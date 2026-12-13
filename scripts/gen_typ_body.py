#!/usr/bin/env python3
"""把成品 HTML 的题卡正文回写成 typ 的 `=== 思路分析`（v15.40）。

## 为什么

现代写法是「正文写进 typ，分段只是生成物」——这样 `bootstrap --force` /
`finish.py` 重建时不会丢东西。但人在 HTML 里改语气更快（`<code>`、`<b>` 直接写），
写到一半再手工转成 Typst 语法，既慢又容易踩 `#` / `$` / `*` 的转义坑。

这个工具补上最后一段：HTML → Typst，按题写回 typ 的讲解小节。

    python scripts/gen_typ_body.py --root . --check     # 只报告：每题 HTML 多少字、typ 多少字
    python scripts/gen_typ_body.py --root . --apply     # 写回 typ（原文件先备份）

规则：

- 只写**讲解小节**（`=== 思路分析` 这类，或题号下第一个 `===`）；
  `= 学习目标` / `= 作业布置` / `= 下节预告` 不动——那几节本来就是老师写的。
- `#warn[…]` 从页面的 `.callout.warn` 重新生成；`#tip` / `#note` 同理。
- 图（`<!--__SVG_…__-->`）与图注（`.fig-note`）**跳过**：它们由 build.json 管，
  写进 typ 只会变成第二份。
- 题面卡（`.spec`）、代码（`pre.code`）、板书（`details.board`）跳过。
- 空卡（正文只有 TODO）不写，避免把骨架写进 typ。
"""
import argparse
import html as htmlmod
import io
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

try:
    import _console; _console.utf8()
except ImportError:
    pass

CARD = re.compile(r'<section class="mod" id="([a-zA-Z]+\d{3,4}[a-z0-9]*)">(.*?)</section>',
                  re.S)
QHEAD = re.compile(r'<div class="qhead">.*?</div>\s*', re.S)
STRIP = re.compile(r'<!--.*?-->', re.S)
SKIP_BLOCK = re.compile(r'<(div class="spec"|pre\b|details\b|figure\b|script\b).*?</\1>',
                        re.S)
FIG_NOTE = re.compile(r'<p class="fig-note">.*?</p>', re.S)
CALLOUT = re.compile(r'<div class="callout (warn|tip|note)">\s*'
                     r'<span class="ico">[^<]*</span>\s*<span>(.*?)</span>\s*</div>', re.S)

TYP_SPECIAL = re.compile(r'([\\#$@*`<>_\[\]])')


def esc(t):
    """正文文本 → Typst 安全文本（先把特殊字符转义，再加标记）。"""
    return TYP_SPECIAL.sub(r'\\\1', t)


def inline(s):
    """HTML 行内 → Typst 行内：<code>/<b>/<br>/&amp; 之类。"""
    slots = []

    def stash(piece):
        slots.append(piece)
        return '\x00%d\x00' % (len(slots) - 1)

    s = re.sub(r'<code[^>]*>(.*?)</code>',
               lambda m: stash('`%s`' % htmlmod.unescape(m.group(1))
                                  .replace('`', chr(92) + '`')),
               s, flags=re.S)
    s = re.sub(r'<(b|strong)[^>]*>(.*?)</\1>', lambda m: stash('*%s*' % m.group(2)), s, flags=re.S)
    s = re.sub(r'<br\s*/?>', lambda m: stash('\n'), s)
    s = re.sub(r'<[^>]+>', '', s)
    s = esc(htmlmod.unescape(s))
    for i, frag in enumerate(slots):
        s = s.replace('\x00%d\x00' % i, frag)
    return s.strip()


def html_to_typ(body):
    """题卡正文（HTML 片段）→ Typst 文本。

    按**出现顺序**逐块转换。早先的写法先 sub 掉 callout、再只收集
    p/h4/ul——夹在中间的 `#warn[…]` 于是被整块丢掉（算法五第 13 讲复演时
    typ 的易错点全变成 `易错点 · 草稿`，一查才知道）。现在 callout 也进
    同一个 alternation，谁在前谁先出。
    """
    body = STRIP.sub('', body)
    body = SKIP_BLOCK.sub('', body)
    body = FIG_NOTE.sub('', body)

    out = []
    pat = re.compile(
        r'<h4 class="sub">(.*?)</h4>'
        r'|<ul>(.*?)</ul>'
        r'|<p[^>]*>(.*?)</p>'
        r'|<div class="callout (warn|tip|note)">\s*<span class="ico">[^<]*</span>'
        r'\s*<span>(.*?)</span>\s*</div>', re.S)
    for m in pat.finditer(body):
        if m.group(1) is not None:
            title = inline(m.group(1))
            # 「代码实现 / 板书分析」之后的内容不归正文（代码、板书由 typ 结构化字段管）
            if re.sub(r'[\s*`]', '', title) in ('代码实现', '板书分析', '代码', '板书'):
                break
            out.append('=== ' + title)
        elif m.group(2) is not None:
            items = re.findall(r'<li[^>]*>(.*?)</li>', m.group(2), re.S)
            block = '\n'.join('- ' + inline(x) for x in items if x.strip())
            if block:
                out.append(block)
        elif m.group(3) is not None:
            txt = inline(m.group(3))
            if txt:
                out.append(txt)
        else:
            kind, inner = m.group(4), m.group(5)
            items = [x.strip() for x in re.split(r'<br\s*/?>', inner) if x.strip()]
            if len(items) <= 1 and '<li' in inner:
                items = re.findall(r'<li[^>]*>(.*?)</li>', inner, re.S)
            lines = ['- ' + inline(re.sub(r'^<li[^>]*>|</li>$', '', x).strip())
                     for x in items if x.strip()]
            out.append('#%s[\n%s\n]' % (kind, '\n'.join(lines) if lines else inline(inner)))
    return ('\n\n'.join(out)).strip() + '\n'


