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

# 与 typ_skeleton.HINT_PARTS 同一份名单：`= 作业布置` 里的 `== A…` 是提示，
# 不是题卡，正文要留在这一节里（别在第一个 `==` 处截断）。
HINT_PARTS = ('作业布置', '作业安排')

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
    # Typst 的反斜杠转义是**写法**，不是内容：`\#` `\>` `\_` 在页面上应该只是
    # `#` `>` `_`。不还原的话反斜杠会被一起印出来——算法七第 10 讲的成品里
    # 就有 2 处可见的 `\_`（`gen_typ_back._text()` 转义时写进去的，转回来时没人拆）。
    # `*` 与 `_` 先用占位符藏起来再还原：它们要先让粗体/下标正则看不到，否则
    # `\*a\*` 会被配成一对粗体——转义的意思正是「别解释这个字符」。
    s = s.replace('\\*', '\x01').replace('\\_', '\x02')
    s = re.sub(r'\\([\\#@$<>^~`])', r'\1', s)
    s = html.escape(s)
    s = re.sub(r'\*([^*\n]+)\*', r'<b>\1</b>', s)          # Typst 粗体是单星
    s = re.sub(r'(?<![\w/])([A-Za-z]+)_([A-Za-z0-9]+)(?![\w/])',
               r'\1<sub>\2</sub>', s)
    s = s.replace('\x01', '*').replace('\x02', '_')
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
            mh = re.fullmatch(r'===\s+(.+)', para)          # 小节标题（`=== 名称`）
            if mh:
                out.append('<h4 class="sub">%s</h4>' % inline(mh.group(1)))
            elif re.fullmatch(r'\$[^$]+\$', para, re.S):       # 独占一行的公式
                out.append('<div class="formula">%s</div>'
                           % html.escape(_math(para[1:-1])))
            elif re.fullmatch(r'\x02T\d+\x02', para):          # 表格占位符（v15.35）
                # 表格是块级元素，不能包进 <p>：`<p><table>` 会被浏览器自动闭合，
                # 段落间距与实际 DOM 不一致（联系图上看得出表格上下多一块空白）。
                out.append(para)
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
    """把一段正文里的 **`#warn` 块**摘出来，返回 (纯正文, [callout html])。

    v15.3 修：以前 `#tip` / `#note` 也一起被摘走、当成「易错点」。
    但教师 typ 里 `=== 关键思路` 的正文**整段就写在一个 `#tip[…]` 里**
    （老模板的默认写法，算法四第 11 讲、算法四/01 迭代版都是），摘走之后正文变成 0 字，
    卡片上只剩一个「提示」框顶在易错点位置——题面/思路全空，看起来像 typ 没写。
    现在只有 `#warn` 算易错点；`#tip/#note` 留在正文里（`blocks()` 会把它
    原样排成提示框，位置不动）。
    """
    warns, rest = [], txt
    while True:
        m = re.search(r'#warn\[', rest)
        if not m:
            break
        kind, body, end = _take_callout(rest, m.start())
        warns.append(_callout(kind, body))
        rest = rest[:m.start()] + rest[end + 1:]
    # 空 callout（老模板 `=== 关键思路` 下面只留 `#tip[\n\n]`）要整块删掉：
    # 留着会渲染成一个空的「提示」框，题面卡的 purpose 还会被它占走
    # （历史 typ 里这种空壳很常见：旧讲次还没填内容时就是 `#tip[\n\n]`）。
    while True:
        m = re.search(r'#(?:warn|tip|note)\[', rest)
        if not m:
            break
        _k, body, end = _take_callout(rest, m.start())
        if len(re.sub(r'\s+', '', body)) >= 8:
            break
        rest = rest[:m.start()] + rest[end + 1:]
    return rest, warns


# v15：小节名不统一是常态，**别名不认就静默丢掉 70% 的预填**。
# 老师这一讲写 `=== 思路分析`，下一讲可能写 `=== 思路`（算法七第 10 讲）、
# `=== 解题思路`、或者把「题意」单独拆成一节（`=== 题意` + `=== 思路`）。
# 只认字面 `思路分析` 时，`scaffold --prefill` 一句话都填不出来，
# 而它只在最后打印「typ 里没解析出『思路分析』」——人往往已经写了一半才发现。
THINK_SECS = ('思路分析', '思路', '解题思路', '分析', '讲解')
MEAN_SECS = ('题意', '目的', '题目大意', '题意与思路', '考点')

