#!/usr/bin/env python3
"""从纪要 CSS 里裁出 figure 真正用到的那部分样式，替代逐讲手写 figure.css。

**为什么这是最大的一处提速**（算法七第 10 讲实测）：

    figure 用到的 class                 69 个
    纪要 CSS 里**已经写过**样式的       66 个
    本讲手写 figure-lesson.css 覆盖的   65 个（其中 64 个是重抄）

也就是说，那 198 行手写 CSS 里有 90% 是把纪要已有的规则抄一遍，
还要逐条把 `--blue` 之类改写成成品的 `--accent`。抄错一个符号就是
一个静默视觉缺陷（本讲踩过：漏了 `pointer-events:none`，Demo 点不动）。

现在改成「**机械裁剪**」：按 figure 的 class 名单，把纪要 <style> 里
命中的规则原样取出来，再把纪要的调色板变量在 `figure.dv` 上做别名桥接。
跨讲次视觉一致性由 `assets/figure.css`（通用件）保证，本讲只需要那一层桥接。

用法：
    python gen_figure_css.py <纪要.html> -o .build/figure.css \
        [--svg-dir .build/svg] [--append assets/figure.css]

产物特点：
  · 只保留**被 figure 用到**的选择器，其余丢掉（纪要 CSS 有 295 行，裁完约 120 行）
  · 丢弃 `:root` / `body` / `.page` 这类版面级规则——它们是纪要自己的排版，
    不是图件样式。照搬会和成品打架（这正是 SKILL.md 里「别整份搬纪要的 CSS」那条）
  · `figure.dv` 上做变量别名，把纪要的 --blue/--amber-ink 等映射到成品调色板
  · 自动补 `svg text{pointer-events:none}` 一类的交互保护规则
"""
import argparse
import json
import os
import re
import sys

try:                                   # Windows 控制台默认 GBK：print("✓") 会把整条判据带崩
    import _console; _console.utf8()    # noqa: E402 —— 见 _console.py 的说明
except ImportError:                    # 单独拷走某个脚本时退化为无操作
    pass

# 纪要里这些是**版面级**选择器，不属于图件，必须丢掉
DROP_SELECTORS = (':root', 'body', '.page', 'html', '@media (prefers-color-scheme')

# 纪要尾部常带一段「组件名无关的移动端安全网」，全是
#   [class*="grid"]:not([data-keep-columns]){grid-template-columns:...!important}
# 这类**属性选择器 + !important**。它会盖掉我们从容器类继承来的
# `grid-template-columns`，把多列布局压成单列（算法七第 10 讲实测：
# 9 格组合矩阵塌成一列竖排）。
# 判别依据不是类名而是「属性子串选择器 + !important」，比逐个列类名稳。
SAFETY_NET_PAT = re.compile(r'\[\s*(?:class|data-[\w-]+)\s*[*^$~|]?=')

# `[data-keep-columns]{grid-template-columns:repeat(2,…)!important}` 是同一张网
# 的「放行」另一半：它把任何标了该属性的网格强制压成 2 列。本讲 5×5 网格
# Demo 正好标了 `data-keep-columns`（纪要本意是「窄屏别塌成 1 列」），
# 这条规则一进来就把 5 列变成 2 列——而且带 !important，`.grid` 压不住。
# 同理 `[data-grid]:not(...)` 会把 `.grid` 的 5 列改成 1 列。
# 处理方式：这些属性规则整体丢弃，让组件自己的 `.grid` / `.sgrid` 说了算。
LAYOUT_ATTR_PAT = re.compile(r'\[\s*data-(?:keep-columns|grid|cols)\b')

# 没有类/ID 的选择器（h1 / table / pre / nav a / button / * / [data-x] …）在纪要里
# 是**整页**的排版规则。原样搬进成品会跑出 figure.dv 之外：
#   `h1{font-size:29px!important}`        → 改掉 hero 大标题
#   `nav a{min-height:44px!important}`    → 改掉吸顶目录
#   `th,td{padding:9px 8px!important}`    → 改掉正文 .cx-table
#   `button,summary,[role=button]{…44px}` → 改掉页面上所有按钮
# 注意 `nav[data-scrollable]`、`[role="button"]` 这类**属性选择器**同样没作用域，
# 不能因为「里面有 `[`」就放过（第一版就是这么错的）。
# 判据：按逗号切开后，**每一段**都不含 `.类` 或 `#id` 才需要收窄。
SCOPED_PAT = re.compile(r'[.#]')


def needs_scope(sel):
    return not any(SCOPED_PAT.search(part) for part in sel.split(','))


