#!/usr/bin/env python3
"""跨讲次自检：把「typ 解析 + 已有产物校验」在一批历史课次上跑一遍。

## 为什么需要它

`regress.py` 验的是**判据本身**会不会红（故意改坏一个产物）；
`verify.py` 验的是**一份产物**对不对。
两者都缺同一件事：**同一套解析与判据，换一讲还成不成立**。

算法四第 11 讲实测出的两个缺陷，都是「单个讲次看不出来、跨讲次才暴露」：

| 缺陷 | 单讲表现 | 跨讲表现 |
| --- | --- | --- |
| 代码标记前多了中文标签 | 该题代码变成 5 行讲解片段，`verify` 判绿（它比的还是同一题号的两份） | 多讲之后能一眼看出「这题代码没有 `main`」 |
| `== 内容提要` 被当成题目 | `gen_plan` 报「缺题面卡」，像产物缺东西 | 8 讲里 3 讲有这种标题，才确认是解析器多造了实体 |

所以本脚本检查的不是「产物排版」，而是 **typ 骨架自身的一致性**——
这些判据每条都能在**没有产物**的情况下独立成立，因此对任何一讲都适用。

## 八条判据

| # | 判据 | 档位 | 抓什么 |
| --- | --- | --- | --- |
| 1 | 能解析出题号 | FAIL | typ 结构变了 / 正则失效 |
| 2 | 每题的 AC 代码里都有 `main` | **FAIL** | 代码被讲解片段顶掉（C8） |
| 3 | 两题代码不得完全相同 | **FAIL** | 题号标错（A0914 的代码标成 A0618） |
| 4 | `#image` 指向的文件都存在 | FAIL | 图片改名 / 漏导出 |
| 5 | codes 的键不是题号时给提示 | WARN | 变体代码块（`A0612DFS` 之类）是有意的，但要看见 |
| 6 | 有产物时跑 `verify.py` | WARN（`--strict` 时 FAIL） | 判据在别的讲次上不成立 |
| 7 | 打印层与 `board_h` 是否配套 | WARN | 加载了 print.css 却没调限高，图会独占整页 |
| 8 | 题卡正文不得过薄 | WARN | 散文偏少的那几张卡（有代码/板书还是骨架，分得清） |

第 8 条判的是 `verify.py` 结构上抓不到的一类：一张卡可以
**spec / code / board 三件套齐全**（在 verify 眼里完全合格），
而正文只有两句话。阈值 550 字是从仓库 12 讲、40 多张题卡的真实字数
分布校准出来的（充分讲解 717~4083 字，散文最少 196~421 字），
理由写在 `THIN_CHARS` 的注释里。

v15.60 更正过这条的**结论**：原来把散文少一律说成「只贴了骨架」，
实测那几张 196~421 字的卡都有 24~56 行代码与板书图，不是骨架。
现在报告里直接给出散文/代码行/板书三个数，只有连代码与板书都没有的
才写「更像骨架」——见 `depth_of()` 与 `thin_note()`。

第 2 条是最值钱的一条：**AC 代码一定是个完整程序，一定含 `main`**。
讲解片段不是。这一条能把「解析器悄悄换掉了代码」变成一句明确的红。

## 两条「不判红」的取舍

**① 历史产物不判红。** 仓库里的旧产物是按当时的判据建的；判据后来又加了几条
（`图件公共类都有样式`、`标签配平`…），旧产物自然过不了。把这种事判红，
这个脚本就会**永远红**——而「一条永远在响的 FAIL，比没有判据更糟」
（会训练人忽略红色）。所以默认 WARN，要拿它当门禁时用 `--strict`。

**② 空壳 typ 不算缺陷。** 有的课次里 `课堂笔记.typ` 只是模板占位
（真内容在 `算法六_11笔记.typ`）。判断依据不是「0 个题号」而是
**「typ 里有没有题干形状的 H2」**：真的一个有，解析却给 0，才是解析器坏了。

用法：

    python scripts/selftest.py --root ../../笔记
    python scripts/selftest.py --root ../../笔记 --lesson 周日/0830算法四/11
    python scripts/selftest.py --root ../../笔记 --no-verify   # 只查 typ，不跑 verify
    python scripts/selftest.py --root ../../笔记 --selfcheck   # 反向测试它自己

退出码 0 表示全部讲次通过；非 0 时逐条打印，**不要当成「产物没问题」**——
它响说明某一讲的骨架或判据有问题，而那一讲的成品很可能是按坏骨架建的。
"""
import argparse
import glob
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import typ_skeleton  # noqa: E402
import typst_html    # noqa: E402 —— --scan 要看预填覆盖
import _typfile      # noqa: E402 —— 「这一讲的 typ 叫什么」只认这一份实现
import _buildstate   # noqa: E402 —— 「.build 是哪种形态」只认这一份实现（v15.59）

try:                                   # Windows 控制台默认 GBK：print("✓") 会把整条判据带崩
    import _console; _console.utf8()    # noqa: E402 —— 见 _console.py 的说明
except ImportError:                    # 单独拷走某个脚本时退化为无操作
    pass

FAILS = []
WARNS = []
STRICT = False


def fail(where, msg):
    FAILS.append('%s: %s' % (where, msg))


def warn(where, msg):
    WARNS.append('%s: %s' % (where, msg))


def check_typ(typ_path, lesson_dir, label):
    """typ 骨架自检。返回 (info, 结果列表)。"""
    raw = open(typ_path, encoding='utf-8').read()
    info = typ_skeleton.parse(raw)
    qs = [q for q, _, _ in info['questions']]

    # 1) 至少解析出一个题号。
    #    但「0 个」要先分清是哪种：
    #      · typ 里**没有**题干形状的 H2 → 这是空壳 typ（模板占位），不是缺陷；
    #      · typ 里**有**，解析却给 0 → 解析器坏了，这才是 FAIL。
    #    「一条永远在响的 FAIL 比没有判据更糟」，空壳不该占用红色。
    if not qs:
        has_q_head = bool(re.search(r'^==\s+.*[A-Za-z]+\d{3,4}', raw, re.M))
        if has_q_head:
            fail(label, 'typ 里有题干形状的 H2，却解析出 0 个题号 —— 解析器坏了')
        else:
            warn(label, '是空壳 typ（只有模板标题，真内容在别的文件里），已跳过')
        return info

    # 2) 每题 AC 代码必须是完整程序
    #    「完整」的可靠形状只有一个：含 main。讲解片段（三五行的转移式子）
    #    一定没有。这是唯一能在**没有产物**时发现「代码被顶掉」的判据。
    for q in qs:
        code = info['codes'].get(q)
        if code is None:
            warn(label, '%s 没有 oiAssist 代码（确认是课堂没写，不是漏标）' % q)
            continue
        if not code.strip():
            # 空代码块（```cpp 后面直接 ```）：**还没写**，不是被讲解顶掉。
            # 两者混报的后果是诊断指向错误的方向——人看到「顶掉了」会去翻标记格式，
            # 而实际要做的只是补代码（v15.48：算法五第 02 讲 A1422 实测）。
            warn(label, '%s 的「代码实现」是空的（还没写）' % q)
            continue
        if not re.search(r'\bmain\s*\(', code):
            fail(label, '%s 的「AC 代码」里没有 main —— 多半是正文讲解片段顶掉了真代码'
                       '（代码标记前多了中文标签？见 pitfalls C8）' % q)

    # 3) 两题代码不得完全相同：同一份代码挂在两个题号上，说明其中一个标错了
    seen = {}
    for q in qs:
        code = info['codes'].get(q)
        if not code:
            continue
        key = code.strip()
        if key in seen:
            fail(label, '%s 与 %s 的 AC 代码逐字相同 —— 有一个题号标错了'
                       '（A0914 的代码标成 A0618 就是这么发生的）' % (seen[key], q))
        else:
            seen[key] = q

    # 4) #image 指向的文件必须存在
    for p in typ_skeleton.all_images(info):
        full = os.path.normpath(os.path.join(lesson_dir, p))
        if not os.path.exists(full):
            fail(label, 'typ 引用了不存在的图片：%s' % p)

    # 5) codes 里非题号的键：变体代码块是有意的，但必须看见
    extra = sorted(k for k in info['codes'] if k not in set(qs))
    if extra:
        warn(label, 'codes 里另有 %s（变体代码块，如回溯版；不是错）' % extra)

    # 6) typ 里不得残留 Markdown / LaTeX 语法（v11 新增）
    #
    #    这类残渣的可怕之处是**它不报错**：Typst 把 `!\[板书：A0922\](img/…)`
    #    老实排成一行字，页面上就是那一串反斜杠（算法六第 10 讲实测：A0922 的
    #    板书图整张丢了，只剩这行 Markdown 图片语法）；`\bmod`、`\frac`、
    #    `\binom` 同样会原样打出来，读者看到的是「公式坏了但排版没坏」。
    #    来源是转写/纪要往 typ 里写内容时混进了 Markdown 语法，或从别处粘贴了
    #    LaTeX。deliverable 是学生看的笔记，这类残渣必须当 FAIL。
    #
    #    只挑「在 Typst 里没有任何正当用法」的形状，避免误报：
    #    图片语法 `!\[…\](…)`、链接尾巴 `\](`、以及反斜杠命令（`\bmod` 等）。
    #    **不要**去收 `\,` / `\ ` / `\;` 这类「转义 + 标点」：它们是 Typst 的
    #    正常写法（`\,` 是细空格，本仓库的 typ 里满篇都是），第一版把它们当
    #    LaTeX 残留，于是本讲自己被判了 8 处假红。
    #    ⚠ 方括号在这里**两种写法都要收**：Typst 里想要字面的 `[` 得写 `\[`，
    #    所以残渣常常是 `!\[…\](…\])` 这种「全转义」形态。第一版只认 `![`
    #    不认 `!\[`，于是这一讲真出现的那行 Markdown 图片语法**没被拦下**——
    #    判据要按「残渣实际长什么样」写，不是按它该长什么样写。
    hits = []          # (start, end, 名称, 片段)
    for name, pat in (
        ('Markdown 图片语法', r'!\\?\[[^\]\n]*\\?\]\\?\([^)\n]*\)'),
        ('Markdown 链接残留', r'\\?\]\\?\([^)\n]*\)'),
        ('LaTeX 命令残留', r'\\[A-Za-z]{2,}(?=\s|\{|_)'),
    ):
        for m in re.finditer(pat, raw):
            line_start = raw.rfind('\n', 0, m.start()) + 1
            line = raw[line_start:raw.find('\n', m.start())]
            if line.lstrip().startswith('//'):     # typ 的注释行里反斜杠是正常的
                continue
            hits.append((m.start(), m.end(), name, m.group(0)[:48]))
    # 同一段残渣会被多条形状同时命中（`!\[x\](y)` 既是图片语法也是「链接尾巴」），
    # 只保留最靠左、最长的那个，否则一处残渣刷出两三条，读的人会以为有好几处。
    hits.sort(key=lambda h: (h[0], -(h[1] - h[0])))
    residue, kept_end = [], -1
    for start, end, name, snip in hits:
        if start < kept_end:                       # 落在上一处残渣内部
            continue
        residue.append((name, snip))
        kept_end = end
    if residue:
        shown = '；'.join('%s: %s' % r for r in residue[:3])
        fail(label, 'typ 里残留 Markdown / LaTeX 语法 %d 处（页面上会原样打出来）：%s'
                    % (len(residue), shown))

    # 7) 打印层与 board_h 配套（只有写过 build.json 的讲次才判）
    cfg_path = os.path.join(lesson_dir, '.build', 'build.json')
    if os.path.exists(cfg_path):
        try:
            cfg = json.load(open(cfg_path, encoding='utf-8'))
        except ValueError as e:
            fail(label, 'build.json 不是合法 JSON：%s' % e)
            cfg = {}
        css = cfg.get('css') or []
        if 'print.css' in css and not cfg.get('board_h'):
            warn(label, '加载了 print.css 却没写 board_h —— 竖版板书会独占整页，'
                        '从 140mm 起手再调（见 pitfalls B2 / D10）')
        if cfg.get('board_h') and 'print.css' not in css:
            warn(label, '写了 board_h 但 css 里没有 print.css —— 该旋钮会被忽略')

    return info


def _built_htmls(lesson_dir):
    """课次目录下的产物 HTML，返回 (课堂笔记产物, 其它产物)。

    为什么要按「笔记」这个词分两类：讲次目录里还躺着 `互动讲义`、`题目解析`
    这类**别的产物**，它们与 `课堂笔记` 不是一种东西——`verify` 的判据
    （PART 数、题号顺序、题卡三件套、板书图）对它们本就不成立。实测：
    周五算法四第 11 讲的 `算法四_11讲_互动讲义.html` 拿去和本讲 typ 比，
    报出「PART 数 0」+「A0612/A0816/A0618 卡片缺失」，可它压根不是题卡式页面；
    周五/一对一/1211 的 `题目解析.html` 同理。把这类噪声写成「历史产物没跟上判据」，
    只会教人忽略 FAIL —— 这比不报更糟。

    纪要 / 课堂总结是**输入**，两份都不算产物，也不列进「其它」。

    `其它产物` 要回传、要打印：**跳过不等于装作没有**。少了这句，
    将来真有一份叫 `第12讲.html` 的笔记产物就会无声退出验厂。
    """
    notes, others = [], []
    for p in glob.glob(os.path.join(lesson_dir, '*.html')):
        name = os.path.basename(p)
        if '纪要' in name or '总结' in name:
            continue
        (notes if '笔记' in name else others).append(p)
    return notes, others


