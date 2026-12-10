#!/usr/bin/env python3
"""从班测的 `*.md` 题面生成 `.spec` 题面卡，并把题意压成一段待润色的草稿。

为什么需要：每讲的题面卡（任务 / 输入 / 输出 / 范围）在五道题里逐字重复，
实测占正文约 20%，而且完全机械——`输入格式`、`输出格式`、`数据范围` 就是
题面里现成的三段。抄五遍没有信息增益，还容易抄错上下界。

**只生成机械的部分**。`思路`、`识别信号`、`易错点` 不生成：
那是讲课的内容，模板化产出会变成套话，这恰恰是这份笔记区别于题解站的地方。

用法：
    # 单题：读班测目录里的 A1895.md，写出 .build/spec/A1895.*
    python gen_spec.py "班测/班测 28865/A1895.md" --out .build/spec

    # 整讲的题一起生成
    python gen_spec.py "班测/班测 28865" --all --out .build/spec

产物：
    <out>/<题号>.spec.html   直接贴进 part*.html 的题面卡
    <out>/<题号>.intro.md    题意草稿（**必须改写**，见下）

三条设计要点：

1. **范围取「对于全部数据」那一句**，不取子任务表。表格里的分档对卡片太长，
   判断上下界只需要最后那句总结；子任务表在课堂板书里本来就有。
2. **LaTeX 转 house style**：手里已有的卡片写的是 `1 ≤ n, m ≤ 10⁶`、`aᵢ`，
   所以这里把 `$...$` 转成 Unicode 上下标 + 数学符号，而不是原样留 `$...$`
   （HTML 里没人渲染 LaTeX）。
3. **注意行要留住**：`注意：输入输出规模较大…` 这类不是废话，
   它决定了要不要关同步——归到「范围」里，别丢。
"""
import argparse
import glob
import html
import os
import re
import sys

try:                                   # Windows 控制台默认 GBK：print("✓") 会把整条判据带崩
    import _console; _console.utf8()    # noqa: E402 —— 见 _console.py 的说明
except ImportError:                    # 单独拷走某个脚本时退化为无操作
    pass

# ---------- LaTeX → 纯文本 ----------

SUP = str.maketrans('0123456789+-()n', '⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁽⁾ⁿ')
SUB = {'i': 'ᵢ', 'j': 'ⱼ', 'k': 'ₖ', 'n': 'ₙ', 'm': 'ₘ',
       '1': '₁', '2': '₂', '3': '₃', '4': '₄', '0': '₀'}