# 纪要调色板 → 成品调色板的别名（写在 figure.dv 上，只影响图件）
VAR_ALIAS = {
    '--blue': 'var(--accent)',
    '--blue-deep': 'var(--accent-deep)',
    '--sky': 'var(--accent)',
    '--amber': 'var(--amber-strong)',
    '--amber-ink': 'var(--amber-deep)',
    '--ok': 'var(--accent)',
    '--bad': 'var(--red)',
    '--sans': 'var(--font-sans)',
    '--mono': 'var(--font-mono)',
    # 注意：`--ink-2` 同样**不能桥接**——base.css 里 `--ink-2` 是原色，
    # `--ink-soft:var(--ink-2)` 是它的别名。桥成 `--ink-2:var(--ink-soft)`
    # 就成环（`--ink-2 → --ink-soft → --ink-2`），连带 `--muted` / `--cm` /
    # `--grey` / `--faint` 四条桥接链全部 invalid。
    '--line-soft': 'var(--line)',
    '--ok-bg': 'var(--accent-soft)',
    '--bad-bg': 'var(--amber-soft)',
    '--radius': '10px',
    # 注意：**`--surface` / `--surface-2` 不能桥接**。它们在成品调色板里
    # 本来就同名同义（base.css 的 `--surface:#fff`、`--surface-2:#edf6f1`），
    # 而 base.css 里还有一条别名 `--panel2:var(--surface)`。把它们桥成
    # `--surface:var(--panel2)` 之后，链条变成
    #     figure.dv 的 --surface → :root 的 --panel2 → var(--surface) → 又回到自身
    # ——**成环**，两个变量在 computed-value 阶段双双变成 invalid，于是图件里
    # 所有 `background:var(--surface)` 都变透明（`.pair` 的底、`.cbelt` 的白底注释条）。
    # `verify.py` 的「变量无自引用」只认字面 `--x:var(--x)`，看不出这种跨层成环；
    # 现在由 main() 末尾的「桥接链成环」判据兜住（算法六第 11 讲实测）。
    '--amber-bg': 'var(--amber-soft)',
    # 下面四个漏桥接时是**静默变黑**：图件里 var(--muted) 没有兜底值，
    # 自定义属性解析失败会退回 initial（文字 = 黑），在深色主题下就是黑底黑字。
    # 纪要自己的 :root 定义了它们，但那一层被 DROP_SELECTORS 丢掉了
    # （不能整份搬，会和成品调色板打架），所以必须在这里逐个补。
    '--muted': 'var(--ink-soft)',
    '--text': 'var(--ink)',
    '--warn': 'var(--amber)',
    '--warn-soft': 'var(--amber-soft)',
    # v8：算法五第 11 讲实测又漏了一批（同为「静默变黑 / 静默无边框」那一族）。
    # 判据不是靠记性，而是脚本末尾的「未桥接变量」自检——见 main()。
    '--surface2': 'var(--panel2)',
    '--edge': 'var(--line-strong)',
    '--up': 'var(--green)',
    '--up-soft': 'rgba(21,128,61,.12)',
    '--down': 'var(--red)',
    '--down-soft': 'rgba(192,52,29,.10)',
    '--font': 'var(--font-sans)',
    '--accent-contrast': 'var(--on-accent)',
    # v15.39：算法五第 13 讲（Dijkstra）实测。纪要用 `--edge-c` 画图的边线、
    # 节点描边（SVG 的 stroke / fill），`--sel-text` 是「选中态的文字色」——
    # 前者本名不在成品调色板里（漏桥接 → stroke 消失，图变成只有文字没有边），
    # 后者与 `--on-accent` 同名同义（深色主题下是深字，浅色主题下是白字）。
    '--edge-c': 'var(--line-strong)',
    '--sel-text': 'var(--on-accent)',
    '--cm': 'var(--ink-soft)',
    # 纪要的深色代码块是 `background:var(--code-bg)` + `color:var(--code-text)`。
    # 这里**必须成对桥接**：底色走成品的 `--code-bg`（深），字色就必须是
    # 同一套的浅色 `--code-ink`。早先写成 `var(--ink)`（正文色，深绿近黑），
    # 于是深底上印深字 = 整块黑。
    # 算法五第 11 讲实测：`.tag-update-rules` 里那段 maketag 代码整块发黑，
    # 300px 联系图上就是一块深色方块 —— 而 verify 全绿、页面不报错。
    '--code-text': 'var(--code-ink)',
    # v9：算法四第 11 讲（状压）实测又漏一批，全是「棋盘格 / 双色标注」那一族：
    # 棋盘底色 cell-a/cell-b 走成品的 board-a/board-b（深浅主题各一套），
    # 两条对角线的玫红/青绿走成品的 red / accent，灰色禁位走 ink-soft。
    '--accent-text': 'var(--accent-deep)',
    '--accent-soft-2': 'rgba(14,156,116,.20)',
    '--border-strong': 'var(--line-strong)',
    '--cell-a': 'var(--board-a)',
    '--cell-b': 'var(--board-b)',
    '--grey': 'var(--ink-soft)',
    '--rose': 'var(--red)',
    '--rose-soft': 'var(--red-soft)',
    '--teal': 'var(--accent)',
    '--teal-soft': 'var(--accent-soft)',
    # v11：算法六第 10 讲实测又漏六个。它们的名字是**纪要模板自己的**
    # 那套调色板（soft / soft2 / faint / line2 / acc-soft / accent-ink），
    # 而**:root 被丢掉之后它们全无定义**——症状依旧是「静默」那一族：
    # `--soft` 当卡片底、`--line2` 当边框，解析失败 → 底色透明、边框消失，
    # 页面结构完整、verify 全绿、300px 联系图上看不出来。
    # 这一讲讲义里我是在 lesson.css 里手工桥接的，说明「每讲现补」这件事
    # 本来就该由生成器做掉：这套名字来自同一个纪要生成器，换讲次还会再出现。
    '--soft': 'var(--panel)',
    '--soft2': 'var(--surface-2)',
    '--faint': 'var(--ink-soft)',
    '--line2': 'var(--border)',
    '--acc-soft': 'var(--accent-soft)',
    '--accent-ink': 'var(--accent-deep)',
    # v13：算法六第 11 讲（背包DP）实测又漏三个。`--accent-line` 是纪要的
    # 「细线 / 虚线框 / 左边条」颜色，`--ok-soft` / `--bad-soft` 是徽标底色。
    # 漏了同样是静默那族：`.insight` 只剩左边框没颜色、`.chip.bad` 底色透明。
    '--accent-line': 'var(--border)',
    '--ok-soft': 'var(--accent-soft)',
    '--bad-soft': 'var(--red-soft)',
    # v15：把 11 份历史纪要全扫了一遍，`var()` 未定义的一共 15 个名字，
    # 分属两套模板（深蓝代码风格 / 橙青双色风格）。它们此前**一直**让成品里的
    # 边框消失、字退回初始黑，而只打印一行提醒（bootstrap 只抄最后一行，看不见）。
    # 现在：要么进这张表，要么生成器直接红（见下面的 hard 判据）。
    #   深蓝代码风格（`--code-*` 一族在深色代码块里用）
    '--amber-fill': 'var(--amber-strong)',
    '--band': 'var(--surface-2)',
    '--demo-bg': 'var(--surface-2)',
    '--code-head': 'var(--code-bg)',
    '--code-line': 'rgba(255,255,255,.16)',
    '--code-hl': 'var(--amber-strong)',
    '--code-hlbg': 'rgba(240,163,60,.16)',
    #   橙青双色风格（`--orange-*` 是次要强调色，`--teal-*` 是主色）
    '--card': 'var(--surface)',
    '--chip': 'var(--surface-2)',
    '--fig-bg': 'var(--surface-2)',
    '--orange': 'var(--amber-deep)',
    '--orange-soft': 'var(--amber-soft)',
    '--orange-border': 'var(--amber-strong)',
    '--teal-border': 'var(--accent)',
    '--teal-ink': 'var(--accent-deep)',
    # v15.1（周五/1720算法四/12 实测）：这一套纪要有一个**第二强调色**
    # `--accent2`，用来区分「第二个区间」（ST 表的 h2 格、第二根柱子）。
    # 纪要是 indigo + teal 两种，而成品的 `--accent` 本身就是青绿——两个都用
    # `--accent` 就分不出来了，所以第二色走调色板里现成的 `--purple`
    # （深浅两套都有定义，打印也在 print.css 里覆盖过）。
    '--accent2': 'var(--purple)',
    '--accent2-soft': 'var(--purple-soft)',
    # v14：算法七第 9 讲（数论与容斥）实测又漏五个。这一族是纪要的
    # 「红绿双色对照」配色：`--good`/`--good-soft`/`--good-border` 是「✓ 正确做法」，
    # `--accent-border`/`--bad-border` 是两侧框线。`:root` 被丢掉之后它们全无定义，
    # 结果是「✓ 的那条框线消失、正确写法的文字退回初始黑」——
    # 页面结构完整、verify 全绿、300px 联系图看不出来（静默那一族的老配方）。
    # 成品的绿走 assets/figure.css 的 `--green`（打印与深浅色都已调过）。
    '--accent-border': 'var(--accent)',
    '--bad-border': 'var(--red)',
    '--good': 'var(--green)',
    '--good-soft': 'rgba(21,128,61,.12)',
    '--good-border': 'var(--green)',
    # v15.42：算法七第 13 讲（单调队列优化 DP）实测又漏两个——纪要用
    # `ok-brd` / `bad-brd` 当 `.fbr.ok` / `.chip.bad` 的**边框色**（缩写下划线的
    # 另一种命名），漏桥接时 `.fbranch` 对照卡只剩底色、边框整条消失。
    # 与 `--good-border` / `--bad-border` 同名同义，落到同样的绿 / 红。
    '--ok-brd': 'var(--green)',
    '--bad-brd': 'var(--red)',
}

