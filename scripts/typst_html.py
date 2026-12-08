#!/usr/bin/env python3
"""Typst 课堂笔记 → HTML 片段的**最小**转换器（v14）。

## 只解决一件事：让 `scaffold.py --prefill` 有正文可填

一节课的「思路 / 易错点」老师已经写在 typ 里了。以前的做法是：scaffold 生成
一片黄底 TODO，人再照 typ 重打一遍——**打字时间比思考时间长**，这是「完善笔记」
慢的主因之一。现在把 typ 的 `=== 思路分析` 正文与 `#warn[ … ]` 直接转成 HTML
段落预填进题卡，人只剩：核对、补课堂原话、把纪要图搬进来。

## 取舍：不做完整 Typst 解析

- **不引第三方库**（typst 的 Python 绑定要编译，装不上就没有这条快路）；
- **不追求还原排版**，只保证「内容对、可读、`verify.py` 认」：
  行内公式 → `<code>`，强调 → `<b>`，列表 → `<ul>`，`#warn` → callout；
- 转不动的写法**原样保留**（宁可页面上一行怪字，也别悄悄吞掉内容）——
  它只是**草稿**，后面还有一轮人工核对。

## 已知不做的事

- 多行公式的排版（`#table` / 分式 / 求和）→ 转成等宽段落，不做数学排版；
- `#image` / `#raw` 块 → 跳过（图与代码由 build.py 从 typ 的结构化字段取）；
- 交叉引用 `@label`、`#figure` 图注 → 保留原文。
"""
import html
import re

# `$…$` 里常见的记号 → 读得出来的字符
MATH_WORDS = [
    (r'\\times', '×'), (r'\\approx', '≈'), (r'\\leq', '≤'), (r'\\geq', '≥'),
    (r'\\le\b', '≤'), (r'\\ge\b', '≥'), (r'\\ne\b', '≠'), (r'\\pm', '±'),
    (r'\\cdot', '·'), (r'\\quad', '　'), (r'\\,', ' '), (r'\\;', ' '),
    (r'\\alpha', 'α'), (r'\\beta', 'β'), (r'\\log', 'log'), (r'\\bmod', 'mod'),
    (r'\\max', 'max'), (r'\\min', 'min'), (r'\\sum', 'Σ'), (r'\\in\b', '∈'),
    (r'\\to\b', '→'), (r'\\cdots', '…'), (r'\\dots', '…'),
    (r'\\left', ''), (r'\\right', ''), (r'\\\{', '{'), (r'\\\}', '}'),
]

CALLOUT_ICO = {'warn': '易错点', 'tip': '提示', 'note': '注意'}


def _math(s):
    """`$…$` 的内容 → 一行能读的文本。"""
    t = s.strip()
    for pat, rep in MATH_WORDS:
        t = re.sub(pat, rep, t)
    t = t.replace('"', '').replace('\\', '')
    return re.sub(r'\s+', ' ', t).strip()


def inline(s):
    """行内 Typst → HTML：行内公式、`代码`、*强调*、下标、转义与实体。"""
    slots = []

    def stash(html_piece):
        slots.append(html_piece)
        return '\x00%d\x00' % (len(slots) - 1)

    s = re.sub(r'\$([^$]+)\$', lambda m: stash('<code>%s</code>'
                                               % html.escape(_math(m.group(1)))), s)
    s = re.sub(r'`([^`]+)`', lambda m: stash('<code>%s</code>'
                                             % html.escape(m.group(1))), s)
    s = html.escape(s)
    s = re.sub(r'\*([^*\n]+)\*', r'<b>\1</b>', s)          # Typst 粗体是单星
    s = re.sub(r'(?<![\w/])([A-Za-z]+)_([A-Za-z0-9]+)(?![\w/])',
               r'\1<sub>\2</sub>', s)
    for i, frag in enumerate(slots):
        s = s.replace('\x00%d\x00' % i, frag)
    return s.strip()


def _take_callout(s, start):
    """从 `#warn[` 的位置切出配对括号里的内容，返回 (kind, body, end_index)。"""
    m = re.match(r'#(warn|tip|note)\[', s[start:])
    depth, i = 0, start + m.end() - 1
    while i < len(s):
        if s[i] == '[':
            depth += 1
        elif s[i] == ']':
            depth -= 1
            if depth == 0:
                break
        i += 1
    return m.group(1), s[start + m.end():i], i


def _callout(kind, body):
    cls = kind if kind in CALLOUT_ICO else 'note'
    return ('<div class="callout %s">\n  <span class="ico">%s</span>\n'
            '  <span>%s</span>\n</div>' % (cls, CALLOUT_ICO[cls],
                                           blocks(body, callout_inner=True)))