SYMBOLS = [
    # 先处理带花括号的「取模」写法，否则 `\bmod` 会残留在正文里（实测发生过）
    (r'\\pmod\{([^{}]*)\}', r'(mod \1)'),
    (r'\\bmod', 'mod'),
    (r'\\mod(?![a-zA-Z])', 'mod'),
    (r'\\leqslant', '≤'), (r'\\leq', '≤'), (r'\\le(?![a-zA-Z])', '≤'),
    (r'\\geqslant', '≥'), (r'\\geq', '≥'), (r'\\ge(?![a-zA-Z])', '≥'),
    # `\lt` / `\gt` 是 `\le` / `\ge` 的「严格」版本，题面里写成
    # `$n(1\lt n \lt 10)$` 很常见。符号表里没有它俩时，残留判据会把
    # 整张卡判红（A0612 实测），而修法本该只是补一条映射。
    (r'\\lt(?![a-zA-Z])', '<'), (r'\\gt(?![a-zA-Z])', '>'),
    (r'\\neq', '≠'), (r'\\ne(?![a-zA-Z])', '≠'),
    (r'\\times', '×'), (r'\\div', '÷'),
    # 多字符的排前面：`\cdots` / `\ldots` 必须先于 `\cdot` / `\ldot` 匹配，
    # 否则 `\cdots` 会被吃成 `·` + 残留的 `s`（实测出现过 `·s`）。
    (r'\\cdots', '…'), (r'\\ldots', '…'), (r'\\dots', '…'),
    (r'\\cdot', '·'),
    (r'\\sim', '~'), (r'\\approx', '≈'),
    (r'\\sum', 'Σ'), (r'\\prod', '∏'),
    (r'\\in(?![a-zA-Z])', '∈'), (r'\\infty', '∞'),
    # 同余与取整：CRT / 数论题面里高频，漏了就会留下 `\equiv` 触发残留判据
    (r'\\equiv', '≡'), (r'\\pm', '±'), (r'\\mp', '∓'),
    (r'\\lfloor\s*', '⌊'), (r'\\rfloor', '⌋'),
    (r'\\lceil\s*', '⌈'), (r'\\rceil', '⌉'),
    (r'\\lvert|\\rvert|\\vert', '|'),
    (r'\\left\||\\right\|', ''),
    (r'\\%', '%'),
    # 箭头：`$u \to v$` 在题面里表示有向边，残留的 `\to` 会触发残留判据
    # （A0956 实测）。`\rightarrow` / `\Rightarrow` 同族，一起收。
    (r'\\rightarrow', '→'), (r'\\Rightarrow', '⇒'),
    (r'\\leftarrow', '←'), (r'\\Leftarrow', '⇐'),
    (r'\\to(?![a-zA-Z])', '→'),
    (r'\\mapsto', '↦'),
    # 其他常见的「看着像标点」的命令
    (r'\\ast', '∗'), (r'\\star', '⋆'),
    (r'\\ldots', '…'),
    (r'\\textbf\{([^{}]*)\}', r'\1'), (r'\\emph\{([^{}]*)\}', r'\1'),
    (r'\\operatorname\{([^{}]*)\}', r'\1'),
    # 反斜杠+空格是 LaTeX 的「薄空格」，常见于 `$n\ (1\le N)$`。
    # 不处理会留下 `n\ (1≤ N)` 这种残渣（实测出现过）。
    (r'\\[ ]', ' '),
    (r'\\quad|\\qquad|\\,|\\;|\\:', ' '),
]

# 花括号在 LaTeX 里两种身份：**分组**（`\frac{a}{b}`，最后要删掉）和
# **字面量**（`\{0,1\}`，必须留下）。早期实现一律删掉，于是
# `$a_{ij}\in\{0,1\}$` 变成 `aᵢj∈\0,1\` —— 反斜杠残留、集合符号丢失，
# 而页面看着只是「有点怪」。用哨兵把字面量先换出来，最后再换回去。
LBRACE, RBRACE = '\x01', '\x02'


def _sup(m):
    return str(m.group(1)).translate(SUP)


def _sub(m):
    s = m.group(1)
    # 逐字符映射：`_{ij}` 要变成 `ᵢⱼ` 而不是 `_ij`。
    # 只要有一个字符没有对应下标字形，就整体退回 `_(xxx)`——
    # 混排（`a_{i2}`）比不写下标更难读。
    if s and all(c in SUB for c in s):
        return ''.join(SUB[c] for c in s)
    if s in SUB:
        return SUB[s]
    # 单字符走不到这里（已被 `_(\w)` 那条正则吃掉），所以这里必然是
    # 多字符且含下标字形的式子，如 `_{N-1}` → `(N-1)`。
    # 括号是必需的：`t_N-1` 会被读成「t 下标 N，再减 1」。
    return '(%s)' % s


