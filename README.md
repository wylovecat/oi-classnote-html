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

这个 Skill 把整条链路固化下来：**`课堂笔记.typ` 是唯一真源**——图片清单、代码、
PART 数、题号全部从它解析，期望数字不写死在校验脚本里；再把这些「看起来对、
其实错了」的坑逐条变成机器判据（`verify` / `browser_check` / `regress`）。

一轮完整迭代（构建 → 校验 → 浏览器层 → 屏幕与图件联系图）约 **4 s**，
人只负责写讲解；机械活（含图件归位）全部由脚本生成。

板书图可以点开看：点一下（或聚焦后回车）打开全屏查看器，**双击以点击处为中心放大**、
滚轮连续缩放、拖动平移、`Esc` 退出——竖版扫描里那行 `c_i ≤ 10^9` 才看得清。
查看器是公共件 `assets/zoom.html`，构建时注入，打印时自动隐身。

## 快速开始

**第 0 步：装依赖**（换机器只做一次；缺依赖时脚本会自动找到它装好的解释器）：

```bash
python3 scripts/doctor.py --fix    # 建 ~/.cache/oi-classnote-html/venv，装 pillow/bs4/lxml/playwright + chromium
python3 scripts/doctor.py          # 体检：模块 / chromium / typst 逐项打勾
```

**开讲前 30 秒：先知道这一讲是 10 分钟还是 40 分钟**（只读，不写任何文件）：

```bash
python scripts/preflight.py --root <课次目录>
# 顺带查纪要链接现在能不能取到（只查不落盘）
python scripts/preflight.py --root . --recap "https://r.qq.com/wetype/voicerecorder?share_token=XXXX"
```

它查六件事：依赖与 chromium、typ 骨架与预填覆盖、同目录的同班导出件、班测缺卡、
纪要（能否取到 / 班次日期 / 标题是否对得上）、`录音转写.txt` 是不是这一讲的。
最后给一句「预计 10~15 分钟（草稿档）」和下一步命令。**退出码 0 = 没有阻塞项**；
1 = 有 `✗`（缺 typ、0 题、图文件缺失、缺核心依赖、纪要取不到）。`--fast` 跳过依赖体检，
`--offline` 不联网。

**一条命令铺场**（纪要已抓过；没抓过就加 `--recap <分享链接>`）：

```bash
python scripts/bootstrap.py --root . --recap "https://r.qq.com/wetype/voicerecorder?share_token=XXXX"
```

它替代了下面旧流程第 1~4 步的全部机械活（抓纪要 → 抽图件 → 题面卡 → figure.css →
骨架 → 图件自动归位 → brief → typ 草稿），约 0.5 s。跑完读 `.build/brief.md`：
每题都带着纪要原文、图在哪个小节、以及从纪要里摘出的**易错候选**。

它会打印**预填了几张卡、多少字**（题意 / 思路 / 图注 / `qtag` / 首屏 sub / 摘要）
和**几处易错点草稿**。看到 `预填 0 张卡` 就是 typ 的小节名没被认出来——先跑
`python scripts/selftest.py --prefill` 确认解析器没退化，再照着报的小节名补别名。

> **v14 之前建的讲次会被拒绝**：那些 `.build/` 里没有 `build.json`、自带 `build.py`，
> 分段用的是旧键名（`IMG_A1487` / `SVG_BOARD`），当前工具链无法原地重建。
> 默认直接拒、不写任何文件；确实要重建就加 `--accept-legacy`——旧 `.build`
> 会整目录改名为 `.build.legacy-<时间戳>` 保留（不删），但只存在于旧分段里的正文要自己搬。
>
> 搬之前先让工具把「要搬什么」列出来（v15.52）：
>
> ```bash
> python scripts/extract_body.py --root .                 # 打到屏幕
> python scripts/extract_body.py --root . --out body.md   # 存成文件
> ```
>
> 它按题输出**可直接粘进 typ** 的 Typst 片段（`=== 思路分析` + 各小节，转义与
> `gen_typ_back` 同一套），并排除 typ 里已有的四类：题面卡 / 易错点 / AC 代码 / 板书图。
> 演示图与图注不用抄——`--accept-legacy` 会把旧分段里的图件抽进 `.build/svg` 带走。