def _is_canon_typ(lesson_dir, typ):
    """`typ` 是不是这一讲的正规 typ（答案只认 `_typfile.typ_of`）。

    为什么要问：一个目录里放两份 `*笔记*.typ` 是常态（`课堂笔记.typ` +
    当年手写页面时留下的 `算法X_NN笔记.typ`），而跨讲次自检是按 glob 出的
    每份 typ 各跑一遍产物。于是**好产物被拿去跟别人的 typ 比**：实测
    周日/1330算法五/11 的页面题名「Floyd 算法」对 `算法五_11笔记.typ`
    报 ✗（那份写的是「【模板】Floyd 算法」），而它对 `课堂笔记.typ` 是全绿的。
    """
    try:
        canon = _typfile.typ_of(lesson_dir)
    except OSError:
        return True
    return (os.path.normcase(os.path.abspath(canon))
            == os.path.normcase(os.path.abspath(typ)))


# 「题卡正文过薄」的阈值。**这是实测校准出来的，不是拍的**：
# 仓库里 12 讲、40 多张题卡的正文（去掉题面卡/代码/板书折叠区）字数分布——
#   · 讲解充分的：算法七第 11 讲 2090~4083 字，算法五第 11 讲 1186~2292 字
#   · 本讲（算法四 11）：717~1296 字
#   · 散文最少的几张：196 / 265 / 408 / 421 字
# 阈值取 550：比最薄的「讲了但简洁」（717）低一截，比散文最少的（421）高一截，
# 中间留够余量，不会因为一讲写得精简就报警。
#
# v15.60 更正：那几张 196/265/408/421 的卡当初被记成「只是骨架、没写讲解」，
# 实际打开看是**散文少、内容在代码与板书里**（196 字那张有 24 行 AC 代码 +
# 1 张板书 + 题型/定义/数据/思路四段）。所以阈值不动，但结论不能再说「是骨架」——
# 见 `thin_note()`：只有连代码与板书都没有的卡才这么写。
THIN_CHARS = 550


def depth_of(card):
    """一张题卡的三个量：(散文字数, 代码行数, 板书图数)。

    为什么一次性都取出来（v15.60）：这条判据原来说「可能只贴了骨架」，
    而实测的三张「偏薄」卡里，A0932 有 24 行 AC 代码 + 1 张板书、
    A0956 有 4 段讲解 + SPFA 模板——散文短，不是没写。只看散文字数
    就把它们说成骨架，等于让人去补一张本来完整的卡。

    散文数在**摘掉**`.spec` / `pre.code` / `details.board` 之后才数，
    所以「散文少」必须与「代码/板书有没有」一起看才有意义。

    代码行数按 `span.cl` 数（`verify` 认的也是这个）。只数 `\\n` 会得到 1：
    代码块是每条一行一个 `<span class="cl">`，`get_text()` 里根本没有换行
    （实测 a0932 的 24 行被数成 1 行，差点把「有 24 行代码」说成「1 行」）。
    """
    code = card.select('pre.code')
    lines = 0
    for pre in code:
        cls = pre.select('.cl')
        lines += len(cls) if cls else len(pre.get_text().strip().splitlines())
    boards = len(card.select('img.board-img'))
    for bad in card.select('.spec, pre.code, details.board, script'):
        bad.decompose()
    return {'chars': len(card.get_text(' ', strip=True)), 'code': lines, 'boards': boards}


def thin_note(items, limit=THIN_CHARS):
    """把几张偏薄的卡说成一句人话（`''` = 没得说）。

    分开说两件事：**散文偏少**是事实，**是不是骨架**得看有没有代码与板书。
    只有两样都没有的卡才写「更像骨架」——否则写明内容在别处，让人自己判断。
    """
    items = [(q, d) for q, d in items if d['chars'] < limit]
    if not items:
        return ''
    parts = ['%s(散文 %d 字 · 代码 %d 行 · 板书 %d 张)'
             % (q, d['chars'], d['code'], d['boards']) for q, d in items]
    bones = [q for q, d in items if d['code'] == 0 and d['boards'] == 0]
    if bones:
        tail = '；其中 %s 连代码与板书都没有，更像骨架' % '、'.join(bones)
    else:
        tail = '；内容可能在代码与板书里，看一眼再决定'
    return '散文偏少（< %d 字）：%s%s' % (limit, '、'.join(parts), tail)


def check_depth(html_path, label):
    """题卡正文是不是太薄——只放了骨架、没写讲解。

    为什么这条要在 `selftest` 里、而不是 `verify.py` 里：`verify` 判的是
    「该有的东西在不在」（spec / code / board 三件套齐全），而一条卡可以
    **三件套齐全、正文只有两句话**——它在 verify 眼里完全合格。
    这正是「机器全绿但讲不清」的典型，只能靠字数这种粗信号抓。

    只 WARN：字数不是质量，写得简洁不是缺陷。它响的意思是
    「这张卡散文偏少」，是不是缺陷要人看一眼——信息够，人才判断得动。
    """
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return
    soup = BeautifulSoup(open(html_path, encoding='utf-8').read(), 'lxml')
    items = []
    for c in soup.select('section.mod[id]'):
        # 只查**题卡**：id 是题号形状（a1295 / t0398 / cf1000a）。
        # 知识点小节（m31 / m32 / m35）也带 pre.code，但它们的正文本来就短，
        # 还要扣掉图件与代码——按题卡的阈值去判它们，每讲都会稳定误报。
        if not re.fullmatch(r'(?:[a-z]+\d{3,4}[a-z0-9]*)', c.get('id') or ''):
            continue
        items.append((c.get('id'), depth_of(c)))
    note = thin_note(items)
    if note:
        warn(label, '%s 里这些题卡%s'
                   % (os.path.basename(html_path), note))


PREFILL_SRC = """= 学习目标
- 回顾全排列的回溯写法，理解 13! 已经接近 int 上限。
- 掌握用整数二进制状态描述选取情况。

= 知识纲要
从全排列的回溯写法出发，用 vis 跳过已出现元素。优化方向是直接找到未出现元素。

= 课堂练习

== A0001 关键思路写法
=== 关键思路
*题意*：给定 n，求 1 到 n 的全排列个数。

#tip[
这是老师写在提示块里的整段讲解，说明为什么可以取反后用 lowbit。
]
// <<< audio-sync:idea:A0001
=== 板书分析
#image("img/x.png")

=== 代码实现
```cpp
int main(){return 0;}
```

== A0002 空壳题
=== 关键思路
#tip[

]
=== 代码实现
```cpp
int main(){return 1;}
```
"""


def prefill_cases():
    """`typst_html.parse_lesson` 的回归用例（v15.3，不需要笔记根目录）。

    这一组全是「静默」缺陷：页面能构建、verify 全绿，只是预填悄悄变成 0 字，
    人要重打一遍 2000 字却不知道为什么。三条判据各对应一次实测：

      1. 小节叫 `=== 关键思路`（教师 19 份真实 typ 里最常见）——只认精确别名时
         整讲预填 0 字；
      2. `=== 关键思路` 正文整段写在 `#tip[…]` 里——把 tip 当易错点摘走后正文为空；
      3. `=== 板书分析` 里含「分析」二字——按关键词包含匹配会被误当成思路，
         把 `#image(...)` 那一行顶进正文；
      4. 空壳 `#tip[\n\n]` 与 `// <<< audio-sync:…` 注释——前者会生成空「提示」框
         并占走 purpose，后者会原样排进正文。
    """
    import typst_html
    info = typst_html.parse_lesson(PREFILL_SRC)
    a1, a2 = info.get('A0001', {}), info.get('A0002', {})
    plain = lambda v: re.sub(r'<[^>]+>', '', (v or ''))
    checks = [
        ('关键思路 被认作思路小节', bool(a1.get('body'))),
        ('题意 进 purpose', '给定 n' in plain(a1.get('purpose'))),
        ('#tip 里的整段讲解留在正文', '为什么可以取反' in plain(a1.get('body'))),
        ('板书分析 没把 #image 顶进正文', '#image' not in plain(a1.get('body'))),
        ('// audio-sync 注释不进正文', 'audio-sync' not in plain(a1.get('body'))),
        ('空壳 tip 不留假正文', plain(a2.get('body')).strip() == ''
         and plain(a2.get('purpose')).strip() == ''),
        # Windows 编辑器常加 UTF-8 BOM；它贴在第一个 `=` 前面时，那一节会被静默丢掉。
        ('BOM 开头的标题不被丢掉',
         '学习目标' in typst_html.parse_sections('\ufeff= 学习目标\n\n- 甲\n')),
    ]
    bad = [name for name, ok in checks if not ok]
    print('=== 预填回归用例（%d 条） ===' % len(checks))
    for name, ok in checks:
        print('  %-34s %s' % (name, '✓' if ok else '✗ 不回预填会静默变 0 字'))
    return 1 if bad else 0


QTAG_RECAP = """<div class="part-head"><b>Part 2</b><span>练习</span></div>
<h2>A0612 全排列</h2><p>标题就是题名，没有新信息。</p>
<h3>3.1 八皇后：三条对角线也要判重</h3><p>冒号后面那句才是考点。</p>
<h2>2.2 例题</h2><p>没命中题名的小节不许猜。</p>
"""


def qtag_cases():
    """`scaffold.qtag_map` 的三条规矩（v15.3）：命中题名 / 取冒号后 / 没用就不填。"""
    import scaffold
    qs = [('A0612', '全排列', '课堂练习'), ('A0618', '八皇后', '课堂练习')]
    got = scaffold.qtag_map(QTAG_RECAP, qs)
    checks = [
        ('冒号后的考点成为 qtag', got.get('A0618') == '三条对角线也要判重'),
        ('标题就是题名时不填', 'A0612' not in got),
        ('没命中题名的小节不猜', len(got) == 1),
    ]
    bad = [name for name, ok in checks if not ok]
    print('=== qtag 预填用例（%d 条） ===' % len(checks))
    for name, ok in checks:
        print('  %-34s %s' % (name, '✓' if ok else '✗ %r' % got))
    return 1 if bad else 0


def scan(root, pattern):
    """按文件名模式扫一批 typ，做**跨讲次体检**（v15.18）。

    为什么需要它：`selftest --root` 曾经只认 `课堂笔记.typ`（v15.48 起默认已是
    `*笔记*.typ`），而老师的原始文件叫 `算法六_02笔记.typ`。想确认「解析器在
    全部历史讲次上都没退化」，以前只能临时写脚本（v15.3 发现「18 份预填 0 字」
    就是这么发现的）。现在一条命令：

        python scripts/selftest.py --scan --root <笔记根>

    报三件事：每讲的题/图/代码数、**预填覆盖**（有正文却 0 字的会点名）、
    硬问题（代码无 `main`、两题同一份代码）。
    """
    typs = sorted(glob.glob(os.path.join(os.path.abspath(root), '**', pattern),
                            recursive=True))
    if not typs:
        sys.exit('没找到 %s（root=%s）' % (pattern, root))

    def has_prose_section(txt):
        """typ 里有没有「写了正文的小节」——用来区分「空壳」和「解析器退化」。

        不能只看标题里有没有「思路」：C28 那一类事故正是**标题换了名字**
        （`关键思路` 不在别名表里），标题本身不可信。所以按「排除代码/板书/图解
        之外的 `===` 小节，正文去掉注释后 ≥ 20 字」判断——有正文却预填 0 字，
        就是解析器没认出这一节。
        """
        for m in re.finditer(r'^=== ([^\n]+)\n(.*?)(?=^=== |^== |\Z)',
                             txt, re.M | re.S):
            title = m.group(1)
            if any(k in title for k in ('代码', '板书', '图解', '图示', '图片')):
                continue
            body = re.sub(r'//[^\n]*', '', m.group(2))
            if len(re.sub(r'\s+', '', body)) >= 20:
                return True
        return False

    rows, hard = [], []
    total_q = pre_q = files_pre = 0
    for t in typs:
        rel = os.path.relpath(t, os.path.abspath(root)).replace('\\', '/')
        txt = open(t, encoding='utf-8').read()
        info = typ_skeleton.parse(txt)
        pre = typst_html.parse_lesson(txt)
        qs = info['questions']
        chars = sum(len(re.sub(r'<[^>]+>', '', (v.get('purpose') or '') +
                               (v.get('body') or ''))) for v in pre.values())
        got = [q for q, v in pre.items() if v.get('body') or v.get('purpose')]
        notes = []
        if not qs:
            notes.append('0 题（模板/空壳）')
        for q, _n, _s in qs:
            code = info['codes'].get(q, '')
            if code and 'main' not in code:
                hard.append('%s：%s 的代码里没有 main' % (rel, q))
                notes.append('%s 无 main' % q)
        # 硬：引用的图片文件不存在。typ 读得动、`typst compile` 才炸；
        # 云盘同步漏了 img/ 时就是这样（v15.19）。
        missing_imgs = {md.group(1) for md in
                        re.finditer(r'^\s*#image\("([^"]+)"', txt, re.M)
                        if not os.path.exists(os.path.join(os.path.dirname(t),
                                                          md.group(1)))}
        for img in sorted(missing_imgs):
            hard.append('%s：引用的图片不存在：%s' % (rel, img))
        # 硬：同一讲里题号重复（`== A0001` 出现两次 → 成品里两张同名卡）
        ids = [q for q, _n, _s in qs]
        for q in sorted({q for q in ids if ids.count(q) > 1}):
            hard.append('%s：题号 %s 出现了 %d 次' % (rel, q, ids.count(q)))

        seen, visited = {}, set()
        for q, _n, _s in qs:
            if q in visited:      # 题号重复已经单独报过，别再拿它跟自己比
                continue
            visited.add(q)
            c = info['codes'].get(q, '')
            if not c:
                continue
            if c in seen:
                hard.append('%s：%s 与 %s 代码逐字相同' % (rel, q, seen[c]))
            else:
                seen[c] = q
        if qs and chars == 0:
            # 两种「0 字」必须分开说，否则一次扫描 40 行 `**预填 0 字**` 会被
            # 读成「解析器全线退化」，而实际大多是「typ 里压根没写讲解」：
            # 算法六_07 / 算法七_07 只有 `=== 板书分析` 与 `=== 代码实现`，
            # 没有思路/题意可预填——0 字是对的（2026-12 实测核对过两份）。
            # 有正文却取不到才是 C28 那类解析退化，那种同时会进 hard。
            if has_prose_section(txt):
                notes.append('**有正文但预填 0 字（查小节名）**')
                hard.append('%s：有正文小节，但预填 0 字（查小节名，见 C28）'
                            % rel)
            else:
                notes.append('只写了板书/代码，typ 里没有讲解')
        total_q += len(qs)
        pre_q += len(got)
        files_pre += 1 if got else 0
        # 显示用文件名（变体的尾巴 `.260905` 才是区别所在，别从右边截掉）
        rows.append((os.path.basename(t), len(qs), len(info['images']),
                     len(info['codes']), chars, '；'.join(notes)))

    print('%-40s %3s %3s %4s %6s  %s' % ('文件', '题', '图', '代码', '预填', '备注'))
    for rel, nq, ni, nc, ch, nt in rows:
        print('%-40s %3d %3d %4d %5d  %s'
              % (rel[:40], nq, ni, nc, ch, nt))
    print('')
    print('汇总：%d 份 / %d 题 / 能预填 %d 题（%d 份）'
          % (len(rows), total_q, pre_q, files_pre))
    if hard:
        print('')
        print('硬问题 %d 条：' % len(hard))
        for h in hard:
            print('  - %s' % h)
        return 1
    print('硬问题 0 条 ✓')
    if pre_q == 0 and total_q:
        print('! 一份都预填不出来：先跑 --prefill 用例，再查小节名（C28）')
        return 1
    return 0


