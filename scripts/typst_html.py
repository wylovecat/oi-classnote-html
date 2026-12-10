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
            mh = re.fullmatch(r'===\s+(.+)', para)          # 小节标题（`=== 名称`）
            if mh:
                out.append('<h4 class="sub">%s</h4>' % inline(mh.group(1)))
            elif re.fullmatch(r'\$[^$]+\$', para, re.S):       # 独占一行的公式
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


def parse_lesson(typ_text):
    typ_text = _strip_bom(typ_text)
    """按题号取出「目的 / 思路正文 / 易错块」。

    返回 `{题号: {'name', 'purpose', 'body', 'warns'}}`。认
    `== A1234 题名` 与其下的「思路类」小节（见 `THINK_SECS`，含 `思路分析`
    / `思路` / `解题思路` 等别名）与「题意类」小节（`MEAN_SECS`）；
    其余小节（板书分析 / 代码实现）跳过——图和代码由 build.py 从结构化字段取。

    填不出来就留空（宁可少填，不要错填）：人看到 TODO 会补，看到错内容会以为是自己的。
    """
    out, cur, sec, buf = {}, None, None, []
    secs = {}                                   # 本题已收集的小节：{类别: 文本}

    def flush():
        kind = sec_kind(sec) if sec else None
        txt = '\n'.join(buf).strip()
        if cur and kind and txt:
            secs.setdefault(cur, {})[kind] = txt

    def emit():
        """本节收尾：把收集到的小节拼成 purpose / body / warns。"""
        if not cur or cur not in secs:
            return
        got = secs[cur]
        think = got.get('think', '')
        mean = got.get('mean', '')
        rest, warns = _split_callouts(think)
        paras = [p.strip() for p in re.split(r'\n\s*\n', rest) if p.strip()]
        purpose = blocks(mean) if mean else ''
        if not purpose and paras:
            first = re.sub(r'^\*?(目的|目标|题意)\*?\s*[:：]\s*', '', paras[0])
            plain = re.sub(r'<[^>]+>', '', blocks(first))
            # 只有「像一句话题意」才拿来当 purpose：带「目的/题意：」前缀，
            # 或者本身就短。否则会把整段思路（常见 300~800 字，甚至一个
            # `#tip[…]` 块）塞进题面卡第一行——比留空更难发现。
            looks_mean = bool(re.match(r'^\*?(目的|目标|题意)\*?\s*[:：]', paras[0]))
            if looks_mean or len(plain) <= 120:
                purpose = blocks(first)
                paras = paras[1:]
        if not purpose:
            # 只有「思路」没有「题意」时，题目卡的第一段会用题面卡兜底；
            # 这里留空比拿正文首段冒充目的好——那是「思路」，不是「这题让你做什么」。
            purpose = ''
        out[cur]['purpose'] = purpose
        out[cur]['body'] = blocks('\n\n'.join(paras))
        out[cur]['warns'] = warns

    for ln in typ_text.split('\n'):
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
            # `//` 注释不是正文：`// >>> audio-sync:idea:A0612` 这类标记块会出现在
            # 思路小节里，漏掉的话正文末尾会多出一行「// <<< audio-sync:idea:A0612」
            # （v15.3 实测：算法四第 11 讲三张卡全带着这行）。代码围栏在
            # `=== 代码实现` 下，不在思路小节里，所以这里按行丢注释是安全的。
            if ln.lstrip().startswith('//'):
                continue
            buf.append(ln)
    flush()
    if cur:
        emit()
    return out


def parse_sections(typ_text):
    typ_text = _strip_bom(typ_text)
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
            # `= 作业布置` 里的 `== A0912 …（作业提示）` 是提示、不是题卡：
            # 它不结束本节，降一级当小标题，正文照常收集（v15.5，见 typ_skeleton.HINT_PARTS）。
            if any(h in (cur or '') for h in HINT_PARTS):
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
