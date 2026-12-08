# oi-classnote-html

把 OI 算法课的**录音纪要**与**Typst 课堂笔记**合并成一份自包含 HTML 讲义。

**交付物就是这份 HTML**：学生点开链接就能看，深浅色跟随系统，交互 Demo 能点。
A4 PDF 不是交付物——v8 起默认不出，只有确实有人要打印时才 `--pdf`。

## 这个 Skill 解决什么

一节课有两份材料，各有缺口：

- `课堂笔记.typ` — 老师手写的板书图、AC 代码、作业布置，但**没有口头讲解**
- 录音笔纪要 — 老师讲的思路、图解、易错点、现场演示，但**没有代码和题号**

手工合并要处理：纪要页面是 Nuxt 空壳需调接口、SVG 图和 Demo 要抠出来复用、
代码要逐字对齐、板书图漏一张就少一条数据范围约束、深色代码块打印成黑块、
懒加载导致 PDF 缺图……每次重做一遍很浪费。

这个 Skill 把整条链路固化下来。**v2 的核心变化：typ 是唯一真源**——
图片清单、代码、PART 数、题号全部从 `课堂笔记.typ` 解析，不再人工维护、
也不再把期望数字写死在校验脚本里。

**v3 的核心变化：把「看起来对」的坑变成机器判据**——板书图透明底、分页废页、
Demo 数据与题面不一致、重复 id、Demo 点不动，这五类都不会让页面报错，
只会悄悄产出错东西。现在分别由 `build.py` 的垫白、`pdf_audit.py` 的填充率、
`verify.py` 的 id 查重兜住，其余写进 `references/pitfalls.md`。

**v7 的核心变化：把「生成器自己」也纳入检验**——算法七第 11 讲花了四轮才对齐版面，
而每一轮 `verify` + `pdf_audit` 都是绿的。查下来四个缺陷全在
`gen_figure_css.py` 里（`@media` 被摊平、纯元素选择器逃出作用域、
变量漏桥接、JS 动态类被裁掉），**它们让成品排版错，却一个判据都不触发**。
现在这四条都进了脚本与判据，并新增 `regress.py`：
把产物故意改坏六次，确认判据真的会红——**包括「好文件必须判绿」这一档**。

同时立了一条经验：`verify` 验的是「东西在不在、对不对」，它验不了「排得好不好看」。
所以每轮仍要**看联系图**，并按风险顺序抽 `--pages`（首屏 / 页数异常的页 / 含图件表格代码的页）。

**v8 的核心变化：把 PDF 从交付物降级为可选**。笔记是发给学生点开看的，不是印出来的。
默认一轮从 22 s 降到 **14 s**，且不再每讲都要调 `board_h`、查半空页——那些只有打印才成立。
同时修掉一个「机器全绿、肉眼一看整段读不出」的真缺陷：`base.css` 的 `code`
浅底胶囊漏进图件的深色 `<pre>`，浅底按行盒铺成一排横条，字色又是浅色，
整段代码读不出内容。现在有静态判据（`verify.py` 第 5 组）与坏用例（`regress.py`）。

**v13 的核心变化：判据开始覆盖「算出来的颜色」**。算法六第 11 讲一次踩全四个
生成器静默缺陷（`@media` 条件丢失、类名存进变量被裁、变量桥接成环、同名不同义），
共同点是**结构完整、`verify` 全绿、只有肉眼看得出**。除了逐个修生成器，还做了两件事：

- `verify.py` 新增「CSS 变量引用链不成环」（`--a:var(--b)` + `--b:var(--a)` 这种
  跨层成环，字面自引用判据看不见）；`regress.py` 多一格**只测这条判据**的坏用例；
- `browser_check.py` 新增**图件对比度**判据：A7/A13/A14 三族坑的共同结果都是
  「底色或字色退回初始值」，静态判据查成因，这条查结果（< 2 判红、2~3 只提醒）。

## 快速开始

**一条命令铺场**（纪要已抓过；没抓过就加 `--recap <分享链接>`）：

```bash
python scripts/bootstrap.py --root .      # 纪要→图件→题面卡→figure.css→骨架→brief，约 1 s
```

它替代了下面第 1~4 步的全部机械活；跑完读 `.build/brief.md`（60 行）就能动笔。
分步执行的旧流程仍然有效：

