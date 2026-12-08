#!/usr/bin/env python3
"""把 qq_recap.py 抓下来的录音分享页 HTML 转成结构化 Markdown。

qq_recap.html2md() 是纯正则压缩，遇到 <pre><span class="cl"> 这种逐行包裹的代码会
粘成一行，PART 标题、spec/chain/pcards/prem 等组件也会丢。本脚本用 BeautifulSoup
按块类型遍历，尽量还原原文的层级与代码缩进。

用法：
    python qq_recap_md.py "从位运算到 ST 表.html" -o "第12讲_课堂纪要.md"
"""
import argparse
import re
import sys

from bs4 import BeautifulSoup, NavigableString

try:                                   # Windows 控制台默认 GBK：print("✓") 会把整条判据带崩
    import _console; _console.utf8()    # noqa: E402 —— 见 _console.py 的说明
except ImportError:                    # 单独拷走某个脚本时退化为无操作
    pass

LT, GT = '\x01', '\x02'


def raw_text(node) -> str:
    """取纯文本，<br> 记作换行，不动空白。"""
    if isinstance(node, NavigableString):
        return str(node)
    parts = []
    for ch in node.children:
        if getattr(ch, 'name', None) == 'br':
            parts.append('\n')
        else:
            parts.append(raw_text(ch))
    return ''.join(parts)


def norm(s: str) -> str:
    return re.sub(r'\s+', ' ', s.replace('\u00a0', ' ')).strip()


def inline(node) -> str:
    """行内文本：保留 code / b / i 的 Markdown 语义。"""
    if isinstance(node, NavigableString):
        return re.sub(r'\s+', ' ', str(node).replace(LT, '<').replace(GT, '>'))
    name = getattr(node, 'name', None)
    cls = ' '.join(node.get('class', [])) if name else ''
    if name == 'br':
        return '\n'
    inner = ''.join(inline(c) for c in node.children)
    if name == 'code':
        return '`%s`' % inner.strip()
    if name in ('b', 'strong') and inner.strip():
        return '**%s**' % inner.strip()
    if name in ('i', 'em') and inner.strip():
        return '*%s*' % inner.strip()
    if name == 'sup':
        return '^' + (inner if len(inner) == 1 else '(%s)' % inner)
    if name == 'span' and 'hl' in cls.split():
        return '**%s**' % inner
    if name == 'span' and 'term' in cls.split():
        return '`%s`' % inner
    return inner


def code_block(pre) -> str:
    """<pre class="code"> 里每行是 <span class="cl">，保留缩进。"""
    lines = [raw_text(cl).rstrip() for cl in pre.find_all('span', class_='cl')]
    if not lines:
        lines = [l.rstrip() for l in raw_text(pre).split('\n')]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    indent = min((len(l) - len(l.lstrip()) for l in lines if l.strip()), default=0)
    lines = [l[indent:] if l.strip() else '' for l in lines]
    return '```cpp\n' + '\n'.join(lines) + '\n```'


def list_md(node) -> str:
    out = []
    ordered = node.name == 'ol'
    for i, li in enumerate(node.find_all('li', recursive=False), 1):
        marker = '%d.' % i if ordered else '-'
        out.append('%s %s' % (marker, norm(inline(li))))
    return '\n'.join(out)


def render_spec(node) -> str:
    out = []
    for row in node.find_all('div', class_='spec-row'):
        k = row.find(class_='spec-k')
        v = row.find(class_='spec-v')
        if k and v:
            out.append('- **%s**：%s' % (norm(inline(k)), norm(inline(v))))
    return '\n'.join(out)


def render_mech(node) -> str:
    out = []
    for row in node.find_all('div', class_='mech-row'):
        k = row.find('span', class_='mech-k')
        codes = [norm(inline(c)) for c in row.find_all('code')]
        mut = row.find('span', class_='mech-mut')
        head = '**%s**' % norm(inline(k)) if k else ''
        body = '，'.join(c for c in codes if c)
        line = '- ' + head + ('：' + body if body else '')
        if mut:
            line += '（%s）' % norm(inline(mut))
        out.append(line)
    return '\n'.join(out)