SEC_START = re.compile(r'^(===?)\s+(.+?)\s*$')


def replace_section(text, start_idx, new_body):
    """把 `start_idx` 处那个 `===` 小节的正文换成 new_body（保留标题行）。"""
    lines = text[start_idx:].split('\n')
    head = lines[0]
    keep_tail = []
    i = 1
    while i < len(lines):
        ln = lines[i]
        if re.match(r'^\s*(===?|=)\s+\S', ln):
            break
        # 已有的 #warn / #tip / #note 由新正文重建；其余原样保留（图片标记块等）
        keep_tail.append(ln)
        i += 1
    rest = '\n'.join(lines[i:])
    tail_txt = '\n'.join(keep_tail)
    # 保留 typ 自己的图片标记块（`// >>> oiAssist:note:image`）——新正文里没有图
    imgs = re.findall(r'// >>>[^\n]*image[^\n]*\n.*?// <<<[^\n]*\n?', tail_txt, re.S)
    # 页面里的 `<h4 class="sub">思路分析</h4>` 会被转成同名 `===`，去掉重复的那一行
    nb = new_body.strip()
    if nb.startswith(head.strip()):
        nb = nb[len(head.strip()):].lstrip(chr(10)).strip()
    parts = [head, '', nb]
    if imgs:
        parts += ['', '\n'.join(x.strip() for x in imgs)]
    return text[:start_idx] + '\n'.join(parts) + '\n\n' + rest


def cards(root, bdir):
    out = {}
    for p in [os.path.join(bdir, 'template.html')] + \
             sorted(__import__('glob').glob(os.path.join(bdir, 'part*.html'))):
        s = io.open(p, encoding='utf-8').read()
        for m in CARD.finditer(s):
            body = QHEAD.sub('', m.group(2), count=1)
            out[m.group(1).upper()] = body
    return out


def card_sections(typ):
    """题号 → (typ 里的 思路 小节起始下标, 小节名)。只认第一个非「题意/板书/代码」的 ===。"""
    out = {}
    lines = typ.split('\n')
    idx = 0
    cur = None
    starts = []
    for ln in lines:
        m2 = re.match(r'^==\s+([A-Za-z]+\d{3,4})', ln)
        if m2:
            cur = m2.group(1).upper()
            starts = []
        m3 = re.match(r'^===\s+(.+?)\s*$', ln)
        if m3 and cur:
            starts.append((m3.group(1), idx))
        idx += len(ln) + 1
    # 每个题号取第一个「讲解类」小节
    cur = None
    for ln in lines:
        m2 = re.match(r'^==\s+([A-Za-z]+\d{3,4})', ln)
        if m2:
            cur = m2.group(1).upper()
        m3 = re.match(r'^===\s+(.+?)\s*$', ln)
        if m3 and cur and cur not in out:
            name = m3.group(1)
            if name in ('板书分析', '代码实现'):
                continue
            out[cur] = name
    # 找每题的起始偏移
    pos = {}
    cur = None
    for m in re.finditer(r'^==\s+([A-Za-z]+\d{3,4})[^\n]*\n', typ, re.M):
        cur = m.group(1).upper()
        pos.setdefault(cur, m.end())
    res = {}
    for q, name in out.items():
        base = pos.get(q, 0)
        m = re.search(r'^===\s+%s\s*$' % re.escape(name), typ[base:], re.M)
        if m:
            res[q] = base + m.start()
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--build-dir', default='.build')
    ap.add_argument('--typ', default='课堂笔记.typ')
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()

    root = os.path.abspath(a.root)
    bdir = os.path.join(root, a.build_dir)
    typ_p = os.path.join(root, a.typ)
    typ = io.open(typ_p, encoding='utf-8').read()
    cs = cards(root, bdir)
    secs = card_sections(typ)

    plan = []
    for q, body in sorted(cs.items()):
        if q not in secs:
            continue
        new = html_to_typ(body)
        plain = re.sub(r'[\\*`#\[\]]', '', new)
        if len(plain.strip()) < 200 or 'TODO' in new:
            plan.append((q, 0, len(plain), '跳过（正文太短 / 还有 TODO）'))
            continue
        plan.append((q, len(plain), 0, 'ok'))

    for q, n_new, _n_old, note in plan:
        print('%-6s %5d 字  %s' % (q, n_new, note))
    if a.check or not a.apply:
        print('（只报告；写回加 --apply）')
        return 0

    out = typ
    # 从后往前替换，避免偏移失效
    jobs = [(secs[q], html_to_typ(cs[q])) for q, n, _, note in plan if note == 'ok']
    for start, new in sorted(jobs, reverse=True):
        out = replace_section(out, start, new)

    bak = typ_p + '.bak-' + time.strftime('%Y%m%d-%H%M%S')
    shutil.copy2(typ_p, bak)
    io.open(typ_p, 'w', encoding='utf-8', newline='\n').write(out)
    print('写回 %d 题 → %s（备份：%s）' % (len(jobs), typ_p, os.path.basename(bak)))
    print('下一步：bootstrap.py --root . --force（从 typ 重建）→ iterate.py --fast')
    return 0


if __name__ == '__main__':
    sys.exit(main())
