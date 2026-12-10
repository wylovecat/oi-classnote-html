#!/usr/bin/env python3
"""把 brief 里的纪要原文转成 **typ 草稿**（v15.2）。

## 为什么

v15.1 实测：一讲 25 分钟里，**15 分钟在往 typ 里敲正文**——而正文的内容
brief 里已经按题归好了（`gen_brief` 从纪要摘的段落）。敲的那些字不是「想」出来的，
是「搬 + 改语气」，完全可以先给一份草稿，人只做编辑。

产物是 `.build/typ-draft.typ`：

```typst
== A0921 快速幂 | 取余运算

=== 思路分析

*目的*：…
把 b 写成二进制 …
```

把它贴进 `课堂笔记.typ` 的对应题号下面，再按课堂语气改。**不自动写进 typ**——
草稿是「让人少打字」，不是「替人决定正文」。

## 转换不做的事

- 不做完整 Typst 排版（表格 → ```text 围栏，公式 → 反引号）；
- 不猜 `#tip` / `#warn`（那是讲课判断，草稿里只留正文）；
- 转不动的原样保留——它只是草稿，后面还有一轮人工核对。
"""
import argparse
import html as htmlmod
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

try:
    import _console; _console.utf8()
except ImportError:
    pass

import gen_brief            # noqa: E402  —— 复用它的「节 → 题」映射
import typ_skeleton         # noqa: E402
import typst_html           # noqa: E402


def read(p):
    with io.open(p, encoding='utf-8') as f:
        return f.read()


def _inline(t):
    """行内：`<code>` → 反引号、`<b>` → 单星、尖括号/#/@/$ 转义。"""
    slots = []

    def stash(html_piece):
        slots.append(html_piece)
        return '\x00%d\x00' % (len(slots) - 1)

    t = re.sub(r'<code[^>]*>(.*?)</code>',
               lambda m: stash('`%s`' % htmlmod.unescape(re.sub(r'<[^>]+>', '', m.group(1)))),
               t, flags=re.S)
    t = re.sub(r'<(b|strong)>(.*?)</\1>',
               lambda m: stash('*%s*' % re.sub(r'<[^>]+>', '', m.group(2))),
               t, flags=re.S)
    t = re.sub(r'<[^>]+>', '', t)
    t = htmlmod.unescape(t)
    # Typst 行内标记里这些字符会咬人：`<x>` 被当 label、`#` 是表达式、`@` 是引用
    t = (t.replace('\\', '\\\\').replace('<', '\\<').replace('>', '\\>')
          .replace('#', '\\#').replace('@', '\\@'))
    t = re.sub(r'\s+', ' ', t).strip()
    for i, frag in enumerate(slots):
        t = t.replace('\x00%d\x00' % i, frag)
    return t