def render_chain(node) -> str:
    out = []
    for step in node.find_all('div', class_='chain-step'):
        h = step.find(class_='cs-h')
        n = step.find(class_='cs-n')
        p = step.find('p')
        no = norm(inline(n)) if n else ''
        title = norm(inline(h)).replace(no, '', 1).strip().strip('*').strip() if h else ''
        line = '%s. **%s**' % (no or '?', title)
        if p:
            line += ' — %s' % norm(inline(p))
        out.append(line)
    return '\n'.join(out)


def render_pcards(node) -> str:
    out = []
    for card in node.find_all('article', class_='pcard'):
        top = card.find(class_='pc-top')
        h4 = top.find('h4') if top else None
        ptype = top.find(class_='ptype') if top else None
        title = norm(inline(h4)) if h4 else ''
        tag = norm(inline(ptype)) if ptype else ''
        out.append('\n#### %s%s\n' % (title, '（%s）' % tag if tag else ''))
        p = card.find('p')
        if p:
            out.append(norm(inline(p)) + '\n')
        ul = card.find('ul')
        if ul:
            out.append(list_md(ul) + '\n')
    return '\n'.join(out).strip('\n')


def render_prem(node) -> str:
    h = node.find(['h4', 'h5'])
    p = node.find('p')
    title = norm(inline(h)) if h else ''
    body = norm(inline(p)) if p else ''
    return '- **%s**：%s' % (title, body) if title else '- ' + body


def render_cx(fig) -> str:
    """复杂度对比条：三行「做法 + 复杂度 + 说明」。"""
    rows = []
    for item in fig.select('.cx > div'):
        name = item.find(class_='cx-name')
        if not name:
            continue
        spans = name.find_all('span')
        label = norm(inline(spans[0])) if spans else ''
        tag = norm(inline(spans[1])) if len(spans) > 1 else ''
        bars = [norm(inline(b)) for b in item.find_all(class_='cx-bar')]
        rows.append('| %s | %s | %s |' % (label, tag, ' ／ '.join(bars)))
    if not rows:
        return ''
    md = ['| 做法 | 复杂度 | 说明 |', '| --- | --- | --- |'] + rows
    note = fig.find(class_='cx-note')
    if note:
        md.append('')
        md.append('*%s*' % norm(inline(note)))
    return '\n'.join(md)


def render_figure(fig, out):
    """figure.dv：SVG 只留标题与题注，交互 Demo 留标签与说明。"""
    title = fig.get('data-visual-title', '')
    vtype = fig.get('data-visual-type', '')
    tag = fig.find('span', class_='demo-tag')
    cap = fig.find('figcaption')

    cx = fig.find('div', class_='cx')
    if cx:
        label = norm(inline(cap)) or title
        out.append('\n**%s**\n' % title if title else '')
        out.append(render_cx(fig) + '\n')
        if label and norm(inline(cap)):
            pass
        return

    if tag:
        out.append('\n> **%s**\n' % norm(inline(tag)))
        # Demo 的状态栏文字对理解有帮助，收集非空提示
        for sel in ('.qp-hint', '.qp-msg', '.kp-hint', '.demo-hint'):
            el = fig.select_one(sel)
            if el and norm(inline(el)):
                out.append('%s\n' % norm(inline(el)))
    elif title:
        out.append('\n> **图示 · %s**\n' % title)

    if cap and norm(inline(cap)):
        out.append('*%s*\n' % norm(inline(cap)))
    elif vtype:
        out.append('*%s*\n' % vtype.split('｜')[-1])