# 图件里必须有的保护规则（纪要有时漏写，漏了就是静默交互失效）
SAFETY = """
/* ---- 交互保护（由 gen_figure_css.py 自动补齐）----
   JS 后加的 <text> 会压在 <circle> 上，不设 pointer-events:none 时
   点数字没反应、只有圆环边缘可点。这条漏掉页面看起来完全正常。 */
figure.dv svg text{pointer-events:none}
figure.dv svg .nd,figure.dv svg circle,figure.dv svg rect{cursor:default}
"""


def split_rules(css):
    r"""把 CSS 拆成 (媒体查询, 选择器, 声明块) 列表，跳过 @ 规则与注释。

    **必须保留 @media 外壳**。早期实现用 `([^{}]+)\{([^{}]*)\}` 直接抠规则，
    把 `@media (max-width:680px){ .flow{flex-direction:column} }` 摊平成
    无条件的 `.flow{flex-direction:column}`——桌面端布局当场塌掉：

      · `.flow{flex-direction:column}`   → 5 步流程图竖排成一条
      · `.sgrid{grid-template-columns:1fr}` → 2×2 卡片组变单列
      · `[data-keep-columns]{…repeat(2…)!important}`
            → 5×5 网格 Demo 只剩 2 列（这条还带 !important，谁也压不住）

    而且它**不报错**：页面结构完整、脚本全绿，只有肉眼看才知道塌了。
    纪要的移动端规则一律写在 @media 里，所以只要把外壳带出来就对了。
    """
    css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    out = []
    i, n = 0, len(css)
    stack = []                     # 嵌套的 @media / @supports 条件
    while i < n:
        j = css.find('{', i)
        k = css.find('}', i)
        if j == -1 and k == -1:
            break
        if k != -1 and (j == -1 or k < j):
            if stack:              # 一个 @media 块结束
                stack.pop()
            i = k + 1
            continue

        head = css[i:j].strip()
        depth, m = 0, j
        while m < n:               # 找到与 j 处 '{' 配对的 '}'
            if css[m] == '{':
                depth += 1
            elif css[m] == '}':
                depth -= 1
                if depth == 0:
                    break
            m += 1
        body = css[j + 1:m]

        if head.startswith('@media') or head.startswith('@supports'):
            # 只存条件本身（`(max-width:680px)`），拼回去时再补 `@media `。
            # 直接存整段会在输出里变成 `@media @media (…)`，浏览器整条忽略——
            # 于是移动端规则又变回「不生效」，而生成器报告里看不出任何异常。
            #
            # 取条件不能靠 `head.split(None, 1)`：纪要里两种写法都有，
            #   `@media (max-width: 600px){`   ← 有空格
            #   `@media(max-width:480px){`     ← **没空格**（同样合法）
            # 早期实现遇到没空格的那种，`' ' in head` 为 False 就压成 `'all'`，
            # 于是输出变成 `@media all{ .cmp{grid-template-columns:1fr} }`——
            # **外壳还在、条件没了**：移动端的单列规则变成无条件规则，
            # 桌面上的 2 列对照图当场竖排。而生成器报告里一切正常
            # （算法六第 11 讲实测：`.cmp` / `.calcgrid` / `.factors` / `.domstats`
            #   四条移动端覆盖全部落到 `@media all`）。
            cond = head[len('@media'):].strip() if head.startswith('@media') \
                else head[len('@supports'):].strip()
            stack.append(cond or 'all')
            i = j + 1
            continue
        if head.startswith('@'):   # @font-face / @keyframes 等：整块跳过
            i = m + 1
            continue

        media = ' and '.join(stack) if stack else None
        if head and body.strip():
            out.append((media, head, body.strip()))
        i = m + 1
    return out