def selfcheck(root, typs):
    """反向测试：判据从没红过，就等于没有判据。

    造两份坏 typ，确认第 2 条（代码里没 main）与第 3 条（两题代码相同）
    真的会红，同时**好 typ 必须绿**——只测「坏的要红」会漏掉「好的也红」
    这种过度敏感。

    用例构造有一个必须注意的点：拿**已经被 C8 修好**的 typ 去做
    「标记前加中文标签」的实验是**空转**的——解析器现在认得出那种写法了，
    判据当然不红。所以用例要改成复刻**仍然存在**的失效面：
    某题压根没导出代码，正文里的讲解片段顶上来。这条教训本身就值得记：
    **反向测试的用例也要跟着修复一起更新，否则它会变成一句「验证过了」。**
    """
    if not typs:
        sys.exit('--selfcheck 需要一份真实 typ 作为底稿（root 下没找到 课堂笔记.typ）')
    # 挑代码块最多的那一讲做底稿：它最像「老师真会写」的样子
    def n_blocks(t):
        return len(typ_skeleton.parse(open(t, encoding='utf-8').read())['codes'])
    src = max(typs, key=n_blocks)
    good = open(src, encoding='utf-8').read()
    lesson_dir = os.path.dirname(src)
    if not typ_skeleton.parse(good)['codes']:
        sys.exit('底稿 %s 里没有代码块，无法做反向测试' % src)

    img_dir = os.path.abspath(os.path.join(lesson_dir, 'img')).replace('\\', '/')
    probe = tempfile.mkdtemp(prefix='selftest_case_')

    def write(tag, text):
        d = os.path.join(probe, tag)
        os.makedirs(d, exist_ok=True)
        # 图片改绝对路径（Windows 上 symlink 要管理员权限，不能靠它模拟目录结构）
        open(os.path.join(d, '课堂笔记.typ'), 'w', encoding='utf-8').write(
            text.replace('#image("img/', '#image("%s/' % img_dir))
        return d

    # 取第一段被标记的代码，把它换成一段没有 main 的片段
    m = re.search(r'^// >>> .*?oiAssist:note:code:(\S+)\s*$', good, re.M)
    m2 = re.search(r'^// <<< .*?oiAssist:note:code:%s\s*$' % re.escape(m.group(1)),
                   good, re.M)
    bad_main = (good[:m.start()]
                + '```cpp\nint v = lowbit(i);\nans += v;\n```\n'
                + good[m2.end():])

    # 把第二题的代码块内容替换成第一题的（模拟题号标错）
    qs = [q for q, _, _ in typ_skeleton.parse(good)['questions']]
    bad_dup = None
    if len(qs) >= 2:
        def block_of(qid):
            a = re.search(r'^// >>> .*?oiAssist:note:code:%s\s*$' % qid, good, re.M)
            b = re.search(r'^// <<< .*?oiAssist:note:code:%s\s*$' % qid, good, re.M)
            return (a, b) if a and b else (None, None)
        (a1, b1), (a2, b2) = block_of(qs[0]), block_of(qs[1])
        if a1 and a2:
            bad_dup = (good[:a2.start()]
                       + good[a1.start():b1.start()].replace(qs[0], qs[1])
                       + good[b2.start():])

    # 把第一题的代码块整段清空（模拟「还没写」）——v15.48 实测算法五第 02 讲
    # A1422 就是这样：```cpp / ``` 之间什么都没有。它**不是**「被讲解顶掉」，
    # 那时该报「还没写」，而不是让人去翻标记格式。
    bad_empty = (good[:m.start()] + '```cpp\n\n```\n' + good[m2.end():])

    cases = [('好 typ 必须绿', good, 0), ('代码里没有 main', bad_main, 1),
             ('代码块是空的 → 只提醒', bad_empty, 0)]
    if bad_dup is not None:
        cases.append(('两题代码相同', bad_dup, 1))

    # v11：第 6 条（Markdown / LaTeX 残渣）也要有反向用例。
    # 这条判据的两个实现细节都是踩出来才对的（见 pitfalls A10）：
    #   ① 残渣常是「全转义」形态 `!\[…\](…)`，只认 `![` 会空转；
    #   ② 不能顺带收 `\,`（Typst 的细空格，底稿里满篇都是），否则好 typ 也红。
    # 这一格同时把 ② 验了：底稿里有 `\,` 时必须仍然判绿。
    m3 = re.search(r'^= ', good, re.M)
    bad_residue = None
    if m3:
        bad_residue = (good[:m3.end()]
                       + '\n板书残渣：!\\[板书：A0922 集合求和\\](img/A0922\\_集合求和.png)\n'
                         '系数是 $ binom(k,m) \\bmod 10007 $\n'
                       + good[m3.end():])
        cases.append(('正文残留 Markdown/LaTeX', bad_residue, 1))

    print('=== selftest 反向测试（底稿 %s）==='
          % os.path.relpath(src, root).replace('\\', '/'))
    problems = []
    for name, text, want in cases:
        d = write(str(len(problems)) + name[:4], text)
        # 只查 typ 骨架：产物与这条判据无关，跑 verify 会引入无关噪声
        r = subprocess.run([sys.executable, os.path.abspath(__file__),
                            '--root', d, '--lesson', '.', '--no-verify'],
                           capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        ok = (r.returncode == 0) == (want == 0)
        print('  %-18s exit=%d 期望=%d  %s'
              % (name, r.returncode, want, '✓' if ok else '✗'))
        if not ok:
            problems.append(name)
            for ln in r.stdout.split('\n'):
                t = ln.strip()
                if t.startswith(('✗', '- ')) or t.startswith('  -'):
                    print('      ' + t)

    shutil.rmtree(probe, ignore_errors=True)
    if problems:
        print('✗ 与预期不符：%s（判据或本脚本有问题，别当成「产物没问题」）'
              % problems)
        return 1
    print('✓ 全部按预期：坏 typ 变红 / 好 typ 判绿')
    return 0


# 子进程调用里「文本模式必须带 encoding」的静态判据（v15.42）。
#
# 为什么要有：`text=True` 不给 `encoding` 时，Python 按**本地码页**解码
# （中文 Windows = GBK），而本仓库每个入口都 `_console.utf8()` 把 stdout 改成了
# UTF-8——`✓`/`✗` 那几个字节 GBK 解不了，异常抛在 subprocess 的读线程里，
# `r.stdout` 直接变成 None。后果不是报错，而是**判据看起来跑过了、却什么都没看到**：
# `browser_check --selfcheck` 会稳定报「缺判据」，于是 `rehearse.py --full`
# 在中文 Windows 上永远是红的（实测过：整个发布门禁形同虚设）。
# 十处调用里九处本来就写了 encoding，只有两处漏了——靠人盯代码盯不住，所以上机器。
LINT_SAMPLE = '''
import subprocess
subprocess.run(['x'], capture_output=True, text=True)                  # 违反：缺 encoding
subprocess.run(['x'], capture_output=True, universal_newlines=True)     # 违反：同上
subprocess.run(['x'], capture_output=True, text=True, encoding='utf-8')  # 合规
subprocess.run(['x'], capture_output=True)                             # 与文本无关
subprocess.run(['x'], capture_output=True, text=False)                 # 二进制模式
'''

_IPC_FUNCS = {'run', 'Popen', 'call', 'check_call', 'check_output'}


def lint_encoding(sources):
    """`sources` = [(名字, 源码)] → [(名字, 行号, 片段)]。

    只报「命中了文本模式、却没有 encoding」的调用；`text=False` 不算。
    """
    import ast
    bad = []
    for name, src in sources:
        try:
            tree = ast.parse(src)
        except SyntaxError as e:
            bad.append((name, getattr(e, 'lineno', 0) or 0, '语法错误，无法静态检查'))
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            fname = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, 'id', '')
            if fname not in _IPC_FUNCS:
                continue
            kw = {k.arg: k.value for k in node.keywords if k.arg}
            if 'encoding' in kw or 'errors' in kw:
                continue
            text = kw.get('text', kw.get('universal_newlines'))
            if text is None:
                continue
            if isinstance(text, ast.Constant) and text.value is False:
                continue
            bad.append((name, node.lineno, '%s(... text=%s)' % (fname, ast.unparse(text))))
    return bad


def lint_report(scripts_dir=None, quiet=False):
    """跑一遍静态判据，并用一段坏样本证明它真的会红。"""
    scripts_dir = scripts_dir or HERE
    sources = []
    for f in sorted(glob.glob(os.path.join(scripts_dir, '*.py'))):
        with open(f, encoding='utf-8') as fh:
            sources.append((os.path.basename(f), fh.read()))
    bad = lint_encoding(sources)

    # 反向测试：判据必须对坏样本开火，否则它自己就是「静默失效」
    fired = bool(lint_encoding([('sample.py', LINT_SAMPLE)]))
    if not quiet:
        print('=== 子进程编码判据 ===')
        print('  反向测试（坏样本必须红）      %s' % ('✓' if fired else '✗ 判据没开火'))
        for name, line, why in bad:
            print('  ✗ %s:%d  %s' % (name, line, why))
        if bad:
            print('  → 加 encoding=\'utf-8\', errors=\'replace\'（与本仓库其余调用一致）')
        else:
            print('  ✓ %d 个脚本扫过，文本模式的子进程调用都带了 encoding'
                  % len(sources))
    if not fired:
        return 1
    return 1 if bad else 0


def marks_cases():
    """`_parse_marks` 的回归用例（v15.42）。

    这条解析喂给「成品审计」，判错的方向有两种，而且都很难被发现：
      · 漏判（行尾不是 ✗ 就跳过）→ **判据红了，审计报绿**；
      · 误判（把汇总行、小节标题当成判据名）→ 审计满屏假红。
    真实样本来自 browser_check / verify 的实际输出。
    """
    sample = '\n'.join([
        '=== 移动 390 ===',
        '  横向溢出 ≤ 1                                     ✓ got 0',
        '  无元素撑破视口（滚动容器内不计）                             ✗ [\'board-body\']',
        '  字/底对比度 ≥ 2（深底深字会整段读不出）                       ✗ [[\'pre.\', 1.14]]',
        '  板书图点得开（放大查看器）                                ✗ 点上去没有反应',
        '  图件子元素不压出图框（窄屏塌陷）                             ✓ []',
        '',
        '未通过 2 项：[\'无元素撑破视口（滚动容器内不计）\']',
    ])
    got = _parse_marks(sample)
    want = ['无元素撑破视口（滚动容器内不计）',
            '字/底对比度 ≥ 2（深底深字会整段读不出）',
            '板书图点得开（放大查看器）']
    checks = [
        ('带证据的行也要认（行尾不是 ✗）', got == want),
        ('汇总行不算判据', not any('未通过' in g for g in got)),
        ('小节标题不算判据', not any(g.startswith('=') for g in got)),
        ('通过的判据不算', len(got) == 3),
    ]
    print('=== 判据行解析用例（%d 条）===' % len(checks))
    bad = 0
    for name, ok in checks:
        print('  %-34s %s' % (name, '✓' if ok else '✗ %r' % got))
        bad += 0 if ok else 1
    return 1 if bad else 0