# v15.3：**别名不能只认字面相等**。教师真实 typ 里小节多半叫
# `=== 关键思路`（老模板的默认名），而 THINK_SECS 里只有
# `思路 / 思路分析 / 解题思路 / 分析 / 讲解` —— 一个都不等，
# 于是整讲预填 0 字，脚本只在最后打一行「检查小节名」。
# 实测 19 份真实 typ / 76 题：可预填 **3 题（1 份）→ 45 题（12 份）**。
# 所以判据改成「规范化后包含关键词」：关键思路 / 核心思路 / 思路与代码 /
# 复杂度分析 / 解题讲解 都算思路类。
THINK_KEYS = ('思路', '讲解', '题解')
MEAN_KEYS = ('题意', '目的', '大意', '考点')


def _norm_sec(title):
    return re.sub(r'[\s：:·、，,。.；;（）()【】\[\]「」“”"\'’]+', '', title or '')


def sec_kind(title):
    """`=== 小节名` → 'think' / 'mean' / None。

    先按精确别名（历史行为），再按关键词包含（v15.3）。
    顺序有意：`题意与思路` 这种复合节仍按精确表算「题意」，
    否则它的正文会被当成思路正文重复排一遍。
    """
    t = _norm_sec(title)
    if t in THINK_SECS:
        return 'think'
    if t in MEAN_SECS:
        return 'mean'
    if any(k in t for k in THINK_KEYS):
        return 'think'
    if any(k in t for k in MEAN_KEYS):
        return 'mean'
    return None


def _strip_bom(t):
    """去掉 UTF-8 BOM：它贴在第一个 `=` 前面时，那一节标题会静默丢失。"""
    return t.lstrip('\ufeff') if t else t


# 这些小节名只是「正文」的通用叫法：卡片本身已经有「思路分析」标题，
# 不要再把 `=== 关键思路` 排成一个小标题。
GENERIC_THINK = ('思路分析', '思路', '解题思路', '关键思路', '核心思路', '分析',
                 '讲解', '题解')


WARN_SECTION = ('易错', '常见错误', '踩坑', '坑点')


def _is_warn_section(title):
    """老师会单独写一个 `=== 易错点` 小节（真讲次：算法四第 11 讲，6 个）。
    它是易错块的**正文形式**，要变成 `.callout.warn`，而不是混进思路正文。"""
    return any(k in (title or '') for k in WARN_SECTION)


def _skip_section(title):
    """不是讲解正文的小节：图由 build.py 取，代码逐字比对，都不该进正文。"""
    t = re.sub(r'\s+', '', title or '')
    if any(k in t for k in ('代码', '板书', '图解', '图示', '图片')):
        return True
    return t.startswith('图')


# Typst 里以 `#函数(` 开头的**指令行**（`#mindmap(...)`、`#figure(...)`、`#raw(...)`）：
# 它们不是正文，页面上也渲染不出来；`#note[` / `#tip[` / `#warn[` 是方括号内容块，不在此列。
CALL_LINE = re.compile(r'^\s*#([A-Za-z_][\w-]*)\s*\(')
CONTENT_CALLS = {'note', 'tip', 'warn'}


def _call_info(line):
    """这一行是不是 typst 指令 → (函数名, 未闭合括号深度)；不是就 None。"""
    m = CALL_LINE.match(line)
    if not m or m.group(1) in CONTENT_CALLS:
        return None
    return m.group(1), line.count('(') - line.count(')')


# 只有**表格类**指令要留 TODO：它装的是文字内容，学生要读到。
# `#mindmap` / `#quote-flow` 这些是老师用 figment 现画的示意图，本来就不在
# 这个 HTML 的范围内（真实讲次里一节能有 4~5 个），逐个 TODO 会把页面逼成作业现场。
TODO_DIRECTIVES = ('tbl', 'table', 'grid')


def _directive_todo(name):
    if name not in TODO_DIRECTIVES:
        return ''
    return ('TODO typ 指令 #%s：这一段在 typ 里是表格，未自动转换——'
            '按原稿补成 HTML 表格' % name)



# ---------------- Typst 表格 → HTML ----------------