def blocks(s, callout_inner=False):
    """块级 Typst → HTML：`#warn[ ]` 块 / 列表 / 段落 / 独占一行的公式。"""
    s = (s or '').strip()
    if not s:
        return ''
    out = []

    # 1) 强调块：先切出来，块前的内容递归处理
    while True:
        m = re.search(r'#(warn|tip|note)\[', s)
        if not m:
            break
        kind, body, end = _take_callout(s, m.start())
        out.append(blocks(s[:m.start()], callout_inner))
        out.append(_callout(kind, body))
        s = s[end + 1:]
    s = s.strip()

    # 2) 列表 + 段落：逐行扫，`+ `/`- ` 连续行收成一个 <ul>
    buf, items = [], []

    def flush_list():
        if items:
            out.append('<ul>%s</ul>' % ''.join('<li>%s</li>' % inline(x)
                                               for x in items))
            items.clear()

    def flush_text():
        text = '\n'.join(buf).strip()
        buf.clear()
        if not text:
            return
        for para in re.split(r'\n\s*\n', text):
            para = para.strip()
            if not para:
                continue
            if re.fullmatch(r'\$[^$]+\$', para, re.S):       # 独占一行的公式
                out.append('<div class="formula">%s</div>'
                           % html.escape(_math(para[1:-1])))
            elif callout_inner:
                out.append(inline(para.replace('\n', ' ')))
            else:
                out.append('<p>%s</p>' % inline(para.replace('\n', ' ')))

    for ln in s.split('\n'):
        m = re.match(r'^\s*[+-]\s+(.*)$', ln)
        if m:
            if not items and buf:
                flush_text()
            items.append(m.group(1))
        else:
            flush_list()
            buf.append(ln)
    flush_list()
    flush_text()
    return '\n'.join(x for x in out if x)


def _split_callouts(txt):
    """把一段正文里的 callout 块摘出来，返回 (纯正文, [callout html])。"""
    warns, rest = [], txt
    while True:
        m = re.search(r'#(warn|tip|note)\[', rest)
        if not m:
            break
        kind, body, end = _take_callout(rest, m.start())
        warns.append(_callout(kind, body))
        rest = rest[:m.start()] + rest[end + 1:]
    return rest, warns


def parse_lesson(typ_text):
    """按题号取出「目的 / 思路正文 / 易错块」。

    返回 `{题号: {'name', 'purpose', 'body', 'warns'}}`。只认
    `== A1234 题名` 与其下的 `=== 思路分析`；其余小节（板书分析 / 代码实现）
    跳过——图和代码由 build.py 从结构化字段取，不从这里走。

    填不出来就留空（宁可少填，不要错填）：人看到 TODO 会补，看到错内容会以为是自己的。
    """
    out, cur, sec, buf = {}, None, None, []

    def flush():
        if not (cur and sec == '思路分析'):
            return
        txt = '\n'.join(buf).strip()
        if not txt:
            return
        rest, warns = _split_callouts(txt)
        paras = [p.strip() for p in re.split(r'\n\s*\n', rest) if p.strip()]
        purpose = ''
        if paras:
            first = re.sub(r'^\*?(目的|目标|题意)\*?\s*[:：]\s*', '', paras[0])
            purpose = blocks(first)
            paras = paras[1:]
        out[cur]['purpose'] = purpose
        out[cur]['body'] = blocks('\n\n'.join(paras))
        out[cur]['warns'] = warns

    for ln in typ_text.split('\n'):
        mq = re.match(r'^==\s+([A-Za-z]+\d{3,4})\s+(.*)$', ln)
        ms = re.match(r'^===\s+(.*)$', ln)
        if mq:
            flush()
            buf = []
            cur, sec = mq.group(1), None
            out[cur] = {'name': mq.group(2).strip(), 'purpose': '', 'body': '',
                        'warns': []}
        elif ln.startswith('= '):
            flush()
            cur, sec, buf = None, None, []
        elif ms:
            flush()
            buf = []
            sec = ms.group(1).strip()
        elif cur:
            buf.append(ln)
    flush()
    return out


def parse_sections(typ_text):
    """`= 学习目标` / `= 作业布置` / `= 下节预告` 这类一级小节 → HTML 片段。

    这三节的正文老师每次都写了（几条目标、作业清单、下讲内容），
    而 scaffold 以前只给它们留一句 `TODO 这一段的内容`——等于让人重打一遍。
    遇到 `== xxx` 就收尾：那是题目卡部分，走 `parse_lesson()`，不在这里重复。
    """
    out, cur, buf = {}, None, []

    def flush():
        if cur:
            body = blocks('\n'.join(buf).strip())
            if body.strip():
                out[cur] = body

    for ln in typ_text.split('\n'):
        m1 = re.match(r'^=\s+(.+?)\s*$', ln)      # 一级标题（`=` 后必须有空格）
        m2 = re.match(r'^==\s+', ln)
        if m1:
            flush()
            cur, buf = m1.group(1).strip(), []
        elif m2:
            flush()
            cur, buf = None, []
        elif cur:
            buf.append(ln)
    flush()
    return out


if __name__ == '__main__':
    import sys
    if len(sys.argv) < 2:
        sys.exit('用法：python typst_html.py 课堂笔记.typ   # 打印每题解析到的内容量\n'
                 '（这个文件是给 scaffold.py / gen_brief.py 引用的库，一般不单独跑）')
    info = parse_lesson(open(sys.argv[1], encoding='utf-8').read())
    for q, v in info.items():
        plain = re.sub(r'<[^>]+>', '', v['purpose'] + ' ' + v['body'])
        print('== %s %s  目的=%d字 正文=%d字 易错=%d块'
              % (q, v['name'], len(re.sub(r'<[^>]+>', '', v['purpose'])),
                 len(re.sub(r'<[^>]+>', '', v['body'])), len(v['warns'])))
        print('   ', plain[:110].replace('\n', ' '))