def used_classes(svg_dir, script_text=''):
    """figure 里实际用到的 class 名单。

    除了静态 `class="…"`，还要收**脚本动态创建的类名**——否则整块样式会漏。
    本讲实测：网格 Demo 的 25 个格子由 JS `createElement('div')` +
    `className='cell'` 生成，静态 HTML 里一个 `.cell` 都没有，
    裁剪时 `.cell` / `.cell.start` / `.cell.obs` 全被丢掉，
    页面上是 25 个**没有边框、没有尺寸、没有颜色**的空 div——
    而生成器报告「77/78 个 class 已有样式」，看着几乎满分。

    判据取脚本里的三种写法：`className='x'`、`classList.add('a','b')`、
    `classList.toggle('x',…)`。
    """
    cls = set()
    for fn in os.listdir(svg_dir):
        if not fn.endswith('.html'):
            continue
        s = open(os.path.join(svg_dir, fn), encoding='utf-8').read()
        for c in re.findall(r'class="([^"]+)"', s):
            cls.update(c.split())

    for m in re.findall(r"className\s*=\s*'([^']+)'", script_text):
        cls.update(m.split())
    # `classList.toggle('on', o === 'asc')` 的**第二个参数是条件，不是类名**。
    # 早先整段参数一起抽引号字符串，于是 `'asc'` / `'desc'` 被当成类名收进
    # 「需要用到的类」，报告里永远挂着两个「需要自己补的」——
    # 假噪声会让人习惯性忽略这一行，真正的漏类（v13 的 `.dcell`）就藏在里面。
    # 取参规则：`add(...)` 全部参数都是类名；`toggle(...)` 只取第一个。
    for m in re.finditer(r'classList\.(add|toggle)\(([^)]*)\)', script_text):
        args = m.group(2)
        first = args.split(',')[0]
        cls.update(re.findall(r"'([\w-]+)'",
                              args if m.group(1) == 'add' else first))
    # 第三种写法：脚本用 **innerHTML 拼字符串**建节点，类名写在 HTML 片段里，
    # 如 `c.innerHTML='<div class="bit"></div><span class="blab">…'`。
    # 只认 className= / classList.* 时，这类类名一个都收不到：
    # 算法四第 11 讲实测，`.blab` / `.par` / `.pnext` / `.pick` 四个整族被裁掉，
    # 页面结构完整、verify 全绿，只有点开 Demo 才发现标签没有字号、选中项没有底色。
    # 它们全都来自 innerHTML 片段，所以直接扫脚本里的 `class="…"` 就够。
    for m in re.findall(r'class="([^"]+)"', script_text):
        cls.update(_class_tokens(m))

    # 第四种写法：**类名先存进变量、再拼进属性**。
    #
    #     h += '<div class="' + cls + '"><small>j=' + j + …
    #     var cls = 'dcell';  cls += ' w';  cls += ' r ' + (isNew ? 'new' : 'old');
    #
    # 静态 HTML、`className=`、`classList.*`、`class="…"` 四种正则**一种都收不到**
    # （属性值里只有变量名），于是 `.dcell` 整族被裁掉：页面上一排 dp 格子退化成
    # 一行贴着的小字，而生成器报告「72/77 已有样式」，看着几乎满分
    # （算法六第 11 讲的滚动数组演示实测）。
    #
    # 判据从**定义处**推名字：先找出被拼进 class 属性的变量，再把它的初值与
    # 每一次 `+=` 追加的字面量都拆成类名。别枚举类名——枚举永远漏。
    for var in sorted(set(re.findall(r'class="\'\s*\+\s*(\w+)\s*\+\s*\'"',
                                     script_text))):
        for m in re.finditer(r'\b%s\s*\+?=\s*([^;]+);' % re.escape(var),
                             script_text):
            cls.update(_class_tokens(m.group(1)))
    return cls