def _match_pair(s, i, op='(', cl=')'):
    """`s[i] == op` → 配对闭括号的下标；找不到返回 -1。"""
    depth = 0
    for k in range(i, len(s)):
        if s[k] == op:
            depth += 1
        elif s[k] == cl:
            depth -= 1
            if depth == 0:
                return k
    return -1


def _top_brackets(s):
    """取出 `s` 里**顶层**的 `[...]` 内容（嵌套括号算在同一段里）。"""
    out, i, n = [], 0, len(s)
    while i < n:
        if s[i] == '[':
            j = _match_pair(s, i, '[', ']')
            if j < 0:
                break
            out.append(s[i + 1:j])
            i = j + 1
        else:
            i += 1
    return out


def _split_top(s):
    """按顶层逗号切（括号/方括号里的逗号不算）。"""
    out, buf, depth = [], [], 0
    for ch in s:
        if ch in '([{':
            depth += 1
        elif ch in ')]}':
            depth -= 1
        if ch == ',' and depth == 0:
            out.append(''.join(buf))
            buf = []
        else:
            buf.append(ch)
    if ''.join(buf).strip():
        out.append(''.join(buf))
    return [x.strip() for x in out]


def _cell(text):
    inner = inline(text.strip())
    # Typst 里 `\` 是强制换行；表格单元里常用来分两行
    return inner.replace('\\', '<br>')


def html_table(call):
    """把 `#tbl(… table.header(...), […] …)` 转成 `<table class="cx-table">`。

    老师的讲次里表格不少（组合数学第 10 讲一讲 6 张），而且都是 `#tbl` 这个
    自定的包装：`columns:` 给列宽、`table.header(...)` 给表头、其余顶层 `[...]`
    按行列顺序排。解析失败返回 None（调用方会留一句 TODO，不静默丢）。
    """
    try:
        open_at = call.index('(')
        close_at = call.rindex(')')
        inner = call[open_at + 1:close_at]
        headers = []
        m = re.search(r'table\.header\s*\(', inner)
        if m:
            h0 = m.end() - 1
            h1 = _match_pair(inner, h0)
            headers = _top_brackets(inner[h0 + 1:h1])
            inner = inner[:m.start()] + inner[h1 + 1:]
        cells = _top_brackets(inner)
        # 列数：columns: (a, b, c) / columns: 3 / 表头个数
        ncol = 0
        m = re.search(r'columns\s*:\s*\(', inner)
        if m:
            c0 = m.end() - 1
            c1 = _match_pair(inner, c0)
            ncol = len([x for x in _split_top(inner[c0 + 1:c1]) if x])
        else:
            m = re.search(r'columns\s*:\s*(\d+)', inner)
            ncol = int(m.group(1)) if m else 0
        ncol = ncol or len(headers) or len(cells)
        if not cells or ncol <= 0:
            return None
        out = ['<table class="cx-table">']
        if headers:
            out.append('<thead><tr>%s</tr></thead>'
                       % ''.join('<th>%s</th>' % _cell(h) for h in headers))
        out.append('<tbody>')
        for r in range(0, len(cells), ncol):
            row = cells[r:r + ncol]
            out.append('<tr>%s</tr>' % ''.join('<td>%s</td>' % _cell(c) for c in row))
        out.append('</tbody></table>')
        return '\n'.join(out)
    except Exception:      # noqa: BLE001 —— 解析失败就交给调用方留 TODO
        return None


TABLE_CALL = re.compile(r'(?m)^[ \t]*#(tbl|table)\s*\(')


def stash_tables(text):
    """把顶层 `#tbl(…)` / `#table(…)` 换成占位符，返回 (文本, [HTML 表格])。

    在**按行解析之前**做：调用可能跨十几行，先整块扣掉，后面的行循环就不用
    跟踪括号深度了。占位符用控制字符，`blocks()` 不会动它，最后再换回来。
    """
    out, tables, i = [], [], 0
    while True:
        m = TABLE_CALL.search(text, i)
        if not m:
            out.append(text[i:])
            break
        out.append(text[i:m.start()])
        open_at = m.end() - 1
        close_at = _match_pair(text, open_at)
        if close_at < 0:
            out.append(text[m.start():])
            break
        call = text[m.start():close_at + 1]
        html = html_table(call)
        if html:
            out.append('\n\x02T%d\x02\n' % len(tables))
            tables.append(html)
        else:
            out.append('\nTODO typ 表格：这一段没能自动转换，按原稿补成 HTML 表格\n')
        i = close_at + 1
    return ''.join(out), tables