def latex_to_text(s: str) -> str:
    """把行内 LaTeX 转成 house style 的纯文本（可放进 <code>）。"""
    # 先把字面花括号换出哨兵，最后再还原（见 LBRACE 注释）
    s = s.replace(r'\{', LBRACE).replace(r'\}', RBRACE)
    # 组合数必须**先**处理：`C_{n+m}^n` 这类同时带下标和上标的写法，
    # 走通用规则会被拆成 `C_n + mⁿ`（实测 A2031 就这么坏过）。
    # house style 是 `C(n+m, n)`，语义也只剩这一种写法。
    s = re.sub(r'C_\{([^{}]*)\}\s*\^\{([^{}]*)\}', r'C(\1, \2)', s)
    s = re.sub(r'C_\{([^{}]*)\}\s*\^(\w)', r'C(\1, \2)', s)
    s = re.sub(r'C_(\w)\s*\^\{([^{}]*)\}', r'C(\1, \2)', s)
    s = re.sub(r'C_(\w)\s*\^(\w)', r'C(\1, \2)', s)
    # \frac{a}{b} -> a/b；`\dfrac` / `\tfrac` 是同一件事的不同排版尺寸，
    # 只认 `\frac` 会留下 `\dfracN×(N-1)2` 这种残渣（A1310 实测踩到）。
    s = re.sub(r'\\(?:d|t)?frac\{([^{}]*)\}\{([^{}]*)\}', r'\1/\2', s)
    # \text{...} / \mathrm{...}
    s = re.sub(r'\\(?:text|mathrm|mathit)\{([^{}]*)\}', r'\1', s)
    for pat, rep in SYMBOLS:
        s = re.sub(pat, rep, s)
    # 兜底：符号表没覆盖到的 `\cmd`（`\gcd` / `\lcm` / `\sin`…）去掉反斜杠，
    # 留可读的函数名。以前这类残留会让整张卡判红、拒绝写盘（A1663 实测）；
    # 函数名本身是通用写法，去掉反斜杠不影响理解。
    s = re.sub(r'\\([a-zA-Z]+)', r'\1', s)
    # 上标：^5 / ^{12}
    s = re.sub(r'\^\{([^{}]*)\}', _sup, s)
    s = re.sub(r'\^(\w)', _sup, s)
    # 下标：_i / _{i}
    s = re.sub(r'_\{([^{}]*)\}', _sub, s)
    s = re.sub(r'_(\w)', _sub, s)
    s = s.replace('{', '').replace('}', '')
    s = s.replace(LBRACE, '{').replace(RBRACE, '}')
    return re.sub(r'\s+', ' ', s).strip()


def inline(s: str) -> str:
    """把一段带 $...$ 的 Markdown 转成 HTML 片段：公式进 <code>。"""
    parts = re.split(r'(\$[^$]+\$)', s)
    out = []
    for p in parts:
        if p.startswith('$') and p.endswith('$') and len(p) > 2:
            t = latex_to_text(p[1:-1])
            if t:
                out.append('<code>%s</code>' % html.escape(t))
        else:
            # 反引号是 Markdown 的行内代码（题面里 `*` `.` 这类棋盘符号最常见）。
            # 原样 escape 会让页面上出现**字面的反引号**，而题面卡看起来
            # 只是「有点怪」——A0816 / A0914 的棋盘描述都是这种写法。
            # 先按反引号切段，成对的转成 <code>，落单的（奇数个）当普通字符。
            buf = []
            for i, seg in enumerate(p.split('`')):
                if i % 2 == 1 and seg and p.count('`') % 2 == 0:
                    buf.append('<code>%s</code>' % html.escape(seg))
                else:
                    buf.append(html.escape(seg.replace('**', '')))
            out.append(''.join(buf))
    return ''.join(out).strip()


# ---------- 解析题面 ----------

HEAD = re.compile(r'^##\s+(.+?)\s*$')
TITLE = re.compile(r'^#\s+(\S+)\s*(.*)$', re.M)


def sections(md: str) -> dict:
    """按 `## 标题` 切段，返回 {标题: 正文}。"""
    out, cur, buf = {}, None, []
    for ln in md.split('\n'):
        m = HEAD.match(ln)
        if m:
            if cur is not None:
                out[cur] = '\n'.join(buf).strip()
            cur, buf = m.group(1), []
        elif cur is not None:
            buf.append(ln)
    if cur is not None:
        out[cur] = '\n'.join(buf).strip()
    return out