**之后只有三步**：

```bash
# 1. 读 .build/brief.md（每题：纪要原文、易错候选、图在哪个小节）
#    正文写进 typ 的 === 思路分析 / = 知识纲要；想先在 HTML 里改语气，改完收回 typ：
#    python scripts/gen_typ_body.py --root . --apply

# 2. 一次写完整讲的易错点（别一题一次编辑）
python scripts/set_warns.py --root . --check            # typ 已有 / 草稿 / 待写 / 成品
cat warns.md | python scripts/set_warns.py --root . --stdin
#    warns.md 的格式：`## A1234` 分题，下面每行一条

# 3. 收尾一条命令：回写 typ → 从 typ 重建 → 校验 → typ 语法检查（数秒）
#    默认只交付 HTML；要 PDF 请明确说，再跑 iterate.py --pdf
python scripts/finish.py --root .
python scripts/finish.py --root . --full                # 含浏览器层与联系图
```

要打印时加 `python scripts/iterate.py --pdf`；发版前用
`python scripts/rehearse.py --full --pdf --variants` 在合成讲次上验一遍全链路。

产物名按仓库惯例：`算法六_12课堂笔记.html`（`.pdf` 只在 `--pdf` 时才有）。

<details><summary>分步执行的旧流程（排查问题时用）</summary>

```bash
# 1. 抓纪要（给出分享链接即可；失败会按「链接失效 / 网络抖动」分开提示）
python scripts/qq_recap.py "https://r.qq.com/wetype/voicerecorder?share_token=XXXX"

# 2. 判定归属：用返回的 createTimeMs 比对班次，别猜
#    2026-12-06 13:30 → 周日 13:30 班

# 3. 看清 typ 骨架（PART / 题号 / 图 / 代码一次拿全）
python scripts/typ_skeleton.py 课堂笔记.typ

# 3b. 跨讲次自检：确认解析器在这份 typ 上没有退化
python scripts/selftest.py --root ../..          # 全部课次
python scripts/selftest.py --root ../.. --selfcheck    # 反向测试它自己
python scripts/selftest.py --prefill                   # 解析回归用例（10 条，0.1 s）
python scripts/selftest.py --scan --root "<笔记根>"     # 跨讲次体检：预填覆盖 / 代码无 main
python scripts/selftest.py --deliverables --root "<笔记根>"  # 成品审计：已发出去的 HTML 还可用吗
python scripts/selftest.py --deliverables --browser --root "<笔记根>"  # 再加浏览器层（JS/点不开/深底深字）
python scripts/selftest.py --lint                      # 静态判据：子进程文本模式必须给 encoding

# 4. 机械部分全部生成（bootstrap 已经替你跑过；单独排查时用）
python scripts/extract_figures.py ".recap/<纪要>.html" -o .build/svg
python scripts/gen_spec.py "班测/<班测>" --all --out .build/spec
python scripts/gen_figure_css.py ".recap/<纪要>.html" -o .build/figure.css \
       --append assets/figure.css
python scripts/scaffold.py --root .                     # 骨架（黄底 TODO）
python scripts/place_figures.py --root . --auto         # 图件归位
python scripts/gen_brief.py --root .                    # 60 行 brief

# 5. 一轮校验（起/收服务、传期望图片数、拼联系图都替你做掉）
python scripts/iterate.py --fast   # 只 build + verify（约 1 s）
python scripts/iterate.py          # 默认一轮：浏览器层 + 联系图（数秒）
python scripts/iterate.py --pdf    # 要打印时，另加导出与分页体检
python scripts/iterate.py --pages 7,13   # 细看某几屏

