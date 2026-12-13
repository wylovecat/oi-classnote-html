#!/usr/bin/env python3
"""五层校验：结构 → 代码逐字 → 资源完整 → 交互绑定 → 静默失效。

与 v1 的差别：所有期望值都从 typ / 产物自身推导，不再需要命令行传
--parts 5 --questions 5 --images 8 这类一次性数字（换一节课就全错）。

v8 的差别：交付物是 HTML，**打印层可能根本不存在**。以前几条判据默认
`details.board` 与 `print.css` 一定在，换个「不出 PDF」的讲次就会稳定报红——
而那是**预期的**，不是缺陷。现在按产物实际有没有 print 样式分档：
有就按打印标准查，没有就跳过并说明。

用法：
    python verify.py "算法五_12课堂笔记.html" --typ 课堂笔记.typ
    python verify.py ... --url http://127.0.0.1:8848/   # 可选，跑浏览器层

判据分三档：
  [FAIL] 必须为 0，否则退出码 1
  [WARN] 建议修，不阻塞
"""
import argparse
import os
import re
import sys

from bs4 import BeautifulSoup, Comment

sys.path.insert(0, __file__.rsplit('\\', 1)[0].rsplit('/', 1)[0])
import typ_skeleton  # noqa: E402
import jsrefs  # noqa: E402

try:                                   # 「.build 是哪种形态」只认这一份实现（v15.59）
    import _buildstate
except ImportError:                    # 单独拷走 verify.py 时退化为「认不出来」那档
    _buildstate = None

try:                                   # Windows 控制台默认 GBK：print("✓") 会把整条判据带崩
    import _console; _console.utf8()    # noqa: E402 —— 见 _console.py 的说明
except ImportError:                    # 单独拷走某个脚本时退化为无操作
    pass

# v15：依赖自检与解释器透明升级。缺 playwright/pillow 时不再抛裸 traceback，
# 而是切到 doctor 记录过的解释器（见 _deps.py），切不过去就打印一条能粘的修法。
try:
    import _deps; _deps.ensure(need=('bs4', 'lxml'))
except SystemExit:
    raise
except Exception as _e:      # _deps 自己出问题时别把脚本一起带崩
    print('! _deps 自检异常：%s' % _e)


def strip_css_noise(css: str) -> str:
    """去掉 CSS 注释，避免「注释里提到的坏写法」被当成真的坏写法。

    v5 的实际教训：修好 A7 之后，在 figure.css 里写了一段说明文字
    ``--amber-soft: var(--amber-soft)`` 是自引用、别这么写——
    结果这条**注释**把新的自引用判据直接判红了，正确产物反而过不了。
    凡是「拿正则扫源码」的判据，都得先把注释摘掉，否则它会去判自己的文档。
    """
    css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    css = re.sub(r'"(?:\\.|[^"\\])*"', '""', css)
    css = re.sub(r"'(?:\\.|[^'\\])*'", "''", css)
    return css


def esc_stains(soup):
    """页面正文里可见的反斜杠转义（`\\_` / `\\>` / `\\#` …）→ 前几处。

    为什么只认这几个字符：Typst 里需要转义的符号是 `\\ # @ $ < > * _ ^ ~ `` `，
    而 C++ 代码里的 `\\n`、`\\"`、`\\t` 是**字符串内容**，不是转义残留——
    所以带字母的 `\\x` 一律不算，`pre` / `code` 里的也一律跳过。
    """
    from bs4 import Comment
    bad = []
    for node in soup.find_all(string=True):
        if isinstance(node, Comment):
            continue
        if node.find_parent(['pre', 'code', 'script', 'style']) is not None:
            continue
        for m in re.finditer(r'\\[\\#@$<>*_^~`]', node):
            bad.append('%r…' % node[max(0, m.start() - 12):m.end() + 8].strip())
    return bad


def ac_code(card, src):
    """卡片里的 AC 代码 → (用来出 diff 的那段, 是否与 typ 逐字一致)。

    一张卡**可能有两段 `pre.code`**：完整 AC + 关键片段。算法四第 12 讲的 A0687
    就是 28 行完整程序 + 2 行「区间查询」摘录，而这里原先取 `pre[-1]`——于是
    判据拿摘录去和 typ 比，稳定报「A0687 2 行 ✗」，看起来像页面代码被截断了。
    错的不是页面，是判据取错了对象。

    现在要求「**有一段**与 typ 逐字相同」；出 diff 时挑行数最接近的那段，
    这样「AC 真被截断」仍然会红（截断段更接近 typ 的行数）。
    """
    cands = []
    for p in card.select('pre.code'):
        cands.append('\n'.join(cl.select_one('.ct').get_text() for cl in p.select('.cl')))
    if not cands:
        return '', False
    n = len(src.splitlines())
    best = min(cands, key=lambda t: abs(len(t.splitlines()) - n))
    return best, any(t.rstrip() == src.rstrip() for t in cands)