def pick_range(hint: str) -> str:
    """从「提示」段里挑出范围信息。

    优先级：`对于全部数据` > `对于 100%` > 最长的 `对于 ...` 行。
    全量那一句一定要有；如果还有分档（`对于 60% 的数据…`），
    把它作为前缀补上——分档常常是「暴力能拿多少分」的关键，别丢。
    表格形式（子任务表）只在没有文字总结时才回退去用。
    """
    if not hint:
        return ''
    lines = [ln.strip() for ln in hint.split('\n') if ln.strip()]

    table = [ln for ln in lines if ln.startswith('|')]
    plain = [ln for ln in lines
             if not ln.startswith('|') and not re.match(r'^[-: |]+$', ln)]

    def clean(s):
        return re.sub(r'^[-*]\s*', '', s).strip()

    full = ''
    for kw in ('对于全部', '对于所有', '保证有'):
        for ln in plain:
            if kw in ln:
                full = clean(ln)
                break
        if full:
            break
    if not full:
        for ln in plain:
            if re.search(r'100\s*\\?%', ln):
                full = clean(ln)
                break

    # 「对于 100% 的数据，」**换行**再写约束（v15.30 实测 A0683）：
    # 题面里那两句被硬换行拆成两行，旧逻辑只取了「对于100%的数据，」，
    # 题面卡的「范围」行于是只剩半句话——**不报错**，学生看不到范围。
    # 判据：全量那行以「，/；/：」结尾，且后面紧跟的行不是另一个「对于」分档。
    if full:
        fi = next((i for i, x in enumerate(plain) if clean(x) == full), -1)
        joined = full
        if fi >= 0 and re.search(r'[，,；;：:]\s*$', joined):
            j = fi + 1
            while j < len(plain):
                nxt = clean(plain[j])
                if (not nxt or '对于' in nxt or re.search(r'\d+\s*\\?%', nxt)
                        or nxt.startswith(('注意', '保证'))):
                    break
                joined = joined.rstrip() + ' ' + nxt
                j += 1
        full = joined

    # 分档（非 100% 的「对于 X% 的数据」）
    parts = []
    for ln in plain:
        c = clean(ln)
        if c == full:
            continue
        # `对于 $100\%$` 已经是 full 本身，别当前缀重复一遍。
        # 百分比可能带反斜杠（`$30\%$`）、也可能裸写（`60%`），两种都要认。
        if '对于' not in c or re.search(r'100\s*\\?%', c):
            continue
        if re.search(r'\d+\s*\\?%', c):
            parts.append(c.rstrip('；;。'))

    # 「子任务#N（X分）」这种按分数分档的写法（洛谷部分老题、以及 A1403）。
    # 它既没有 `%`、也没有「对于全部数据」，旧逻辑会整段丢掉范围——
    # 于是题面卡少一整行，而少一行**不报错**（build 只查卡片存在）。
    # 处理：最后一条（分数最高）就是全量，前面几条作为分档前缀。
    if not full:
        scored = [clean(ln) for ln in plain if re.search(r'子任务\s*#?\s*\d', ln)]
        if scored:
            full = scored[-1]
            parts = [s.rstrip('；;。') for s in scored[:-1]]
            # 子任务之外的补充条件（如「所有操作的高度 h 满足 …」）也要留
            tail = [clean(ln) for ln in plain
                    if ln not in scored and not re.search(r'子任务\s*#?\s*\d', ln)
                    and '对于' not in ln]
            if tail:
                full = full.rstrip('；;。') + '；' + '；'.join(t.rstrip('；;。') for t in tail)

    if not table:
        if parts and full:
            return '；'.join(parts) + '；' + full
        return full or (max((clean(x) for x in plain if '对于' in x),
                            key=len, default=''))

    # 只有子任务表、没有文字总结：抽表里最紧的一行当范围
    if not full:
        rows = [r for r in table[2:] if r.strip('| ')]
        cells = [c.strip() for c in rows[-1].strip('|').split('|')] if rows else []
        if cells:
            return clean('，'.join(x for x in cells[2:] if x))

    # 有文字总结、也有子任务表：把表里的**特殊条件列**压成一句补在后面。
    # 那些条件（「树的形态为一条链」「只有两个黑点」）是判断子任务的依据，
    # 比百分比更有用；只补特殊条件，不搬整张表。
    if table and full:
        special = []
        for r in table[2:]:
            if not r.strip('| '):
                continue
            cells = [c.strip() for c in r.strip('|').split('|')]
            if len(cells) >= 5 and cells[4]:
                special.append(cells[4])
        if special:
            return full.rstrip('。') + '；子任务含：' + '、'.join(special)
    return full


def pick_note(hint: str) -> str:
    """`注意：…` 这类不是废话（决定要不要关同步），单独留住。"""
    for ln in hint.split('\n'):
        ln = ln.strip().lstrip('-* ')
        if ln.startswith('注意'):
            return ln
    return ''