def _recap_ready(lesson_dir):
    """这讲的 `.recap/` 里有没有纪要 HTML —— bootstrap 接手的前提。

    为什么要单独判这一条（v15.43 实测）：`_build_state() == 'none'` 只说明
    「没有 .build」，不等于「能接手」。`bootstrap` 的第一件事是读 `.recap/*.html`，
    而算法七第 10 讲的 `.recap` 根本不存在（当年是手写页面，没有走纪要链路），
    于是照审计给的那句 `bootstrap.py --root <目录>` 跑，只会得到
    「没有 .recap/*.html —— 先跑 qq_recap.py」。下一步动作又指错了。
    """
    return bool(glob.glob(os.path.join(lesson_dir, '.recap', '*.html')))


def build_state_cases():
    """`.build` 形态判据与两道护栏的反向用例（v15.43）。

    为什么这几条必须反向证明：它们的输出不是「红/绿」，而是**下一步动作**。
    判错的方向也不是红绿颠倒，是「让人照着一条跑不通的命令去试」：
      · 把旧 schema 的 .build 认成可重建 → `build.py` 得 `KeyError: 'typ'`；
      · 把没有 .build 的讲次认成可重建 → `build.py` 得 FileNotFoundError。
    这两个真实样本（算法六第 12 讲、算法七第 10 讲）都是这样被误分类的，
    而审计当时给的建议都是「重跑一次 build 即可」。
    """
    tmp = tempfile.mkdtemp(prefix='cns-build-state-')
    cases = []
    try:
        def mk(name, cfg, extra=()):
            d = os.path.join(tmp, name)
            b = os.path.join(d, '.build')
            os.makedirs(b)
            if cfg is not None:
                with io.open(os.path.join(b, 'build.json'), 'w', encoding='utf-8') as f:
                    f.write(json.dumps(cfg))
            for e in extra:
                io.open(os.path.join(b, e), 'w', encoding='utf-8').close()
            return d

        modern = mk('modern', {'typ': '课堂笔记.typ', 'parts': ['p.html'],
                               'css': [], 'js': 'a.js'})
        # 真实样本的键集：算法六第 12 讲那份 build.json
        old = mk('old', {'out': '', 'parts': ['template.html'], 'css': ['style.css'],
                         'js': 'app.js', 'zoom': 'z.html'},
                 extra=['build.py', 'template.html'])
        none = os.path.join(tmp, 'none')
        os.makedirs(none)
        nojson = mk('nojson', None, extra=['build.py', 'part2.html'])

        cases.append(('现代 .build（有 typ）→ ok', _build_state(modern) == 'ok'))
        cases.append(('只有 5 个键的 build.json → legacy', _build_state(old) == 'legacy'))
        cases.append(('没有 .build 目录 → none', _build_state(none) == 'none'))
        cases.append(('没有 build.json → legacy', _build_state(nojson) == 'legacy'))
        # `none` 的下一步还要看有没有纪要：没有 .recap 时 bootstrap 也跑不通
        cases.append(('.recap 空 → 没准备好接手', not _recap_ready(none)))
        rdir = os.path.join(none, '.recap')
        os.makedirs(rdir)
        io.open(os.path.join(rdir, '纪要.html'), 'w', encoding='utf-8').close()
        cases.append(('.recap 有纪要 → 可以接手', _recap_ready(none)))

        def run(script, d, *args):
            r = subprocess.run(
                [sys.executable, os.path.join(HERE, script), '--root', d] + list(args),
                text=True, encoding='utf-8', errors='replace',
                capture_output=True, timeout=300)
            return r.returncode, (r.stdout or '') + (r.stderr or '')

        rc, out = run('build.py', old)
        cases.append(('build.py 对旧 schema 点名拒绝',
                      rc != 0 and '旧 schema' in out and 'KeyError' not in out))
        rc, out = run('build.py', none)
        cases.append(('build.py 对缺配置点名拒绝',
                      rc != 0 and '不存在' in out and 'FileNotFoundError' not in out))
        rc, out = run('scaffold.py', old, '--dry-run')
        cases.append(('scaffold 对旧 schema 拒绝', rc != 0 and 'v14 之前的布局' in out))
        rc, out = run('scaffold.py', nojson, '--dry-run')
        cases.append(('scaffold 对没有 build.json 拒绝', rc != 0 and 'v14 之前的布局' in out))

        # typ 文件名：算法七第 10 讲的叫 `算法七_10笔记.typ`，写死 `课堂笔记.typ`
        # 会让「接手已有成品」在第一步就失败。两个入口各验一次。
        import bootstrap as _bs
        import scaffold as _sc
        alt = os.path.join(tmp, 'alt-typ')
        os.makedirs(alt)
        io.open(os.path.join(alt, '算法七_10笔记.typ'), 'w', encoding='utf-8').close()
        cases.append(('改过名的 typ 能认出来',
                      os.path.basename(_sc.typ_path_of(alt)) == '算法七_10笔记.typ'
                      and os.path.basename(_bs._typ_of(alt)) == '算法七_10笔记.typ'))
        io.open(os.path.join(alt, '课堂笔记.typ'), 'w', encoding='utf-8').close()
        cases.append(('两个都在时优先 课堂笔记.typ',
                      os.path.basename(_sc.typ_path_of(alt)) == '课堂笔记.typ'
                      and os.path.basename(_bs._typ_of(alt)) == '课堂笔记.typ'))
        # iterate 自己也要认（它的 verify 步骤曾对着不存在的 typ 跑）
        import iterate as _it
        os.remove(os.path.join(alt, '课堂笔记.typ'))
        cases.append(('iterate 也认改过名的 typ',
                      os.path.basename(_it.typ_of(alt)) == '算法七_10笔记.typ'))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    bad = [n for n, ok in cases if not ok]
    print('=== .build 形态判据（%d 条）===' % len(cases))
    for n, ok in cases:
        print('  %-38s %s' % (n, '✓' if ok else '✗'))
    return 1 if bad else 0


def carry_cases():
    """`gen_figure_css._carry_vars()` 的反向用例（v15.44）。

    这条修的是「`:root` 被 `DROP_SELECTORS` 丢掉、保留下来的规则还在 `var(--x)`
    引用它」。判据两个方向都会错，而且都不报错：
      · 不继承 → 引用解析失败、退回 initial：字变纯黑、边框消失；
      · 继承过头 → 把纪要整页调色板搬进图件，连不该动的也动了。
    所以既要证明「纪要里有定义的被带回」，也要证明「只引用没定义的仍然算缺」。
    """
    import gen_figure_css as g

    styles = (
        ':root{--node-stroke:#b9c2dc;--s0:#2563eb;--chain:var(--s0)}'
        '@media (prefers-color-scheme:dark){:root{--node-stroke:#414a63;'
        '--s0:#6ea8ff}}'
    )
    kept = ('.ht-e{stroke:var(--node-stroke)}'
            '.pv .s0{fill:var(--s0)}'
            '.orphan{color:var(--nope-xyz)}'
            '.chained{color:var(--chain)}')

    light, dark = g._carry_vars(kept, styles, set())
    checks = [
        ('引用得到、纪要有定义 → 带回明色', light.get('--node-stroke') == '#b9c2dc'),
        ('两个都带回（不是只带第一个）',
         {'--node-stroke', '--s0'} <= set(light)),
        ('深色块里的值带进 dark', dark.get('--node-stroke') == '#414a63'),
        ('纪要也没定义 → 不带（仍然算缺）', '--nope-xyz' not in light),
        ('值里有 var( → 跳过（二次引用不搬）', '--chain' not in light),
        ('别处已声明 → 不重复带',
         g._carry_vars(kept, styles, {'--node-stroke'})[0].get('--node-stroke') is None),
    ]

    bad = [n for n, ok in checks if not ok]
    print('=== 变量继承用例（%d 条）===' % len(checks))
    for n, ok in checks:
        print('  %-34s %s' % (n, '✓' if ok else '✗'))
    return 1 if bad else 0


def recap_cases():
    """`bootstrap.recap_mismatch()` 的反向用例（v15.46）。

    这条判的是「这份纪要是不是这一讲的」。两个方向都会错：
      · 漏判 → 页面标题对、内容张冠李戴，而 verify 全绿（算法七第 10 讲实测）；
      · 误判 → 好纪要被判红，接手动不动就被拦住，人就会去加 --allow-mismatch，
              这条检查等于废掉。
    所以「重合要放行」「零交集要拦」「任一侧没题号就不判」三条都得验。
    """
    import bootstrap as bs
    typ = 'A0802 A1234 A1666 A2006 A2031 A2032'
    cases = [
        ('题号有重合 → 放行',
         not bs.recap_mismatch(typ, '讲评 A1234 与 A2006 的做法')[0]),
        ('零交集 → 判错',
         bs.recap_mismatch(typ, '这次讲 A0604 和 A1122')[0]),
        ('纪要不是题号形式 → 不判',
         not bs.recap_mismatch(typ, '这次只讲思路，没提题号')[0]),
        ('typ 没题号 → 不判',
         not bs.recap_mismatch('第10讲 组合数学', 'A0604 A1122')[0]),
        ('小写题号也认',
         not bs.recap_mismatch(typ, '讲评 a1666')[0]),
    ]
    bad = [n for n, ok in cases if not ok]
    print('=== 纪要主题核对用例（%d 条）===' % len(cases))
    for n, ok in cases:
        print('  %-30s %s' % (n, '✓' if ok else '✗'))
    return 1 if bad else 0


def typ_cases():
    """「这一讲的 typ 叫什么」的反向用例（v15.49）。

    同一件事本来有 8 份实现，其中 4 份写死 `课堂笔记.typ`（`finish`、
    `gen_typ_back`、`set_warns`、`preflight`）。真实讲次里有的叫
    `算法X_NN笔记.typ`，于是同一讲在不同入口得到相反结论：`bootstrap` 找得到、
    `finish` 报「找不到」。这类判据的输出不是红绿，而是**下一步动作**，
    所以除了验解析顺序，还要实际跑那四条命令——只 import 函数看不出它们
    是否还用着自己那份写死实现。
    """
    import bootstrap as bs
    import iterate as it
    import scaffold as sc
    import _typfile

    tmp = tempfile.mkdtemp(prefix='cns-typ-')
    cases = []
    try:
        def mk(name, typ_files=(), cfg=None):
            d = os.path.join(tmp, name)
            os.makedirs(d)
            for n in typ_files:
                io.open(os.path.join(d, n), 'w', encoding='utf-8').close()
            if cfg is not None:
                b = os.path.join(d, '.build')
                os.makedirs(b)
                with io.open(os.path.join(b, 'build.json'), 'w', encoding='utf-8') as f:
                    f.write(json.dumps(cfg))
            return d

        def base(d):
            return os.path.basename(_typfile.typ_of(d))

        both = mk('both', ['课堂笔记.typ', '算法七_10笔记.typ'])
        cases.append(('两个都在 → 课堂笔记.typ（现行命名优先）',
                      base(both) == '课堂笔记.typ'))

        renamed = mk('renamed', ['算法七_10笔记.typ'])
        cases.append(('只有改过名的 → 四个入口都认得',
                      base(renamed) == '算法七_10笔记.typ'
                      and os.path.basename(sc.typ_path_of(renamed)) == '算法七_10笔记.typ'
                      and os.path.basename(bs._typ_of(renamed)) == '算法七_10笔记.typ'
                      and os.path.basename(it.typ_of(renamed)) == '算法七_10笔记.typ'))

        # 反向证明「排掉模板」这条：不留神就会把 `课堂笔记模板.typ` 当成本讲真源，
        # 而它是一份空白模板——整讲预填 0 字，且没有任何报错。
        tmpl = mk('tmpl', ['课堂笔记模板.typ'])
        cases.append(('只有模板 → 不认（退回默认名，让报错点名）',
                      base(tmpl) == '课堂笔记.typ'
                      and not os.path.exists(_typfile.typ_of(tmpl))))

        cfg_alt = mk('cfg-alt', ['课堂笔记.typ', '算法七_10笔记.typ'],
                     {'typ': '算法七_10笔记.typ'})
        cases.append(('build.json 里的 typ 是权威', base(cfg_alt) == '算法七_10笔记.typ'))

        # 改名之后 build.json 还写着旧名：这时按名字找回来的就是真源，
        # 比「配置说 课堂笔记.typ，那我就报找不到」有用。
        cfg_miss = mk('cfg-miss', ['算法七_10笔记.typ'], {'typ': '课堂笔记.typ'})
        cases.append(('配置里的名字失效 → 继续按名字找',
                      base(cfg_miss) == '算法七_10笔记.typ'))

        empty = mk('empty')
        cases.append(('什么都没有 → 返回 <root>/课堂笔记.typ',
                      _typfile.typ_of(empty) == os.path.join(empty, '课堂笔记.typ')))

        def run(script, d, *args):
            r = subprocess.run(
                [sys.executable, os.path.join(HERE, script), '--root', d] + list(args),
                text=True, encoding='utf-8', errors='replace',
                capture_output=True, timeout=300)
            return r.returncode, (r.stdout or '') + (r.stderr or '')

        lesson = mk('entry', ['算法七_10笔记.typ'],
                    {'typ': '算法七_10笔记.typ', 'parts': ['p.html'],
                     'css': [], 'js': 'a.js'})
        rc, out = run('finish.py', lesson, '--dry-run')
        cases.append(('finish --dry-run 在改过名的讲次上能过',
                      rc == 0 and '找不到' not in out))
        # 这两条不是在验「没材料时会不会报错」，而是验**报的是哪一个错**：
        # 写死 typ 时它们停在「找不到 typ」，改对之后才轮到下一个真问题。
        rc, out = run('gen_typ_back.py', lesson, '--dry-run')
        cases.append(('gen_typ_back 越过 typ 那一关（停在没成品 HTML）',
                      rc != 0 and '没找到成品 HTML' in out))
        rc, out = run('set_warns.py', lesson, '--check')
        cases.append(('set_warns 越过 typ 那一关（停在没分段）',
                      rc != 0 and '没有 .build 分段' in out))
        rc, out = run('preflight.py', lesson, '--fast', '--offline')
        cases.append(('preflight 认得出改过名的 typ',
                      '算法七_10笔记.typ' in out and '没有 `课堂笔记.typ`' not in out))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    bad = [n for n, ok in cases if not ok]
    print('=== typ 文件名用例（%d 条）===' % len(cases))
    for n, ok in cases:
        print('  %-38s %s' % (n, '✓' if ok else '✗'))
    return 1 if bad else 0