```bash
# 1. 抓纪要（给出分享链接即可）
python scripts/qq_recap.py "https://r.qq.com/wetype/voicerecorder?share_token=XXXX"

# 2. 判定归属：用返回的 createTimeMs 比对班次，别猜
#    2026-12-06 13:30 → 周日 13:30 班

# 3. 看清 typ 骨架（PART / 题号 / 图 / 代码一次拿全）
python scripts/typ_skeleton.py 课堂笔记.typ

# 3b. 先跑一次跨讲次自检：确认解析器在这份 typ 上没有退化
#     （挖坑成本最低的一步——骨架读错，后面全错）
python scripts/selftest.py --root ../..        # 全部课次，约 8 s
python scripts/selftest.py --root ../.. --selfcheck   # 反向测试它自己

# 4. 机械部分全部生成，人只写讲解
python scripts/extract_figures.py ".recap/<纪要>.html" -o .build/svg   # figure + 补 id + 修 viewBox
python scripts/gen_spec.py "班测/<班测>" --all --out .build/spec        # 题面卡
python scripts/gen_figure_css.py ".recap/<纪要>.html" -o .build/figure.css \
       --append assets/figure.css                                      # 图件样式（零手写；--append 不能省）
python scripts/scaffold.py --root .                                     # build.json + 5 个分段 + app.js
#    首屏 / meta / 目录由 build.json 的 shell 段生成（gen_shell.py 被 build.py 自动调用）
#    留下的每一处待写都是黄底 TODO：<p class="todo">TODO 题意：…</p>

# 5. 之后的全部步骤，一条命令（起/收服务、传期望图片数、拼联系图都替你做掉）
cd 笔记/周六/1330算法六/12
python ~/.skills/oi-classnote-html/scripts/iterate.py --fast   # 构建+校验，约 3 s
python ~/.skills/oi-classnote-html/scripts/iterate.py          # 默认一轮（不出 PDF），约 14 s
python ~/.skills/oi-classnote-html/scripts/iterate.py --pdf    # 要打印时，约 22 s
python ~/.skills/oi-classnote-html/scripts/iterate.py --pages 7,13   # 细看某几页

# 6. 把「题意/思路/易错/作业」回写 typ，再编译
typst compile 课堂笔记.typ
```

产物名按仓库惯例：`算法六_12课堂笔记.html`（`.pdf` 只在 `--pdf` 时才有）。

### 为什么把 5–8 步合成一条命令

v5 把一轮从 18.5 s 压到 9.2 s，靠的是「等真实条件」而不是「死等」：

| 步骤 | v4 | v5 | 做法 |
| --- | --- | --- | --- |
| `to_pdf` | 10.2 s | **5.3 s** | 逐屏滚动（每屏 sleep 120ms）+ 固定等 800ms → `img.decode()` + `fonts.ready`；输出逐像素一致 |
| `pdf_audit` | 5.0 s | **0.9 s** | pdfplumber → pymupdf（打开就要 3.3 s，占七成）；换前做过 9 份产物的逐页等价验证 |
| 合计 | **18.5 s** | **9.2 s** | |

但**真正贵的是轮数**：算法六第 12 讲为两个缺陷（公式条黑底、表格末列被压扁）
导出了 5 轮，每轮还要现写渲染脚本、逐张读图。`iterate.py` 把这条手工回路压成
一条命令，默认出 `.build/preview/contact.png` —— **全部页面拼一张**，
颜色与版面缺陷一眼可见（正文细节再 `--pages`）。

失败即停也省整轮：回放那次黑底缺陷时，`verify` 在 1.9 秒就判红，
一次 15 秒的导出被直接省掉。

一次导出多份时用 `--jobs` 并发（同一浏览器多页面）：4 份串行 27.8 s → 并发 **8.0 s**。

## 目录