def range_is_thin(rng: str) -> bool:
    """范围行是不是只有一条「注意」而没有真正的规模约束。

    A0623 的题面把规模写进了描述句（`N(1≤N≤100)`、`M(2≤M≤10000)`），
    「提示」段只剩一条 `注意：…有向图…`。于是题面卡的「范围」行变成
    一句提醒，**规模一个数字都没有** —— 而这一行正是学生判断复杂度用的。
    判据：去掉公式后不含任何数字，就算「薄」。
    """
    if not rng:
        return True
    return not re.search(r'\d', rng)


def squeeze_bounds(desc: str) -> str:
    """从描述里抽出带上下界的括号片段，拼成一句范围。

    A0623 这类题面把规模写在描述里（`$N(1\\leq N\\leq 100)$`），
    「提示」段只剩一条注意。第一版回退成「把整段描述塞进范围行」——
    结果题面卡里出现一整段重复的题面，比没有范围更糟。
    这里只挑**含 ≤ / < 的括号内容**，那才是规模。
    """
    out = []
    for m in re.finditer(r'\$([^$]*)\$', desc):
        t = latex_to_text(m.group(1))
        if re.search(r'[≤≥<>]', t) and t not in out:
            out.append(t)
    return '；'.join(out)


def first_para(desc: str, limit=220) -> str:
    """题意草稿：取描述的前一两句，够具体为止。"""
    paras = [p.strip() for p in desc.split('\n') if p.strip()
             and not p.strip().startswith('|')]
    if not paras:
        return ''
    text = ''
    for p in paras:
        text = (text + p) if not text else (text + p)
        if len(latex_to_text(re.sub(r'\$[^$]*\$', 'x', text))) >= limit:
            break
    # 按句号切，别把一句话截半
    sents = re.split(r'(?<=[。！？])', text)
    out, n = '', 0
    for s in sents:
        if n >= limit and out:
            break
        out += s
        n = len(out)
    return out.strip()


def strip_md_media(s: str) -> str:
    """去掉题面里的 Markdown 图片 / 链接（v15.20）。

    洛谷题面常在描述里放样例图：`![](https://cdn.luogu.com.cn/upload/pic/18.png)`。
    以前整张题面卡会被判「残留物」而拒绝生成（C5 的判据写得对，但**处置太重**：
    一张配图不该让四行题面卡全部手写）。现在：图片 → `（题面配图）`，
    `[文字](url)` → `文字`；真正的 LaTeX / `$` / `**` 残渣仍然判红。
    """
    s = re.sub(r'!\[([^\]]*)\]\([^)]*\)',
               lambda m: m.group(1).strip() or '（题面配图）', s)
    s = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', s)
    return s


def parse(md_path: str) -> dict:
    md = open(md_path, encoding='utf-8').read()
    sec = sections(md)
    mt = TITLE.search(md)
    qid = mt.group(1) if mt else os.path.splitext(os.path.basename(md_path))[0]
    name = (mt.group(2).strip() if mt else '')

    desc = sec.get('题目描述', '')
    inp = sec.get('输入格式', '')
    outp = sec.get('输出格式', '')
    hint = sec.get('提示', '')

    desc, inp, outp, hint = (strip_md_media(x) for x in (desc, inp, outp, hint))
    # 块级公式 `$$ … $$`（LaTeX cases / 分式）转不成纯文本。以前整张卡被判残留物、
    # 拒绝写盘，于是只能手写四行（v14.1 的 A1663 就是这样）。现在换成一句占位：
    # 卡片仍然可用（输入/输出/范围都在），公式本身在题面里，学生看原题。
    desc, inp, outp, hint = (re.sub(r'\$\$.*?\$\$', '（公式见原题）', x, flags=re.S)
                             for x in (desc, inp, outp, hint))
    return {
        'id': qid,
        'name': name,
        'desc': desc,
        'input': inp,
        'output': outp,
        'range': pick_range(hint),
        'note': pick_note(hint),
    }