def _class_tokens(raw):
    """从 `class="…"` 的属性值里取出真正的类名。

    静态 HTML 里它就是空格分隔的类名列表。但脚本里拼出来的片段会夹进 JS 表达式：

        '<span class="pick'+(last?'hot':'')+'">'

    直接 split 会把 `hot':'')+'` 这种碎片当类名（生成器于是报告一堆乱码
    「需要自己补的」）；把括号整段删掉又会把 `hot` 一起删掉，`.pick` 保住了、
    `.pick.hot` 却没保住——而「当前选中项」正是这个 Demo 唯一的视觉反馈。

    所以两步都要：先删拼接表达式取字面类名，再从表达式里捞引号字符串。
    """
    frag = re.sub(r'\([^()]*\)', ' ', raw).replace("'", ' ')
    out = {t for t in frag.split() if re.fullmatch(r'[a-zA-Z][\w-]*', t)}
    out |= set(re.findall(r"'([a-zA-Z][\w-]*)'", raw))
    return out


def _recap_var(styles, name):
    """取纪要 `:root`（或任意处第一处声明的）某个变量的值。"""
    m = re.search(r'%s\s*:\s*([^;}]+)' % re.escape(name), styles)
    return m.group(1).strip() if m else None


def _media_inner(styles, needle):
    """取 `@media (…needle…)` 的块内容（按花括号配平，不靠正则缩进）。"""
    i = styles.find(needle)
    if i < 0:
        return ''
    j = styles.find('{', i)
    if j < 0:
        return ''
    depth = 0
    for k in range(j, len(styles)):
        if styles[k] == '{':
            depth += 1
        elif styles[k] == '}':
            depth -= 1
            if depth == 0:
                return styles[j + 1:k]
    return ''


def _extra_files(a):
    """`--declared-from` 指定的样式表；默认取 `--append` 同目录的 base.css。"""
    extra = list(a.declared_from)
    if not extra and a.append:
        cand = os.path.join(os.path.dirname(os.path.abspath(a.append)), 'base.css')
        if os.path.exists(cand):
            extra = [cand]
    return extra


def _extra_declared(a):
    """这些样式表里登记过的变量名。"""
    got = set()
    for f in _extra_files(a):
        if os.path.exists(f):
            got |= set(re.findall(r'(--[\w-]+)\s*:',
                                  open(f, encoding='utf-8').read()))
    return got


def _carry_vars(kept_text, styles, declared):
    """图件规则引用、但**别处都没有定义**的变量 → 把纪要里的原定义取回来。

    为什么不是继续往 VAR_ALIAS 里补：`--node-stroke` / `--s0` / `--s1` /
    `--text-2` / `--syn-c` / `--syn-k` / `--code-border` 这组名字是**这一份
    纪要自己的调色板**，换个讲次就换一套——写进别名表既补不完，又容易把别处
    的同义变量指错（`--surface` 成环那次就是这么来的）。

    它们的出处其实一直在：`DROP_SELECTORS` 把 `:root` 整块丢掉了（那是对的，
    纪要的整页排版不该进成品），但**保留下来的规则还在 `var(--x)` 引用它们**。
    于是成品里这些引用解析失败、退回 initial：字变纯黑、边框消失，页面不报错。
    正确做法是把「引用得到、别处没有」的那几个原样继承，只挂在 `figure.dv` 上，
    深浅色各取纪要自己那一份。

    值里含 `var(` 的跳过：那是二次引用，继承过来只会把缺定义往后挪一层。
    """
    used = set(re.findall(r'var\(\s*(--[\w-]+)\s*\)', kept_text))
    cand = sorted(v for v in used if v not in declared)
    light, dark = {}, {}
    dark_block = _media_inner(styles, 'prefers-color-scheme:dark')
    for v in cand:
        val = _recap_var(styles, v)          # 第一处 = 明色那套
        if not val or 'var(' in val:
            continue
        light[v] = val
        if dark_block:
            dv = _recap_var(dark_block, v)
            if dv and 'var(' not in dv:
                dark[v] = dv
    return light, dark


