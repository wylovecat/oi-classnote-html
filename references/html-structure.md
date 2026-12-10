# 合并版 HTML 结构规范

产出物的 DOM 约定。改动前先读这份，避免破坏校验脚本和 Demo 绑定。

## 整体骨架

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="content-status" content="substantive">
  <meta name="artifact-kind" content="doc">
  <title>第12讲 倍增 · 课堂笔记（算法四）</title>
  <style>/* base + extra + figure + print */</style>
</head>
<body>
  <div id="progress"></div>          <!-- 阅读进度条 -->
  <div class="page">
    <header class="hero">…</header>   <!-- 首屏 -->
    <div class="meta-bar">…</div>     <!-- 课程/教师/时间/类型 -->
    <nav class="toc">…</nav>          <!-- 吸顶目录 -->
    <section class="part" id="part1">…</section>
    …                                  <!-- part2 ~ part5 -->
    <div class="foot">…</div>          <!-- 页脚 -->
  </div>
  <script>/* Demo + 增强脚本 */</script>
</body>
</html>
```

`.page` 最大宽度 860px（讲义比普通阅读型页面宽），移动端 `--page-gutter: 14px`。

## 样式分层（四层，顺序有意义）

| 层 | 职责 | 能不能动 |
| --- | --- | --- |
| `base.css` | 调色板变量、hero、part、mod、spec、表格、goals、steps | 跨讲次共用，尽量别改 |
| `extra.css` | TOC、代码块、折叠板书、callout、卡片组、页脚 | 合并版新增的都放这里 |
| `lesson.css` | **本讲的局部修正**（可选层） | 每讲一份；放不下公共层的改动 |
| `figure.css` | 从纪要继承的图解 / Demo 样式（`.fx`、`.console`、`.bits`、`.duo`…） | 跟着纪要走 |
| `print.css` | A4 分页、浅底代码、details 展开、图高限制 | 只写 `@media print` |

**顺序**：`base → extra → lesson → figure → print`。`lesson.css` 夹在中间是有意的：
它要能盖住 `extra` 的规则，又绝不能跑到 `print` 后面（打印层必须最后）。

`lesson.css` 收两类东西：**公共层不能改**的行为（改了会影响别的讲次），
以及本讲独有的布局修正。算法七第 11 讲的实例——`.callout` 是 flex、
`.ico` 是 `flex:0 0 auto` 无宽度上限，标签写成一句话就会把正文挤成窄列；
但别的讲次标签都短，所以不该改公共层：

```css
.callout .ico{max-width:42%;overflow-wrap:anywhere}
.callout>span:last-child{min-width:0}
@media (max-width:520px){
  .callout{flex-direction:column;gap:4px}
  .callout .ico{max-width:none}
}
```

**图件层的变量桥接**是这套分层的关键。纪要的 CSS 用 `--surface / --muted /
--surface-2` 这套名字，成品用 `--panel / --ink-soft`；不桥接，SVG 里的
`fill="var(--ink)"` 还能用，但 `.console` 里的 `var(--muted)` 会落到初始值上：

```css
figure.dv{
  --surface: var(--panel2);
  --surface-2: var(--panel);
  --muted: var(--ink-soft);
  --amber-bg: var(--amber-soft);
  --green:#15803D; --red:#C0341D;
}
```

别名写在 `figure.dv` 上而不是 `:root`：**只影响图件**，不会顺手改掉正文里
同名的 `--muted`。深浅色与打印都由 `:root` 那层覆盖，图件自动跟随。

**同名类冲突**：纪要的 `.note`（要点格）和成品的 `.callout.note` 会撞车——
`<div class="callout note">` 同时命中两条规则。要点格必须收窄成 `.notes .note`。

## PART 容器

```html
<section class="part" id="part1">
  <div class="part-head">
    <span class="part-no">PART 1</span>
    <h2>作业讲解：位运算加速八皇后</h2>
    <i aria-hidden="true" class="pstrip"></i>
  </div>
  <section class="mod" id="a1487">…</section>
</section>
```

`id` 供 TOC 锚点跳转，同时 `scroll-margin-top: 64px` 补偿吸顶条高度。

## 题目卡片

```html
<section class="mod" id="a1487">
  <div class="qhead">
    <span class="qid">A1487</span>
    <h3 class="qtitle">棋盘挑战</h3>
    <span class="qtag">位运算 · 状态压缩</span>   <!-- 或 .qtag.solid -->
  </div>

  <p>一句话题意</p>

  <div class="spec">
    <div class="spec-row">
      <span class="spec-k">任务</span>
      <span class="spec-v">找出所有满足规则的放置方案</span>
    </div>
    …
  </div>

  <!-- 纪要 SVG 原样嵌入 -->
  <figure class="dv" data-visual-id="board-constraint-map" data-visual-title="…">…</figure>

  <div class="mech">
    <div class="mech-row">
      <span class="mech-k">判定可放</span>
      <code>avail = full &amp; ~(col | lv | rv)</code>
      <span class="mech-mut">full = (1&lt;&lt;N)−1，N 位全 1</span>
    </div>
  </div>

  <div class="callout warn">
    <span class="ico">易错点</span>
    <span>…</span>
  </div>

  <div class="code-wrap">…</div>

  <details class="board">
    <summary>课堂板书（点击展开）</summary>
    <div class="board-body"><img class="board-img" src="data:image/jpeg;base64,…"></div>
  </details>
