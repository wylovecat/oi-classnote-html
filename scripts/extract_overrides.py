#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从**已有成品**里把「只存在于页面里」的短文本收回 `overrides.json`。

背景（v15.46）：接手别人的讲次（有成品 HTML、没有 .build）时，`bootstrap` 能从
typ 重建出结构，但下面这几类短文本 typ 里没有、只在页面上：

    qtag        题卡右上角的考点标签（`<span class="qtag">`）
    part_sub    PART 标题下面那句副标题（`<p class="part-sub">`）
    fig_note    图件下面那句「该看哪一块」（`<p class="fig-note">`）
    sub         首屏那句概括（`<p class="sub">`）
    description 分享卡片的摘要（`<meta name="description">`）

它们本来就有存放处——`.build/overrides.json`（v15.21 起的机制，`build.py` 在
产物层最后一步套用）。缺的只是**反向入口**：从旧页面读一遍写进去。
没有它，接手之后要么手抄十几处，要么整份重建后正文倒退
（算法七第 10 讲实测：11185 → 10017 字符、多出 5 处 `TODO 标签`）。

用法：
    python scripts/extract_overrides.py --root <讲次目录> --html <旧成品.html> [--apply]

默认只报告（打印提取到多少条）；加 `--apply` 才写 `.build/overrides.json`。
写入是**合并**：已有的键不动，只补缺的——所以可以在 bootstrap 之后跑，
也可以反复跑。

为什么用正则而不是解析器：成品是本工具自己生成的 HTML，这几处结构固定；
而且 `build.py` 的 `apply_overrides()` 用的就是这套模式（正反两向必须一致，
否则一边能写、另一边套不上）。
"""
import argparse
import html as htmllib
import io
import json
import os
import re
import sys


def _plain(s):
    """把 <b>/<span> 之类的内联标签去掉，留纯文本（写回时会被转义）。"""
    s = re.sub(r'<[^>]+>', '', s)
    return htmllib.unescape(s).strip()


def _bad(s):
    """空、或者还是占位符的，别写进 overrides —— 写进去等于把 TODO 固化。"""
    return (not s) or ('TODO' in s)


def extract(page):
    """→ dict(overrides 片段)。只收「有内容且不是占位符」的条目。"""
    ov = {}

    # qtag：题号 + 题名后面紧跟的那一个
    tags = {}
    for m in re.finditer(
            r'<span class="qid">([^<]+)</span>\s*<h3[^>]*>.*?</h3>\s*'
            r'<span class="qtag">(.*?)</span>', page, re.S):
        q, t = m.group(1).strip(), _plain(m.group(2))
        if not _bad(t):
            tags[q.upper()] = t
    if tags:
        ov['qtag'] = tags

    # PART 副标题：<h2>名称</h2> 后面紧跟的那个 .part-sub
    subs = {}
    for m in re.finditer(r'<h2>([^<]+)</h2>\s*<p class="part-sub">(.*?)</p>',
                         page, re.S):
        name, t = m.group(1).strip(), _plain(m.group(2))
        if not _bad(t):
            subs[name] = t
    if subs:
        ov['part_sub'] = subs

    # 图注：figure 的 data-visual-id → 它后面那条 .fig-note
    notes = {}
    for m in re.finditer(
            r'data-visual-id="([^"]+)"[\s\S]*?</figure>\s*(?:<!--[^>]*-->\s*)*'
            r'<p class="fig-note">(.*?)</p>', page, re.S):
        fid, t = m.group(1).strip(), _plain(m.group(2))
        if not _bad(t):
            notes[fid] = t
    if notes:
        ov['fig_note'] = notes

    m = re.search(r'<p class="sub">(.*?)</p>', page, re.S)
    if m:
        t = _plain(m.group(1))
        if not _bad(t):
            ov['sub'] = t

    m = re.search(r'<meta name="description" content="([^"]*)"', page)
    if m:
        t = htmllib.unescape(m.group(1)).strip()
        if not _bad(t):
            ov['description'] = t

    return ov


def merge(old, new):
    """已有的键不动，只补缺的；同键位下按条目补齐（不覆盖已有条目）。"""
    out = dict(old or {})
    for k, v in new.items():
        if isinstance(v, dict):
            cur = dict(out.get(k) or {})
            for kk, vv in v.items():
                cur.setdefault(kk, vv)
            out[k] = cur
        else:
            out.setdefault(k, v)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.', help='讲次目录（含 .build/）')
    ap.add_argument('--html', required=True, help='要提取的成品 HTML')
    ap.add_argument('--build-dir', default='.build')
    ap.add_argument('--apply', action='store_true', help='写进 .build/overrides.json')
    a = ap.parse_args()

    root = os.path.abspath(a.root)
    if not os.path.exists(a.html):
        sys.exit('找不到 %s' % a.html)
    with io.open(a.html, encoding='utf-8', errors='replace') as f:
        page = f.read()

    got = extract(page)
    if not got:
        print('! 一条也没提取到 —— 旧页面结构和 overrides 的键对不上（换过模板？）')
        return 1

    print('=== 从成品提取短文本：%s ===' % os.path.basename(a.html))
    print('  qtag       %d 条' % len(got.get('qtag') or {}))
    print('  part_sub   %d 条' % len(got.get('part_sub') or {}))
    print('  fig_note   %d 条' % len(got.get('fig_note') or {}))
    print('  sub        %s' % ('有' if got.get('sub') else '—'))
    print('  description %s' % ('有' if got.get('description') else '—'))

    ov_path = os.path.join(root, a.build_dir, 'overrides.json')
    old = {}
    if os.path.exists(ov_path):
        try:
            with io.open(ov_path, encoding='utf-8') as f:
                old = json.load(f)
        except ValueError:
            print('! 现有 overrides.json 不是合法 JSON，将整体重写')
    out = merge(old, got)

    if not a.apply:
        print('\n（只报告；写回加 --apply → %s）' % ov_path)
        return 0

    os.makedirs(os.path.dirname(ov_path), exist_ok=True)
    with io.open(ov_path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2, sort_keys=True)
    print('\n写入 %s（合并后 qtag %d / part_sub %d / fig_note %d）'
          % (ov_path, len(out.get('qtag') or {}), len(out.get('part_sub') or {}),
             len(out.get('fig_note') or {})))
    print('下一步：iterate.py --root %s（build 会在产物层套用这些短文本）' % root)
    return 0


if __name__ == '__main__':
    sys.exit(main())