```
oi-classnote-html/
├── SKILL.md                          主流程（9 步 + 四条硬约束）
├── skill.json                        元数据（v2.8.0）
├── references/
│   ├── typst-notes-format.md         typ 语法、oiAssist 标记块、classnote 版式
│   ├── html-structure.md             DOM 约定、组件清单、校验判据
│   └── pitfalls.md                   A/B/C/D 四类坑与交付前清单
├── scripts/
│   ├── _console.py                   Windows 控制台 GBK 保护（所有入口调一次 utf8()）
│   ├── qq_recap.py                   抓纪要 → HTML + MD
│   ├── qq_recap_md.py                纪要 HTML → 结构化 Markdown
│   ├── typ_skeleton.py               ★ 解析 typ：PART/题号/图/代码（单一真源）
│   ├── typst_html.py                 ★ v14：typ 正文 → HTML 片段（预填用）
│   ├── bootstrap.py                  ★ v14：一条命令铺场（1.0 s）
│   ├── gen_brief.py                  ★ v14：60 行 brief，取代三份长材料
│   ├── place_figures.py              ★ v14：按映射表搬「待归位」的图
│   ├── gen_plan.py                   ★ typ + 纪要 + 题面三方对齐 → .build/plan.md
│   ├── scaffold.py                   ★ 一条命令生成 .build/ 全部机械骨架
│   ├── extract_figures.py            ★ 纪要 figure → svg，补 id / 去角标 / 对账
│   ├── jsrefs.py                     ★ 抽「脚本引用了哪些 DOM id」的唯一实现
│   ├── selftest.py                   ★ 跨讲次自检：typ 骨架 + 历史产物，12 讲一次跑完
│   ├── build.py                      配置驱动组装；漏图 exit(1)
│   ├── cpp_highlight.py              C++ 着色，复刻 typst 配色
│   ├── iterate.py                    ★ 一条命令：build→verify→browser→联系图（--pdf 才导 PDF）
│   ├── gen_spec.py                   ★ 班测 .md → 题面卡 + 题意草稿
│   ├── gen_shell.py                  ★ build.json 的 shell 段 → 首屏/meta/TOC
│   ├── gen_figure_css.py             ★ 从纪要 CSS 裁出 figure.css（零手写，--append 必带）
│   ├── gen_demos.py                  ★ 生成 demos.py 骨架（每个 Demo 四条机械判据）
│   ├── browser_check.py              ★ 浏览器层：JS 错误/溢出/解码/SVG 越界/**对比度**/Demo 行为
│   ├── progress.py                   ★ 进度：TODO 几处、每张卡到「草稿档」还是「讲透档」
│   ├── to_pdf.py                     A4 打印导出；多份 --jobs 并发
│   ├── pdf_audit.py                  ★ 导出后体检：尺寸/越界/图片数/填充率/图占比
│   ├── screen_preview.py             ★ 默认渲染检查：全页截图 → 联系图，不出 PDF
│   ├── verify.py                     五组静态校验（期望值从 typ 推导）
│   └── regress.py                    ★ 反向测试矩阵：确认 verify 真的会红（9 格）
└── assets/
    ├── base.css                      基础样式（含 --mono/--line 等别名）
    ├── extra.css                     TOC / 代码块 / 折叠 / 卡片组 / 移动端
    ├── figure.css                    ★ 图件层通用件：SVG 类名 + Demo 外壳（跨讲复用）
    ├── demos_template.py             gen_demos.py 的模板（别直接跑）
    ├── figure-lesson.css             旧的手写模板（v6 起用 gen_figure_css.py 代替）
    ├── print.css                     A4 打印（**默认不加载**，仅 --pdf 时用）
    ├── app.js                        交互 Demo
    └── build.json                    配置示例
```

> 本讲目录里还会多一层可选的 `lesson.css`（本讲独有的版式修正），
> 排在 `extra.css` 之后、`figure.css` 之前。见 `references/html-structure.md`。

## v14：把「完善笔记」压进 10 分钟（26 分 5 秒 → ~8 分钟）

先摆账（同一讲、v13 时期实测，共 26 分 5 秒）：

| 时间花在哪 | 用时 | 谁的问题 |
| --- | --- | --- |
| 图件 CSS 四个静默缺陷：改一版 → 看一版图，往返 6 轮 | ~12 min | 生成器 |
| 正文从零手打 5 张卡（题意/思路/易错） | ~5 min | 流程 |
| 读 typ（472 行）+ 录音转写（331 行）+ 纪要（269 行） | ~4 min | 流程 |
| 手工把 10 个图从「待归位」搬进题卡 | ~3 min | 流程 |

四条各配一件工具，本轮全部落到脚本里：

| 措施 | 工具 | 效果（实测） |
| --- | --- | --- |
| 生成器缺陷不再复发 + 判据兜住 | v13 已修（A11~A14） | 往返 0 轮 |
| 正文从 typ **预填** | `scaffold.py --prefill` + `scripts/typst_html.py` | TODO 22 → 1 |
| 一页纸取代三份长材料 | `gen_brief.py`（60 行，含「图在纪要哪个小节」） | 读材料 4 min → 1~2 min |
| 映射表取代手工搬图 | `place_figures.py` | 10 个图 3 min → 0.1 s |
| 一条命令铺场 | `bootstrap.py` | 6 条命令 → 1.0 s |
| 能推的短文本全推掉 | kicker / 时间 / TOC 首项 / 页脚 / 题面卡任务行 | 15 处 TODO → 8 句 |

复演验证（把第 11 讲复制一份、删掉 `.build` 从零跑）：

