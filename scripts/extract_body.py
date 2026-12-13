#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把**只存在于旧页面里**的正文，导出成「可直接粘进 typ」的 Typst 片段。

背景（v15.52）：v14 之前的讲次常常是这样落笔的——页面先手工写好（`.build` 是
v14 老排法），typ 后来才补，而且只补了 `=== 板书分析` 与 `=== 代码实现`。
于是**讲解**（题意 / 状态怎么来的 / 公式 / 边界 / 根怎么找）只存在于页面里：

    typ 5.2 KB（骨架 + 4 段 AC 代码）
    页面 8603 字符正文（其中 1841 字 typ 里没有）

`gen_typ_body --apply` 对这份老排法写回 **0 题**（它认的是现行题卡结构），
所以只能人工搬。本脚本把「要搬什么」整理成粘上就能编译的 Typst：

    python scripts/extract_body.py --root <讲次目录> [--html <旧成品.html>] [--out f.md]

输出（默认打到 stdout）按题分块：

    ## A1295 树节点
    ```typ
    === 思路分析
    <题意段>
    === 状态就是题面那句话
    <段落 / 公式 / 列表>
    ```
    演示图与图注（不用抄，重建时由 --accept-legacy 从旧分段带走）

为什么转义要复用 `gen_typ_back.to_typst()`：那是「HTML → Typst」唯一的一份实现，
`# $ _ * < > ~` 的转义口径必须与回写 `#warn` 时一致，否则同一段文字一处能编译、
另一处报 `unclosed delimiter`。

不搬的有四类，都是 typ 里已有的：题面卡（由 `班测/*.md` 生成）、易错点（`#warn`）、
AC 代码（`oiAssist:note:code`）、板书图（`oiAssist:note:image`）。
"""
import argparse
import glob
import io
import os
import re
import sys

from bs4 import BeautifulSoup

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_typ_back          # noqa: E402 —— to_typst：HTML → Typst 的唯一实现
import typ_skeleton          # noqa: E402
import _typfile              # noqa: E402 —— typ 文件名

# 这些块不用搬：它们的来源不是页面
SKIP_CLASS = ('qhead', 'spec', 'code-wrap', 'warn')


def _cls(node):
    return set(node.get('class') or [])


def _typst(node):
    """一个 HTML 块 → 规整过的 Typst 文本。"""
    txt = gen_typ_back.to_typst(node)
    txt = '\n'.join(ln.rstrip() for ln in txt.split('\n'))
    return re.sub(r'\n{3,}', '\n\n', txt).strip()


def cards(html):
    """→ [(题号, [(小节名 or None, Typst 文本)], [(种类, 文本)])]。

    小节名 `None` 表示「还没进任何 `===`」——那几段是题意，落到 `=== 思路分析`。
    """
    soup = BeautifulSoup(html, 'lxml')
    out = []
    for card in soup.select('section.mod[id]'):
        qid = (card.get('id') or '').upper()
        if not qid:
            continue
        prose, notes = [], []
        cur = None
        for ch in card.children:
            name = getattr(ch, 'name', None)
            if name is None:
                continue
            if _cls(ch) & set(SKIP_CLASS):
                continue
            if name == 'h4' and 'sub' in _cls(ch):
                title = ch.get_text(' ', strip=True)
                # 「代码实现」那一节的内容就是 typ 里的代码块，整段跳过
                cur = '__code__' if title == '代码实现' else title
                continue
            if cur == '__code__':
                continue
            if name == 'figure':
                notes.append(('交互演示图', _typst(ch)))
                continue
            if name == 'p' and 'fig-note' in _cls(ch):
                notes.append(('图注', _typst(ch)))
                continue
            if name == 'details':           # 板书图：typ 里已有 #image
                continue
            if name in ('p', 'ul', 'ol', 'div'):
                text = _typst(ch)
                if text and not text.startswith('TODO'):
                    prose.append((cur, text))
        out.append((qid, prose, notes))
    return out


def render(root, blocks, src_name=''):
    """→ 一份 markdown（可直接看，也可整块复制）。"""
    typ_p = _typfile.typ_of(root)
    titles = {}
    if os.path.exists(typ_p):
        try:
            with io.open(typ_p, encoding='utf-8') as f:
                titles = {q: t for q, t, _ in typ_skeleton.parse(f.read())['questions']}
        except Exception:                       # noqa: BLE001 —— 标题只是装门面
            titles = {}

    total = sum(len(t) for _, pr, _ in blocks for _, t in pr)
    noted = sum(len(t) for _, _, no in blocks for _, t in no)
    L = ['# %s：旧页面里的正文（手搬到 typ 用）' % (src_name or os.path.basename(root.rstrip('/\\'))),
         '',
         '这一讲的 typ 只有骨架（板书图 / 代码 / 易错点），讲解只写在页面里。',
         '',
         '下面的代码块已按 `gen_typ_back.to_typst()` 同一套规则转成 Typst 源码，',
         '**整块复制，贴到该题 `== <题号> <题名>` 之后、`=== 板书分析` 之前**。',
         '',
         '已排除（typ 里已有，不用搬）：题面卡 · 易错点 `#warn` · AC 代码 · 板书图。',
         '',
         '要搬的正文 **%d 字**；另有 %d 字是演示图与图注，**不用抄**——'
         % (total, noted),
         '`bootstrap --force --accept-legacy` 会把旧分段里的图件抽进 `.build/svg` 带走。',
         '']
    for qid, prose, notes in blocks:
        L += ['## %s %s' % (qid, titles.get(qid, '')), '']
        if not prose:
            L += ['（这一题的正文都在 typ 里，没东西要搬）', '']
        else:
            L.append('```typ')
            last = '\x00'
            for sec, text in prose:
                if sec != last:
                    L += ['=== %s' % ('思路分析' if sec is None else sec), '']
                    last = sec
                L += [text, '']
            while L and L[-1] == '':
                L.pop()
            L += ['```', '']
        if notes:
            L += ['演示图与图注（**不用抄**，仅供核对）：', '']
            L += ['- **%s**：%s' % (k, t.replace('\n', ' ')) for k, t in notes]
            L.append('')
    return '\n'.join(L) + '\n'


def find_html(root, explicit=None):
    if explicit:
        return explicit
    cand = [p for p in glob.glob(os.path.join(root, '*课堂笔记*.html'))
            if not os.path.basename(p).startswith('.')]
    if not cand:
        sys.exit('没找到成品 HTML（*课堂笔记*.html）—— 用 --html 指定')
    return sorted(cand, key=os.path.getmtime)[-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--html', default=None, help='旧成品 HTML（默认最新一份 *课堂笔记*.html）')
    ap.add_argument('--out', default=None, help='写到文件（默认打印到 stdout）')
    a = ap.parse_args()

    root = os.path.abspath(a.root)
    src = find_html(root, a.html)
    blocks = cards(io.open(src, encoding='utf-8').read())
    if not blocks:
        sys.exit('%s 里没有题卡（section.mod[id]）——这份页面不是本工具生成的？' % src)
    md = render(root, blocks, os.path.basename(src))
    if a.out:
        d = os.path.dirname(os.path.abspath(a.out))
        if d:
            os.makedirs(d, exist_ok=True)
        io.open(a.out, 'w', encoding='utf-8', newline='\n').write(md)
        print('写出 %s（%d 题 / 正文 %d 字）'
              % (a.out, len(blocks), sum(len(t) for _, pr, _ in blocks for _, t in pr)))
    else:
        sys.stdout.write(md)


if __name__ == '__main__':
    main()