def esc_cases():
    """Typst 转义「写进去的」与「转回来时」是否对称（v15.50）。

    `gen_typ_back._text()` 会把 `# @ $ < > * _ ^ ~` 前加反斜杠——这在 typ 里是
    **写法**，在页面上应该只是一个字符。`typst_html.inline()` 原先不做这一步，
    于是反斜杠被一起印出来：算法七第 10 讲的成品里就有 2 处可见的 `\\_`。

    两个方向都得验：**该还原的还原**（`\\_` → `_`），**不该解释的不解释**
    （`\\*a\\*` 不能变成粗体）——只验前者，会把「转义反而制造出格式」放过去。
    """
    import typst_html as th
    import verify as vf
    from bs4 import BeautifulSoup as BS
    cases = [
        ('`\\_` 还原成 `_`', th.inline(r'H\_1') == 'H_1'),
        ('`\\>` 还原成 `>`', th.inline(r'dp[v] \> 0').strip() == 'dp[v] &gt; 0'),
        ('`\\*a\\*` 不成粗体', '<b>' not in th.inline(r'a \* b \* c')),
        ('未转义的 `*粗*` 照旧是粗体', '<b>粗</b>' in th.inline('*粗*')),
        ('未转义的 `H_1` 照旧是下标', '<sub>1</sub>' in th.inline('H_1')),
        ('页面里的 `\\_` 会被点名',
         bool(vf.esc_stains(BS('<p>H\\_1</p>', 'lxml')))),
        ('代码块里的 `\\n` 不算残留',
         not vf.esc_stains(BS('<pre>printf("\\n")</pre>', 'lxml'))),
    ]
    bad = [n for n, ok in cases if not ok]
    print('=== 转义对称用例（%d 条）===' % len(cases))
    for n, ok in cases:
        print('  %-34s %s' % (n, '✓' if ok else '✗'))
    return 1 if bad else 0


def code_pick_cases():
    """「卡片里哪段才是 AC 代码」的反向用例（v15.51）。

    真实样本：算法四第 12 讲 A0687 有两段 `pre.code`——28 行完整程序 + 2 行
    区间查询摘录。判据原先取 `pre[-1]`，于是稳定报「A0687 2 行 ✗」，
    看起来像页面代码被截断，实际页面是好的。

    两个方向都要验：**带摘录的卡要绿**（否则每次都要人去翻一遍），
    **AC 真被截断的卡要红**（否则「有一段像摘录」就成了免死金牌）。
    """
    import verify as vf
    from bs4 import BeautifulSoup as BS

    def pre(lines):
        rows = ''.join('<span class="cl"><span class="ln">%d</span>'
                       '<span class="ct">%s</span></span>' % (i + 1, ln)
                       for i, ln in enumerate(lines))
        return '<pre class="code"><code>%s</code></pre>' % rows

    src = '\n'.join('line%d();' % i for i in range(1, 29))     # 28 行「AC 代码」
    ac = src.split('\n')
    excerpt = ['int k = log2(R - L + 1);', 'cout << max(f[L][k], f[R][k]);']

    def card(*blocks):
        return BS('<section class="mod" id="a0687">%s</section>'
                  % ''.join(pre(b) for b in blocks), 'lxml').select_one('#a0687')

    cases = [
        ('只有 AC 代码 → 一致', vf.ac_code(card(ac), src)[1]),
        ('AC + 摘录 → 仍一致（取错对象就红）', vf.ac_code(card(ac, excerpt), src)[1]),
        ('AC 被截断 + 摘录 → 不一致', not vf.ac_code(card(ac[:5], excerpt), src)[1]),
        ('只有摘录 → 不一致', not vf.ac_code(card(excerpt), src)[1]),
        ('出 diff 的那段最接近 typ 行数',
         len(vf.ac_code(card(ac, excerpt), src)[0].splitlines()) == 28),
    ]
    bad = [n for n, ok in cases if not ok]
    print('=== AC 代码取段用例（%d 条）===' % len(cases))
    for n, ok in cases:
        print('  %-34s %s' % (n, '✓' if ok else '✗'))
    return 1 if bad else 0


def balance_cases():
    """`verify.unbalanced_tags()` 的行号必须是**原文件**行号（v15.51）。

    为什么值得单独立一条：这个判据的输出是「去第 N 行看看」。算法四第 12 讲
    那份页面多一个 `</section>`，判定报 @650，而真实位置在第 1261 行——
    中间的差值就是被剥掉的 `<style>` 行数。照着提示去翻，看到的是正常标签，
    于是这条判据的价值从「指出问题」掉成「让人怀疑判据」。

    两条都要：**行号对得上**（有 style 块时也不能漂），**别的问题照样报**。
    """
    import verify as vf
    style = '<style>\n' + '\n'.join('.x%d{color:red}' % i for i in range(20)) + '\n</style>'
    body = '\n'.join('<div>%d</div>' % i for i in range(5))
    good = '<header>\n%s\n</header>\n%s\n' % (style, body)
    bad = good + '<section class="part" id="p1"><p>x</p></section>\n</section>\n'
    n_lines = bad.count('\n') + 1          # 那行多余的闭合标签之后还有一行换行
    got = vf.unbalanced_tags(bad)
    cases = [
        ('配平的页面 → 没问题', vf.unbalanced_tags(good) == []),
        ('多余的 </section> → 报出来', len(got) == 1 and got[0].startswith('section')),
        ('行号是原文件行号（不随 style 块漂移）',
         bool(got) and got[0].endswith('@%d' % (n_lines - 1))),
        ('少一个 </div> → 报数量', any('少' in x for x in
                                    vf.unbalanced_tags('<div><div></div>'))),
    ]
    bad_cases = [n for n, ok in cases if not ok]
    print('=== 标签行号用例（%d 条）===' % len(cases))
    for n, ok in cases:
        print('  %-34s %s' % (n, '✓' if ok else '✗'))
    return 1 if bad_cases else 0


def title_cases():
    """`verify.title_ok()` 的反向用例（v15.55）。

    这条判据原本按字面等号比，于是把教师**故意**写的「题名 · 一句话题意」
    判成错：实测算法四第 12 讲的 `.build/part3b.html` 里三张卡手写成
    `<h3 class="qtitle">ST表1 · 区间最大值</h3>`，同一份里还有「快速幂 | 取余运算」。
    放宽成「相等，或以 typ 题名开头 + 分隔符」之后，**截断与换题照旧红**——
    那才是这条判据原本要抓的东西（「集合 Subset Sums」写成「集合」）。
    """
    import verify as vf

    cases = [
        ('逐字相同', vf.title_ok('ST表1', 'ST表1')),
        ('后面接一句话题意 → 算过', vf.title_ok('ST表1 · 区间最大值', 'ST表1')),
        ('竖线分隔也算', vf.title_ok('快速幂 | 取余运算', '快速幂')),
        ('截断（要抓的就是它）→ 红', not vf.title_ok('集合', '集合 Subset Sums')),
        ('换了一道题 → 红', not vf.title_ok('忠诚 · 区间最小值', 'ST表1')),
        ('只多空格 → 算过', vf.title_ok('  ST表1  ', 'ST表1')),
        ('不是分隔符的粘连 → 红', not vf.title_ok('ST表10', 'ST表1')),
        ('页面没有题名 → 红', not vf.title_ok('', 'ST表1')),
    ]
    bad = [n for n, ok in cases if not ok]
    print('=== 题名容忍度用例（%d 条）===' % len(cases))
    for n, ok in cases:
        print('  %-34s %s' % (n, '✓' if ok else '✗'))
    return 1 if bad else 0


def body_cases():
    """`extract_body.cards()/render()` 的反向用例（v15.52）。

    这个工具的产物是**给人粘进 typ 的 Typst 源码**，所以错的代价很高：
    粘错了要么编译失败（`unclosed delimiter`），要么把不该搬的东西搬回去
    （易错点写进正文就会在页面上出现两次）。

    四件事各有反向：该进 `思路分析` 的进得去、`===` 小节保留、
    **不该搬的四类真的没进来**（题面卡 / 易错点 / 代码 / 板书图）、
    转义与 `gen_typ_back` 同一个口径。
    """
    import extract_body

    html = ('<section class="mod" id="a1000">'
            '<div class="qhead"><span class="qid">A1000</span> 题名'
            '<span class="qtag">模板题 · dp</span></div>'
            '<p>题意段：状态照抄这句话。</p>'
            '<div class="spec">任务不该出现</div>'
            '<h4 class="sub">状态怎么来</h4>'
            '<p>正文里有 <code>x_1</code> 与 <strong>重点</strong>，还有 1 &gt; 0。</p>'
            '<div class="formula">f[u] = f[v] + 1</div>'
            '<figure class="dv">演示文字</figure>'
            '<p class="fig-note">图注文字</p>'
            '<div class="callout warn"><span class="ico">易错点</span>'
            '<span>易错内容不该出现</span></div>'
            '<h4 class="sub">代码实现</h4>'
            '<div class="code-wrap"><pre class="code"><code>int main(){}</code></pre></div>'
            '<details class="board"><summary>课堂板书</summary></details>'
            '</section>')

    blocks = extract_body.cards(html)
    md = extract_body.render(tempfile.gettempdir(), blocks, 'fixture.html')
    prose = '\n'.join(t for _, pr, _ in blocks for _, t in pr)
    cases = [
        ('题号与题数', len(blocks) == 1 and blocks[0][0] == 'A1000'),
        ('题意段落进 `=== 思路分析`', '=== 思路分析' in md and '题意段' in md),
        ('自定义小节名保留', '=== 状态怎么来' in md),
        ('行内代码用反引号', '`x_1`' in prose),
        ('粗体转成 *…*', '*重点*' in prose),
        ('公式行保留', 'f[u] = f[v] + 1' in prose),
        ('题面卡没搬', '不该出现' not in prose),
        ('易错点没搬（否则页面上写两遍）', '易错内容' not in prose),
        ('代码没搬', 'int main' not in prose),
        ('板书图没搬', '课堂板书' not in md),
        ('图注列在「不用抄」里', '不用抄' in md and '图注文字' in md),
        ('`>` 按 gen_typ_back 的口径转义', '\\>' in prose),
    ]
    bad = [n for n, ok in cases if not ok]
    print('=== 手搬清单用例（%d 条）===' % len(cases))
    for n, ok in cases:
        print('  %-34s %s' % (n, '✓' if ok else '✗'))
    return 1 if bad else 0


def verdict_cases():
    """`_with_real()` 的反向用例（v15.53）。

    为什么值得单独立一条：成品审计的分档按「下一步动作」排（能不能重建 /
    要不要先接手），分档一命中就把结论写死，`real`（不在 `OLD_BUILD_MARKS`
    里的红判据）再没人看。实测算法四第 12 讲：结论「⚠ v14 旧布局」，
    合计行「✗ 内容缺陷 0」，而它真正红的是「题名与 typ 一致」。
    一个说「没有内容缺陷」的审计会被当成绿灯，比不报更糟。

    三条都要有反向：该补的补进文字、已经露过面的不重复、
    已经在 ✗ 档里的不重复计数。
    """
    f = _with_real
    v_legacy = '⚠ v14 旧布局：板书图可放大（不能原地重建）'
    v_shown = '⚠ v14 旧布局：题名与 typ 一致（不能原地重建）'
    cases = [
        ('旧布局：真缺陷补进结论',
         f(v_legacy, 'legacy', ['题名与 typ 一致'], [])
         == (v_legacy + '＋✗ 内容缺陷：题名与 typ 一致', True)),
        ('旧布局：已露过面就不重复写',
         f(v_shown, 'legacy', ['题名与 typ 一致'], []) == (v_shown, True)),
        ('旧布局：只有旧构建标记 → 原样',
         f(v_legacy, 'legacy', [], []) == (v_legacy, False)),
        ('缺 .build：真缺陷也要计数',
         f('~ 缺纪要，接不了手（没有 .build、.recap 空）', 'bootstrap',
           ['题名与 typ 一致'], [])[1] is True),
        ('先重建档：浏览器层真红也要计数',
         f('~ 先重建再看：JS 报错', 'stale', [], ['JS 报错']) ==
         ('~ 先重建再看：JS 报错', True)),
        ('✗ 档：补文字但不重复计数',
         f('✗ 浏览器层：JS 报错', 'broken', ['题名与 typ 一致'], ['JS 报错'])
         == ('✗ 浏览器层：JS 报错＋还有红判据：题名与 typ 一致', False)),
        ('被取代：一律不动',
         f('· 已被同目录新产物取代', 'superseded', ['题名与 typ 一致'], [])
         == ('· 已被同目录新产物取代', False)),
        ('可交付：不动也不计数',
         f('✓ 可交付', 'ok', [], []) == ('✓ 可交付', False)),
        # 没跑浏览器层时的那句话：`✓ 可交付` 不含「页面点得开吗」。
        ('跑过浏览器层就不提醒', browser_note(True, 23) == ''),
        ('没跑浏览器层要提醒，并说明代价',
         '--browser' in browser_note(False, 23) and '分钟' in browser_note(False, 23)),
        ('没有成品就不提醒', browser_note(False, 0) == ''),
        # `_why()`：结论里别只写一条红判据——少写的那一条会变成别人的行动。
        ('无红判据 → 空串', _why([]) == ''),
        ('一条 → 原样', _why(['样式块唯一（微信预览）']) == '样式块唯一（微信预览）'),
        ('两条都给出来',
         _why(['样式块唯一（微信预览）', '板书图可放大（注入件在）'])
         == '样式块唯一（微信预览）；板书图可放大（注入件在）'),
        ('超过两条 → 前两条 + 等 N 条',
         _why(['甲', '乙', '丙', '丁']).endswith('等 4 条')
         and _why(['甲', '乙', '丙', '丁']).startswith('甲；乙')),
        ('宽度仍然卡住', len(_why(['长' * 40, '长' * 40], width=30)) <= 30),
    ]
    bad = [n for n, ok in cases if not ok]
    print('=== 审计分档用例（%d 条）===' % len(cases))
    for n, ok in cases:
        print('  %-34s %s' % (n, '✓' if ok else '✗'))
    return 1 if bad else 0