def convert(html: str) -> str:
    soup = BeautifulSoup(html, 'lxml')
    page = soup.find('div', class_='page') or soup.body
    out = []

    hero = page.find('header', class_='hero')
    if hero:
        kicker = hero.find('p', class_='kicker')
        if kicker:
            out.append('> ' + norm(inline(kicker)) + '\n')
        h1 = hero.find('h1')
        if h1:
            out.append('# ' + norm(inline(h1)) + '\n')
        sub = hero.find('p', class_='sub')
        if sub:
            out.append(norm(inline(sub)) + '\n')

    for part in page.find_all('section', class_='part', recursive=False):
        head = part.find('div', class_='part-head')
        if head:
            no = head.find('span', class_='part-no')
            h2 = head.find('h2')
            title = norm(inline(h2)) if h2 else ''
            label = norm(inline(no)) if no else ''
            out.append('---\n')
            out.append('## %s · %s\n' % (label, title) if label else '## %s\n' % title)

        for mod in part.find_all('section', class_='mod', recursive=False):
            tab = mod.find('div', class_='mod-tab')
            if tab:
                no = tab.find('span', class_='mod-no')
                h3 = tab.find('h3')
                t = norm(inline(h3)) if h3 else ''
                n = norm(inline(no)) if no else ''
                out.append('### %s %s\n' % (n, t) if n else '### %s\n' % t)

            for el in mod.children:
                name = getattr(el, 'name', None)
                if not name or name == 'template':
                    continue
                cls = set(el.get('class', []))
                if name == 'div' and 'mod-tab' in cls:
                    continue
                if name == 'p':
                    txt = norm(inline(el))
                    if txt:
                        out.append(txt + '\n')
                elif name == 'pre':
                    out.append(code_block(el) + '\n')
                elif name == 'figure':
                    render_figure(el, out)
                elif name == 'table':
                    out.append(convert_table(el) + '\n')
                elif name in ('ul', 'ol'):
                    out.append(list_md(el) + '\n')
                elif name == 'div':
                    if 'mech' in cls:
                        s = render_mech(el)
                    elif 'spec' in cls:
                        s = render_spec(el)
                    elif 'chain' in cls and 'chain-step' not in cls:
                        s = render_chain(el)
                    elif 'pcards' in cls:
                        s = render_pcards(el)
                    elif 'prem' in cls:
                        s = render_prem(el)
                    elif 'common' in cls:
                        s = '**小结**：' + norm(inline(el))
                    elif 'chip-row' in cls:
                        s = ' '.join('`%s`' % norm(inline(c))
                                     for c in el.find_all(class_=re.compile(r'^chip'))
                                     if norm(inline(c)))
                    elif 'flow' in cls:
                        s = '\n'.join('%d. **%s** — %s' % (i + 1, norm(inline(b)), norm(inline(sp)))
                                      for i, (b, sp) in enumerate(
                                          (n.find('b'), n.find('span'))
                                          for n in el.find_all(class_='fnode')))
                    else:
                        s = ''
                    if s:
                        out.append(s + '\n')

    md = '\n'.join(out)
    md = re.sub(r'[ \t]+\n', '\n', md)
    md = re.sub(r'\n{3,}', '\n\n', md)
    return md.strip() + '\n'


def convert_table(tbl) -> str:
    rows = []
    for tr in tbl.find_all('tr'):
        cells = [norm(inline(c)) for c in tr.find_all(['td', 'th'])]
        if cells:
            rows.append(cells)
    if not rows:
        return ''
    width = max(len(r) for r in rows)
    out = []
    for i, cells in enumerate(rows):
        out.append('| ' + ' | '.join(cells + [''] * (width - len(cells))) + ' |')
        if i == 0:
            out.append('|' + '|'.join([' --- '] * width) + '|')
    return '\n'.join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('html')
    ap.add_argument('-o', '--out', default='')
    a = ap.parse_args()
    md = convert(open(a.html, encoding='utf-8').read())
    if a.out:
        open(a.out, 'w', encoding='utf-8').write(md)
        print('写入 %s（%d 字符）' % (a.out, len(md)))
    else:
        sys.stdout.write(md)


if __name__ == '__main__':
    main()