def task_line(desc: str) -> str:
    """「任务」一行：取描述的**最后一句**（题面通常在那里点明要求做什么）。

    拿不到就留一个显眼的占位，让人一眼看到还得自己写——比生成一句
    似是而非的套话好，那种话最容易被原样贴出去。
    """
    # Markdown 的无序列表（`- Add …` / `- Remove …`）不能被 `' '.join` 拍平：
    # A1403 的描述就是「一段话 + 两条操作定义 + 一句结论」，拍平后成了
    # 「…两种操作： - Add L, R, h：… - Remove L, R, h：…」——一条**读不通**的
    # 长句，而题面卡看起来完全正常（不报错、不越界）。
    # 处理：列表项各自成句，句间用「；」分隔。
    lines, buf = [], []
    for ln in desc.split('\n'):
        s = ln.strip()
        if not s or s.startswith('|'):
            continue
        m = re.match(r'^[-*+]\s+(.*)$', s)
        if m:
            buf.append(m.group(1).strip())
        else:
            if buf:
                lines.append('；'.join(buf))
                buf = []
            lines.append(s)
    if buf:
        lines.append('；'.join(buf))
    text = ' '.join(lines)
    # 题面配图被替换成 `（题面配图）` 后，描述里还会留下「（原始状态如上图所示）」
    # 这种指着图的句子——它们进了「任务」行就是噪音（v15.20 实测 A0802）。
    text = re.sub(r'（[^）]*图[^）]*）', '', text)
    # 题面常用「所以，请你…」承接上文；单独摘出来读着突兀，去掉这个连接词。
    text = re.sub(r'^(所以|因此|于是)[，,]\s*', '', text)
    sents = [s.strip() for s in re.split(r'(?<=[。！？])', text) if s.strip()]
    cand = ''
    for s in reversed(sents):
        t = latex_to_text(re.sub(r'\$([^$]*)\$', r'\1', s))
        if re.search(r'求|请计算|请你|输出|最少|最大', t):
            cand = s
            break
    if not cand:
        return '（这里写一句话的任务概括）'
    return inline(cand)


def build_spec(p: dict) -> str:
    """生成题面卡：四行 spec。范围里的「注意」并入范围行，别丢。"""
    def rows(k, v):
        return ('      <div class="spec-row"><span class="spec-k">%s</span>'
                '<span class="spec-v">%s</span></div>' % (k, v))

    # 输入/输出可能多段，压成一句
    def one(s):
        # 同样不能 `' '.join` 拍平：A0623 的输入格式是「第一行… / 第二到
        # 第 M+1 行… / 第 M+2 到第 N+M+1 行…」三条并列，拍平后全连成一句，
        # 「第 2 到第 M+1 行：第 i+1 行…」这种换行处本该断开的位置彻底消失。
        # 换成「；」连接，读起来仍是并列关系。
        items = [x.strip() for x in s.split('\n')
                 if x.strip() and not x.startswith('|')]
        # 原文每段已经以「。」结尾，再补「；」会得到「。；」这种双重标点；
        # 有的题面段末本来就是「；」（A1122 的输出格式「占用一行；」+ 换行），
        # 连起来变成「；；」。两类都去掉再连。
        items = [re.sub(r'[。．.；;，,、]\s*$', '', it) for it in items]
        return inline('；'.join(items) + ('。' if items else ''))

    # 范围与「注意」分成两行：合成一行时，A0623 那种「提示段只有一条注意」
    # 的题面会让「范围」行里一个规模数字都没有，而真正的规模写在描述里。
    rng = inline(p['range']) if p['range'] else ''
    if range_is_thin(p['range']):
        squeezed = squeeze_bounds(p['desc'])
        rng = inline(squeezed) if squeezed else ''
    note_raw = p['note']
    note = ''
    if note_raw:
        # 「注意：…」里的公式同样要过 LaTeX 转换。早期直接 html.escape，
        # 于是 `注意：测试数据中 $a$ 到 $b$ …` 的 `$` 原样留在卡片上，
        # 被残留判据拦下（这是**对的**：HTML 里没人渲染 `$...$`）。
        note = inline(re.sub(r'^注意[：:]\s*', '', note_raw))

    parts = ['    <div class="spec">']
    parts.append(rows('任务', task_line(p['desc'])))
    parts.append(rows('输入', one(p['input'])))
    parts.append(rows('输出', one(p['output'])))
    if rng:
        parts.append(rows('范围', rng))
    if note:
        parts.append(rows('注意', note))
    parts.append('    </div>')
    return '\n'.join(parts)