</section>
```

## 组件清单

| class | 用途 | 关键样式 |
| --- | --- | --- |
| `.qhead` | 题头行 | flex + wrap，`break-after: avoid` |
| `.qid` | 题号徽标 | 深绿底白字，等宽字体 |
| `.qtag` | 难度/算法标签 | 琥珀底；`.solid` 为紫色 |
| `.spec` | 题面卡片 | 虚线边框 |
| `img.board-img` | 板书图；点击/回车打开**放大查看器** | `cursor:zoom-in`；查看器样式在 `.bz*`（`assets/zoom.html` 注入） |
| `.mech-row` | 机制 chip | 虚线框，含 `code` |
| `.callout.tip/.warn/.note` | 提示/易错/强调 | 左侧 4px 色条 |
| `.chain` / `.chain-step` | 三步压缩链 | 640px 以上横向，打印纵向 |
| `.prem` | 前提块 | 圆点 + 标题 |
| `.pcards` / `.pcard` | 例题卡组 | 640px 以上三列，打印单列 |
| `.cx-table` | 复杂度表 | 首列等宽 |
| `.goal` | 学习目标 | 左侧色条 + 序号圆点 |
| `.homework` | 作业区 | 题号 chip |
| `.next-card` | 下节预告 | 渐变底 |
| `#progress` | 阅读进度 | `position: fixed` |

## 代码块

**行号与代码必须分节点**，否则取文本时会吃掉缩进：

```html
<div class="code-wrap">
  <div class="code-bar">
    <span class="code-lang">cpp</span>
    <button class="copy-btn" type="button">复制</button>
  </div>
  <pre class="code"><code>
    <span class="cl"><span class="ln">1</span><span class="ct">#include …</span></span>
    <span class="cl"><span class="ln">2</span><span class="ct">using namespace std;</span></span>
  </code></pre>
</div>
```

复制逻辑：

```js
const txt = [...code.querySelectorAll('.cl .ct')].map(l => l.textContent).join('\n');
```

**不要**用 `l.textContent.replace(/^\s*\d+\s?/, '')` —— 它会把首行的两个空格缩进一起吃掉。

语法色写在 `.ct` 的行内 `style` 上（由 `cpp_highlight.py` 生成），CSS 只管容器和行号。

## 交互 Demo

两个 Demo 靠固定 id 绑定，**改结构时不能动**：

### 八皇后棋盘

```html
<div id="qp-board"></div>      <!-- 36 个 button 由脚本生成 -->
<div id="qp-status"></div>
<div id="qp-masks"></div>
<div id="qp-msg"></div>
<button id="qp-undo">撤销一步</button>
<button id="qp-reset">重新开始</button>
```

### 快速幂单步

```html
<input id="fp-x">  <input id="fp-n">  <input id="fp-p">
<div id="fp-bits"></div>   <div id="fp-ptr"></div>
<div id="fp-ans"></div>    <div id="fp-xv"></div>  <div id="fp-nv"></div>
<div id="fp-ans-card"></div>
<div id="fp-log"></div>
<button id="fp-step">执行一步</button>
<button id="fp-run">跑完剩余</button>
<button id="fp-reset">重置示例</button>
```

**脚本生成的 `<text>` 必须 `pointer-events:none`**：纪要常把数字画在圆圈上方
（先 append circle 再 append text），点击监听却在 circle 上，文字会把点击全吃掉。
点圆环边缘有效、点数字无效，是最容易被忽略的交互 bug。

验证方式（`page.evaluate` 里跑）：

```js
document.getElementById('qp-board').children[3].click();
document.getElementById('qp-msg').textContent;   // "✓ 第 1 行放在第 4 列，掩码已更新"

document.getElementById('fp-step').click();
document.getElementById('fp-step').click();
document.getElementById('fp-ans').textContent;   // "3"（3^13 mod 1000 第 2 步）
```

点击类 Demo 要用**真实坐标**验证，别用 `dispatchEvent`——它绕过命中测试，
正好测不出「文字挡住圆圈」这类问题：

```python
box = page.eval_on_selector('#csSvg', '''s => {
  const t = [...s.querySelectorAll('text')].find(x => x.textContent === '1');
  const r = t.getBoundingClientRect();
  return [r.left + r.width / 2, r.top + r.height / 2];
}''')
page.mouse.click(*box)        # 先 scrollIntoView，否则点在视口外
```

`page.mouse.click` 用的是视口坐标：元素在 9000px 处时先
`element.scrollIntoView({block:'center'})`，否则点击落在 (x, 9000) 上，静默无效。

## 构建占位符

源文件里用 HTML 注释占位，`build.py` 替换：

| 占位符 | 内容 |
| --- | --- |
| `/*__CSS__*/` | base + extra + print |
| `/*__JS__*/` | 纪要原脚本 |
| `<!--__SVG_BOARD__-->` | 对应 `data-visual-id` 的 figure |
| `<!--__CODE_A1487__-->` | 着色后的 AC 代码 |
| `<!--__IMG_A1487__-->` | base64 内联的板书图 |