def pair_cases():
    """`_built_htmls()` / `_is_canon_typ()` 的反向用例（v15.54）。

    这两条都是「诊断指错了对象」，代价不是漏报而是**假红**：一份好产物被拿去
    跟别人的 typ 比，或者被当成题卡式页面验，于是报出一堆不成立的红。
    假红多了，FAIL 就变成背景噪声——那和没有判据是一样的。

    四件事各有反向：课堂笔记产物选得对、纪要/总结不入选、
    别的产物归到「其它」而不是装作没有、正规 typ 只认 `_typfile.typ_of`。
    """
    d = tempfile.mkdtemp(prefix='oi-pair-')
    try:
        for name in ('课堂笔记.typ', '算法X_1笔记.typ', '课堂笔记.html',
                     '第12讲 倍增_课堂笔记.html', '算法X_1讲_互动讲义.html',
                     '第12讲_课堂纪要.html', '课堂总结.html', '题目解析.html'):
            io.open(os.path.join(d, name), 'w', encoding='utf-8').write('x')
        notes, others = _built_htmls(d)
        n_notes = sorted(os.path.basename(p) for p in notes)
        n_others = sorted(os.path.basename(p) for p in others)
        cases = [
            ('课堂笔记产物两份都选上',
             n_notes == ['第12讲 倍增_课堂笔记.html', '课堂笔记.html']),
            ('纪要 / 总结不算产物',
             not any('纪要' in x or '总结' in x for x in n_notes + n_others)),
            ('别的产物归到「其它」（不是装作没有）',
             n_others == ['算法X_1讲_互动讲义.html', '题目解析.html']),
            ('正规 typ = 课堂笔记.typ', _is_canon_typ(d, os.path.join(d, '课堂笔记.typ'))),
            ('旧名那份不算正规', not _is_canon_typ(d, os.path.join(d, '算法X_1笔记.typ'))),
        ]
        # build.json 点名旧名之后，正规 typ 要跟着换——这是 `typ_of` 的权威来源
        os.makedirs(os.path.join(d, '.build'))
        io.open(os.path.join(d, '.build', 'build.json'), 'w', encoding='utf-8').write(
            '{"typ": "算法X_1笔记.typ"}')
        cases += [
            ('build.json 点了名就以它为准',
             _is_canon_typ(d, os.path.join(d, '算法X_1笔记.typ'))),
            ('原先那份随之不再是正规 typ',
             not _is_canon_typ(d, os.path.join(d, '课堂笔记.typ'))),
        ]
    finally:
        shutil.rmtree(d, ignore_errors=True)

    bad = [n for n, ok in cases if not ok]
    print('=== 产物配对用例（%d 条）===' % len(cases))
    for n, ok in cases:
        print('  %-34s %s' % (n, '✓' if ok else '✗'))
    return 1 if bad else 0


def zoom_cases():
    """`verify.viewer_copies()` 的反向用例（v15.58）。

    为什么要数「注入了几份查看器」：往一份**已经有查看器**的页面里再注一次，
    `verify` 那一组照样全绿，而真实双击不缩放（实测：`bz-view` 5→10 份，
    `scale` 仍 1.00，直接派发 dblclick 却正常 2.4）。**判据绿、学生点不开**。
    """
    import verify as vf

    one = ("var imgs = document.querySelectorAll('img.board-img'); zoombind(imgs);")
    zoom_html = open(os.path.join(os.path.dirname(HERE), 'assets', 'zoom.html'),
                     encoding='utf-8').read()
    cases = [
        ('没有查看器 → 0 份', vf.viewer_copies('<p>nothing</p>') == 0),
        ('一份 → 1', vf.viewer_copies(one) == 1),
        ('叠两份 → 2（要判红的就是它）', vf.viewer_copies(one + '\n' + one) == 2),
        ('真实注入件数出来是一份', vf.viewer_copies(zoom_html) == 1),
        # 决定「红不红」的那一行：必须能单独调，改回旧写法用例才会红。
        ('0 / 1 份不报', vf.viewer_problem(0) == '' and vf.viewer_problem(1) == ''),
        ('2 份要报，且写明几份', '2 份' in vf.viewer_problem(2)),
    ]
    bad = [n for n, ok in cases if not ok]
    print('=== 查看器份数用例（%d 条）===' % len(cases))
    for n, ok in cases:
        print('  %-34s %s' % (n, '✓' if ok else '✗'))
    return 1 if bad else 0


def remedy_cases():
    """`verify.zoom_fix_hint()` 的反向用例（v15.59）。

    为什么要单测这句文案：它给的是「下一步动作」。实测三讲里两讲是 v14 旧布局
    （`build.py` 在 `cfg['typ']` 上 `KeyError`）、一讲根本没有 `.build`，
    而原来一律写「重新 build 即可」——**三条都跑不通**。
    """
    import verify as vf

    ok = vf.zoom_fix_hint('ok')
    legacy = vf.zoom_fix_hint('legacy')
    none = vf.zoom_fix_hint('none')
    unknown = vf.zoom_fix_hint('unknown')
    cases = [
        ('四种形态文案互不相同', len({ok, legacy, none, unknown}) == 4),
        ('每种都给得出同一条可跑命令',
         all('sanitize.py' in t and '--zoom' in t
             for t in (ok, legacy, none, unknown))),
        ('只有能原地重建的那档说「重跑 build」',
         '重跑 build' in ok and '重跑 build' not in legacy
         and '重跑 build' not in none and '重跑 build' not in unknown),
        ('旧布局要写明不能重建', '不能重建' in legacy),
        ('没有 .build 要写明', '没有 .build' in none),
        # 认不出来就别谎称知道形态：既不提「没有 .build」，也不提「不能重建」。
        ('认不出来时不谎称知道形态',
         '没有 .build' not in unknown and '不能重建' not in unknown),
        # 这条判据会进审计那一行（宽度见 `_why`）：太长就只剩半句。
        ('够短，能在那行里整句显示', max(len(t) for t in (ok, legacy, none, unknown)) <= 46),
    ]
    bad = [n for n, okk in cases if not okk]
    print('=== 缺查看器的修法文案（%d 条）===' % len(cases))
    for n, okk in cases:
        print('  %-34s %s' % (n, '✓' if okk else '✗'))
    return 1 if bad else 0


def patch_cases():
    """`sanitize.py` 的两处结构修补（v15.59）。

    这个脚本本来只做「合并样式块」；`--zoom` 是这一轮加的，理由是 `verify` 那条
    红原来指向「重新 build 即可」，而三讲里没有一讲跑得通。用例照这条写：
    合样式、注查看器、**内容指纹不变**、已有查看器不叠、没有 `</body>` 不许乱写。
    """
    import sanitize as sn
    import verify as vf

    two = ('<html><head><style>a{color:red}</style>'
           '<style>b{color:blue}</style></head>'
           '<body><h3 class="qtitle">甲乙丙</h3>'
           '<img class="board-img" src="x.png"></body></html>')
    one, notes = sn.fix(two, do_zoom=True)
    again, notes2 = sn.fix(one, do_zoom=True)
    # 只有一份样式的页面：注入的查看器自己带一个 <style>，所以「按需合并」必须
    # 在注入**之后**再判断，否则成品会留下两份样式块——微信预览会整段丢样式。
    single = ('<html><head><style>a{color:red}</style></head>'
              '<body><img class="board-img" src="x.png"></body></html>')
    just_zoom, _ = sn.fix(single, do_zoom=True)
    try:
        sn.inject_zoom('<html><body>没有收尾标记')
        broke = ''
    except SystemExit as e:
        broke = str(e)
    cases = [
        ('两份样式合成一份', one.count('<style') == 1),
        ('缺查看器时注入一份', vf.viewer_copies(vf.scripts_of(one)) == 1),
        ('内容指纹不变（卡数/板书图/字数）',
         sn.fingerprint(one) == sn.fingerprint(two)),
        ('指纹里的卡数真数得出来', sn.fingerprint(two)['cards'] == 1),
        ('指纹抓得到真改正文',
         sn.fingerprint(two.replace('甲乙丙', '甲乙丁')) != sn.fingerprint(two)),
        ('已有查看器就不再叠', vf.viewer_copies(vf.scripts_of(again)) == 1),
        ('跳过要说明白，不是悄悄不动', '跳过' in ''.join(notes2)),
        ('没有 </body> 就报错', bool(broke)),
        ('说明里写清样式块份数（注入后 3 → 1）', any('3 → 1' in n for n in notes)),
        ('只一份样式的页面注完仍是一份（微信只认一份）',
         just_zoom.count('<style') == 1),
        # 默认写出的名字：`verify` 那条红给的命令不带 -o，人照着敲就是这个默认。
        ('默认名是 _分发（只转分发版）',
         sn.out_name('/x/课堂笔记.html') == '/x/课堂笔记_分发.html'),
        ('--zoom 时默认名是 _修好（不叫分发版）',
         sn.out_name('/x/课堂笔记.html', zoom=True) == '/x/课堂笔记_修好.html'),
        ('--in-place 才写回原件', sn.out_name('/x/a.html', in_place=True) == '/x/a.html'),
        ('给了 --out 就用它', sn.out_name('/x/a.html', out='/y/b.html', zoom=True) == '/y/b.html'),
    ]
    bad = [n for n, okk in cases if not okk]
    print('=== 就地修补用例（%d 条）===' % len(cases))
    for n, okk in cases:
        print('  %-34s %s' % (n, '✓' if okk else '✗'))
    return 1 if bad else 0


def depth_cases():
    """`depth_of()` / `thin_note()` 的反向用例（v15.60）。

    为什么值得立：这条提示原来把「散文少、内容在代码与板书里」也说成
    「只贴了骨架」，实测三张卡**没有一张是骨架**（A0932 有 24 行 AC 代码，
    A0956 有 4 段讲解）。照那句话去补，等于改一张本来完整的卡。
    """
    from bs4 import BeautifulSoup

    def card(qid, n_chars, code_lines=0, boards=0):
        pre = ''
        if code_lines:
            pre = '<pre class="code">%s</pre>' % '\n'.join(
                'int x%d = %d;' % (i, i) for i in range(code_lines))
        img = '<img class="board-img" src="b.png">' * boards
        return ('<section class="mod" id="%s"><div class="qhead">'
                '<span class="qid">%s</span></div><p>%s</p>%s%s</section>'
                % (qid, qid.upper(), '字' * n_chars, pre, img))

    def depth(html):
        return depth_of(BeautifulSoup(html, 'lxml').select_one('section.mod'))

    with_code = depth(card('a1001', 100, code_lines=12, boards=2))
    bare = depth(card('a1002', 100))
    fat = depth(card('a1003', 900))
    # 真实产物里的代码块是「一行一个 span.cl」，get_text() 里没有换行：
    # 按 \n 数会数成 1 行。这条用例挡住那个口径错误。
    spans = depth('<section class="mod" id="a1004"><pre class="code">%s</pre>'
                  '<p>短</p></section>'
                  % ''.join('<span class="cl">int x%d;</span>' % i for i in range(24)))
    note_code = thin_note([('a1001', with_code)])
    note_bare = thin_note([('a1002', bare)])
    note_both = thin_note([('a1001', with_code), ('a1002', bare)])
    cases = [
        ('代码行数数得出来', with_code['code'] == 12),
        ('按 span.cl 数行（不是按换行，否则 24 行会数成 1）', spans['code'] == 24),
        ('板书图数数得出来', with_code['boards'] == 2),
        ('散文里不含代码文字', with_code['chars'] < 200),
        ('散文少但有代码 → 不说骨架',
         '更像骨架' not in note_code and '代码 12 行' in note_code),
        ('连代码板书都没有 → 说骨架', '更像骨架' in note_bare),
        ('够长就不报', thin_note([('a1003', fat)]) == ''),
        ('多张卡只点名没有代码那张',
         '更像骨架' in note_both and 'a1002' in note_both.split('；其中')[-1]
         and 'a1001' not in note_both.split('；其中')[-1]),
    ]
    bad = [n for n, okk in cases if not okk]
    print('=== 题卡深度用例（%d 条）===' % len(cases))
    for n, okk in cases:
        print('  %-34s %s' % (n, '✓' if okk else '✗'))
    return 1 if bad else 0