## 生成后的「残留物」判据
#
# 这两条是实测出来的：题面卡一旦混进 Markdown / LaTeX 残渣，页面看着像
# 「格式有点怪」，但根本问题是**内容错了**，而且会一路带到成品里：
#
#   A0802  任务行混进了 `![](https://cdn.luogu.com.cn/...png)` —— 一张图片
#          的 Markdown 语法 + 一个**外链**。成品要求零外链，这直接破功。
#   A2031  `$C_{n+m}^n \bmod p$` 被转成 `Cₙ + mⁿ \bmod p` —— 公式已经不是原式。
#
# 共同点：**不报错**。生成器照常写出文件，build 照常内联，verify 也查不到
# （它只比对题号与题名）。所以必须在源头判死。
RESIDUE = [
    (r'!\[[^\]]*\]\(', 'Markdown 图片语法（会变成外链且内容错位）'),
    (r'\]\(https?://', 'Markdown 链接残留'),
    (r'\\[a-zA-Z]+', 'LaTeX 命令残留'),
    (r'\$', '未转换的 $ 数学定界符'),
    (r'\*\*', 'Markdown 粗体 **（应转成 <b> 或不加）'),
    (r'\^\{|_\{', '未转换的 LaTeX 上下标'),
]


def find_residue(spec_html: str):
    """返回 [(行号, 片段, 说明)]，空列表表示干净。"""
    # 只看可见文本，避免把 class="spec-row" 之类误判
    text = re.sub(r'<[^>]+>', '', spec_html)
    hits = []
    for pat, why in RESIDUE:
        for m in re.finditer(pat, text):
            frag = text[max(0, m.start() - 18):m.end() + 18]
            hits.append((frag.strip(), why))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src', help='单题 .md，或班测目录（配合 --all）')
    ap.add_argument('--all', action='store_true', help='把目录里每个 .md 都生成')
    ap.add_argument('--out', default='.build/spec')
    ap.add_argument('--force', action='store_true', help='覆盖已存在的产物')
    a = ap.parse_args()

    if a.all or os.path.isdir(a.src):
        paths = sorted(glob.glob(os.path.join(a.src, '*.md')))
    else:
        paths = [a.src]
    if not paths:
        sys.exit('没找到 .md：%s' % a.src)

    os.makedirs(a.out, exist_ok=True)
    bad = []
    for path in paths:
        p = parse(path)
        spec_p = os.path.join(a.out, '%s.spec.html' % p['id'])
        intro_p = os.path.join(a.out, '%s.intro.md' % p['id'])
        if not a.force and os.path.exists(spec_p):
            print('跳过（已存在）：%s' % spec_p)
            continue
        spec_html = build_spec(p)
        hits = find_residue(spec_html)
        if hits:
            bad.append((p['id'], spec_p, hits))
            print('%s ✗ 题面卡有残留物，未写盘：' % p['id'])
            for frag, why in hits[:4]:
                print('    %-40s ← %s' % (frag, why))
            continue
        open(spec_p, 'w', encoding='utf-8').write(spec_html + '\n')

        draft = first_para(p['desc'])
        intro = ('%s %s\n\n' % (p['id'], p['name']) +
                 '<!-- 题意草稿：**必须改写**。这里只是把题面压成一段，\n'
                 '     它的语气是题面语气，不是讲课语气。改完删掉本注释。 -->\n\n' +
                 draft + '\n')
        open(intro_p, 'w', encoding='utf-8').write(intro)
        print('%s → %s / %s' % (p['id'], os.path.basename(spec_p),
                                os.path.basename(intro_p)))

    if bad:
        print('\n%d 张题面卡没写盘。修法二选一：' % len(bad))
        print('  ① 改题面 Markdown（去掉图片/外链，公式写规范）后重跑；')
        print('  ② 手写这张卡，跳过生成器。')
        print('**不要**手改 .build/spec/ 里的产物——下次生成会被覆盖。')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