**替换顺序**：SVG → 代码（按 key 长度倒序）→ 图片。最后断言无残留。

## 校验判据

**不要写死数字**。同一套判据在算法四第12讲是 `5/5/6/10`，换到算法五第12讲就是
`5/4/7/8`——写死的判据会在换课时全错，却仍然「跑完」。期望值统一从 `typ_skeleton` 取：

```python
import typ_skeleton
info = typ_skeleton.parse(open('课堂笔记.typ', encoding='utf-8').read())

# 结构
len(soup.select('section.part'))  >= len(info['parts'])
[q.get_text(strip=True) for q in soup.select('.qid')] == [q for q,_,_ in info['questions']]
len(soup.select('img.board-img')) >= len(typ_skeleton.all_images(info))
len(soup.select('pre.code'))      >= len(info['codes'])

# 自包含
re.findall(r'(?:src|href)="https?://', s)   # []
re.findall(r'<!--__[A-Z0-9_]+__-->', s)     # []

# 代码逐字：取「该题卡片内最后一段」pre.code
for q, _, _ in info['questions']:
    pre = soup.select_one('#' + q.lower()).select('pre.code')[-1]
    txt = '\n'.join(cl.select_one('.ct').get_text() for cl in pre.select('.cl'))
    assert txt.rstrip() == info['codes'][q].rstrip(), q
```

为什么要取 `[-1]`：题卡里讲思路的片段（Floyd 三行、BF 骨架）排在 AC 代码**前面**，
按全文索引 `pre[0]` 会拿到片段，四段代码会同时比对失败。

或直接跑 `scripts/verify.py <html> --typ 课堂笔记.typ`，四层判据一次过。

## 资源内联与打印

- **板书图点开可放大**（v15.32）：`assets/zoom.html` 由 `build.py` 注入到文档末尾，
  运行时把 `.bz` 查看器建出来（静态 DOM 里没有它，`verify.py` 因此查「样式 + 脚本」
  这对标记，而不是查元素）。它复用图片已内联的 data URI，不发请求、不加文件；
  `@media print` 里整块隐身，PDF 链路不受影响。改这两个文件时跑
  `browser_check.py`（第 7 组真点一次）与 `regress.py`（第 11 格删掉注入件）。
- 板书图**不要** `loading="lazy"`：它们在 `<details>` 里，懒加载永不触发，
  打印时 `naturalWidth = 0`，PDF 整块空白。
- 长代码块（> 28 行）加 `.long`，打印时 `break-inside: auto`；
  整块 `avoid` 会把它推到下一页，前一页只剩一段提示（实测出现 3% 填充率的废页）。
- `INTERACTIVE DEMO` 角标只在屏幕上有意义，`@media print` 隐藏。
- **板书图优先「一图一块」**：两张图优先拆成两个独立的
  `<details class="board">`，各自 `break-inside: avoid`。这是最稳的结构——
  任何一块都不会被页边界劈开。

  ```html
  <details class="board">
    <summary>课堂板书 · 第 1 页（点击展开）</summary>
    <div class="board-body"><img class="board-img" …></div>
  </details>
  <details class="board">
    <summary>课堂板书 · 第 2 页（点击展开）</summary>
    <div class="board-body"><img class="board-img" …></div>
  </details>
  ```

- 只有当**两张图合计一页放得下**时，才用 `class="board multi"`（打印时放开
  `break-inside`，否则整块下推、前面留一页只有一行摘要）。两张竖版图合计常超过
  可用高度（1240×1715 与 1240×1733 加起来远超 A4 版心），此时 `.multi` 会在页边界
  处被拆开：**边框留在上一页、第二张图跑到下一页，中间留下一个空心的虚线框**。
  算法七第 11 讲实测：21 页 / 1 个半空页（43%），拆成两块 + 限高 140mm 后
  变成 20 页 / 0 个半空页。
- **卡片组**（`.notes` / `.pcards` / `.outline-cards` / `.chain`）在打印里
  `break-inside: avoid`，否则会被页边界劈成两半。
- **标题**（`.part-head` / `.mod-no` / `.mod>h3` / `.qhead`）加 `break-after: avoid`，
  避免标题孤零零留在页底。
- 竖版板书图限高（本次 160mm）：铺满页宽会到 260mm，超过 A4 可用高度。
  限高后每页填充率 39%～94%，末页偏低属正常。

## 响应式断点

| 断点 | 变化 |
| --- | --- |
| `max-width: 900px` | TOC 改为单行横向滚动（固定 51px 高），锚点偏移降到 62px |
| `max-width: 600px` | 页面边距 14px、`.cx-table` 改为 `display:block; overflow-x:auto`（表格常比视口宽 20px） |
| `min-width: 640px` | `.chain` 横向、`.pcards` 三列 |
| `prefers-color-scheme: dark` | 全套变量反转，代码块 `#111C17` 底 |
| `@media print` | 隐藏 TOC/进度条/复制钮，展开 details，代码浅底 |