```
bootstrap 1.0 s → 逐字确认 brief → 写 1 句首屏 sub + 2 个 PART 副标题 + 5 个 qtag
→ place_figures 0.1 s → iterate 5.5 s（build/verify/browser/联系图全绿，0 TODO）
```

**剩下的 10 分钟里，9 分钟在写那 8~12 句只有人能写的话**——这是这条流水线现在的形状。

同时修掉三个在复演里现形的坑：`scaffold` 在「PART 既有题目又有小节图」时会**静默
丢掉小节图**（B9）；`scaffold` 在 kicker/part-sub/qtag 留的**字面 TODO 没有类名**，
`verify` 永远报绿而页面上挂着 15 处（C17）；`splitext('X.spec.html')[0]` 得到
`'X.spec'`，让 brief 报「题面卡全缺」（C18）。

## v10 / v11：把「人要做的事」再削掉两层

| 版本 | 变化 | 实测 |
| --- | --- | --- |
| v10 | 新增 `scaffold.py`：一条命令生成 `build.json` + 分段 HTML + `app.js` + 三个公共 CSS，留下的每一处都是**黄底 TODO**（可数、可见，`verify` 判红） | 61 KB 产物里只有约 6 KB 需要人想；骨架就绪 3 s |
| v10 | `gen_spec` / `gen_shell` / `gen_plan` / `gen_demos` 四件套补齐 | 题面卡、首屏、目录、Demo 断言全部不用手抄 |
| v11 | 教师 typ 是**半成品**时（内容提要已写、代码与板书图漏导出）的兜底流程；`.formula` / `.fig-note` 沉进公共件 | 补代码/补图靠同班次的 `*_NN笔记.typ` 对照 |
| v11 | Windows 控制台 GBK 让 `print('✓')` 抛 `UnicodeEncodeError`、退出码 1（看着和「判据红了」一模一样） | 所有脚本入口调 `_console.utf8()` |

## v13 修掉的四个生成器缺陷（算法六第 11 讲，背包 DP）

**这一轮的主线不是「排版坏了」，而是「名字/条件在解析时被悄悄改掉了」**。
四条都不报错，`verify` 与 `browser_check` 全绿，只有肉眼看图或读
`getComputedStyle` 才知道。细节见 `references/pitfalls.md` A11~A14。

| # | 问题 | 症状 | 修法 |
| --- | --- | --- | --- |
| 1 | `@media` 外壳留下了、**条件丢了** | `@media(max-width:480px)`（无空格）被压成 `@media all{…}`，桌面端两列对照图竖排 | 按前缀切条件；输出自查 `@media all` 条数 |
| 2 | 类名存变量再拼进 `class="'+cls+'"` | 7 个 dp 格子退化成一串贴着的小字，`.dcell` 整族无样式 | 从**变量定义处**推类名（`cls='dcell'; cls+=' w'`） |
| 3 | 变量桥接**成环** | `--surface → --panel2 → --surface`，图件所有 `background:var(--surface)` 变透明 | 同名同义的变量不桥接；`verify` 新增成环判据 |
| 4 | **同名不同义** | 纪要的 `--code-bg` 是浅色胶囊、成品是深色代码块底 → 图件 `code`/公式条深底深字 | 读纪要自己的取值，浅色时才补 `figure.dv code{…}` |

另外三件流程上的事：`gen_demos.py` 的「控件触发后有反应」被 Demo 末尾的**重置按钮**
骗过（C15，改成每次点击前后各比一次）；教师导出件才是真源时先把 `课堂笔记.typ`
**复制**过去（D17）；`classList.toggle('on', o==='asc')` 的第二个参数是条件不是类名，
别再被当成「需要自己补的类」（A12 补记）。

还有一处**判据自己制造的红**（C16）：`iterate.py` 的题面卡预检要求「每个题号都有
`.spec.html`」，而 `build.py` 只在段文件里出现 `<!--__SPEC_xxx__-->` 时才需要它——
整块手写 `.spec` 的讲次会被一句「缺题面卡」直接拦下。现在预检只查被占位符引用到的题号。

### 顺手把历史课次重刷了一遍

旧版 `assets/figure.css` 的 `--surface:var(--panel2)` 桥接让**每一讲**的图件底色透明
（当时没人发现，因为它不报错）。修好之后重生成 + 重建了六讲，全部转绿：

| 课次 | `@media` 条件 | verify |
| --- | --- | --- |
| 周六/0830算法七/10 | 1 → 14 | 成环 → **全绿** |
| 周六/1720算法六/10 | 13 → 13 | 成环 → **全绿** |
| 周六/1720算法六/11 | 1 → 11 | `.fx` 无规则 → **全绿**（顺带修好 C16 的预检） |
| 周日/0830算法四/11 | 14 → 14 | 成环 → **全绿** |
| 周日/1330算法五/11 | 13 → 13 | 成环 → **全绿** |
| 周日/1720算法七/11 | 19 → 19 | 成环 → **全绿** |

