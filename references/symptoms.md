# 常见症状速查（按现象查）

这里是 SKILL.md 原来那张「现象 → 原因 → 处理」大表，共几十条。它记录的是
**历史上踩过的现象**，多数已经在脚本里修掉了——留着是因为「页面看着正常、
判据全绿，但其实不对」这类毛病还会以别的形式出现，按现象查最快。

> 判据本身的设计原则在 [`pitfalls.md`](pitfalls.md)（A/B/C/D 四类，带编号，
> 交付前清单在文件末尾）。这张表只回答「现在看到这个现象，先查哪里」。

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 图件里的代码块深底上叠一排浅色横条、字读不出 | `base.css` 的 `code` 浅底胶囊漏进深色 `<pre>`（`code` 是 inline，底按行盒铺开） | `figure.dv pre code{background:none}`；`verify.py` 第 5 组有判据 |
| 图件代码块里标识符（`dfs`/`u`/`dp` 这些裸文本）深底深字、只剩关键字和注释看得见 | `figure.dv pre code` 被某条规则固定成 `color:var(--ink)`（深色文本色），盖掉了 `pre` 的浅色 `--code-ink` | 把该规则改成 `color:inherit`；`verify.py` 5e-2 有判据（A20，v15.34） |
| 目录里只有一份成型的 `*_.html`（末尾下划线）、没有 `.build/` | 上一次自动化的产物留下了、工作区丢了 | 反解成 `.build`（style.css/app.js + 切 parts + 极简本地 build.py + 注入 zoom），不重算图/代码（D37，v15.34） |
| `finish.py` 直接 `KeyError: 'typ'` / `bootstrap --force` 会把正文冲成 TODO | 用的是从成品反解的 `.build`（build.json 无 `typ` 键），却走了 skill 自带的通用 build/bootstrap | v15.34 起 finish.py 自动识别「反解工作区」，走 local build.py → gen_typ_back → verify |
| 树图里某节点的标注（如 `dp=17`）挤在相邻节点下面、成了 `dp=1p=17` | SVG 文字 `x` 写错（应等于目标节点的 `cx`）；几何判据判不出「该属于哪个节点」 | 改 `text` 的 `x` 回节点中心；`fig_preview` 联系图仍要逐图看（C50，v15.34） |
| `verify` 报「打印层未加载」以为出错了 | v8 默认就不加载 `print.css` | 不是错误；要打印时把 `print.css` 加回 `css` 并跑 `--pdf` |
| 代码首行缩进丢失 | 行号与代码同节点，正则吃掉了空白 | 拆成 `.ln` / `.ct` 两个节点 |
| A0932 代码变成 A0689 的 | 占位符前缀互相匹配 | key 按长度倒序替换 |
| 代码逐字比对全红 | 题内讲解片段排在 AC 代码前，索引对错 | 取该卡片**最后**一段 `pre.code` |
| PDF 里 8 张图只出 1 张 | `loading="lazy"` | 生成时不写 lazy；导出时改 eager 后滚屏 |
| 导出卡死超时 | `networkidle` 等不到 | 改 `wait_until="load"` |
| 找不到 chromium-1223 | playwright 与已装浏览器不符 | 传 `executable_path` |
| 打印整页黑块 | 深色代码块背景 | `@media print` 改浅底 |
| 板书图打印消失 | print 样式里 `display:none` | 改成展开显示 |
| 少一张 `-p2.png` | 手工维护图片清单 | 用 `build.py`，漏图 exit(1) |
| 校验「通过」但换课就废 | 判据写死了题数/图数 | 用 `verify.py`，从 typ 推导 |
| Demo 数字与图不符 | 纪要预置答案数组抄错 | 按边表现算，别抄结果 |
| `browser_check` 长时间没任何输出（不报错、CPU 接近 0） | `loading="lazy"` 的图不进视口就永不解码，`img.decode()` 永不 settle | 用 `_pagewait.wait_ready`（先切 eager + 4 s 上限）；v15.33 起五个脚本都走它（C48） |
| `rehearse --full` 报 `browser_check` 0.08 s 失败在 `import playwright` | 依赖导入排在 `_deps.ensure()` 之前，换解释器还没发生就先抛 | 把依赖导入挪到 `ensure()` 之后（C48） |
| 手机上（390px）图件挤成一竖条 / 字压在一起，桌面版正常 | 图件里的 `@media(max-width:480px)` 把某列压到 100%，剩下的列被挤成一条 | `lesson.css` 里带 `figure.dv ` 前缀重排（`lesson.css` 排在 `figure.css` 之前，同特异度压不过去）；`browser_check` 第 8 组会报（C49） |
| `browser_check` 报「图件内文字不互相压住」，截图却看不出重叠 | 判据量的是整段文字的包围盒，折行的段落把右列「罩」进来了 | 按行取 `Range.getClientRects()`，丢 <8px 碎片（C49，v15.33 已修） |
| 图片 `naturalWidth` 全是 0 | 无头浏览器没 resize，`innerWidth=0` | 先 `browser_resize` 再测 |
| 长代码块前出现半空页 | 整块 `break-inside: avoid` | 长块加 `.long` 允许跨页 |
| 板书图打印成黑底 | RGBA 透明通道被 `convert('RGB')` 压黑 | 先垫白底再合成 |
| 整页只剩一行「课堂板书」 | 多图 `details` 整块下推 | 加 `.multi`，打印时 `break-inside:auto` |
| 卡片组被页面劈成两半 | 网格容器没设 `break-inside` | 给 `.notes/.pcards/.outline-cards` 加 `avoid` |
| Demo 点数字没反应 | JS 后加的 `<text>` 盖住圆圈 | `pointer-events:none` |
| 试算器答案与题面样例不符 | Demo 用的是自拟数据 | 换成题目样例，数字由运行时枚举算出 |
| `verify` 说「可交互 figure 0 个」 | 只认 `.demo-shell` 一种外壳 | 把 `.console/button.cbtn` 加进选择器 |
| `verify` 说「引用的 1 个 id 全部存在」，其实 31 个 | 脚本用包装函数取值，名字从 `$id` 换成了 `el` | 判据要从**定义处**推名字，别枚举名字（v9） |
| `extract_figures` 说「0 个 id 全部有归属 ✓」 | 同上；空集永远满足「全部存在」 | 同上，`want` 为空就不该判绿（v9） |
| 某题代码块是 5 行讲解片段，不是 AC 代码 | 标记行前面多了个中文标签，被当成无标记块覆盖了 AC 代码 | `CODE_MARK` 允许标记前有任意内容；标记块优先（v9） |
| `verify` 报「题号顺序 ['内容提要','图解']」 | `== 内容提要` 这类小节被当成题目 | 用题号形状判，非题标题重置 `cur_q`（v9） |
| `regress` 报「与预期不符」，产物却是好的 | 那一格的前提（图件里有没有 `pre>code`）没跟着产物走 | 每格都和 `verify` 对应判据同一套前提（v9） |
| 位格子全是空方块，看不出 0 还是 1 | 脚本动态建格子时只设了 `className`，没设 `textContent` | 用颜色编码离散值时，同时把值写出来（v9） |
| 某题的「AC 代码」没有 `main` | 老师漏点「加入笔记」，正文讲解片段按 `cur_q` 落到该题号 | `selftest.py` 第 2 条判据直接点名；补上 `oiAssist:note:code:` 标记（v9） |
| 两题代码一模一样 | 复制代码块时没改题号标记 | `selftest.py` 第 3 条判据；`verify` 比的是「同题号两份」，发现不了（v9） |
| `selftest` 报某讲「0 个题号」 | 该讲的 `课堂笔记.typ` 只是模板占位 | 不是缺陷；真内容在 `算法六_11笔记.typ` 这类文件里（v9） |
| `selftest` 一直红，但产物是好的 | 历史产物按当时的判据建的，后来加的判据自然不过 | 默认只 WARN；要当门禁用 `--strict`（v9） |
| typst 报 `unknown variable: dp` | 数学模式写代码式公式 | 公式改用反引号，不进 `$...$` |
| Demo 点了没反应 | figure 上只有 `data-visual-id`，没有 `id` | `extract_figures.py` 自动补；判断时要带前导空白匹配 |
| `'id="x"' in html` 骗过检查 | `data-visual-id="x"` 里含同名子串 | 用 `re.search(r'\sid="x"', head)` 或取 DOM 属性 |
| 题名少半截 / 贴成上一讲的 | 手抄题名，题号却对 | `verify.py` 现在逐字比对 `.qtitle` |
| 一页只有 12 个字 | 竖图多却没降限高 | 140mm 起手，`pdf_audit.py` 复查 |
| 上一讲的 figure 混进来 | 复制 `.build/` 时没清 `svg/` | 复制后先 `rm -rf .build/svg` |
| `build.py` 说「typ 启用 5 张」但内联 6 张 | 其中一张来自被注释的行 | 看紧跟的「提示」行，确认是有意内联 |
| 三块代码全变未替换占位符 | `build.json` 没写 `codes`（旧版会取到空字典） | 新版可省略；旧版补 `codes` 或升级脚本 |
| 某条公式条/代码条整块黑底、字几乎看不见 | CSS 变量**自引用**（`--x: var(--x)`），变量失效退回初始黑 | 要继承就**什么都不写**；`verify.py` 第 5 组会拦 |
| 回写 typ 后加粗全没了，编译却通过 | 写了 `**重点**`，Typst 粗体是单星 | 批量换成 `*重点*`，跳过 cpp 围栏 |
| 页数暴涨但每页填充率都正常 | 表格末列被压成一字一行 | 只给长文本列加 `min-width`，别写死全部列宽 |
| 一页只剩「代码实现」四个字 | 长代码块整块 `avoid` + 标题 `break-after:avoid` 一起被推走 | > 28 行加 `.long`，`break-inside:auto` |
| `verify`/`pdf_audit` 全绿但 PDF 有黑块 | 判据只覆盖结构，不覆盖颜色 | **逐页渲染抽看关键页**，别只看退出码 |
| 导出得到 0.04 MB 的「空白 PDF」 | `--url` 的服务根与 HTML 位置对不上，实际请求到了 404 页 | `to_pdf` 现在会拦下并删掉半截文件 |
| 产物名变成 `算法六_03课堂笔记` | 目录名不是纯数字时，`re.search(r'\d+')` 从名字里抠出了数字 | 讲次只认**纯数字**目录名（v5 已修） |
| meta-bar 少一项却不报错 | 「类型」没有默认值，`rows.get()` 返回 None 就被跳过 | 默认值写进 `gen_shell.py` |
| 某题「无代码块」，代码却明明在页面上 | 改稿漏删一个 `</div>`，提前关掉了 `<section class="mod">`，代码被挤出卡片 | `verify.py` 新增「标签配平」+「题卡内容齐全」两条，会点出行号 |
| 第 N 页只有一段代码 + 一大片空白 | 单图板书 `break-inside:auto` 被拆开，或整块 `avoid` 放不下被下推 | `pdf_audit.py` 新增「半空页」判据；先查 `details.board` 的 `break-inside` |
| 板书虚线框是空的，图在下一页 | 只写了 `details.board.multi{auto}`，单图块继承了 `auto` 被拆开 | 先把 `details.board` 设 `avoid`，再给 `.multi` 放开（v6 已修进 print.css） |
| 打印时四张卡横排、文字溢出卡片 | `print.css` 按 grid 写 `grid-template-columns`，但 `.chain` 已被 extra.css 改成 flex | 按 flex 改 `flex-direction:column`；那条 grid 规则对 flex 无效（v6 已修） |
| PART 副标题竖排成四行 | `.part-head` 是 flex，副标题作为子项被挤成窄列 | 包一层 `.part-txt`（两种结构 v6 都支持） |
| 图在窄屏变形 / 右侧文字被裁 | SVG 属性被序列化成小写 `viewbox`，浏览器忽略 | `extract_figures.py` 落盘时改写；判断用屏幕坐标比对 |
| `pdf_audit` 通过但有一页接近空白 | 稀疏判据的 `chars < 200` 放过了「257 字 + 34% 填充」的页 | 看新增的「半空页」一行，`iterate.py` 会单独列出来 |
| 改一个错字也要等 20 秒 | 每轮都跑浏览器层与联系图 | 改文案用 `--fast`（**1 秒**）；默认路径已不导出 PDF，只有 `--pdf` 才走打印体检（v12 起整轮 6.4 s） |
| 明明只改了一个字，`build` 却要重编码 7 张板书 | 图片没缓存，每次 LANCZOS 重缩放 + JPEG | v12 已按「源文件 mtime + 尺寸 + 质量」落盘缓存（`.build/.cache/img/`，可随时删）；仍慢就查是不是图被真的改了 |
| `iterate` 比所有步骤耗时之和还慢一大截 | 每步一次 `CreateProcess`，Windows 上 0.7 s/次 | v12 默认在本进程 `runpy` 跑；出怪问题时 `--no-inproc` 退回旧行为（见 v12） |
| `screen_preview` 为了截一张图又启动一次 chromium | 浏览器层与联系图各开一个浏览器 | v12 用 `browser_check --shot` 顺手截图，`screen_preview --from-shot` 只切屏（省 ~2.4 s） |
| 9 格矩阵 / 多列卡组打印成一列竖排 | 裁剪纪要 CSS 时留下了 `[class*="grid"]{…!important}` 安全网 | `gen_figure_css.py` 已按「属性子串选择器 + !important」丢弃；别手工搬纪要 CSS |
| 9 格矩阵表头在上一页、格子从下一页开始 | `figure.dv` 整体 avoid 但内部 grid 仍会被切开 | `print.css` 已给 `figure.dv .grid9/.model-row/.form-row/.vs` 加 avoid |
| 每讲手写 200 行 figure.css 还总抄错 | 纪要 CSS 已覆盖 66/69 个 class | 跑 `gen_figure_css.py`，零手写 |
| 桌面端流程图 / 2×2 卡片组竖向塌成一列 | 裁剪器把 `@media (max-width:680px)` 的规则**摊平成无条件规则** | `gen_figure_css.py` 已保留 `@media` 外壳（v7）；判据看输出里 `@media` 条数 |
| 页面所有 `<h1>` 变小 / 目录变高 / 正文表格 padding 变了 | 纪要的**纯元素选择器**（`h1`、`nav a`、`th,td`）逃出了 `figure.dv` 作用域 | 已收窄成 `figure.dv h1` 等（v7）；判据：每条规则要么含 `.类`/`#id`，要么以 `figure.dv ` 开头 |
| 5×5 网格 Demo 只剩 2 列 | `[data-keep-columns]{grid-template-columns:repeat(2,…)!important}` 是移动端安全网的「放行」另一半 | `LAYOUT_ATTR_PAT` 一并丢弃（v7） |
| 公式块没有底色 / 边框 / 不是等宽 | `gen_figure_css.py` 漏了 `--append assets/figure.css`，成品专有类（`.fx/.console/.dcard`）一条规则都没有 | 必须带 `--append`；`verify.py` 的新判据「图件公共类都有样式」会拦 |
| 栅格 Demo 的格子全都没有样式 | `.cell` 由 JS `className='cell'` 动态创建，`used_classes()` 只扫静态 HTML，把 `.cell` 整族裁掉了 | 收类名时同时扫 `<script>` 的 `className=` / `classList.*`（v7 已修） |
| 图件里文字变纯黑（深色主题下黑底黑字） | 纪要 `:root` 定义的 `--muted/--warn/--text` 随 `:root` 一起被丢掉，图件里 `var()` 无兜底 → 退回初始黑 | `VAR_ALIAS` 补齐这四个（v7） |
| 桌面端两列对照图 / 三列因子格竖排成一列 | 纪要用 `@media(max-width:480px)`（**没有空格**，同样合法）写移动端覆盖，生成器取条件时压成 `@media all{…}`——**外壳还在、条件没了** | 按前缀切条件 + 输出自查 `@media all` 条数（v13，pitfalls A11） |
| Demo 的格子/标签全没有样式，退化成一行贴着的小字 | 类名先存进变量、再拼进 `class="'+cls+'"`，四种收类名的写法一个都匹配不上 | 从**变量定义处**推类名；`classList.toggle` 只取第一个参数（v13，A12） |
| 图件底色全变透明（节点圆圈、白底标签条看不见底） | 图件层把**同名同义**的 `--surface` 桥成 `var(--panel2)`，撞上 base.css 的 `--panel2:var(--surface)` → 跨层成环，两个变量双双 invalid | 同名同义**不要桥接**；`verify.py`「引用链不成环」判据（v13，A13） |
| 图件里的 `code` / 公式条变成深底深字，整段读不出 | **同名不同义**：纪要的 `--code-bg` 是浅色胶囊（#eef0f8），成品是深色代码块底（#12271f） | 生成时读纪要自己的取值，浅色才补 `figure.dv code{…}`（v13，A14）；`browser_check` 对比度判据兜底 |
| `gen_demos` 报「点了没反应」，人手点却是好的 | 判据比的是「点完一圈**之后**」的文本，而末尾那个**重置**按钮把状态复原了 | 改成每次点击前后各比一次（v13，C15） |
| `iterate` 一上来就报「缺题面卡」，可产物里题面卡都在 | 预检要求**每个题号**都有 `.spec.html`，而 build 只在出现 `<!--__SPEC_xxx__-->` 占位符时才需要；整块手写的讲次一个占位符都没有 | 预检只查被占位符引用到的题号（v13，C16） |
| `verify` 报「板书图 5（typ 启用 6）」，少的那张是「知识纲要」整页板书 | PART 里既有题目又有**小节图**时，小节图没有分支去渲染；孤儿判据又按「配置键」算，永远不报 | PART 有题目时也渲染小节图；孤儿判据改成按**页面里的占位符**统计（v14，B9） |
| `verify` 全绿，可页面首屏写着「TODO 主题」、每个 PART 副标题都是 TODO | scaffold 留的是**纯文本** `TODO …`，没有 `.todo` 类，旧判据只看类名 | `verify.py` 新增「正文无字面 TODO」；能推的（kicker/时间/TOC/页脚/任务行）全部自动（v14，C17） |
| brief 报「题面卡全缺」，而 `.build/spec/` 里明明都有 | `os.path.splitext('X.spec.html')[0]` 得到 `'X.spec'`，与题号比永远不等 | 文件名→题号统一用 `.split('.')[0]`（v14，C18） |
| `verify` 说「引用的 1 个 id 全部存在」，其实有 6 个 | 脚本用 `$id('x')` 包装函数取值，正则没抓到 | 判据同时收 `$id(...)`（v7） |
| `verify` 说「可交互 figure 1 个」，其实是 2 个 | 交互件是「可点的 `.cell` / `td[data-i]`」，没有 `input`/`button` | 选择器已扩（v7） |
| 两条板书图之间出现空心虚线框 | 两张竖版板书塞进一个 `details.board.multi`，允许跨页后正好卡在页边界 | **拆成两个独立的单图 `details.board`**，各自 `avoid`（比 `.multi` 稳） |
| 提示块右侧正文被挤成每行六七个字 | `.callout` 是 flex，`.ico` 是 `flex:0 0 auto` 且无宽度上限；标签写成一整句话就会吃掉大半宽度 | 标签控制在 12 字内，细节移进正文；`lesson.css` 加 `.ico{max-width:42%}` + 窄屏改列向 |
| Typst `**` 双星粗体**每讲稳定报两条假警报** | 文件头「使用说明」注释里就有「标记\*\*之间\*\*会被覆盖」，判据没跳过 `//` 注释 | `build.py` / `verify.py` 现在跳过 Typst 注释行（v7） |
| 题面卡里冒出 `![](http://…)` 或 `\bmod` | `gen_spec.py` 转换器漏了，且生成后没人看 | 已加残留物判据，**拒绝写盘**并打印片段 |
| `C_{n+m}^n` 变成 `Cₙ + mⁿ` | 通用上下标规则把同时带上下标的组合数拆坏了 | 已加专属规则 → `C(n+m, n)`；`\equiv` 等补进符号表 |
| 题面卡缺一张，等到 build 才报错 | build 才发现，前面几秒白跑 | `iterate.py` 建之前先查缺卡，直接点出题号 |
| 每讲现写 `demos.py` | 机械活：认控件、查 id、想断言 | `gen_demos.py` 生成 4 条/图，人只补语义 |
| Demo 脚本抛异常，后面全死但页面正常 | 静态校验看不到 | `browser_check.py` 第 0 组监听 `pageerror` / `console.error` |
| 题面卡上下界抄错 | 手抄 `*.md` 里的范围 | 用 `gen_spec.py` + `<!--__SPEC_xxx__-->` |
| 脚本打 `✓` 时报 `UnicodeEncodeError: 'gbk' codec …`，退出码 **1** | Windows 控制台/管道默认 GBK，`print('✓')` 崩在最后一行；**判据其实已全部通过** | 已内置 `_console.utf8()`（v11）；见到这个堆栈先去查编码，别改产物（见 C13） |
| `selftest` 判「typ 里残留 Markdown / LaTeX 语法」 | 转写/粘贴把 `!\[…\](…)`、`\bmod` 写进了 typ，Typst 老实排成一行字 | 改成 `#image(...)` 与 `$ ... $`；判据**不要**去收 `\,`（Typst 的细空格，正常写法，见 A10） |
| `extract_figures` 报「脚本引用的 0 个 id 全部有归属」 | 纪要用 `var $=function(id){return document.getElementById(id)}` 这种**匿名包装**，或 `el = id => …` | v11 已收匿名/箭头两种；数目仍是 0 就去看 `jsrefs.py`（见 C14） |
| `regress` 报「与预期不符：图件公共类无样式」而产物是好的 | 本讲图件一个都没用 `.fx/.console/.dcard`，删掉没人用的规则当然不红 | v11 已改成「按产物实际用到的公共类」决定测不测（见 C14） |
| 目录顺序乱 / 某道题在目录里出现两次 / 少了「知识纲要」 | PART 顺序不是「题号打头」，默认 TOC 排法不适用；或题全在首项时首项被链了两次 | v15.30 起 `scaffold.derive_toc` 自动推（`toc_extra_before`/`toc_skip` 别手写）；边界见该函数 docstring |
| 成品里多出一个「图解（待归位）」PART | `scaffold.py` 的临时 PART 7 没删 | 图搬进题卡后，从 `build.json` 的 `parts` 删掉并删除 `part7.html`（第 6 步） |
| 「作业讲解」凭空出现，或该有却没有 | 作业讲评是有条件的：大家都做完了就不讲 | 只看两处：typ 有没有 `= 作业讲解`、录音开头有没有在讲上一讲的题（第 4 步） |
| `gen_figure_css` 报「有 N 个变量既没桥接、也没有兜底值」 | 纪要模板的调色板变量（`--soft/--faint/--line2/…`）随 `:root` 一起被丢掉了 | 进 `VAR_ALIAS`（v11 已补六个），**别写进 `lesson.css`**——换讲次还会再出现（见 D15） |
| 换台机器一上来就是 `ModuleNotFoundError: No module named 'playwright'` | 系统 Python 里没装浏览器驱动，而 skill 的浏览器层全靠它 | `python scripts/doctor.py --fix` 装一次；之后 `iterate.py`/`bootstrap.py` 会**自动切到**它记下的解释器（v15，见 `_deps.py`） |
| 装了 venv 还是提示缺依赖、切换像没生效 | venv 的 `bin/python` 是符号链接，`realpath` 会解析回系统解释器，`hack` 成「同一个」而跳过 `execv` | v15 已改成比 `abspath` 并加 `CNOTE_REEXEC_DONE`；`CNOTE_PY=/path/to/python` 可手动指定 |
| bootstrap 比迭代还慢（Windows 上 4 s 起） | 六个步骤各 `CreateProcess` 一次，每次约 0.7 s，比六步的计算还多 | v15 默认在本进程 `runpy` 跑（实测 4.2 s → 1.0 s）；`CNOTE_NO_INPROC=1` 退回子进程 |
| `gen_figure_css` 报「裁剪丢了 1 个类」并 exit 1 | 纪要有规则、产物里没有——裁剪器把它丢了（**我们自己的 bug**），不是纪要的锅 | 看上一行的「保留/丢弃」与 `split_rules()`；别手工补 CSS |
| 图件里某些 class 灰着没有样式、但页面不报错 | 纪要自己就没给这些类样式（模板 JS 拼出来的），成品不劣于源页面 | 只提醒不判红；要补就在 `assets/figure.css` 里给同名规则；CI 想一律判红用 `--strict` |
| `brief` 报「还有 N 张图在『图解（待归位）』」 | `--auto` 没跑或那一节归不到题 | `place_figures.py --auto`（或 `--map` 指定）；跑完这个 PART 会自动删掉 |
| `extract_figures` 报「脚本里一个 id 引用都没抽到」而纪要明明有交互 | 包装函数写成 `function $(id){…}`，`\w` 不匹配 `$` | v15.1 已改成 `[\w$]+`；再有新写法就去看 `jsrefs.py`（见 C23） |
| 题面卡被判「LaTeX 命令残留」而公式看着已经转了 | 符号表用 `\b` 判边界，而 `\le2`（后面跟数字）没有词边界 | v15.1 已改成 `(?![a-zA-Z])`（见 C24） |
| 搬完图，某几段图注孤零零留在「待归位」PART | 图块正则没算上 `<!-- prefill：图注… -->` 那一行 | v15.1 已修（见 D23） |
| 给本讲补的样式（`lesson.css`）跑一次 bootstrap 就没了 | `scaffold --force` 把 `lesson.css` 当生成物覆盖 | v15.1 已改成「已存在则保留」（见 D22） |
| 交互件「点了没反应」，人点却是好的 | 控件初值就在 `max` 上，`n+1` 被 clamp 回原值 | v15.1 已改成候选值依次试（见 C26） |
| 想知道「这 12 个 figure 各自长什么样」 | 整页联系图（16 屏）看不出单个 figure 的细节 | 看 `.build/preview/figures.png`（`fig_preview.py` 生成，一张图看完所有 figure + 几何告警） |
| 图件里「✓ 正确做法」的绿框没了、字变纯黑，「✗」那侧的红框也没了 | 纪要把 `--good/--good-border/--bad-border/--accent-border` 定义在 `:root`，那一层被丢弃后无定义；`var()` 无兜底 → `border-color` 失效、`color` 退回初始黑 | 进 `VAR_ALIAS`（v14 已补五个）。`verify.py` 的「var() 引用都有定义」只扫行内 `var()`，扫不到 CSS 规则体（见 A15） |
| 全页只有一个公式条没底色、不居中、不等宽 | 纪要模板偶有把公式条写成 `.formula-main`（自带 `.fmod` 角标），而它 CSS 里只定义 `.formula` | `assets/figure.css` 两个名字都给上（v14 已加）；生成器那行「需要自己补的 class」要当待办读（见 A16） |
| PART 正文开头是一整行 `// >>> oiAssist:note:…`，小标题显示成 `=== 名称` | `typst_html.parse_sections()` 没跳过 `//` 与 `#image(` 行，也没把 `=== 名称` 当标题 | v14 已修；这类「把 typ 源码摆到页面上」的失败不会报错，联系图上看首屏几行（见 C19） |
| 笔记正文讲的是另一讲的题（内容与 typ 主题完全不符） | 目录里的 `录音转写.txt` 是**别的讲次**留下的，而 `verify.py` 只比题号/代码/图数 | 正文只认 r.qq.com 纪要 + typ；用「纪要标题 ↔ typ `title:`」和「`createTimeMs` 落在本班次」两处核对（见 D18） |
| 真跑一讲才发现是 40 分钟不是 10 分钟：typ 是空壳 / 纪要在生成 / 少几张题面卡 / 转写是别的讲次 | 这些都**不在** `verify` 的判据里，它们决定的是「开跑前该换什么材料」 | `python scripts/preflight.py --root .`（v15.31，只读，30 秒）——档位 + `✗`/`!` 逐条点名（D17 / D18 / 班次 / 缺卡） |