# 6. 回写（finish.py 就是下面四步的固定顺序）
python scripts/gen_typ_back.py --root . --apply   # 页面易错点 → typ 的 #warn
python scripts/bootstrap.py --root . --force      # 从 typ 重建（覆盖前备份）
python scripts/iterate.py --fast                  # 必须仍全绿
python scripts/finish.py --root .                 # 或一条命令收尾；只交付 HTML
```

</details>

## 目录

```
oi-classnote-html/
├── SKILL.md                          主流程（9 步 + 四条硬约束）
├── README.md                         怎么用（本文件）
├── CHANGELOG.md                      迭代历史：每轮修掉哪些静默缺陷、判据怎么加、实测账
├── skill.json                        元数据（版本号以文件内的 version 为准）
├── references/
│   ├── typst-notes-format.md         typ 语法、oiAssist 标记块、classnote 版式
│   ├── html-structure.md             DOM 约定、组件清单、校验判据
│   ├── pitfalls.md                   A/B/C/D 四类坑与交付前清单
│   ├── symptoms.md                   「现象 → 先查哪里」速查（SKILL 原来那张大表）
│   └── real-runs.md                  十讲真实讲次记录：形态 / 预填 / 暴露的问题
├── scripts/
│   ├── _console.py                   Windows 控制台 GBK 保护（所有入口调一次 utf8()）
│   ├── qq_recap.py                   抓纪要 → HTML + MD
│   ├── qq_recap_md.py                纪要 HTML → 结构化 Markdown
│   ├── typ_skeleton.py               ★ 解析 typ：PART/题号/图/代码（单一真源）
│   ├── typst_html.py                 ★ v14：typ 正文 → HTML 片段（预填用）
│   ├── preflight.py                  ★ v15.31：开讲前 30 秒预检（档位 / 阻塞项 / 下一步）
│   ├── doctor.py                     ★ v15：依赖体检 / --fix 一键装齐（含 chromium）
│   ├── _deps.py                      ★ v15：缺依赖时透明切换到已装齐的解释器
│   ├── _typfile.py                   ★ v15.13：读写 typ 时保留原换行（Windows CRLF）
│   ├── fig_preview.py                ★ v15：所有 figure 拼一张图 + 逐图几何告警
│   ├── bootstrap.py                  ★ v14：一条命令铺场（v15：0.1 s，含图件自动归位）
│   ├── gen_brief.py                  ★ v14：60 行 brief，取代三份长材料
│   ├── place_figures.py              ★ v14：按映射表搬「待归位」的图
│   ├── gen_plan.py                   ★ typ + 纪要 + 题面三方对齐 → .build/plan.md
│   ├── scaffold.py                   ★ 一条命令生成 .build/ 全部机械骨架
│   ├── extract_figures.py            ★ 纪要 figure → svg，补 id / 去角标 / 对账
│   ├── jsrefs.py                     ★ 抽「脚本引用了哪些 DOM id」的唯一实现
│   ├── selftest.py                   ★ 跨讲次自检：typ 骨架 + 历史产物；`--prefill` 跑解析回归用例
│   │                                  `--deliverables` 审计笔记根目录的成品（可交付/只差重建/内容缺陷/被取代/旧布局）
│   ├── rehearse.py                   ★ 合成讲次复演：铺场→代填易错点→回写→重建，打印预填/耗时账
│   ├── gen_typ_draft.py              ★ v15.2：brief → typ 正文草稿；v15.12 起 `--apply` 直接插入
│   ├── gen_typ_back.py               ★ v15.6：页面里的易错点 → typ 的 #warn（备份 + 跳过已有）
│   ├── set_warns.py                  ★ v15.8：一份 Markdown 一次写完整讲的易错点（--check 看状态）
│   ├── gen_typ_body.py               ★ v15.40：页面题卡正文 → typ 的 === 思路分析（HTML 写、typ 存）
│   ├── set_texts.py                  ★ v15.20：qtag/副标题/图注/首屏 sub 存进 overrides.json（重建不丢）
│   ├── finish.py                     ★ v15.9：收尾一条命令（构建→回写→重建→校验→编译）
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
├── bench/
│   ├── README.md                     复演夹具说明与阈值策略
│   └── lecture/                      合成讲次（typ + 纪要 + 题面 + 板书图）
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

## 变更记录

每一轮的迭代细节——时间花在哪、修掉哪些静默缺陷、判据怎么加、
反向测试如何证明判据真的会红——全部在 [CHANGELOG.md](CHANGELOG.md)。

**只看 README 就够用**：它是「怎么用」，CHANGELOG 是「为什么是这样」。
需要动判据或改生成器时再翻 CHANGELOG，否则容易被历史细节淹没。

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