`selftest.py` 的提示从 **18 条降到 12 条**（成环一类全清），剩下的都是既有问题
（变体代码块、`board_h` 未填、个别讲次的板书图数不符）。旧文件留在各讲
`.build/backup-v13/`，随时可回退。

## v9 修掉的七个真问题（算法四第 11 讲，状压）

**这一轮的共同点不是「排版坏了」，而是「判据自己骗自己」**：`verify` 每一轮都绿，
而每一轮都有静默失效的地方。七个里有五个出在**解析器与判据**，只有两个出在页面。

| # | 问题 | 症状 | 根因 | 修法 |
| --- | --- | --- | --- | --- |
| 1 | 代码标记前多了中文标签 | A0914 显示 5 行讲解片段，不是 AC 代码 | `^// >>> oiAssist:` 只认行首就是标记 | 正则允许中间夹任意内容；且**标记块优先**，无标记块不许覆盖 |
| 2 | `== 内容提要` 被当成题目 | verify 要求页面出现「内容提要」题卡；gen_plan 报「内容提要 缺题面卡」 | 所有 `== xxx` 一律当题 | 用题号形状 `[A-Za-z]+\d{3,4}` 判，非题标题重置 `cur_q` |
| 3 | 包装函数 `el(...)` 抓不到 | 「引用的 1 个 id 全部存在 ✓」，实际 31 个 | 正则硬编码 `$id(...)` | 从**定义处**推名字（`function F(){return document.getElementById`） |
| 4 | 同上，但发生在 `extract_figures.py` | 「0 个 id 全部有归属 ✓」，三个 Demo 全死 | 两个脚本各写一份规则，只修了一个 | 抽出 `scripts/jsrefs.py`，**判据只有一份实现**；`want` 为空不判绿 |
| 5 | `innerHTML` 拼出来的类名被裁掉 | `.blab`/`.par`/`.pnext`/`.pick` 四族无样式 | 收类名只认 `className=`/`classList.*` | 再扫脚本里的 `class="…"`，并正确解析 `'pick'+(x?'hot':'')` |
| 6 | 10 个变量未桥接 | 棋盘格、玫红/青绿对角线全退回初始色 | `cell-a/cell-b/rose/teal/…` 只在纪要 `:root` 里定义 | `VAR_ALIAS` 补 10 个，映射到 `--board-a/--red/--accent` |
| 7 | Demo 数据与题面不符 | 演示算出最小差 0，正文与样例都是 1 | 纪要自拟数据，没人核过 | 换成题目**样例 3**，期望值现算 |

第 3、4 条是同一件事的两次教训，值得单独记一句：
**判据被复制成两三个副本时，修正只命中其中一个副本，另外几个会继续「绿」下去。**
（本讲实测：`extract_figures.py` 报告「0 个 id 全部有归属 ✓」——空集永远满足「全部存在」。）

新增 `scripts/selftest.py` 专门兜这一类：把「typ 骨架 + 已有产物」在一批历史课次上
全跑一遍。它抓的是**单讲看不出来、跨讲才暴露**的那一类——
凡「AC 代码里没有 `main`」就判红（讲解片段一定没有 main），
两题代码逐字相同也判红（题号标错的唯一特征）。

```bash
python scripts/selftest.py --root ../../笔记            # 12 讲一次跑完，约 8 s
python scripts/selftest.py --root ../../笔记 --selfcheck # 反向测试它自己
```

历史产物默认只 WARN（它们是按当时的判据建的），`--strict` 才当门禁——
理由同 pitfalls D7：**一条永远在响的 FAIL，比没有判据更糟。**

## v7 修掉的四个真问题（都出在生成器里）

来自算法七第 11 讲（计数 DP）。**共同点：全都不报错**，`verify` 全绿、
PDF 也能导出，只有肉眼看图或读 `getComputedStyle` 才知道。