_ZOOM_MARK = "querySelectorAll('img.board-img')"
_SCRIPT_RE = re.compile(r'<script[^>]*>(.*?)</script>', re.S)


def scripts_of(page):
    """页面里所有 `<script>` 的文本拼在一起。

    不引 bs4：`verify` 的 main 已经有 soup 了，但 `patch_page.py` 只要数份数，
    为它再解析一遍 DOM 不值得。两处共用这一个函数，注入件的特征串只写一次。
    """
    return '\n'.join(_SCRIPT_RE.findall(page))


def viewer_copies(scripts_text):
    """页面脚本里注入了**几份**板书查看器。

    为什么按这一句数：`assets/zoom.html` 的 script 开头就是
    `var imgs = document.querySelectorAll('img.board-img')`——一次注入一份。
    数 `.bz-view` 会混进 CSS 规则与运行时字符串，数出来的 5 不代表五份。
    """
    return scripts_text.count(_ZOOM_MARK)


def viewer_problem(n):
    """查看器份数 → 这条判据要说的话（`''` = 没问题）。

    拆成函数是为了能反向测试：判据本身写死在 `main()` 里时，改回旧写法
    没有任何用例会变红（v15.55 踩过一次）。决定「红不红」的那一行必须是可调用的。
    """
    return '' if n <= 1 else '脚本里注入了 %d 份（叠在一起会互相挡住，双击不缩放）' % n


def zoom_fix_hint(state):
    """「缺查看器」这条红该给什么修法——按这讲的 `.build` 形态分。

    为什么不能一句话到底：原来一律写「重新 build 即可」，而实测三讲里两讲是
    v14 旧布局（`build.py` 在 `cfg['typ']` 上 `KeyError`），一讲根本没有 `.build`。
    **给不出能跑的动作，等于没给**。

    为什么写得这么短：这条判据进的是审计/扫描的一句话总结，那边按 60 字截断，
    写全命令会被切成半句。完整用法（`--out 修好.html`、改完跑 verify +
    browser_check）在审计的下一步动作与 `references/pitfalls.md` 里给。
    """
    if state == 'ok':
        return 'scripts/sanitize.py --zoom 就地注，或重跑 build'
    if state == 'legacy':
        return 'scripts/sanitize.py --zoom 就地注（v14 旧布局不能重建）'
    if state == 'none':
        return 'scripts/sanitize.py --zoom 就地注（这讲没有 .build）'
    # 认不出来（单独拷走的脚本、`.build` 读不了）时给最保守的那条：
    # 就地注一只查看器不需要任何 .build，一定跑得通；也别谎称知道形态。
    return 'scripts/sanitize.py --zoom 就地注（不用 .build）'



_TITLE_SEP = ('·', '•', '|', '—', '–', '-', '：', ':', '（', '(')


def title_ok(got, name):
    """页面上的题名能不能算「与 typ 一致」。

    这条判据的原始目标是**手抄走样**：`集合 Subset Sums` 写成 `集合`、
    或者把上一讲的标题顺手贴过来。但教师的写法里还有第三种情况——
    题名后面接一句话题意，例如「ST表1 · 区间最大值」。它不是错，是给学生
    的提示：实测算法四第 12 讲的 `.build/part3b.html` 里，三张卡就是
    `<h3 class="qtitle">ST表1 · 区间最大值</h3>` 这么手写的（同一份里还有
    「快速幂 | 取余运算」）。按字面等号判，这三张卡永远红，而页面没有错。

    所以规则改成：**逐字相同**，或 **以 typ 的题名开头、紧跟一个分隔符**。
    截断（页面比 typ 短）与换题（开头就对不上）照旧红——那才是要抓的东西。
    """
    got, name = got.strip(), name.strip()
    if got == name:
        return True
    if not name or not got.startswith(name):
        return False
    rest = got[len(name):].lstrip()
    return bool(rest) and rest[0] in _TITLE_SEP