def html_to_typ(frag):
    """一小段纪要 HTML → Typst 段落列表（草稿用，不追求排版）。"""
    out = []
    # ① 表格：整块塞进 ```text 围栏（草稿阶段对得齐就行，不做真排版）
    for m in re.finditer(r'<table.*?</table>', frag, re.S):
        rows = re.findall(r'<tr[^>]*>(.*?)</tr>', m.group(0), re.S)
        lines = []
        for r in rows:
            cells = [htmlmod.unescape(re.sub(r'<[^>]+>', '', c)).strip()
                     for c in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', r, re.S)]
            if cells:
                lines.append(' | '.join(cells))
        if lines:
            out.append('```text\n%s\n```' % '\n'.join(lines))
    frag = re.sub(r'<table.*?</table>', ' ', frag, flags=re.S)

    # ② 列表 → `- ` 行
    for m in re.finditer(r'<[uo]l.*?</[uo]l>', frag, re.S):
        items = [_inline(x) for x in re.findall(r'<li[^>]*>(.*?)</li>', m.group(0), re.S)]
        items = [x for x in items if x]
        if items:
            out.append('\n'.join('- ' + x for x in items))
    frag = re.sub(r'<[uo]l.*?</[uo]l>', ' ', frag, flags=re.S)

    # ③ 其余块：按 </p> / </div> / </h4> / <br> 切块，**整块**转。
    #    这样 `<div class="step"><span>尝试一 ✗</span><b>起点+终点</b><p>…</p></div>`
    #    会输出成一行「尝试一 ✗ 起点 + 终点 能查，但空间…」——草稿里够用了。
    #    旧写法只取 <p>，把 step 卡片的标签整片丢了（「能查，但空间 O(N²)…」不知道在说哪条）。
    frag = re.sub(r'<(script|style|figcaption)[^>]*>.*?</\1>', ' ', frag, flags=re.S)
    frag = re.sub(r'</(p|div|h4|li|tr|section|blockquote)>', '\x01', frag, flags=re.I)
    frag = re.sub(r'<br\s*/?>|</t[dh]>', '\x01', frag, flags=re.I)
    for chunk in frag.split('\x01'):
        txt = _inline(chunk)
        if not txt or txt.startswith('交互'):
            continue                      # Demo 的操作说明不是讲解
        out.append(txt)
    return [x for x in out if x.strip()]


def plain_to_typ(text):
    """纯文本兜底：按行分组，管道多的连续行塞进 ```text（那张表就还能对着看）。"""
    out, buf = [], []

    def flush():
        if buf:
            out.append('\n'.join(_inline(x) for x in buf))
            buf.clear()

    for ln in (text or '').split('\n'):
        ln = ln.strip()
        if not ln:
            continue
        if ln.count('|') >= 2:
            buf.append(ln)
        else:
            flush()
            out.append(_inline(ln))
    flush()
    rows = [x for x in out if x.count('|') >= 2]
    if rows:
        out = ['```text\n%s\n```' % '\n'.join(rows)] + [x for x in out if x not in rows]
    return '\n\n'.join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--build-dir', default='.build')
    ap.add_argument('--out', default=None, help='默认 <build-dir>/typ-draft.typ')
    ap.add_argument('--budget', type=int, default=1600, help='每题最多多少字（默认 1600）')
    a = ap.parse_args()

    root = os.path.abspath(a.root)
    bdir = os.path.join(root, a.build_dir)
    typ_path = os.path.join(root, '课堂笔记.typ')
    if not os.path.exists(typ_path):
        sys.exit('找不到 课堂笔记.typ')
    typ = read(typ_path)
    info = typ_skeleton.parse(typ)
    pre = typst_html.parse_lesson(typ)

    recaps = sorted([p for p in os.listdir(os.path.join(root, '.recap'))
                     if p.endswith('.html')]) if os.path.isdir(os.path.join(root, '.recap')) else []
    if not recaps:
        sys.exit('没有 .recap/*.html —— 先跑 qq_recap.py 或用 bootstrap --recap')
    recap = read(os.path.join(root, '.recap', recaps[-1]))
    secs = gen_brief.assign_sections(gen_brief.recap_sections(recap), info['questions'])

    by_q = {}
    for s in secs:
        if s['q'] and s['text']:
            by_q.setdefault(s['q'], []).append(s)

    L = ['// 本讲 typ 正文草稿（由 gen_typ_draft.py 生成，v15.2）',
         '// 用法：把每题的「=== 思路分析」整段贴进 课堂笔记.typ 对应题号下面，',
         '//       再按课堂语气改（删掉唠嗑、补上你自己讲的那几句、加 #tip / #warn）。',
         '// 已经写过 思路分析 的题不会出现在这里。', '']
    stats = []
    for q, name, _sec in info['questions']:
        if (pre.get(q) or {}).get('body'):
            stats.append((q, 0, '已有思路分析，跳过'))
            continue
        chunks = by_q.get(q, [])
        if not chunks:
            stats.append((q, 0, '纪要里没有能对上的小节'))
            L.append('== %s %s' % (q, name))
            L.append('')
            L.append('=== 思路分析')
            L.append('')
            L.append('// 纪要里没有能对上的小节——这一题自己写。')
            L.append('')
            continue
        body = []
        for s in chunks:
            # 有原始 HTML 就用 HTML 转（保留行内代码与加粗）；没有就退回纯文本
            src = s.get('raw') or ''
            items = html_to_typ(src) if src else [plain_to_typ(s['text'])]
            body.extend(items)
        text = '\n\n'.join(body)
        if len(text) > a.budget:
            text = text[:a.budget].rstrip() + ' …（截断，看 brief 补全）'
        L.append('== %s %s' % (q, name))
        L.append('')
        L.append('=== 思路分析')
        L.append('')
        L.append('// 草稿：小节 %s（改完删掉这行注释）' %
                 ' / '.join(s['title'] for s in chunks))
        L.append('')
        L.append(text)
        L.append('')
        stats.append((q, len(text), '草稿'))

    out = a.out or os.path.join(bdir, 'typ-draft.typ')
    os.makedirs(os.path.dirname(os.path.abspath(out)) or '.', exist_ok=True)
    io.open(out, 'w', encoding='utf-8', newline='\n').write('\n'.join(L) + '\n')
    print('草稿：%s' % out)
    for q, n, why in stats:
        print('  %-7s %5s  %s' % (q, (('%d 字' % n) if n else '—'), why))
    total = sum(n for _q, n, _w in stats)
    print('  合计 %d 字草稿（原样贴进 typ 后再改；`typst compile` 会告诉你语法坏没坏）' % total)
    return 0


if __name__ == '__main__':
    sys.exit(main())