| # | 问题 | 症状 | 修法 |
| --- | --- | --- | --- |
| 1 | 裁剪器把 `@media` 外壳**摊平** | 5 步流程图、2×2 卡片组**在桌面端**竖排成一条 | 解析时维护 `@media` 栈，规则出栈时补回外壳 |
| 2 | 纯元素选择器逃出 `figure.dv` | `h1`/`nav a`/`th,td`/`button` 改掉 hero、吸顶目录、正文表格 | 无 `.类`/`#id` 的选择器一律加 `figure.dv ` 前缀 |
| 3 | 变量漏桥接 | 纪要 `:root` 里的 `--muted/--warn/--text` 随 `:root` 一起被丢，图件文字退回**初始黑** | `VAR_ALIAS` 补齐这四个 |
| 4 | 只扫静态 HTML 收类名 | JS `className='cell'` 生成的 25 个格子**完全没有样式**（报告仍说 77/78 已覆盖） | 同时扫 `<script>` 的 `className=` / `classList.*` |

附带修好 `verify.py` 的两个盲区（`$id()` 包装函数导致只查到 1/6 个 id 绑定；
`.cell` / `td[data-i]` 外壳不被识别，把 2 个 Demo 报成 1 个），
以及 `**` 双星判据对 Typst `//` 注释的假警报。

## v4 修掉的四个真问题

来自算法六第 11 讲（背包 DP）：

| # | 问题 | 症状 | 修法 |
| --- | --- | --- | --- |
| 1 | `data-visual-id` 冒充 `id` | 演示点了没反应；`'id="x"' in html` 还会返回 True，把检查骗过去 | 新增 `extract_figures.py`，补 id 并对账 |
| 2 | 题名手抄丢半截 | 题号对、标题写成「多米诺」，旧版 verify 一路绿灯 | verify 新增 `.qtitle` 逐字比对 |
| 3 | `.sum-card` 没设 `break-inside` | 对照卡被页边界劈成两半 | 容器与单元都要加 |
| 4 | 竖图多时 160mm 限高偏松 | 16 页里有一页只有 12 个字 | 收到 140mm，14 页、填充率 42%–94% |

另外 `build.py` 现在把「digest 数」拆开报：

```
板书图：内联 6 张（typ 启用 5 张，全部已引用）
        其中 1 张来自 typ 里被 // 注释掉的行（见下）
提示：A1528_小杨买饮料-p2.png 在 typ 里被注释掉了，但 build.json 引用了它（已内联）
```

因为那张 `-p2` 写的正是 `N ≤ 500，L ≤ 2000`——「状态封顶到 L」的前提，属于题面信息。

## v3 修掉的五个真问题

这一轮来自算法七第 12 讲（状压 DP）的实战，五条都是**交付后才可能发现**的类型：

| # | 问题 | 症状 | 修法 |
| --- | --- | --- | --- |
| 1 | 板书图是 RGBA 透明底 | `convert('RGB')` 把透明压成黑，整张板书变黑板（5 张里 4 张中招） | `img_tag()` 先垫白再合成 |
| 2 | 多图 `<details>` 整块 `break-inside: avoid` | 18 页里有一页只有一行「课堂板书（点击收起）」 | 多图块加 `.multi`，打印放开跨页 |
| 3 | 试算器用自拟数据 | 题面输出 7.41，Demo 显示 10.71，学生以为 DP 错了 | 换成题目样例，答案运行时枚举 |
| 4 | JS 生成的 `<text>` 盖住 `<circle>` | 点数字没反应，点圆环边缘才行 | `pointer-events:none` |
| 5 | `verify` 只认 `.demo-shell` 一种交互外壳 | 明明 3 个 Demo，却报「可交互 figure 0 个」 | 选择器扩到 `.console` / `button.cbtn` |
| 6 | `build.json` 不写 `codes` 就取不到代码 | 三块 AC 代码全变未替换占位符，报错信息还指不到根因 | `codes` 改为可省略，省略即取 typ 全部 |

顺带补齐了 `assets/extra.css` 里一直缺失的 `.chain / .pcards / .notes / .outline-cards`——
SKILL.md 让用这些组件，样式表里却没有，上一版产物里那几块是裸的。

## v2 修掉的四个真问题

这四条都是**实际产出过错**才写进去的，不是推演：

| # | 问题 | 后果 | 修法 |
| --- | --- | --- | --- |
| 1 | 板书图清单靠人手工维护 | 漏掉 `A1756-p2.png`，而它写着 `c_i ≤ 10^9`、`可能有重边` | `build.py` 对比 typ 启用图，不等即报错 |
| 2 | 校验判据写死 `5/5/6/10` | 换课实际是 `5/4/7/8`，判据全错但「跑完」 | `verify.py` 从 typ 推导 |
| 3 | 纪要 Demo 的预置数字与图不符 | 页面显示 `max(2,2,1,6)=7`，图注获胜村写反 | 按边表现算 Floyd / argmin |
| 4 | 长代码块整块 `break-inside: avoid` | 65 行代码把 3% 填充率的废页留在前面 | > 28 行加 `.long`，打印允许跨页 |