def unstash(html, tables):
    if not tables or not html:
        return html
    for idx, t in enumerate(tables):
        html = html.replace('\x02T%d\x02' % idx, t)
    return html

def parse_lesson(typ_text):
    """按题号取出「目的 / 思路正文 / 易错块」。

    **一条题下面可能有好几个讲解小节**，而且名字是内容相关的
    （`=== 样例拆解：9 种组合怎么算`、`=== 为什么常规做法会崩`、`=== 五步构造`）。
    v15.20 之前只认「思路类」那一个名字，于是这类真实 typ 整讲**预填 0 字**：
    组合数学第 10 讲实测 4 题预填 0，而 typ 里明明有 5000 多字讲解。

    现在的规则：除了 `题意/目的/考点`（→ purpose）、`代码/板书/图解`（→ 跳过）
    之外的每个小节，都算正文；内容相关的标题保留成小标题，通用叫法
    （`关键思路` / `思路` …）不重复加标题。

    填不出来就留空（宁可少填，不要错填）。
    """
    typ_text, tables = stash_tables(_strip_bom(typ_text))
    out, cur, sec, buf = {}, None, None, []
    secs = {}                                   # cur -> [(kind, 标题, 文本), …]

    def flush():
        txt = '\n'.join(buf).strip()
        if not (cur and txt):
            return
        # `sec` 为空 = 题目标题与第一个 `===` 之间的内容（典型是回写插入的
        # `#warn[…]`、或老师随手写在题号下的说明）。以前这里直接丢掉了。
        title = sec or ''
        secs.setdefault(cur, []).append((sec_kind(title) if title else None,
                                         title, txt))

    def emit():
        """本节收尾：把收集到的小节拼成 purpose / body / warns。"""
        if not cur:
            return
        items = secs.get(cur, [])
        # 易错块可能写在**任何**小节里（回写工具就插在第一个 `===` 里），
        # 所以先把 `#warn` 从每一节里摘出来，再决定这一节是 purpose 还是正文。
        mean_txts, prose = [], []
        warns = []
        for kind, title, txt in items:
            rest, w = _split_callouts(txt)
            warns.extend(w)
            rest = rest.strip()
            if kind == 'mean':
                if rest:
                    mean_txts.append(rest)
            elif _skip_section(title):
                continue
            elif rest and _is_warn_section(title):
                # `=== 易错点` 这种正文小节 → 易错块（别在页面上出现两次）
                warns.append(_callout('warn', rest))
            elif rest:
                prose.append((kind, title, rest))
        mean_txt = '\n\n'.join(mean_txts)
        purpose = blocks(mean_txt) if mean_txt else ''
        parts = []
        for kind, title, rest in prose:
            if not title or (kind == 'think' and _norm_sec(title) in
                             [_norm_sec(x) for x in GENERIC_THINK]):
                parts.append(rest)
            else:
                parts.append('=== %s\n\n%s' % (title, rest))
        # 兜底：只有一个正文小节、且它没有标题时，首段够短才当 purpose
        # （旧行为，保住「=== 关键思路 里第一段写题意」的写法）。
        if not purpose and len(parts) == 1 and not parts[0].startswith('==='):
            paras = [p.strip() for p in re.split(r'\n\s*\n', parts[0]) if p.strip()]
            if paras:
                first = re.sub(r'^\*?(目的|目标|题意)\*?\s*[:：]\s*', '', paras[0])
                plain = re.sub(r'<[^>]+>', '', blocks(first))
                looks_mean = bool(re.match(r'^\*?(目的|目标|题意)\*?\s*[:：]',
                                           paras[0]))
                # 只有一段时别把它当 purpose：否则这段就"消失"了（body 空 → TODO）。
                # 真讲次（算法五第 12 讲 A1756）就一段 76 字的思路，被判成题意，
                # 卡片上「思路」成了空的。带「题意：」前缀的除外。
                if looks_mean or (len(plain) <= 120 and len(paras) > 1):
                    purpose = blocks(first)
                    parts = ['\n\n'.join(paras[1:])] if paras[1:] else []
        out[cur]['purpose'] = unstash(purpose, tables) if purpose else purpose
        out[cur]['body'] = unstash(blocks('\n\n'.join(parts)), tables)
        out[cur]['warns'] = [unstash(w, tables) for w in warns]

    call_depth = 0
    for ln in typ_text.split('\n'):
        if call_depth > 0:          # 多行 typst 调用的续行
            call_depth += ln.count('(') - ln.count(')')
            continue
        if ln.lstrip().startswith('#image('):
            continue                # 图由 build.py 从结构化字段取
        info = _call_info(ln)
        if info:
            name, call_depth = info
            todo = _directive_todo(name)
            if todo:
                buf.append(todo)
            continue
        mq = re.match(r'^==\s+([A-Za-z]+\d{3,4})\s+(.*)$', ln)
        ms = re.match(r'^===\s+(.*)$', ln)
        if mq:
            flush()
            if cur:
                emit()
            buf = []
            cur, sec = mq.group(1), None
            out[cur] = {'name': mq.group(2).strip(), 'purpose': '', 'body': '',
                        'warns': []}
        elif ln.startswith('= '):
            flush()
            if cur:
                emit()
            cur, sec, buf = None, None, []
        elif ms:
            flush()
            buf = []
            sec = ms.group(1).strip()
        elif cur:
            # `//` 注释不是正文（`// >>> audio-sync:idea:…` 这类标记块）。
            if ln.lstrip().startswith('//'):
                continue
            buf.append(ln)
    flush()
    if cur:
        emit()
    return out