def _is_light(color):
    """#rrggbb 的感知亮度 > 0.6 视为浅色；认不出颜色就当「不是浅色」。"""
    m = re.fullmatch(r'#([0-9a-fA-F]{6})', (color or '').strip())
    if not m:
        return False
    r, g, b = (int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255 > 0.6


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('recap', help='纪要 HTML（含 <style>）')
    ap.add_argument('-o', '--out', default='.build/figure.css')
    ap.add_argument('--svg-dir', default='.build/svg')
    ap.add_argument('--append', default=None,
                    help='把这些文件的内容前置（通常是 assets/figure.css）')
    ap.add_argument('--strict', action='store_true',
                    help='「纪要和产物都没有样式」的类也判红（CI 用；平时只提醒）')
    ap.add_argument('--allow-unbridged', default='',
                    help='逗号分隔：确认可接受的未桥接变量（**不写前导 --**，'
                         '如 nope-var-xyz），放行并打印')
    ap.add_argument('--declared-from', action='append', default=[],
                    help='额外的样式表，只用来登记「哪些变量已有定义」'
                         '（通常是 base.css）。不给时自动取 --append 同目录的 base.css。')
    a = ap.parse_args()

    html = open(a.recap, encoding='utf-8').read()
    styles = '\n'.join(re.findall(r'<style[^>]*>(.*?)</style>', html, re.S))
    if not styles.strip():
        sys.exit('纪要里没有 <style>，无法裁剪')
    if not os.path.isdir(a.svg_dir):
        sys.exit('没有 %s —— 先跑 extract_figures.py' % a.svg_dir)

    script_text = '\n'.join(re.findall(r'<script[^>]*>(.*?)</script>', html, re.S))
    need = used_classes(a.svg_dir, script_text)

    kept, dropped = [], 0
    net_dropped = 0
    scoped_n = 0
    for media, sel, body in split_rules(styles):
        if any(d in sel for d in DROP_SELECTORS):
            dropped += 1
            continue
        # 移动端安全网：属性子串选择器 + !important，会把多列压成单列
        if SAFETY_NET_PAT.search(sel) and '!important' in body:
            net_dropped += 1
            dropped += 1
            continue
        # 放行另一半：[data-keep-columns] / [data-grid] 强制列数
        if LAYOUT_ATTR_PAT.search(sel):
            net_dropped += 1
            dropped += 1
            continue
        # 选择器里出现的类名，只要有一个被 figure 用到就留下
        sels = re.findall(r'\.([a-zA-Z][\w-]*)', sel)
        if sels and not (set(sels) & need):
            dropped += 1
            continue
        # 纯元素选择器（* / h1 / pre / table / nav a …）是纪要的**整页**规则，
        # 原样搬会跑出图件：h1 改掉 hero、nav a 改掉吸顶目录、th,td 改掉正文表格。
        # 收窄到 figure.dv 里，图件内的 pre / figcaption / svg 仍按纪要的样子渲染。
        if needs_scope(sel):
            scoped_n += 1
            sel = ', '.join('figure.dv %s' % part.strip()
                            for part in sel.split(','))
        rule = '%-52s{%s}' % (sel, body)
        kept.append(('@media %s{%s}' % (media, rule)) if media else rule)

    kept_text = '\n'.join(kept)
    declared0 = (set(VAR_ALIAS)
                 | set(re.findall(r'(--[\w-]+)\s*:', kept_text))
                 | _extra_declared(a))
    carried, carried_dark = _carry_vars(kept_text, styles, declared0)

    alias = '\n'.join('  %s: %s;' % (k, v) for k, v in sorted(VAR_ALIAS.items()))
    parts = []
    parts.append("""/* ===== figure.css（由 gen_figure_css.py 生成，勿手改）=====
   来源：<纪要>.html 的 <style>，按 figure 实际用到的 %d 个 class 裁剪。
   保留 %d 条规则，丢弃 %d 条（版面级 / 与图件无关）。
   其中 %d 条纯元素选择器已收窄进 figure.dv（原样搬会改掉整页排版）；
   移动端规则连 @media 外壳一起保留（摊平会让桌面端布局塌成单列）。

   变量桥接：纪要用 --blue / --amber-ink 这套名字，成品用 --accent / --amber-deep。
    桥接写在 figure.dv 上而不是 :root，只影响图件，不会顺手改掉正文的同名变量。
    深浅色与打印由 print.css 覆盖 :root，图件自动跟随。 */
""" % (len(need), len(kept), dropped, scoped_n))

    if a.append:
        parts.append('/* ---- 前置：通用件（assets/figure.css）---- */\n')
        parts.append(open(a.append, encoding='utf-8').read())

    parts.append('/* ---- 纪要调色板 → 成品调色板 ---- */')
    parts.append('figure.dv{\n%s\n}\n' % alias)
    if carried:
        parts.append('/* ---- 从纪要继承的变量（:root 被丢弃，但图件规则还在引用）---- */')
        parts.append('figure.dv{\n%s\n}\n'
                     % '\n'.join('  %s: %s;' % (k, v)
                                 for k, v in sorted(carried.items())))
        if carried_dark:
            parts.append('@media (prefers-color-scheme:dark){\nfigure.dv{\n%s\n}\n}\n'
                         % '\n'.join('  %s: %s;' % (k, v)
                                     for k, v in sorted(carried_dark.items())))
    parts.append('/* ---- 从纪要继承的图件规则 ---- */')
    parts.append('\n'.join(kept))
    parts.append(SAFETY)

    # `--code-bg` 是**同名不同义**：纪要里它是「浅色代码胶囊底」（#eef0f8），
    # 成品里它是「深色代码块底」（--code-bg:#12271f）。名字两边都有定义，
    # 所以末尾的「未桥接变量」自检不会响——但语义正好反了。
    # 症状：图件里的行内 `code` 与公式条变成**深底 + 深字**，整块读不出来，
    # 而页面结构完整、verify 全绿、300px 联系图上看不出来（pitfalls A7 那一族）。
    # 判据用纪要自己的取值：只有它确实是浅色时才改写，深色代码风格的纪要不受影响。
    code_bg = _recap_var(styles, '--code-bg')
    if _is_light(code_bg):
        parts.append("""/* ---- 同名不同义修正：纪要的 --code-bg=%s 是浅色胶囊底，
   成品的 --code-bg 是深色代码块底。这里把图件里的胶囊与公式条改回浅底深字。 ---- */
figure.dv code{background:var(--surface-2);color:var(--ink)}
figure.dv .fx{background:var(--surface-2);color:var(--ink)}""" % code_bg)

    css = '\n'.join(parts)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or '.', exist_ok=True)
    open(a.out, 'w', encoding='utf-8').write(css)

    print('纪要 CSS 规则：保留 %d ｜ 丢弃 %d' % (len(kept), dropped))
    if carried:
        print('  另有 %d 个变量只定义在被丢弃的 :root 里、但图件规则还在引用，'
              '已按纪要原值继承：%s' % (len(carried), sorted(carried)))
    if net_dropped:
        print('  其中 %d 条是「移动端安全网 / 强制列数」（属性选择器 + !important）'
              '—— 会把多列压成单列或 2 列，已丢弃' % net_dropped)
    if scoped_n:
        print('  %d 条纯元素选择器已收窄进 figure.dv（原样搬会改掉整页排版）'
              % scoped_n)
    print('figure 用到 %d 个 class，其中：' % len(need))
    rules = split_rules(styles)
    app_css = open(a.append, encoding='utf-8').read() if a.append else ''
    # 有样式的三种来源：纪要自己的 `<style>`、`--append` 的公共图件层、
    # 以及 `assets/figure.css` 里那些**不是**以 `.类{` 形式出现的规则（组合选择器）。
    # 判据按「这个类名在产物里出现过」算，比解析选择器稳（`td[data-i]` / `.dv .x`）。
    hit = sorted(c for c in need
                 if any(('.' + c) in sel for _, sel, _ in rules)
                 or re.search(r'\.%s(?![\w-])' % re.escape(c), app_css))
    unstyled = sorted(set(need) - set(hit) - {'dv'})
    print('  纪要已有样式      : %d' % len(hit))
    print('  没有任何样式的类    : %s' % (unstyled or '—'))
    # 这一条要区分两种「没样式」，否则判据会乱开火：
    #   · 纪要**自己**就没有这个类的规则（`--code-head`、`op-x`、`d2head` 这类，
    #     多由纪要模板的 JS 拼出来）→ 我们的页面不劣于源页面，只提醒；
    #   · 纪要**有**规则，但我们的产物里没有 → 裁剪器把它丢了，是我们自己的 bug，硬红。
    # 后者才是 A16 的判据；前者永远存在，判红就等于「永远红」（等于没有判据）。
    any_rules = split_rules(styles)
    styled_upstream = {c for c in need
                       if any(('.' + c) in sel for _, sel, _ in any_rules)}
    lost = sorted(styled_upstream - set(hit) - {'dv'})
    if lost:
        print('')
        print('! %d 个类**纪要有样式、产物里没有**（裁剪器丢的）：%s'
              % (len(lost), lost))
        print('  症状：这些元素在成品里退回浏览器默认样式，而纪要页面上是正常的。')
        print('  修法：看上一行的「保留 / 丢弃」计数与 split_rules()，别手工补 CSS。')
        hard.append('裁剪丢了 %d 个类' % len(lost))
    # 漏 `--append` 时产物「看起来完全正常」：纪要里有的类全都有规则，
    # 只有成品专有的那几个（.fx/.console/.dcard/.codebox）一个都没有，
    # 于是公式块变成没底色、没边框、不是等宽的裸文本，而页面不报任何错。
    # 这里把静默失败变成一句显眼的警告——生成器不能只在有人记得看文档时才正确。
    if not a.append:
        missing = [c for c in ('fx', 'console', 'dcard', 'demo', 'dv-btn',
                               'codehead') if c not in hit]
        if missing:
            print('')
            print('! 没有传 --append（通常应为 assets/figure.css）：')
            print('  成品专有的图件类将**没有任何样式**：%s' % missing)
            print('  症状是公式块变成无底色/无边框/非等宽的裸文本，且页面不报错。')
            print('  正确用法：--append assets/figure.css')
    print('产物：%s（%d 行）' % (a.out, css.count('\n') + 1))

    # 判据：`@media all{…}` 只在纪要原文就写了 `@media all` 时才合法。
    # 否则说明媒体条件在解析时丢了——外壳还在、条件没了，移动端规则变成
    # 无条件规则，桌面端的多列图当场竖排，而报告里一切正常。
    #
    # 这一条与下面的「成环」都是**必然出错**（不是「可能有问题」），所以记进
    # `hard`、最后返回非 0：`iterate.py` 会停下，不会拿一份排错了的页面继续
    # 往下跑。产物仍然写出来了（先写盘再判），方便人打开看一眼。
    hard = []
    n_all = css.count('@media all{')
    n_src_all = len(re.findall(r'@media\s+all\s*[{(]', styles))
    if n_all > n_src_all:
        print('')
        print('! 输出里有 %d 条 `@media all`（纪要原文只有 %d 条）：媒体条件丢失' %
              (n_all, n_src_all))
        print('  症状：移动端单列规则变成无条件规则，桌面端 2/3 列对照图竖排。')
        print('  修法：看 split_rules() 里取条件的写法，别用 split(None, 1)。')
        hard.append('@media all × %d' % n_all)

    # 未桥接变量自检：`var(--x)` 解析失败会退回 initial，**不报错**。
    # 症状分两类，都很温和：文字变纯黑（深色主题下黑底黑字）、边框消失。
    # 这一条必须机器判——肉眼看图只能看到「怎么有点不对」，看不出是缺变量。
    declared = (set(VAR_ALIAS)
                | set(re.findall(r'(--[\w-]+)\s*:', css))
                | _extra_declared(a))
    # 成品调色板（--panel / --accent-deep / --font-sans …）定义在 base.css 里，
    # 不在本产物中。不把它们算作「已定义」，自检会把整份调色板都报成缺失——
    # 一条永远在响的警报等于没有警报。
    # 兜底写法 `var(--x, fallback)` 是安全的，不算漏
    used = {v for v in re.findall(r'var\(\s*(--[\w-]+)\s*\)', css)}
    missing = sorted(used - declared)
    if missing:
        print('')
        print('! 有 %d 个变量既没桥接、也没有兜底值：%s' % (len(missing), missing))
        print('  症状：该处文字退回初始黑 / 边框消失，页面不报错。')
        print('  修法：补进 VAR_ALIAS，或给它写一个 fallback。')
        # v15：改成硬判据。它此前只打印，而 `bootstrap.py` 只抄报告最后一行，
        # 于是「✓ figure.css」后面那句提醒要人自己翻上来才看得到——算法七第 9 讲
        # 就是这么漏掉五个红绿对照变量的（A15 的 ✓ 框线消失）。
        # 变量名本身以 `--` 开头，直接写会被 argparse 当成新选项 —— 所以放行清单
        # 写成**不带前导横线**的形式（`nope-var-xyz`），两边都归一化再比。
        allowed = {x.strip().lstrip('-') for x in
                   (a.allow_unbridged or '').split(',') if x.strip()}
        left = [x for x in missing if x.lstrip('-') not in allowed]
        if left:
            print('  放行（--allow-unbridged）后仍未处理：%s' % left)
        else:
            print('  已按 --allow-unbridged 全部放行。')
        if left:
            hard.append('未桥接变量 %d 个' % len(left))

    if unstyled:
        print('')
        print('! 有 %d 个 class **一条规则都没有**：%s' % (len(unstyled), unstyled))
        print('  纪要原页面里它们也没有样式（多由模板 JS 拼出来），所以成品不劣于源页面；')
        print('  但值得看一眼是不是「换了个名字的同一件东西」（A16 的 formula-main 就是这样）。')
        print('  真要补：在 assets/figure.css 里给上同名规则。--strict 时这一条也判红。')
        if a.strict:
            hard.append('无样式 class %d 个' % len(unstyled))

    # 桥接链成环自检：`figure.dv` 上的别名 → 成品调色板自己的别名，可能绕回自己。
    # 这类成环**两边都「有定义」**，所以上面的「未桥接变量」判据一声不响；
    # 但 computed-value 阶段整条链 invalid → 底色透明、边框消失，页面看起来
    # 只是「这里怎么没底色」。算法六第 11 讲实测：`--surface → --panel2 →
    # --surface` 让云朵搭配图的白底标签条与节点底色全变透明。
    values = {}
    for f in _extra_files(a):
        if os.path.exists(f):
            values.update(re.findall(r'(--[\w-]+)\s*:\s*([^;}]+)',
                                     open(f, encoding='utf-8').read()))
    values.update(VAR_ALIAS)
    cycles = []
    for k in VAR_ALIAS:
        chain = [k]
        for _ in range(12):
            nxts = re.findall(r'var\(\s*(--[\w-]+)', values.get(chain[-1], ''))
            if not nxts:
                break
            if nxts[0] in chain:
                cycles.append(' → '.join(chain + [nxts[0]]))
                break
            chain.append(nxts[0])
    if cycles:
        print('')
        print('! 桥接链成环 %d 条（图件里这些变量算成 invalid → 底色透明/边框消失）：'
              % len(cycles))
        for c in cycles:
            print('   %s' % c)
        print('  修法：这组名字在成品调色板里本来就同义，**不要桥接**（见 VAR_ALIAS 注释）。')
        hard.append('成环 %d 条' % len(cycles))

    # 报告落盘：`gen_brief.py` 会把这两个列表列进「缺口」，
    # 于是「图件样式有洞」在**读 brief 的那一刻**就能看到，不用翻生成器日志。
    try:
        rep = os.path.join(os.path.dirname(os.path.abspath(a.out)),
                           'figure-css-report.json')
        json.dump({'unstyled': unstyled, 'unbridged': missing,
                   'lost': lost if 'lost' in dir() else [],
                   'hard': hard},
                  open(rep, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    except Exception:
        pass

    if hard:
        print('')
        print('✗ %s —— 产物已写出，但**不要直接交付**（这类问题页面不报错，'
              '只会静默变差）。' % '、'.join(hard))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