另外修了两个资产缺陷：`extra.css` 引用的 `--mono/--line/--panel2/--ink-soft`
在 `base.css` 里没有定义（拿去直接用会掉样式）；TOC 在 1280px 下被横向裁切。
现在 `base.css` 提供别名，32 个变量全部有定义。

## 验证记录

算法六第 11 讲（v13 基准，背包 DP；教师 typ 是空壳，真源在 `算法六_11笔记.typ`）：

| 项目 | 结果 |
| --- | --- |
| `iterate.py` 一轮 | **7.8 s**（build 0.1 / verify 0.3 / browser 4.5 / 联系图 0.4），20 屏 |
| `verify.py` | 全通过（5 PART / 5 题 / 6 板书图 / 5 段代码 / 11 个 figure / 3 个 Demo / 25 个 id） |
| `progress.py` | TODO 0 ｜ 5 张卡全部「讲透档」（1059~2115 字/张） |
| `regress.py` | 9 格全部按预期，含新增的「变量成环」独测格（只触发成环判据） |
| `selftest.py` | 12 讲全通过；`--selfcheck` 四条用例全按预期 |
| 浏览器层 | 1280 / 390 无溢出；SVG 文字不越界；3 个 Demo 的 6 条语义断言全过；图件对比度 0 处 < 3 |
| 对比度判据反向测试 | 注入 `.fx{background:#12271f;color:#173229}` → 判红（对比度 1.14，点名 `div.fx`） |
| `typst compile 课堂笔记.typ` | 通过（回写「不用除以 2」的说明 + 五题对照表） |

同一讲在 v14 的**复演**（复制一份、删掉 `.build`，从零跑新流程）：

| 项目 | 结果 |
| --- | --- |
| `bootstrap.py` | **1.0 s**：图件 11 / 题面卡 5（含 `作业/` 里的 A1820）/ figure.css 431 行 / 骨架 / brief |
| 预填效果 | TODO **1 处**（「图解（待归位）」PART，搬完即消失）；正文预填约 1300 字 |
| `place_figures.py` | 11 张图 0.1 s 归位，空的待归位 PART 自动删掉 |
| 人写的短文本 | 1 句首屏 sub + 2 个 PART 副标题 + 5 个 `qtag`（其余全自动） |
| `iterate.py` | 5.5 s，build/verify/browser/联系图**全绿、0 TODO** |
| 结论 | 机器侧 < 10 s；人工 6~8 min（读 brief、写 8 句、写映射表、看联系图） |

用 skill 自带 css/js 从零构建（v2 基准）：

| 项目 | 结果 |
| --- | --- |
| 从零构建 | 成功，1.02 MB，6 张板书图全部内联 |
| `verify.py` 四层 | 全通过（PART 5 / 题号 4 / 图 6 / 代码 4 / Demo id 11） |
| 反向测试：改 1 个字符 | 准确变红并打出 unified diff |
| 漏图防护 | 故意删掉 `IMG_A1756P2` → `exit(1)` 并列出文件名 |
| CSS 变量完整性 | 32 used / 32 defined，0 缺失 |
| 浏览器实测 | 1280px 无横向溢出，TOC 高 88px，6 张图 `naturalWidth=1080` |

算法四第 11 讲（v9 基准，排列状压）：

| 项目 | 结果 |
| --- | --- |
| `iterate.py` 一轮 | 13.8 s（build 1.3 / verify 1.2 / browser 6.1 / 联系图 3.1） |
| `iterate.py --pdf` | 18.4 s，22 页、14 图、0 越界、0 稀疏页、0 半空页 |
| `verify.py` | 全通过（7 PART / 5 题 / 14 图 / 7 代码 / 31 个 id / 3 个 Demo） |
| `regress.py` | 7 个用例全部按预期（坏文件变红 / 双星只提醒 / 好文件判绿） |
| `selftest.py` | 12 讲全通过；`--selfcheck` 三条用例全按预期 |
| 浏览器层 | 1280 / 390 均无横向溢出；`pageerror` 0；6 条 Demo 语义断言全过 |
| 深色主题 | `figure.dv` 背景 `rgb(19,43,35)`、文字 `rgb(228,243,236)`，无浅底泄漏 |
| 移动端 390px | 沙盘/棋盘/位格子全部完整，`scrollWidth - innerWidth = 0` |

算法七第 12 讲（v3 资产）复验：