def run_verify(html_path, typ_path):
    """跑一次 verify.py，返回 CompletedProcess。

    单独抽出来是为了**并行**：12 讲里 14 份历史产物，串行要 13 s，
    而它们之间没有任何依赖（每份只读自己那个 HTML + typ）。
    v12 起 `main()` 用线程池并发跑这一层，其余（解析 typ / 逐讲打印）保持串行，
    这样输出顺序仍然和串行时一模一样。
    """
    return subprocess.run([sys.executable, os.path.join(HERE, 'verify.py'),
                           html_path, '--typ', typ_path],
                          capture_output=True, text=True,
                          encoding='utf-8', errors='replace')


def check_product(html_path, typ_path, label, result=None):
    """对已有产物跑 verify.py —— 判据换一讲还成不成立。

    默认只 WARN：仓库里的旧产物是按当时的判据建的，后来加的判据
    （`图件公共类都有样式`、`标签配平`…）自然过不了。把这种事判红，
    这个脚本就会永远红，而「永远在响的 FAIL」会被训练成视而不见。
    要当门禁用 `--strict`。
    """
    r = result if result is not None else run_verify(html_path, typ_path)
    if r.returncode == 0:
        return True
    red = [ln.strip() for ln in r.stdout.split('\n')
           if ln.rstrip().endswith('✗') and '结果' not in ln and '项未通过' not in ln]
    msg = '%s 未通过 verify：%s' % (os.path.basename(html_path),
                                    ('；'.join(red))[:110] or r.stderr.strip()[:110])
    (fail if STRICT else warn)(label, msg + ('' if STRICT else '（历史产物，按当时判据建的）'))
    return False


# 「旧构建」判据：它们查的是**构建器在某一版之后才注入/合并的东西**（板书放大查看器、
# 微信预览要求的单一样式块），早就发出去的讲次当然没有——那不是缺陷，是没重建。
# 审计必须把这两类分开：前者重跑 build 就好，后者要改内容或 typ。
# 混在一起报的话，「20 份要处理」这种结论没人会去动。
OLD_BUILD_MARKS = ('板书图可放大', '样式块唯一', '样式内无标签字样',
                   # v15.50 起 `typst_html` 会还原 Typst 转义；在那之前 build 出来的
                   # 页面会把 `\_` 连反斜杠一起印出来。重建就好，不是内容缺陷。
                   '反斜杠转义')

# 成品的最小体积：讲次级自包含 HTML 都在 900 KB 以上，一期纪要 HTML 只有几十 KB。
# 用体积而不是文件名来认「这份是交付物」，比维护一张命名白名单可靠。
DELIVERABLE_MIN_KB = 400


def verify_verdict(html_path, typ_path):
    """跑一次 verify，把红的判据拆成（内容缺陷, 旧构建落后）。"""
    r = run_verify(html_path, typ_path)
    names = _parse_marks(r.stdout)
    stale = [n for n in names if any(m in n for m in OLD_BUILD_MARKS)]
    real = [n for n in names if n not in stale]
    return r.returncode, real, stale


def browser_note(ran, n_pages):
    """审计没跑浏览器层时该说的话（`''` = 不用提醒）。

    为什么必须说：审计里的 `✓ 可交付` 是「静态结构 + 内容」的结论，**不含**
    「页面点得开吗」。实测 23 份里浏览器层 21 份通过、2 份红，而那两份的红
    恰好就是缺查看器（静态那边也红）。不提醒的话，人会把这个 ✓ 当成
    「已经验证可用」——这跟「判据绿、学生点不开」是同一类误读。
    """
    if ran or not n_pages:
        return ''
    mins = max(1, int(round(n_pages * 5 / 60.0)))
    return ('  浏览器层没跑：以上只验了静态结构与内容。加 --browser（约 %d 分钟）'
            '可确认每份真能打开、板书图点得开、页面脚本不报错' % mins)


def _why(names, width=76, most=2):
    """把红判据名压成审计结论里的一句：**最多两条**，超了写明还有几条。

    为什么不是一条（v15.56）：每行只显示第一条红，人会拿它当整页结论。
    实测两次栽在同一份文件上——算法六第 12 讲那一行写的是「⚠ v14 旧布局：
    样式块唯一」，我据此认定「它连查看器都缺」，于是把 `zoom.html` 也注进去，
    弄出两份查看器打架；其实它真正的缺陷只有「多一份 `<style>`」，
    查看器是好的（浏览器层全过，双击 2.40）。**少写的那一条，会变成别人的行动。**
    """
    names = [n for n in names if n]
    if not names:
        return ''
    s = '；'.join(names[:most])
    if len(names) > most:
        s += ' 等 %d 条' % len(names)
    if len(s) > width:
        # 硬切会把句子切断，读者看不出被切过（v15.59 实测：一行里读到
        # 「…改完」就断了，还以为是原文）。留个省略号至少说明「后面还有」。
        s = s[:width - 1] + '…'
    return s


def _with_real(verdict, bname, real, b_real):
    """把「非旧构建」的红判据补进结论，返回 (结论, 这份是否该算进 ✗)。

    为什么必须有这一步：分档是按**下一步动作**排的（能不能重建 / 要不要先接手），
    一命中就把结论写死，`real`（不在 `OLD_BUILD_MARKS` 里的红判据）再没人看。
    实测算法四第 12 讲：v14 旧布局，结论写「⚠ v14 旧布局：板书图可放大」，
    合计行照样报「✗ 内容缺陷 0」——而它真正红的是「题名与 typ 一致」，
    这一条既不在旧构建清单里，也不会因为重建就消失（这份根本不能原地重建）。
    一个说「没有内容缺陷」的审计比不报更糟：它会被当成绿灯。

    三个例外不补：
      · `superseded`（同目录已有新产物，旧那份不该细究）
      · `notyp`（找不到 typ，压根没验过）
      · `broken`（已经在 ✗ 档里，追加即可、不重复计数）
    """
    if bname in ('superseded', 'notyp'):
        return verdict, False
    names = real + b_real
    if not names:
        return verdict, False
    # 结论里已经写过的（bootstrap / 先重建两档会把第一条红判据写进 why）不再重复，
    # 只补没露面的那些；判据名可能被 [:44] / [:56] 截断，所以按前缀认。
    fresh = [n for n in names if n[:12] not in verdict]
    if fresh:
        tail = '＋还有红判据：' if bname == 'broken' else '＋✗ 内容缺陷：'
        verdict = verdict + tail + '；'.join(fresh)[:56]
    # 第二个返回值是「这份要算进 ✗」，而不是「刚补了几个字」：
    # 已经露过面的真缺陷同样要算，否则合计行又会说「内容缺陷 0」。
    return verdict, bname != 'broken'


def _sibling_typ(lesson_dir):
    """→ 这一讲的 typ（转调 `_typfile.typ_of`，不再自己实现一遍）。

    原来这里写的是「`课堂笔记.typ` → `*笔记*.typ` 的第一个」，和 v15.49 收好的
    `typ_of` 差了两处：不看 `.build/build.json` 里记的 `typ`，也不排名字带
    「模板」的那份（`课堂笔记模板.typ` 会让整讲预填 0 字）。同一件事有两份答案，
    迟早分叉——这里直接不复述。
    """
    p = _typfile.typ_of(lesson_dir)
    return p if os.path.exists(p) else None


def _build_state(lesson_dir):
    """这讲的 `.build` 属于哪种形态：'ok' / 'legacy' / 'none'。

    v15.59 起实现搬到 `_buildstate.build_state()`：`verify` 也要用它（缺查看器
    那条红得按形态给出「能不能重跑 build」），两处各写一份迟早会打架。
    这里只留一个别名，二十几处调用点不动。
    """
    return _buildstate.build_state(lesson_dir)


def _legacy_build(lesson_dir):
    """这讲的 .build 是不是 v14 之前的布局（不能原地重建）。"""
    return _build_state(lesson_dir) == 'legacy'


def _parse_marks(stdout, mark='✗'):
    """从 verify / browser_check 的输出里取「判红了的判据名」。

    为什么不能只认「行尾是 ✗」：判据常常把**证据**跟在标记后面
    （`无元素撑破视口（滚动容器内不计）  ✗ ['board-body']`、
    `字/底对比度 ≥ 2  ✗ [['pre.', 1.14]]`），这些行末尾是 `]` 不是 `✗`。
    原来按行尾判断就会把它们整行漏掉——**判据红了，审计却报绿**。
    v15.42 实测：算法七第 11 讲的对比度就是这么被漏掉的（单独跑红、审计报绿）。
    """
    names = []
    for ln in (stdout or '').split('\n'):
        s = ln.rstrip()
        t = s.strip()
        if not t or t.startswith(('未通过', '结果', '=', '- ', '·')):
            continue
        i = s.rfind(mark)
        if i < 0:
            continue
        name = s[:i].strip()
        if len(name) < 4 or name.endswith(('：', ':')):
            continue
        names.append(name)
    return names


BROWSER_OLD_MARKS = ('板书图点得开',)


def browser_verdict(html_path):
    """跑一次浏览器层，返回 (rc, [红掉的判据名])。

    用 `file://` 而不是起 HTTP 服务：成品是**自包含**单文件（图片 base64 内联），
    少一个失败点，也不用动讲次目录。`browser_check --selfcheck` 本身就用
    file:// 跑夹具，这条路是通的。
    """
    bc = os.path.join(HERE, 'browser_check.py')
    uri = 'file:///' + os.path.abspath(html_path).replace('\\', '/')
    try:
        r = subprocess.run([sys.executable, bc, uri], capture_output=True,
                           text=True, encoding='utf-8', errors='replace',
                           timeout=600)
    except subprocess.TimeoutExpired:
        return 124, ['浏览器层超时（600 s）']
    fails = _parse_marks(r.stdout)
    return r.returncode, fails