def unbalanced_tags(s):
    """标签配平问题 → ['section 提前闭合@1261', …]，行号是**原文件**行号。

    为什么行号必须对得上原文件（v15.51）：这里要跳过 `<script>/<style>` 里的
    尖括号，原先的做法是把整块 `re.sub` 成空串——于是后面所有行号都往前挪。
    算法四第 12 讲那份页面（`<style>` 有一百多行）真的就多一个 `</section>`，
    判据报 @650，而文件里那一行在第 1261 行：**按提示去翻，看到的是正常的标签**。
    改成「用空格盖住、保留换行」，行号就与文件一致了。
    """
    def _mask(m):
        return re.sub(r'[^\n]', ' ', m.group(0))

    t = re.sub(r'<script\b.*?</script>', _mask, s, flags=re.S)
    t = re.sub(r'<style\b.*?</style>', _mask, t, flags=re.S)
    out = []
    for tag in ('div', 'section', 'table', 'details', 'nav', 'header', 'figure'):
        depth = 0
        for m in re.finditer(r'<(/?)%s\b[^>]*>' % tag, t):
            depth += -1 if m.group(1) else 1
            if depth < 0:
                out.append('%s 多了一个闭合标签@%d' % (tag, t[:m.start()].count('\n') + 1))
                break
        if depth > 0:
            out.append('%s 少 %d 个' % (tag, depth))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('html')
    ap.add_argument('--typ', default='课堂笔记.typ')
    ap.add_argument('--url', default=None, help='给了就跑渲染与交互检查')
    a = ap.parse_args()

    s = open(a.html, encoding='utf-8').read()
    soup = BeautifulSoup(s, 'lxml')
    typ_text = open(a.typ, encoding='utf-8').read()
    info = typ_skeleton.parse(typ_text)

    fails, warns = [], []

    def need(cond, msg):
        print('  %-40s %s' % (msg, '✓' if cond else '✗'))
        if not cond:
            fails.append(msg)

    def soft(cond, msg):
        print('  %-40s %s' % (msg, '✓' if cond else '!'))
        if not cond:
            warns.append(msg)

    print('=== 1) 结构（期望值来自 typ）===')
    qs = [q for q, _, _ in info['questions']]
    need(len(soup.select('section.part')) >= 3,
         'PART 数 %d（typ 一级小节 %d）' % (len(soup.select('section.part')), len(info['parts'])))

    # 1a) 标签配平。改稿时把 `<div class="fx">` 换成 `<table>` 却留下原来的
    #     `</div>`，浏览器与 lxml 都会**静默容忍**：多余闭合标签提前关掉了
    #     `<section class="mod">`，于是这张卡的代码块、板书图全被挤到卡片外面。
    #     页面看起来完全正常（代码就在下面不远处），只有「卡片里没有 pre.code」
    #     这种二次症状能看出来，很容易误判成代码没生成。
    #     算法七第 10 讲实测踩到，所以在这里守住唯一真源。
    #     v15.51：行号改用 `unbalanced_tags()`，报的是**原文件**行号——原先在
    #     剥掉 `<style>` 之后的文本上数行，报出来的位置比真实位置早一百多行。
    unbalanced = unbalanced_tags(s)
    need(not unbalanced, '标签配平' + ('' if not unbalanced else ' → %s' % unbalanced[:4]))

    # 1b) 每张题卡必须自己带 spec / 代码 / 板书。这是 1a 的**症状判据**：
    #     标签一乱，这里立刻红，而且直接指出是哪道题。
    lost = []
    for q, _, _ in info['questions']:
        card = soup.select_one('#' + q.lower())
        if card is None:
            lost.append('%s 卡片缺失' % q)
            continue
        miss = [k for k, sel in (('spec', '.spec'),
                                 ('code', 'pre.code'),
                                 ('board', 'details.board'))
                if not card.select(sel)]
        if miss:
            lost.append('%s 缺 %s' % (q, '/'.join(miss)))
    need(not lost, '题卡内容齐全' + ('' if not lost else ' → %s' % lost[:4]))

    # 1c) 可见的反斜杠转义。typ 里写 `\_` / `\>` 是对的（那是 Typst 的转义写法），
    #     转到 HTML 时忘了还原，页面就会把反斜杠一起印出来——算法七第 10 讲的
    #     成品里有 2 处 `\_`，谁都看不出那是缺陷，但学生会照着念。
    #     代码块例外：C++ 里的 `\n`、`\"` 是字符串内容，不是转义残留。
    stains = esc_stains(soup)
    need(not stains, '正文无可见反斜杠转义'
         + ('' if not stains else ' → %d 处：%s' % (len(stains), ' '.join(stains[:6]))))

    got_ids = [x.get_text(strip=True) for x in soup.select('.qid')]
    need(got_ids == qs, '题号顺序 %s' % (got_ids or '空'))
    if got_ids != qs:
        print('     typ: %s' % qs)

    # 题名也要对得上：手抄题名最容易把「集合 Subset Sums」写成「集合」，
    # 或者把上一讲的标题顺手贴过来，而题号是对的。
    # 题名后面接一句话题意（「ST表1 · 区间最大值」）算过——见 `title_ok`。
    bad_names = []
    for q, name, _ in info['questions']:
        card = soup.select_one('#' + q.lower())
        got = card.select_one('.qtitle').get_text(strip=True) if card and card.select_one('.qtitle') else ''
        if name and not title_ok(got, name):
            bad_names.append('%s: %r ≠ %r' % (q, got, name))
    need(not bad_names, '题名与 typ 一致')
    for b in bad_names:
        print('     ', b)

    imgs = len(soup.select('img.board-img'))
    need(imgs >= len(typ_skeleton.all_images(info)),
         '板书图 %d（typ 启用 %d）' % (imgs, len(typ_skeleton.all_images(info))))

    need(len(soup.select('pre.code')) >= len(info['codes']),
         '代码块 %d（typ %d）' % (len(soup.select('pre.code')), len(info['codes'])))

    # `details.board`（折叠板书）与「打印层」是两件事：
    #   · 折叠板书在屏幕层也要有——它让长长的板书图不占满首屏；
    #   · print.css 只在真要打印时才加载。
    # 所以这一条按**产物里到底有没有板书图**来定，不按「有没有 print.css」。
    for cls in ('details.board', '.copy-btn', '.toc a'):
        need(len(soup.select(cls)) > 0, '%s 存在' % cls)

    # 打印层是否存在：只报一句状态，**不判红也不提醒**。
    # 交付物是 HTML 时它本来就该缺席；有人要打印才加载 print.css。
    # 写成 soft() 会把「正常状态」混进提醒堆里，让人以为有待办。
    has_print = '@page' in s
    print('  %-40s %s' % ('打印层',
                          '已加载 print.css（要打印）' if has_print
                          else '未加载（交付物是 HTML，正常）'))

    ext = re.findall(r'(?:src|href)="https?://[^"]+"', s)
    need(not ext, '无外部依赖' + ('' if not ext else ' → %s' % ext[:3]))

    left = re.findall(r'<!--__[A-Z0-9_]+__-->', s)
    need(not left, '无残留占位符' + ('' if not left else ' → %s' % sorted(set(left))))

    # 1c) 残留 TODO：`scaffold.py` 生成的骨架里，每一处待写内容都是
    #     `<p class="todo">TODO …</p>`（页面上黄底）。
    #     这一条**必须单独报且必须判红**：TODO 意味着「这段还没写」，
    #     而不是「排版有瑕疵」。让 verify 停下，比交付一份黄底文档强。
    #     用类名而不是文本匹配：人写的正文里出现「TODO」两个字不该判红。
    todos = soup.select('.todo')
    need(not todos, '无残留 TODO' +
         ('' if not todos else ' → 还有 %d 处没写：%s'
          % (len(todos), [t.get_text(strip=True)[:16] for t in todos[:4]])))

    # 1d) **字面** TODO（v14）：scaffold 在首屏 kicker、`part-sub`、`qtag`、
    #     meta-bar 里留的是纯文本 `TODO …`，没有 `.todo` 类——上面那条永远报绿，
    #     而学生打开页面看到的就是「ALGO NOTE · 算法六 · TODO 主题」。
    #     算法六第 11 讲实测：机器判据全绿，页面上还挂着 15 处 TODO。
    #     判据只看**文本节点**并跳过 `.todo` / `<style>` / `<script>`，
    #     人写的正文里出现「TODO」两个字仍不判红。
    lit = []
    for node in (soup.body.find_all(string=re.compile(r'TODO')) if soup.body else []):
        if isinstance(node, Comment):      # 注释里的 TODO 不是页面上的 TODO
            continue
        par = node.parent
        if par.name in ('style', 'script'):
            continue
        if par.get('class') and 'todo' in par.get('class'):
            continue
        lit.append(str(node).strip()[:22])
    need(not lit, '正文无字面 TODO' +
         ('' if not lit else ' → %d 处：%s' % (len(lit), lit[:4])))

    # 1e) 「草稿」字样（v15.7）：scaffold 会把纪要里「像坑」的句子预填成
    #     `<span class="ico">易错点 · 草稿</span>`。草稿是**起点**，不是成品：
    #     学生看到的「易错点」必须是改写成「会怎么错 + 怎么发现」的句子。
    #     只看文本节点，跳过注释（prefill 注释里有「草稿」二字，不该判红）。
    drafts = []
    for node in (soup.body.find_all(string=re.compile(r'草稿')) if soup.body else []):
        # `find_all(string=…)` 连 HTML **注释**一起返回——prefill 注释里就有
        # 「易错点草稿」四个字，不跳过的话这一条永远红（v15.7 实测）。
        if isinstance(node, Comment):
            continue
        par = node.parent
        if par.name in ('style', 'script'):
            continue
        drafts.append(str(node).strip()[:22])
    need(not drafts, '正文无「草稿」字样' +
         ('' if not drafts else ' → %d 处：%s' % (len(drafts), drafts[:4])))

    print()
    print('=== 2) AC 代码逐字比对 ===')
    for q, _, _ in info['questions']:
        if q not in info['codes']:
            soft(False, '%s 无 oiAssist 代码' % q)
            continue
        card = soup.select_one('#' + q.lower())
        if not card:
            need(False, '%s 卡片缺失（id=%s）' % (q, q.lower()))
            continue
        pre = card.select('pre.code')
        if not pre:
            need(False, '%s 无代码块' % q)
            continue
        src = info['codes'][q]
        txt, ok = ac_code(card, src)
        print('  %-40s %s' % ('%s %d 行' % (q, len(txt.splitlines())), '✓' if ok else '✗'))
        if not ok:
            fails.append('%s 代码不一致' % q)
            import difflib
            for line in list(difflib.unified_diff(src.split('\n'), txt.split('\n'),
                                                  lineterm=''))[:12]:
                print('     ', line)

    print()
    print('=== 3) 资源内联 ===')
    zero = soup.select('img.board-img[loading="lazy"]')
    need(not zero, '无 lazy 板书图（打印会缺图）')
    head = re.findall(r'src="data:image/(\w+);base64,([^"]{0,40})', s)
    need(all(len(x[1]) > 20 for x in head), 'base64 图片数据非空')
    svg_n = len(soup.select('figure.dv'))
    soft(svg_n > 0, 'figure.dv %d 个' % svg_n)

    print()
    print('=== 4) 交互 Demo 绑定 ===')
    demos = {}
    # 纪要的交互件不止一种外壳：v1 只有 .demo-shell / range / tab，
    # 换成本讲这种「深色操作台 .console + button.cbtn」就一个也认不出来，
    # 于是打出「可交互 figure 0 个」——提示是假的，实际有 3 个。
    # 有控件就算交互件，别再按外壳类名逐个列。本讲又多了两种外壳：
    #   · 「点格子」式 Demo（.cell / td[data-i]）——只有可点的 div/td，没有 input/button；
    #   · 靠 data-visual-type 自报「交互」的 figure。
    # 漏了它们会打出「可交互 figure 1 个」，而实际有 2 个，属于假警报。
    SEL = ('input, button, .demo-shell, .console, .cell, td[data-i],'
           ' [data-visual-type*="交互"], [data-visual-type*="填表"]')
    for fig in soup.select('figure.dv[data-visual-id]'):
        if fig.select_one(SEL):
            demos[fig['data-visual-id']] = fig
    ids = {el['id'] for el in soup.select('[id]')}

    # 拼两段纪要的 figure 时最容易复制出重复 id：浏览器只认第一个，
    # 脚本会绑到错节点，而页面「看起来」完全正常。
    all_ids = [el['id'] for el in soup.select('[id]')]
    dup = sorted({i for i in all_ids if all_ids.count(i) > 1})
    need(not dup, 'id 无重复' + ('' if not dup else ' → %s' % dup[:5]))

    # 从内联脚本抽 getElementById / querySelector 的目标，核对 DOM 里真有
    #
    # 抽 id 引用的规则**必须与 extract_figures.py 同一份实现**（scripts/jsrefs.py）。
    # v9 之前两处各写一份，结果连续踩三次：先漏 `$id(...)` 包装；补上之后
    # 下一讲改用 `el(...)` 又只剩 1 个可查；而 extract_figures.py 那一份
    # 压根没跟着改，静默报「0 个 id 全部有归属」。
    want = jsrefs.ids_from_soup(soup)
    # 只检查「脚本会取、页面必须有」的那部分；脚本里带存在性判断的也算缺失即降级
    missing = sorted(i for i in want if i not in ids)
    # want 为空**不能一律判绿**：空集恒满足「全部存在」，而它的真实含义可能是
    # 「一个都没抽到」——判据已经失效了。但也有合法情形：这一讲**根本没有交互件**
    # （纯文字纪要 / 只有板书图）。区分办法是看页面上有没有交互控件：
    # 有控件却抽不到 id → 判据失效（红）；没控件 → 0 个引用是对的（绿）。
    interactive = soup.select('figure.dv input, figure.dv button, '
                              '.demo-shell, button.cbtn, .console button')
    if want:
        need(not missing, 'Demo 脚本引用的 %d 个 id 全部存在' % len(want))
    elif interactive:
        need(False, 'Demo 脚本引用的 0 个 id（页面上有交互件却抽不到，判据已失效）')
    else:
        print('  %-40s ✓' % '本讲没有交互 Demo（脚本引用 0 个 id）')
    if missing:
        print('     缺：%s' % missing)
    # 只报数字会有歧义：「引用的 1 个 id 全部存在」既可能是判据失效，
    # 也可能是这页本来就用属性选择器绑定（某讲实测：全部绑定都走
    # `td[data-i]`，1 个 id 是正确的）。把名单一起打出来，能一眼分辨。
    scripts_text = '\n'.join(t.get_text() for t in soup.find_all('script'))
    sels = jsrefs.selector_bindings(scripts_text)
    if sels:
        print('     另有属性/类选择器绑定：%s' % sels[:5])
    soft(len(demos) > 0, '可交互 figure %d 个' % len(demos))

    print()
    print('=== 5) 静默失效（页面看着正常，实际是坏的）===')
    # 这一组全部是「不报错、不红、排版也像样，但内容静默变差」的故障。
    # 都是算法六第12讲实际踩到的，靠翻 PDF 逐页看才发现，所以必须机器化。

    # 5a) CSS 自定义属性自引用 → 该变量在计算值阶段变成 guaranteed-invalid，
    #     SVG 的 fill="var(--x)" 没有兜底值就退回初始黑，整条公式条变黑底。
    #     典型写法：figure.dv{ --amber-soft: var(--amber-soft) }，本意是「继承」。
    #
    #     关键：必须收集**每一条**定义，不能按变量名去重。当时真实写法是
    #     `:root{--amber-soft:…}`（合法）后面又跟一条 `figure.dv{--amber-soft:var(--amber-soft)}`，
    #     用 dict 去重在 `:root` 那条上就停住了，自引用被静默漏掉——判据写成去重
    #     等于没写。所以这里逐条扫，命中即报。
    decls = []
    for style in soup.find_all('style'):
        css = strip_css_noise(style.get_text())
        for m in re.finditer(r'(--[\w-]+)\s*:\s*([^;{}]+)', css):
            decls.append((m.group(1), m.group(2).strip()))
    self_ref = sorted({n for n, v in decls
                       if re.search(r'var\(\s*%s\s*[,)]' % re.escape(n), v)})
    need(not self_ref, 'CSS 变量无自引用' +
         ('' if not self_ref else ' → %s（退回初始黑）' % self_ref[:4]))

    # 5b) 正文/SVG 里用了 var(--x)，但整份样式表都没定义、也没给兜底值。
    defined = {n for n, _ in decls}
    body_html = str(soup.body or '')
    used = set(re.findall(r'var\(\s*(--[\w-]+)\s*[,)]', body_html))
    no_fb = {n for n in used
             if not re.search(r'var\(\s*%s\s*,' % re.escape(n), body_html)}
    orphan = sorted(n for n in no_fb if n not in defined)
    need(not orphan, 'var() 引用都有定义或兜底' +
         ('' if not orphan else ' → %s' % orphan[:4]))

    # 5a2) 引用链**成环**（A→B→…→A），和 5a 的字面自引用同族、但 5a 看不见它：
    #      `figure.dv{--surface:var(--panel2)}` 配上 base.css 的
    #      `--panel2:var(--surface)`，**两边都「有定义」**，所以上面两条判据都不响，
    #      而整条链在 computed-value 阶段变成 invalid → 底色透明、边框消失。
    #      算法六第 11 讲实测：云朵搭配图的白底标签条、节点底色全部变透明。
    #      **不能按「后定义覆盖先定义」取值**：同一变量会在 `:root`、`figure.dv`、
    #      `@media print` 里各定义一次，按「最后一条」取值时，print 里那条具体色
    #      会把桥接那条盖住，成环被判成无环（本讲注入反向用例时实测踩到）。
    #      正确做法是把它当成**多重定义**：从任一 (名字, 值) 出发，沿 var() 走，
    #      只要绕回链上出现过的名字就是成环。
    chain_vals = {}
    for n, v in decls:
        chain_vals.setdefault(n, []).append(v)
    cycles = set()
    for n, v in decls:
        chain, frontier = [n], [v]
        for _ in range(12):
            nxt = next((x for val in frontier
                        for x in re.findall(r'var\(\s*(--[\w-]+)', val)), None)
            if nxt is None:
                break
            if nxt in chain:
                cycles.add(' → '.join(chain + [nxt]))
                break
            chain.append(nxt)
            frontier = chain_vals.get(nxt, [])
    cycles = sorted(cycles)
    need(not cycles, 'CSS 变量引用链不成环' +
         ('' if not cycles else ' → %s（底色/边框透明）' % cycles[:3]))

    # 5c) typ 里写了 **粗体**：Typst 的粗体是单星，** 只会得到一个空 strong
    #     区段（`warning: no text within stars`），加粗效果静默丢失。
    #     HTML 侧看不到，所以要对着 typ 查；cpp 围栏里的 ** 是合法代码，跳过。
    # 注意：还要跳过 Typst 的 `//` 注释行。文件头那段「使用说明」里写着
    # 「标记**之间**会被覆盖」，它是注释、不参与渲染，`**` 完全无害；
    # 不跳过的话每讲都会稳定报两条假警报，报久了就没人看了。
    bad_bold, in_code = [], False
    for i, ln in enumerate(typ_text.split('\n'), 1):
        if ln.strip() == '```cpp':
            in_code = True
            continue
        if in_code and ln.strip() == '```':
            in_code = False
            continue
        if in_code or ln.lstrip().startswith('//'):
            continue
        if '**' in ln:
            bad_bold.append(i)
    soft(not bad_bold, 'typ 无 ** 双星粗体' +
         ('' if not bad_bold else ' → 第 %s 行' % bad_bold[:6]))

    # 5d) figure.css 是不是漏了公共件层。
    #     gen_figure_css.py 不带 `--append assets/figure.css` 时，产物只有
    #     「从纪要裁出来的规则」，`.fx` / `.console` / `.dcard` 这些**成品专有**
    #     的图件样式一个都没有。症状：公式块变成没有底色、没有边框、
    #     不是等宽的裸文本——页面结构完整、脚本全绿、PDF 也不报错，
    #     只有肉眼看图才知道。本讲实测踩过一次（`--append` 忘了带）。
    #     判据：正文用了这些类，就必须在样式表里找到对应规则。
    body_cls = set()
    for el in soup.select('[class]'):
        body_cls.update(el.get('class') or [])
    need_rules = {'fx', 'console', 'dcard'} & body_cls
    all_css = ''.join(st.get_text() for st in soup.find_all('style'))
    all_css = strip_css_noise(all_css)
    # 注意要求 `.fx` 是**主语**（后面紧跟 `{` 或 `,`），不能是后代选择器。
    # 放宽成「出现过 .fx 就算有样式」会被 `.fx .w{…}` 这种后代规则骗过去：
    # 主规则 `\.fx\{background…\}` 被删掉、只剩 `.fx .w` 时，
    # 公式块同样会退化成裸文本，而判据仍然判绿。
    no_style = sorted(
        c for c in need_rules
        if not re.search(r'(?:^|[,}])\s*\.%s\s*[,{]' % re.escape(c), all_css))
    need(not no_style, '图件公共类都有样式' +
         ('' if not no_style else ' → %s 无规则（figure.css 漏 --append？）'
          % no_style))

    # 5e) 图件深色代码块里的 `code` 必须被还原成纯文本（v8 新增）。
    #
    #     base.css 给正文行内代码准备了「浅底小胶囊」：
    #         code{background:var(--accent-soft);padding:1px 5px;border-radius:5px}
    #     `<code>` 是 inline 元素，落进图件的深色 `<pre>` 之后，浅底会
    #     **按行盒一段一段铺开** —— 深底上叠一排浅色横条，而字色又是浅色
    #     （--code-ink），于是「浅条 + 浅字」几乎读不出来。
    #
    #     这一条只能机器判：页面结构完整、verify 全绿、PDF 也不报错，
    #     只有肉眼看图才发现整段代码读不出内容（算法五第 11 讲实测）。
    #     判据：只要产物里有「图件内的 pre」+「base.css 那条 code chip」，
    #     就必须有一条 `figure.dv pre code` 的规则把它压回纯文本。
    # 只在「真的会踩到」的组合上判：图件里有 `pre > code`，且样式表里有
    # 那条会给 `code` 加浅底的规则。两条缺一都不成立——
    # 算法五第 12 讲的图件 pre 里压根没有 <code> 子元素（它是 `pre` 直接
    # 装文本），此时要求它写 reset 规则纯属误报，会把好产物判红。
    has_pre_code = bool(soup.select('figure.dv pre > code'))
    chip = re.search(r'(?:^|[,}])\s*code\s*\{[^}]*background', all_css)
    if has_pre_code and chip:
        reset = re.search(r'figure\.dv\s+pre\s+code\s*\{[^}]*background\s*:\s*none',
                          all_css)
        need(bool(reset), '图件 pre 内的 code 已还原成纯文本' +
             ('' if reset else ' → 缺 figure.dv pre code{background:none}'
                              '（深底上会叠浅色横条）'))

    # 5f) 板书放大：注入件掉了。成因只有两种——用旧版 build.py 重建过，
    #     或者把别的讲次的产物拷了过来。症状温和到极点：图片照旧显示、
    #     折叠区照旧能展开，只是**点上去没反应**（v15.32）。
    if soup.select('img.board-img'):
        # 不能找 `.bz` 元素：查看器是**运行时**才建出来的，静态 DOM 里没有它。
        # 只能查「样式里定义了 .bz-view」+「脚本里绑了 img.board-img」这一对。
        scripts = ''.join(s.get_text() for s in soup.find_all('script'))
        zoom = ('.bz-view' in all_css and 'img.board-img' in scripts)
        # 修法要按这讲的 `.build` 形态给（v15.59）：「重新 build 即可」对旧布局
        # 与没有 .build 的讲次都是跑不通的命令，而这三讲里有两种正好属于后者。
        _state = (_buildstate.build_state(os.path.dirname(os.path.abspath(a.html)))
                  if _buildstate else 'unknown')
        need(zoom, '板书图可放大（注入件在）' +
             ('' if zoom else ' → 缺查看器：' + zoom_fix_hint(_state)))

        # 查看器只该有一份（v15.58）。往一份**已经有查看器**的页面里再注一次，
        # `bz-view` 从一份变两份：`verify` 这一组照样全绿（样式和绑定都还在），
        # 而真实用户点上去是不动的——事件落在先被 `querySelector` 命中的那份上，
        # 它可能是旧实现。**判据绿、学生点不开**，比多一条红更糟。
        n_view = viewer_copies(scripts)
        _vprob = viewer_problem(n_view)
        need(not _vprob, '查看器只一份' + ('' if not _vprob else ' → ' + _vprob))

    # 5g) 微信「文件预览」兼容（v15.37）。
    #     微信直接打开 .html 附件时不是完整浏览器：**多个 <style> 块**、
    #     或**样式注释里出现 `<style>` 之类的标签字样**，都会让整段样式被丢掉，
    #     页面在微信里只剩纯文字。Chrome 逐元素比对完全正常，浏览器判据也不会红，
    #     所以只能对产物结构下判据，并让 build.py 在落盘前合并样式、去掉注释。
    n_style = len(soup.find_all('style'))
    need(n_style <= 1, '样式块唯一（微信预览）' +
         ('' if n_style <= 1 else ' → %d 个 <style>（微信只认一份，可能整段样式丢失）'
          % n_style))
    raw_css = ''.join(st.get_text() for st in soup.find_all('style'))
    taglike = re.findall(r'<[a-zA-Z/!][^>]{0,40}>', raw_css)
    need(not taglike, '样式内无标签字样（微信预览）' +
         ('' if not taglike else ' → %s（会被当成标签吞掉整段样式）'
          % sorted(set(taglike))[:4]))

    print()
    print('=' * 46)
    if fails:
        print('结果：%d 项未通过 ✗' % len(fails))
        for f in fails:
            print('  -', f)
    else:
        print('结果：全部通过 ✓' + ('（%d 项提醒）' % len(warns) if warns else ''))
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