| 项目 | 结果 |
| --- | --- |
| `verify.py` | 全通过，0 提醒（5 PART / 3 题 / 5 图 / 3 段代码 / 3 个 Demo） |
| `pdf_audit.py` | 17 页、209.9×297mm、0 越界、5 图、填充率 39%–94% |
| 反向测试 | 改 `dis[j][i]` → `dis[i][j]`，立刻报红并打出 diff |
| 透明底单测 | 四角像素 `(255,255,255)`，不再是黑 |

## 已知取舍

板书图多为竖版（1240×1754），按页宽铺满会到 260mm，超过 A4 可用高度，
所以打印必须限高。

- 默认 `max-height: 160mm`：算法七第 12 讲 17 页，填充率 39%～94%（末页偏低属正常）
- 要压页数：降到 130mm 能省 2~3 页，手写字变小
- 放到 235mm 能几乎铺满整页，但每张图独占一页，总页数反而涨

**这个取舍要主动告诉用户**，别默默替他选。

## 依赖

```
必装：pillow  beautifulsoup4  lxml  playwright
仅 --pdf 时需要：pymupdf（pdf_audit / 从 PDF 渲染联系图）
```

网络：仅 `r.qq.com`（抓纪要时需要）。
浏览器层与截图需本地起 HTTP 服务（`iterate.py` 自己起、自己收）。
`pdfplumber` 已不再需要——`pdf_audit` 早就换到 pymupdf 了。

## 让 DSH 发现这个 skill（Windows）

DSH 只扫描固定根（`<项目根>/.dsh/skills`、`<dshHome>/skills`…）。这个仓库放在
**任何位置都行**，只要让 `%USERPROFILE%\.dsh\skills\oi-classnote-html` 能读到它。两种做法：

**① 直接 clone 到用户根**（NTFS 上最简单，不需要联接）：

```powershell
git clone https://github.com/wylovecat/oi-classnote-html "$env:USERPROFILE\.dsh\skills\oi-classnote-html"
```

**② 仓库放在别处（比如随工作区走的 `.skills\`、或 E: 上的 GitHub 目录），
在用户根里建一个目录联接指过去**：

```powershell
cmd /c rmdir "$env:USERPROFILE\.dsh\skills\oi-classnote-html"   # 已存在时先删
New-Item -ItemType Junction `
  -Path   "$env:USERPROFILE\.dsh\skills\oi-classnote-html" `
  -Target "D:\path\to\oi-classnote-html"
```

> **注意盘符限制**：目录联接本身必须建在 NTFS 上（用户根天然是 NTFS）；
> 目标可以是任意本地盘，但**源目录若在 exFAT 上（比如某些 F: 盘），
> 不能在它上面建联接**——所以永远是「C: 建联接、指向源」，不要反过来。

### 一份仓库 + 一份便携副本

如果工作区（`<工作区>\.skills\`）要跟着走、方便在别的电脑上直接可用，
可以再放一份**实体副本**（不是联接，联接复制到别的电脑会失效）：

```powershell
# 以「E:\GitHub 是开发仓库、<工作区>\.skills 是只读副本」为例
robocopy "E:\GitHub\oi-classnote-html" "<工作区>\.skills\oi-classnote-html" /MIR `
         /XD .git __pycache__ /XF *.pyc /NFL /NDL /NJH /NJS
```

**只在一处改**（仓库那头），副本用上面的 `robocopy /MIR` 或 `git pull` 刷新；
否则两份会分叉。副本里没有 `.git`，DSH 照样能用（它只读 `SKILL.md` 与脚本）。
把上面那段存成脚本（例如 `_sync\mirror-skill.ps1`）可以一条命令复用，
并且镜像完顺手按 `git ls-files` 逐个哈希对账，避免「看着同步了其实差一个文件」。

### 多个 skill 放在同一目录时

如果本机把所有 skill 都收在同一个目录下，可以用下面这个批量联接脚本：

```powershell
pwsh -File .skills\_sync\sync.ps1 -DryRun   # 先看会做什么
pwsh -File .skills\_sync\sync.ps1            # 逐个建联接
pwsh -File .skills\_sync\sync.ps1 -Prune     # 清掉指向已删 skill 的悬空联接
```

脚本固化了三条实测纪律：**先清悬空联接再扫描**（悬空联接会让 DSH 的该根发现整体失败）、
**删源目录前先删联接**（反过来会留下被句柄钉住、删不掉的空目录）、
**单个条目读不到不许中断整轮**。
它遇到「同名联接已指向另一份可用实体」时只会报 `OK-ALT` 并**不动**那条联接——
避免在「开发仓库 + 便携副本」并存时把 DSH 的指向悄悄改掉。

另一条路是给 `skill-filesystem` 配 `customSkillDirs`，但它只在插件装配期生效，改完要重启。