def deliverables(root, min_kb=DELIVERABLE_MIN_KB, browser=False):
    """把「已经发出去的那份 HTML」当对象验一遍。

    为什么需要它：`selftest` 默认按 `课堂笔记.typ` 找讲次，只认现行命名的那一批；
    而真实笔记根目录里躺着 20 多份命名各异的成品（`算法七_13课堂笔记.html`、
    `第12讲 倍增_课堂笔记.html`…），它们才是学生手里的东西。审计的对象应该是
    **这些文件**，不是 typ。

    `browser=True` 时再逐份跑浏览器层：静态判据只能证明「东西在不在」，
    JS 报错 / 板书图点不开 / 深底深字只有真打开页面才看得见。
    """
    from concurrent.futures import ThreadPoolExecutor
    skip = {'.build', '.recap', '.oi-assist', '.backup', '.github', 'img', '.git'}
    items = []
    for dirpath, dirnames, filenames in os.walk(root):
        # backup-v13 / backup-xxx 这类历史备份里也是 1 MB 的 HTML，别当成品
        dirnames[:] = [d for d in dirnames
                       if d not in skip and not d.lower().startswith('backup')]
        for fn in filenames:
            if not fn.lower().endswith('.html'):
                continue
            if '纪要' in fn or '总结' in fn:
                continue
            p = os.path.join(dirpath, fn)
            try:
                if os.path.getsize(p) < min_kb * 1024:
                    continue
            except OSError:
                continue
            items.append(p)

    if not items:
        print('没找到成品 HTML（root=%s，阈值 %d KB）' % (root, min_kb))
        return 1

    jobs = []
    for p in items:
        typ = _sibling_typ(os.path.dirname(p))
        jobs.append((p, typ))

    def one(job):
        p, typ = job
        if not typ:
            return p, None, [], []
        return (p,) + verify_verdict(p, typ)

    with ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(one, jobs))
    results.sort(key=lambda r: -os.path.getmtime(r[0]))

    print('=== 成品审计：%s ===' % root)
    print('  %-52s %s' % ('文件', '结论'))
    # 同一课次目录里可能有两次构建的成品（`第12讲 SPFA_课堂笔记.html` 与后来的
    # `算法五_12课堂笔记.html`）。旧的那份不是「坏」，是**被取代**——把它报成
    # 内容缺陷会让真正的缺陷淹没在噪声里。所以按目录取最新的一份作为当班成品。
    newest = {}
    for p, _, _, _ in results:
        d = os.path.dirname(p)
        if d not in newest or os.path.getmtime(p) > os.path.getmtime(newest[d]):
            newest[d] = p

    broken, stale_only, ok, notyp, superseded, legacy = [], [], [], [], [], []
    bootstrap_needed = []
    # 分档把「非旧构建」的红判据藏起来的那些（见 `_with_real`）。
    extra_real = []
    # 浏览器层只对「当班成品」跑：被取代的那两份跑它纯属浪费两分钟。
    br = {}
    if browser:
        todo = [p for p, _, _, _ in results
                if not (os.path.dirname(p) in newest and newest[os.path.dirname(p)] != p)]
        print('\n  浏览器层：%d 份逐份打开（每份约 5 s，共约 %.0f 分钟）…'
              % (len(todo), len(todo) * 5 / 60.0))
        with ThreadPoolExecutor(max_workers=3) as ex:
            for p, res in ex.map(lambda x: (x, browser_verdict(x)), todo):
                br[p] = res

    for p, typ, real, stale in results:
        rel = os.path.relpath(p, root).replace('\\', '/')
        brc, bfails = br.get(p, (None, []))
        # 浏览器层红掉的判据也分两档：v15.32 之后才注入的「板书图点得开」属于
        # 旧构建；其余（JS 报错、深底深字、图件几何）是真的会让学生看不到东西。
        b_stale = [x for x in bfails if any(m in x for m in BROWSER_OLD_MARKS)]
        b_real = [x for x in bfails if x not in b_stale]
        if os.path.dirname(p) in newest and newest[os.path.dirname(p)] != p:
            verdict, bucket, bname = '· 已被同目录新产物取代', superseded, 'superseded'
        elif typ is None:
            verdict, bucket, bname = '? 找不到同名 typ，没法验', notyp, 'notyp'
        elif _build_state(os.path.dirname(p)) == 'none':
            # 只有成品 HTML、没有 .build：下一步不是「重建」，是「先接手」。
            # 把它报成「只差重建」会让人照着 iterate 跑，而 iterate 的第一步
            # 就是读 .build/build.json —— 直接 FileNotFoundError。
            # 但「能接手」还要有纪要：`.recap` 空时 bootstrap 自己也拒绝，
            # 所以这里再分一次，免得又给出一条跑不通的命令。
            why = _why(real + stale + b_real, width=44)
            if _recap_ready(os.path.dirname(p)):
                verdict, bucket, bname = ('~ 先 bootstrap 接手（没有 .build）%s'
                                          % ('：' + why if why else ''),
                                          bootstrap_needed, 'bootstrap')
            else:
                verdict, bucket, bname = ('~ 缺纪要，接不了手（没有 .build、.recap 空）%s'
                                          % ('：' + why if why else ''),
                                          bootstrap_needed, 'bootstrap')
        elif _legacy_build(os.path.dirname(p)):
            # 旧形态别再往下判红/绿：这类讲次的下一步是「别原地重建」，
            # 判据红在哪一层都改变不了这个结论——但**红判据的名字仍要露出来**，
            # 否则合计行会报「✗ 内容缺陷 0」而真缺陷就在结论里（见 `_with_real`）。
            why = _why(real + stale + b_real, width=76)
            # 修法文案自己写了「不能重建」时不再补尾注：否则一行里出现两次，
            # 还把本来就紧的宽度又吃掉十几个字（v15.59 实测被切成「（v14 旧布局不…」）。
            tail = '' if (why and '不能重建' in why) else '（不能原地重建）'
            verdict, bucket, bname = ('⚠ v14 旧布局%s%s'
                                      % ('：' + why if why else '', tail), legacy, 'legacy')
        elif b_real and (stale or b_stale):
            # 静态本来就提示「旧构建」，浏览器层又红：先重建再看。
            # 实测依据：算法七第 11 讲的深色代码面板（pre 1.14）在副本里重生成
            # figure.css 后就转绿了——重建能修的东西不该被报成「改内容」。
            # 重建后仍红，下一轮审计自然会把它移进「内容缺陷」。
            verdict, bucket, bname = ('~ 先重建再看：%s' % '；'.join(b_real)[:56],
                                      stale_only, 'stale')
        elif b_real:
            verdict, bucket, bname = ('✗ 浏览器层：%s' % '；'.join(b_real)[:60],
                                      broken, 'broken')
        elif real:
            verdict, bucket, bname = '✗ 内容缺陷：%s' % '；'.join(real)[:70], broken, 'broken'
        elif stale or b_stale:
            why = '；'.join(stale + b_stale)[:44]
            verdict, bucket, bname = '~ 旧构建（%s）' % why, stale_only, 'stale'
        else:
            verdict, bucket, bname = '✓ 可交付', ok, 'ok'
        verdict, hid = _with_real(verdict, bname, real, b_real)
        if hid:
            extra_real.append(rel)
        bucket.append(rel)
        print('  %s  %s' % (rel.ljust(50)[:50], verdict))

    print('\n  合计 %d 份：✓ %d ／ ~ 只差重建 %d ／ ✗ 内容缺陷 %d ／ '
          '· 被取代 %d ／ ~ 先 bootstrap %d ／ ⚠ 旧布局 %d ／ ? 无 typ %d%s'
          % (len(results), len(ok), len(stale_only), len(broken),
             len(superseded), len(bootstrap_needed), len(legacy), len(notyp),
             '' if not extra_real
             else '（其中 %d 份另有内容缺陷，见下）' % len(extra_real)))
    if broken:
        print('  ✗ 这些得改内容（重跑 build 不会自己好）：')
        for rel in broken:
            print('     · %s' % rel)
    if stale_only:
        print('  ~ 这些重跑一次 build 即可（判据加严，旧产物没跟上）：')
        print('     ' + '、'.join(x.split('/')[-1] for x in stale_only[:8])
              + ('…' if len(stale_only) > 8 else ''))
    if browser:
        print('  浏览器层：%d 份通过 / %d 份红（含静态已红的）'
              % (sum(1 for v in br.values() if v[0] == 0), len(br) - sum(
                  1 for v in br.values() if v[0] == 0)))
    else:
        _note = browser_note(False, len(results))
        if _note:
            print(_note)
    if bootstrap_needed:
        print('  ~ 这些只有成品、没有 .build，得先接手（不是「重跑 build」）：')
        # 按「有没有纪要」分流点名（v15.59）：.recap 空的一讲（算法七 10 就是）
        # 看「有 .recap 纪要的：bootstrap…」那条只会白试一次，bootstrap 没有纪要
        # 可读，接不了手。两段都适用的时候才两段都打印——但各自点出是哪几份。
        with_recap, no_recap = [], []
        for rel in bootstrap_needed:
            d = os.path.join(root, os.path.dirname(rel.replace('/', os.sep)))
            r = os.path.join(d, '.recap')
            has = os.path.isdir(r) and bool(os.listdir(r))
            (with_recap if has else no_recap).append(rel)
        for rel in bootstrap_needed:
            print('     · %s' % rel)
        if with_recap:
            print('     有 .recap 纪要的（%d 份）：bootstrap.py --root <讲次目录>'
                  '（从现有成品与 typ 反推分段，跑完再 build）'
                  % len(with_recap))
        if no_recap:
            print('     .recap 空的（%d 份）：先 qq_recap.py 抓纪要，或直接手改现有页面——'
                  'bootstrap 没有纪要可读，接不了手' % len(no_recap))
        print('     只是「样式块 / 查看器」这类结构问题：不接手也能就地修，一条命令——')
        print('     python scripts/sanitize.py "<这份成品>" --zoom --out 修好.html')
        print('     （它自己数查看器份数，已有一份就不再叠；内容指纹变了会拒绝写出；'
              '改完跑 verify + browser_check 验收）')
    if legacy:
        print('  ⚠ 这些是 v14 之前的布局，**不能原地重建**（分段键名与新配置对不上）：')
        for rel in legacy:
            print('     · %s' % rel)
        print('     真要重建：bootstrap --force --accept-legacy —— 旧 .build 整目录改名保留，'
              '但只存在于旧分段里的正文要自己搬')
        print('     先别急着重造：结构类的红（样式块多一份 / 缺查看器）就地就能修，'
              '内容零改动——')
        print('     python scripts/sanitize.py "<这份成品>" --zoom --out 修好.html')
        print('     怎么改、怎么验收见 references/pitfalls.md 的「历史产物怎么救」')
    if extra_real:
        print('  ✗ 这几份另有内容缺陷（不在旧构建清单里，重建不保证消掉）：')
        for rel in extra_real:
            print('     · %s' % rel)
    return 1 if (broken or notyp or legacy or bootstrap_needed or extra_real) else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.', help='笔记仓库根目录（向下找 课堂笔记.typ）')
    ap.add_argument('--lesson', action='append', default=None,
                    help='只测这些相对路径的课次，可重复；省略=全部')
    ap.add_argument('--no-verify', action='store_true', help='只查 typ 骨架，不跑 verify')
    ap.add_argument('--strict', action='store_true',
                    help='把「历史产物未通过 verify」也算 FAIL（当门禁用时）')
    ap.add_argument('--selfcheck', action='store_true',
                    help='反向测试：造两份坏 typ，确认第 2、3 条判据真的会红')
    ap.add_argument('--prefill', action='store_true',
                    help='只跑预填回归用例（不需要笔记根目录，约 0.1 s）')
    ap.add_argument('--scan', action='store_true',
                    help='按 --pattern 扫一批 typ 做跨讲次体检（预填覆盖 / 代码无 main）')
    ap.add_argument('--lint', action='store_true',
                    help='静态判据：text=True 的子进程调用必须显式给 encoding'
                         '（中文 Windows 上漏写会让判据静默失效）')
    ap.add_argument('--deliverables', action='store_true',
                    help='审计整个笔记根目录里的成品 HTML（按体积认），'
                         '分成「可交付 / 只差重建 / 内容缺陷」三档')
    ap.add_argument('--browser', action='store_true',
                    help='配合 --deliverables：再逐份跑浏览器层'
                         '（JS 报错 / 板书图点不开 / 深底深字），每份约 5 s')
    ap.add_argument('--pattern', default='*笔记*.typ',
                    help='配合 --scan：文件名模式（默认 *笔记*.typ，'
                         '含 `笔记迭代` / `笔记.260905` 这类变体）')
    a = ap.parse_args()

    global STRICT
    STRICT = a.strict

    root = os.path.abspath(a.root)
    # 用 `*笔记*.typ` 而不是写死 `课堂笔记.typ`（v15.48 实测）：真实笔记目录里
    # 91 份 typ 只有 23 份叫这个名字，其余是 `算法四_01笔记.typ` / `算法七_10笔记.typ`
    # 这类命名。原先这里只认前者，于是「默认那一跑」只覆盖了四分之一的讲次——
    # 不报错、不警告，只是有一条判据从来没看过它们。`--lesson` 的过滤同理。
    # 根目录的 `课堂笔记模板.typ` 不是讲次，按名字排掉。
    typs = sorted(p for p in glob.glob(os.path.join(root, '**', '*笔记*.typ'),
                                       recursive=True)
                  if '模板' not in os.path.basename(p))

    if a.prefill:
        return max(prefill_cases(), qtag_cases())

    if a.lint:
        return lint_report()

    if a.deliverables:
        return deliverables(root, browser=a.browser)

    if a.scan:
        return scan(root, a.pattern)

    if a.selfcheck:
        lint_rc = lint_report(quiet=True)
        if lint_rc:
            print('✗ 子进程编码判据未通过（先修 scripts/ 里的调用，再看下面的反向测试）')
            return lint_rc
        if max(prefill_cases(), qtag_cases(), marks_cases(),
               build_state_cases(), carry_cases(), recap_cases(),
               typ_cases(), esc_cases(), code_pick_cases(), balance_cases(), body_cases(),
               verdict_cases(), pair_cases(), title_cases(), zoom_cases(),
               remedy_cases(), patch_cases(), depth_cases()):
            sys.exit('回归用例未通过')
        return selfcheck(root, typs)

    if a.lesson:
        want = [os.path.normpath(os.path.join(root, x)).lower() for x in a.lesson]
        typs = [t for t in typs
                if os.path.normpath(os.path.dirname(t)).lower() in want]
    if not typs:
        sys.exit('没找到 课堂笔记.typ（root=%s）' % root)

    print('=== 跨讲次自检：%d 讲 ===' % len(typs))

    # ---- 第一遍：解析 typ（快，串行）+ 收集「产物 × typ」的 verify 任务 ----
    plan = []                       # [(label, info, products, others)]
    jobs = []                       # [(html, typ)]，与 plan 里的 products 顺序一致
    for typ in typs:
        lesson_dir = os.path.dirname(typ)
        label = os.path.relpath(lesson_dir, root).replace('\\', '/')
        info = check_typ(typ, lesson_dir, label)
        if a.no_verify or not _is_canon_typ(lesson_dir, typ):
            products, others = [], []
        else:
            products, others = _built_htmls(lesson_dir)
        plan.append((label, info, products, others))
        for h in products:
            jobs.append((h, typ))

    # ---- 第二遍：verify 并发跑（每份产物互不依赖）----
    results = {}
    if jobs:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(8, len(jobs))) as ex:
            futs = {ex.submit(run_verify, h, t): i
                    for i, (h, t) in enumerate(jobs)}
            for f, i in futs.items():
                try:
                    results[i] = f.result()
                except Exception as e:             # noqa: BLE001
                    results[i] = None
                    warn('?', '并行跑 verify 时出错：%s' % e)

    # ---- 第三遍：按原顺序落结果、逐讲打印 ----
    n_ok = 0
    ji = 0
    for label, info, products, others in plan:
        before = len(FAILS)
        for h in products:
            res = results.get(ji)
            if res is None:                        # 并行那一步没拿到结果：退回串行
                check_product(h, jobs[ji][1], label)
            else:
                check_product(h, None, label, result=res)
            check_depth(h, label)
            ji += 1
        ok = len(FAILS) == before
        n_ok += ok
        print('  %-28s %s  %d 题 / %d 图 / %d 代码%s%s'
              % (label, '✓' if ok else '✗',
                 len(info['questions']), len(typ_skeleton.all_images(info)),
                 len(info['codes']),
                 '' if not products else ' / 产物 %d 份' % len(products),
                 '' if not others else ' / 另有 %d 份非笔记产物（未验）' % len(others)))

    print('\n' + '=' * 66)
    for w in WARNS:
        print('! %s' % w)
    if FAILS:
        print('✗ %d 项未通过（%d 讲通过 / 共 %d 讲）：' % (len(FAILS), n_ok, len(typs)))
        for f in FAILS:
            print('  -', f)
        print('\n注意：某讲骨架坏了，它的**成品也可能是按坏骨架建的**——'
              '别只看产物绿不绿。')
        return 1
    print('✓ %d 讲全部通过%s' % (n_ok, '（%d 项提示）' % len(WARNS) if WARNS else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