def parse_sections(typ_text):
    typ_text, tables = stash_tables(_strip_bom(typ_text))
    """`= 学习目标` / `= 作业布置` / `= 下节预告` 这类一级小节 → HTML 片段。

    这三节的正文老师每次都写了（几条目标、作业清单、下讲内容），
    而 scaffold 以前只给它们留一句 `TODO 这一段的内容`——等于让人重打一遍。
    遇到 `== xxx` 就收尾：那是题目卡部分，走 `parse_lesson()`，不在这里重复。
    """
    out, cur, buf = {}, None, []

    def flush():
        if cur:
            body = blocks('\n'.join(buf).strip())
            body = unstash(body, tables)
            if body.strip():
                out[cur] = body

    call_depth = 0
    for ln in typ_text.split('\n'):
        if call_depth > 0:
            call_depth += ln.count('(') - ln.count(')')
            continue
        if ln.lstrip().startswith('#image('):
            continue
        info = _call_info(ln)
        if info:
            name, call_depth = info
            todo = _directive_todo(name)
            if todo:
                buf.append(todo)
            continue
        m1 = re.match(r'^=\s+(.+?)\s*$', ln)      # 一级标题（`=` 后必须有空格）
        m2 = re.match(r'^==\s+', ln)
        if m1:
            flush()
            cur, buf = m1.group(1).strip(), []
        elif m2:
            # `==` 二级标题有两种：
            #   · 题目（`== A1234 题名`）→ 本节结束，走 parse_lesson；
            #   · 不是题目（`== 内容提要` / `== 图解` / 作业提示）→ **留在本节**，
            #     降一级当小标题。真实讲次（算法四第 11 讲）的 `= 学习目标` 下面是
            #     `== 内容提要` + 一串 bullet；旧实现一见到 `==` 就截断，
            #     「学习目标」整节成了空，页面上多一个「TODO 学习目标：这一段的内容」。
            if not re.match(r'^==\s+[A-Za-z]+\d{3,4}\b', ln) \
                    or any(h in (cur or '') for h in HINT_PARTS):
                buf.append('===' + ln[2:])
            else:
                flush()
                cur, buf = None, []
        elif cur:
            # `//` 注释与 `#image(...)` 都不是正文：前者是 oiAssist 的标记块，
            # 后者由 build.py 从 images 配置里取。漏掉这一条会让「知识纲要」的
            # 正文开头出现一整行 `// >>> oiAssist:note:section-image:知识纲要`,
            # 而且它会一路变成 PART 副标题（算法七第 9 讲实测，verify 不查这一项）。
            if ln.lstrip().startswith('//') or ln.lstrip().startswith('#image('):
                continue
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
