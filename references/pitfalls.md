# 踩坑记录与判据

按「发现成本」排序：越靠前，越容易在交付后才发现（返工最贵）。

---

## A 类：会静默产出错误内容

### A1 板书图漏一张（v2 新增）

**症状**：页面看起来完整，`verify` 也通过，但少了一张 `-p2.png`。

**为什么危险**：`-p2` 通常不是重复图，而是**数据范围 / 输入格式 / 补充说明**。
本次漏掉的那张写着 `1 ≤ c_i ≤ 10^9`、`可能有两条边连接着相同的城市`——
后者直接决定读入时要不要取 min，是解题关键。

**根因**：v1 的 `build.json` 里 `images` 是人工维护的字典，
`build.py` 只用它做替换，从不检查 typ 里还有没有别的图。

**判据**：
```python
# typ 启用图（排除 // 注释行）必须全部被占位符引用
enabled = {basename(p) for p in 全部启用图}
used = set(cfg['images'].values())
assert enabled == used
```

**已修**：`build.py` 用 `typ_skeleton.all_images()` 对比 `images`，
不等就 `exit(1)` 并打印文件名。

---

### A2 纪要 Demo 的预置数值与图不符（v2 新增）

**症状**：页面显示 `max(2, 2, 1, 6) = 7`——字面上的自相矛盾。

**为什么发生**：纪要是 LLM 写的总结，Demo 的距离矩阵、答案数组、
获胜项都是模型「顺手填」的，没有跟它自己画的边权核对过。

**本次三处错误**：

| 位置 | 错误 | 正确 |
| --- | --- | --- |
| 距离矩阵 | 村 3→村 5 = 6 | 7（3-4=1 + 4-5=6） |
| 问题 1 结果 | 显示 7 | 6 |
| 图注 | 「问题 1 落村 3、问题 2 落村 4」 | 问题 1→村 4、问题 2→村 3 |

**判据**：任何出现在页面上的派生数字，都要有「输入 → 计算 → 显示」的链路。
交互 Demo 里把边表写成数组，Floyd / argmin 在 JS 里现算；
图注文字也从同一份结果生成，不要另写一遍。

**自检**：把 Demo 的所有档位跑一遍，看判据是否单调、
分界点是否与文案一致（如 `lim ≥ 10` 可行、`≤ 9` 为 AFK）。

---

### A3 代码逐字比对对错对象

**症状**：四段代码全红，但肉眼看页面完全正常。

**根因**：题卡里不止一段代码。讲思路用的片段（Floyd 三行、BF 骨架、
SPFA 核心循环）排在 **AC 代码之前**。v1 用 `pre.code[0]` / 写死索引，
拿到的是片段。

**判据**：按题号定位卡片，取**该卡片内最后一段** `pre.code`：

```python
pre = soup.select_one('#a0956').select('pre.code')[-1]
```

这条错误在 v1 的 `--code-order "A1487:0,A0921:1,..."` 里也存在——
那个索引是「全文第 n 段」，一改版式就错位。

---

### A4 板书图打印成黑底（v3 新增）

**症状**：屏幕上还好，PDF 里整张板书是黑的，只剩红色笔迹——像拍反了底片。

**根因**：板书导出是 **RGBA 透明底**，`Image.open(p).convert('RGB')` 会把 alpha
直接丢掉、透明处填黑。本次 5 张里 4 张是 RGBA，唯独 `知识纲要.png` 是 RGB，
于是「只有第一张正常」，很容易被误判成「某几张图坏了」。

**判据**：

```python
from PIL import Image
for n in 板书文件名:
    print(n, Image.open(n).mode)   # 出现 RGBA / LA / P 就要垫白
```

**已修**：`build.py::img_tag()` 先 `convert('RGBA')`，在白底上 `paste(..., mask=alpha)`，
再转 RGB。**不要**指望 CSS 的 `background:#fff`——JPEG 不透明，背景色盖不住。

---

### A5 试算器用的是自拟数据，答案与题面样例不符（v3 新增）

**症状**：题面「输出 7.41」，同一页的交互 Demo 写着「DP 最短：10.71」。
学生第一反应是「这个 DP 算错了」。

**根因**：纪要为了图好看，自己编了一组坐标（`(1.2,0.9)`、`(5.2,2.0)`…），
答案由运行时枚举算出、本身没错，但它**不是题目样例**，和题面的输出对不上。

**判据**：Demo 的输入数据要么等于题目样例，要么在图注里明说「自拟数据」。
优先选前者——把样例的 4 个点代进去，`bestDist` 现算出来就是 7.41，
和题面、和 AC 代码的样例输出三者一致。

改数据时注意把 `P.length-1` 之外的硬编码（`arr.length===5`、`for(i=1;i<=5;i++)`、
`'还差 '+(5-seq.length)`）一起改成 `N`，否则点数一变就静默算错。

---

### A6 `data-visual-id` 冒充 `id`，Demo 整块是死的（v4 新增）

**症状**：页面看着正常，点云朵毫无反应。

**根因**：纪要写的是 `<figure data-visual-id="demo-pair-buy">`，脚本里却是
`document.getElementById('demo-pair-buy')`——figure 上**没有 `id` 属性**，
`getElementById` 返回 `null`，脚本第一句 `if(!fig)return;` 直接退出。

**为什么难发现**（这题核心）：

```python
'id="demo-pair-buy"' in html               # True —— 假的！
re.search(r'\sid="demo-pair-buy"', head)    # False —— 这才是真的
```

`data-visual-id="demo-pair-buy"` 里恰好含 `id="demo-pair-buy"` 这个子串。
**任何对整段字符串做子串匹配的检查都会被骗过去**，包括自认为在「验 id 存在」的那种。

**判据**：只认带前导空白或位于标签起始的 `id=`：

```python
re.search(r'\sid="([\w-]+)"', figure_head)
```

**已修**：`scripts/extract_figures.py` 抠图时对比「脚本引用的 id」与
「figure 实际有的 id」，缺的自动补，补完再对账报孤儿 id。

**连带坑**：用 bs4 `fig['id'] = vid` 补完之后，要**把落盘文件读回来再验一次**
（本项目出现过「内存里改了、写文件时被前面的逻辑覆盖回去」的半修状态）。

---

### A7 CSS 变量自引用 → SVG 整条变黑底（v5 新增）

**症状**：PDF 里某条公式条 / 代码条是**深色底 + 深色字**，几乎看不清；屏幕上和别处都正常。

**根因**：`figure.css` 里想做「继承」，写成了

```css
figure.dv{ --amber-soft: var(--amber-soft); }   /* ← 自引用 */
```

CSS 自定义属性自引用会让它在**计算值阶段**变成 guaranteed-invalid，
`fill="var(--amber-soft)"` 又没有兜底值，于是退回**初始值黑**。

**为什么极难发现**：

| 检查 | 结果 |
| --- | --- |
| 浏览器控制台 | 无报错 |
| `getComputedStyle` 读变量 | 返回 `""`，容易当成「没设置」而不是「设置坏了」 |
| 页面结构 | 完全正常 |
| `verify.py` / `pdf_audit.py` | 全绿（当时还没有这条判据） |

本次是**逐页渲染 PDF 抽查**才看出来的：FIG.15 的 `ans = dp[root] − num[root]`
公式条整块黑掉、字几乎不可见。

**判据**（已收进 `verify.py` 第 5 组）：样式表里任何 `--x: …var(--x)…` 都是 FAIL；
正文用了 `var(--y)` 而整份样式表没定义、也没写兜底值，同样 FAIL。

**修法**：要继承就**什么都不写**——`:root` 上的值本来就会继承下来。
真正需要换名的才做别名（`--surface: var(--panel2)`），且别名两侧名字必须不同。

---

### A8 Typst 粗体是单星，`**` 会静默丢加粗（v5 新增）

**症状**：回写 `课堂笔记.typ` 后编译通过，但该加粗的地方全是普通字重。

**根因**：Markdown 习惯写 `**重点**`，Typst 里 `**` 只是**空 strong 区段**：

```
warning: no text within stars
  = hint: using multiple consecutive stars (e.g. **) has no additional effect
```

**为什么危险**：只有 warning，`typst compile` 返回码仍是 0，
且 HTML 侧完全看不出来（那是另一份产物）。本次一次性写了 **27 行**双星。

**判据**：`build.py` 现在会打印「typ 第 N 行用了 \*\* 双星粗体」，
`verify.py` 把它列为 WARN。`cpp` 围栏内的 `**` 是合法代码（乘方），已跳过。

**修法**：批量替换 `\*\*(.+?)\*\*` → `*\1*`，**但必须跳过 cpp 围栏**，
否则会把代码里的 `**` 改坏。

---

### A9 图件公共类没有样式，公式块退化成裸文本（v7 新增）

**症状**：公式块（`<div class="fx">`）渲染出来没有底色、没有边框、字体也不是等宽的，
就是一段普通正文。页面结构完整，`verify` 全绿，PDF 不报错，**肉眼扫过去会以为是设计**。

**根因**：`gen_figure_css.py` 忘了带 `--append assets/figure.css`。
不带它，产物只有「从纪要裁出来的规则」，而成品专有的图件样式
（`.fx` 公式块、`.console` 深色操作台、`.dcard` 对照卡、`.codebox`）
——**一条都没有**。纪要里根本没有 `.fx` 这个类，所以裁剪器「正确地」
裁出了一份没有 `.fx` 的样式表，报告还写着「78 个 class 里 77 个已有样式」。

**为什么危险**：生成器的自评分数统计的是「纪要 CSS 里有没有这个类」，
而不是「页面渲染出来对不对」。**77/78 这个数字看着几乎满分，却完全没覆盖它。**

**判据**（已进 `verify.py` 第 5 组）：

```python
body_cls = {c for el in soup.select('[class]') for c in el['class']}
need = {'fx', 'console', 'dcard'} & body_cls        # 成品专有类
no_style = [c for c in need
            if not re.search(r'\.%s\s*[,{: ]' % c, all_css)]
```

反向测试：把产物里 `.fx{…}` 那条删掉，判据立刻变红。

**自查方式**（比读 CSS 可靠）：直接问浏览器——

```js
getComputedStyle(document.querySelector('.fx')).backgroundColor
// 正常是 var(--surface-2) 的实色；漏了就是 rgba(0, 0, 0, 0)
```

---

### A10 教师 typ 里的 Markdown / LaTeX 残渣，会被原样排成一行字（v11 新增）

**症状**：算法六第 10 讲的 A0922 题卡里，本该是板书图的位置出现一行
`!\[板书：A0922 集合求和\](img/A0922\_集合求和.png)`；知识纲要里
`a^(-1) ≡ a^(p-2)` 的式子后面跟着 `dots.c`。

**为什么危险**：这两处都**不会让任何脚本变红**。Typst 把
`!\[…\](…)` 当成普通文本老实排出来（`\[` 是转义方括号，`\]` 同理），
编译退出码 0；`dots.c` 也是合法文本。于是成品 PDF / HTML 上学生看到的是
一串反斜杠和点号，而 `verify.py` / `pdf_audit.py` 全绿——
它们查的是「结构在不在、代码对不对」，查不了「这一行本来该是图」。

**根因**：内容是通过「转写 / 纪要 / 聊天记录」这条路写进 typ 的，
那一侧的语法是 Markdown + LaTeX。`oiAssist` 只在它自己的标记块之间覆盖，
人工粘贴的部分原样留下。

**判据**（v11 起进 `selftest.py`，不需要产物就能判）：

```python
('Markdown 图片语法', r'!\\?\[[^\]\n]*\\?\]\\?\([^)\n]*\)'),   # !\[x\](y) 与 ![x](y)
('Markdown 链接残留', r'\\?\]\\?\([^)\n]*\)'),
('LaTeX 命令残留',   r'\\[A-Za-z]{2,}(?=\s|\{|_)'),            # \bmod \frac \binom
```

两个实现细节都是踩出来才对的：

1. **方括号两种写法都要收**。第一版只写 `!\[`（匹配字面的 `![`），
   而残渣是 `!\[`（`!` 后跟一个反斜杠），于是**真出现的那一行没被拦下**。
   判据要按「残渣实际长什么样」写，不是按它该长什么样写。
2. **别去收 `\,` / `\ ` / `\;`**。它们是 Typst 的正常写法（`\,` 是细空格，
   本仓库 typ 里满篇都是），第一版把 `\\[(),]` 一起收，于是本讲自己被判了 8 处假红。
   一条会误报的判据，比没有判据更快让人关掉它。

**同一族**（`A9` 是 CSS 侧、这是 typ 侧）：共同点是**残渣不报错**。
凡是「内容从别的语法体系转进来」的地方，都要有一条「残留物」判据：
`gen_spec.py` 有（题面卡）、`selftest.py` 现在也有（typ）。

---

### A11 `@media` 外壳留下了、条件丢了：`@media all{…}`（v13 新增）

**症状**：算法六第 11 讲的「两种组合数求法的复杂度对比」竖着排成一条，
计算器的三个输入框、三个因子格也全都变成单列——而**桌面宽 1280**。
页面结构完整、`verify.py` 全绿、`browser_check` 全绿。

**根因**：`gen_figure_css.py` 的 `split_rules()` 取媒体条件用的是
`head.split(None, 1)[1] if ' ' in head else 'all'`。纪要里两种写法都有：

```css
@media (max-width: 600px){ … }     ← 有空格，split 拿得到
@media(max-width:480px){ … }       ← **没空格**，`' ' in head` 为 False → 压成 'all'
```

于是输出变成 `@media all{ .cmp{grid-template-columns:1fr} }`：
**外壳还在、条件没了**，移动端的单列覆盖变成无条件规则，把桌面上的两列图压成一列。
v7 修过一次「把 `@media` 整个摊平」，这次是同一个坑的变体——外壳保住了，条件没保住。

**判据**：`gen_figure_css.py` 输出后自查 `@media all{` 的条数，多于纪要原文里的条数就报，
并**返回非 0**（`hard` 列表）——这类问题页面不报错，只会在桌面端静默竖排，
所以宁可让 `iterate.py` 停下，也别拿它继续往下跑。
取条件改成按前缀切：`head[len('@media'):].strip() or 'all'`。

**教训**：解析 CSS 外壳时，「有没有空格」这种排版细节不能进判断条件。
凡是用 `split()` 取第二段的地方，都要先问「万一没有空格呢」。

---

### A12 类名先存变量、再拼进 `class="…"`：整族样式被裁掉（v13 新增）

**症状**：算法六第 11 讲「滚动数组枚举顺序演示」里，7 个 `dp` 格子退化成一串
贴着的小字（`j=00 j=10 j=20 …`），没有格子、没有边框、选中的那格也不高亮。
生成器报告「72/77 个 class 已有样式」，看着几乎满分。

**根因**：脚本是这样建格子的——

```js
var cls='dcell';  cls+=' w';  cls+=' r '+(cur.isNew?'new':'old');  cls+=' skip';
h+='<div class="'+cls+'"><small>j='+j+'</small><b>'+arr[j]+'</b></div>';
```

属性值里**只有变量名**。`used_classes()` 原来收四种来源：静态 `class="…"`、
`className='…'`、`classList.*`、脚本里 `innerHTML` 的 `class="…"` 片段——
这四种一个都匹配不上，`.dcell` 整族被当成「纪要里没有样式」裁掉。

**判据**：从**定义处**推名字，不枚举：

```python
for var in re.findall(r'class="\'\s*\+\s*(\w+)\s*\+\s*\'"', script_text):
    for m in re.finditer(r'\b%s\s*\+?=\s*([^;]+);' % var, script_text):
        cls |= _class_tokens(m.group(1))     # 'dcell' / ' w' / ' r '+三元表达式
```

与 C7 / v9 那次（`el('x')` 包装函数）是同一族：**判据的覆盖面比被测对象的写法窄，
于是稳定地报一个偏大的分数**——偏大的分数看起来总是「差不多好了」。

---

### A13 变量桥接**成环**：同名同义的变量被「桥接」反而全部失效（v13 新增）

**症状**：算法六第 11 讲云朵搭配图里，节点圆圈和 `任买其一 → 四个全买`
那条标签的**白底都没了**（标签条压不住虚线边框，节点也没有底色）。
页面结构完整、`verify.py` 的「CSS 变量无自引用」判据**不响**。

**根因**：跨层成环，不是字面自引用：

```
figure.dv{ --surface: var(--panel2) }   ← 图件层的「桥接」
:root{ --panel2: var(--surface) }       ← base.css 自己的别名
→ figure.dv 的 --surface → :root 的 --panel2 → 又回到 --surface
```

两个变量**两边都「有定义」**，所以「未桥接变量」和「字面自引用」两条判据都放过它；
但整条链在 computed-value 阶段变成 invalid，图件里所有 `background:var(--surface)`
退回初始值（透明）。

**修法**：`--surface` / `--surface-2` / `--ink-2` 这组名字在成品调色板里
**本来就同名同义**（base.css 有 `--surface:#fff`、`--ink-2:#5b7268`），
根本不需要桥接——不写就是继承，写了就成环。`assets/figure.css` 与
`gen_figure_css.py` 的 `VAR_ALIAS` 都已按这条改掉。

**判据**（两处，v13 新增）：

1. **产物侧**（`verify.py` 第 5 组）：把所有 `--x: …` 声明收成
「名字 → **多个**值」的表，从任一 (名字, 值) 出发沿 `var()` 走，绕回链上出现过的
名字即成环。两个实现细节都是踩出来才对的：

   - **不能按「后定义覆盖先定义」取值**。同一变量会在 `:root`、`figure.dv`、
     `@media print` 里各定义一次；取「最后一条」时，print 里那条具体色会把桥接盖住，
     注入反向用例时**成环被判成无环**。
   - **反向用例要真跑**。这次注入 `<style>` 里第一条 `figure.dv{` 之后才成功复现，
     第一版判据（按最后一条取值）在坏文件上也判绿——「判据没红」和「改坏没生效」
     在输出上长得一模一样。

2. **生成器侧**（`gen_figure_css.py` 末尾）：沿 `VAR_ALIAS → base.css` 的链走，
成环就打印整条链并**返回非 0**（产物仍写盘，方便打开看一眼）。反向测试：
往 `VAR_ALIAS` 里塞一对互为引用的变量 → 正常产物 0、注入后 1。

---

### A14 同名不同义：纪要的 `--code-bg` 是浅色胶囊，成品的是深色代码块底（v13 新增）

**症状**：图件里的行内 `code`（`dp[i−1][j]`、`max(0, j−lᵢ)`）和公式条
变成**深底 + 深字**，整段读不出来。

**根因**：`--code-bg` 两边都有定义、名字也一样，但语义反了——
纪要里是 `#eef0f8`（浅色胶囊底），成品 `base.css` 里是 `#12271f`（深色代码块底）。
「未桥接变量」判据看不出（两边都有定义），`figure.dv pre code{background:none}`
也管不到（那不是 `pre` 里的 `code`）。

**修法**（`gen_figure_css.py`，v13 新增）：生成时读纪要自己的 `--code-bg`，
**是浅色才补**两条修正，深色代码风格的纪要不受影响：

```css
figure.dv code{background:var(--surface-2);color:var(--ink)}
figure.dv .fx {background:var(--surface-2);color:var(--ink)}
```

**教训**：「同名」不等于「同义」。桥接表里每一个名字，都要问一句
「纪要用它表示什么、成品用它表示什么」——判断依据是**纪实的取值**，不是名字。

---

### A15 纪要的「红绿对照」调色板漏桥接：✓ 那条框线消失、正确做法的字退回初始黑（v14 新增）

**症状**：图件里「✓ 正确做法」的绿色框线不见了、「✗ 错误做法」的红框也不见了，
`.verify` / `.sign.p` 那几个小徽标只剩文字。页面结构完整、`verify.py` 全绿、
300px 的联系图上也看不出来——把那个 figure 单独截一张才发现。

**根因**：纪要 `:root` 里除了 `--blue/--amber` 那套，还有一族**红绿对照**的变量：
`--good`、`--good-soft`、`--good-border`、`--accent-border`、`--bad-border`。
`:root` 被 `DROP_SELECTORS` 丢掉之后，这五个**全无定义**；而图件里的写法是
`border-color:var(--good-border)`、`color:var(--good)`，自定义属性解析失败会退回
initial（`border-color: currentColor` 看着还行、`color` 直接变黑）。

**为什么 `verify.py` 没拦住**：「var() 引用都有定义或兜底」扫的是**正文与图件里的
行内 `var()`**；这五个变量只出现在**图件 CSS 的规则体**里，那条判据不看那里。

**判据**：`gen_figure_css.py` 末尾的「未桥接变量」自检（这次是它先报的：
`有 5 个变量既没桥接、也没有兜底值`）。它是**警告**、退出码 0，所以必须每次都读一遍
那两行输出——`bootstrap.py` 会把它的最后一行抄进摘要，抄的正是这一句。

**修法**：进 `VAR_ALIAS`（v14 已补齐五个，绿走 `assets/figure.css` 的 `--green`），
**不要**写进 `lesson.css`：这套名字来自同一个纪要生成器，换讲次还会再出现。

---

### A16 同一个模板两种类名：`.formula-main` 与 `.formula`（v14 新增）

**症状**：整页 12 个 figure 里只有「越狱：正难则反」那一个公式条**没有底色、
不居中、不是等宽**，退化成一行普通文字；其余全部正常。

**根因**：纪要自己的 CSS 只定义了 `.formula`，而那个 figure 的 markup 写的是
`<div class="formula-main">…<span class="fmod">mod 100003</span></div>`。
`used_classes()` 老实收到 `formula-main` / `fmod`，纪要 CSS 里找不到同名规则 →
**类名根本没有规则**，不是「漏桥接变量」。

**为什么两套判据都没红**：`gen_figure_css.py` 会打印「需要自己补的 class:
['dv', 'fmod', 'formula-main']」——但那是**警告**且退出码 0；对比度判据也不适用
（不是深底深字，是没有底色）。

**修法**：`assets/figure.css` 把两个名字都给上（v14 已加，镜像 `.formula` 的观感：
`--accent-soft` 底、`--accent` 边、等宽居中，`.fmod` 用左边线当角标分隔）。
**教训**：那行「需要自己补的 class」要当成待办读——`dv` 是 `extract_figures.py`
改名用的、可以无视，除此之外的每一个都是**没有样式**的类。

---

### A17 「深色代码块里的裸 pre 要浅色字」被写成了全局规则（v15.21 新增）

**症状**：`browser_check` 报 `pre.` 对比度 1.14。图件里一段代码几乎看不见，
而 `verify`、`typst` 全绿。

**根因**：`assets/figure.css` 里有一句全局的 `figure.dv pre{color:var(--code-ink)}`
（浅色字），本意是修 A7 那一族——深色代码块里没包 `<code>` 的裸 `pre` 仍是深色字。
但真实讲次的示意图里有一个**浅底**的裸 `pre`（`pipe-space-rolling`，容器
`.codewrap` 是浅色），于是浅字浅底。

**修法（两版）**：先是「默认 `inherit` + 已知深色容器补浅色」。第三讲真跑
（算法五第 12 讲）发现它还会盖掉纪要自己的规则：纪要写了
`.flip-card pre{color:var(--code-ink)}`（0,1,1），被 `figure.dv pre`（0,1,2）盖成深字。
最终改成**零特异性默认**：

```css
:where(figure.dv pre){color:inherit}      /* 任何纪要的类规则都优先 */
figure.dv .codewrap pre, … {color:var(--code-ink)}   /* 已知深色容器 */
```

漏掉的深色容器仍由对比度判据点名——这条判据的价值就在这里。

**教训**：为了修一类「深底深字」而加全局规则，会造出对称的「浅底浅字」。
**默认应该是继承**，例外逐个点名；点不全时要有判据兜底（对比度）。


### A18 `<svg>` 默认 `overflow:hidden`：换字体后文字末尾被裁掉（v15.25 新增）

**症状**：图件里的转移式显示成 `dp[u][1] += min(dp[v][0], dp[v][1` ——
末尾的 `])` 没了。`verify`、`typst` 全绿，几何判据也不响（它当时只比 svg 自己的框）。

**根因**：纪要的 SVG 按**它自己的字体**排版（`viewBox="0 0 380 172"`，文字刚好排满）。
成品换了字体栈，同一行宽出 8px；`<svg>` 的默认 `overflow:hidden` 把多出来的一截裁掉。

**修法**：

- `figure.dv svg{overflow:visible}` —— 图件卡片有内边距，几像素溢出落在 padding 里；
- 浏览器层判据改按**图件卡片**判（文字伸到卡片外才红）；
- `fig_preview` 的「压出父盒子」跳过 SVG 内部节点（矢量坐标不是布局盒子）。

**教训**：SVG 的 viewBox 是**设计尺寸**，不是**渲染尺寸**。字体一换，
「刚好排满」就变成「溢出被裁」——这类缺陷在静态 DOM 和 PDF 里都可能看不见
（PDF 用同一套字体，裁剪同样发生），只有截图或屏幕坐标能发现。


## B 类：会让成品不可用

### B0 改稿漏删 `</div>`，整张卡的代码被挤出卡片（v6 新增）

**症状**：`verify.py` 报「A2006 无代码块」，可页面上下翻一遍，
代码**就在那里**，离题卡只隔了几十像素。看起来像「代码没生成」，
于是会去查 `build.py`、查 `codes` 配置——全都正常。

**根因**：把一段 `<div class="fx">…</div>` 换成 `<table>…</table>` 时，
只换了开闭标签，把原来的 `</div>` 留在了 `</table>` 后面。于是：

```
<section class="mod" id="a2006">
  … <table class="cx-table">…</table></div>   ← 多余的 </div>
  … 代码块、板书图 …
</section>
```

浏览器与 `lxml` 都会**静默容忍**多余闭合标签：它把 `<section class="mod">`
提前关掉了，后面的代码块、`details.board` 全成了 `#part1` 的直接子节点。
DOM 里 `#a2006` 这个卡片的 `select('pre.code')` 自然是空的。

**判据（两层，都已进 `verify.py`）**：

1. **标签配平**：逐标签扫开闭，任何位置出现负数就报「提前闭合@行号」，
   结束时净差必须为 0。扫之前要先剥掉 `<script>` / `<style>`，
   否则字符串里的 `<div>` 会干扰计数。
2. **题卡内容齐全**：每道题的卡片内必须同时有 `.spec` / `pre.code` /
   `details.board`。这是 1 的**症状判据**——标签一乱它就红，而且直接
   点名是哪道题缺什么。

**反向验证**（本讲做过）：往产物里注入一个多余 `</div>`，两条同时变红：

```
✗ 标签配平 → ['div 提前闭合@944']
✗ 题卡内容齐全 → ['A2006 缺 code/board']
```

**教训**：凡是「改了块的结构」的编辑，都要重新跑一次 `verify.py`。
这类错误改一个字符就能引入，而任何只检查内容的判据都看不见它。

---

### B0b 单图板书被拆成「空心虚线框 + 图在下一页」（v6 新增）

**症状**：PDF 某一页整页只有一段代码，加一个**空心的虚线框**；
图跑到下一页开头。填充率 34%，但 `pdf_audit.py` 的稀疏判据
（`<20%` 且无图 且 `chars<200`）一条都不满足（那页 257 字），
于是报「通过 ✓」。

**根因**：`print.css` 里只有

```css
details.board.multi{break-inside:auto}   /* 本意：多图块可跨页 */
```

但同一份样式表更早处还有一条 `details.board{break-inside:auto}`。
单图块于是也继承了 `auto`，被允许拆分；而 `.board-img` 自己是
`break-inside:avoid`，结果就是**边框留在当前页、图整个跑到下一页**。

**修法**：把顺序反过来，先立默认再放开：

```css
details.board{break-inside:avoid !important}
details.board.multi{break-inside:auto !important}
```

**判据**：`pdf_audit.py` 新增「半空页」——`填充率 < 45%` 且该页不是
「大图整页」（图自身占高 < 45%），末页豁免。它不设 `chars` 下限，
因为正是 `chars<200` 放过了这一页。`iterate.py` 会把这一条单独提成
`! 半空页 [13]（34%）` 一行，不让它埋在 `[WARN]` 堆里。

**同源的第二个坑**：限高定得越大，单图块越容易放不下、整块下推，
前一页就越空。算法七第 10 讲实测同一份内容：160mm → 24 页 + 2 个半空页；
150mm → 22 页 + 0 个半空页；132mm → 22 页 + 0，但板书字已糊。
**可读性优先，别为了让 `pdf_audit` 那条软提醒闭嘴把图压小。**

---

### B0c `.chain` 打印时仍横排，文字溢出卡片（v6 新增）

**症状**：打印出来「Dyck 四段」的四张卡仍是一行排开，每张只剩 1/4 宽，
`段②` 的 `Cₖ₋₁` 被卡片下边框划掉。

**根因**：`base.css` 把 `.chain` 写成 grid，`print.css` 于是按 grid 改：

```css
.chain{grid-template-columns:1fr !important}   /* 对 flex 完全无效 */
```

而 `extra.css` 又把 `.chain` 覆盖成了 `display:flex;flex-wrap:wrap`。
`grid-template-columns` 作用在 flex 容器上**没有任何效果**，
这条规则静默失效，打印仍是横排。

**修法**：按**实际生效的布局**改，而不是按想象：

```css
@media print{
  .chain{display:flex !important;flex-direction:column !important;gap:4pt !important}
  .chain-step{flex:1 1 auto !important;width:100% !important}
  .chain-arr{display:none !important}   /* 竖排后箭头没意义 */
}
```

**教训**：跨文件覆盖布局时，先确认目标元素**当前是 grid 还是 flex**。
写一条对当前布局无效的属性，CSS 不报错、检查器也看不到，
只有渲染出来才发现。

---

### B0d PART 副标题被挤成竖排（v6 新增）

**症状**：PART 标题旁边那句副标题竖排成四行，每行一两个字。

**根因**：`.part-head` 是 `display:flex`，原本只为
「PART 徽标 + 一行标题 + 装饰条」三种子元素设计。本讲的副标题
`<p class="part-sub">` 直接作为第四个 flex 子项平铺，被挤进剩余空间的一小条。

**修法**：包一层 `.part-txt`（徽标一栏、文字块一栏）。`base.css` 现在
**两种结构都支持**——包了用两栏，没包则靠 `flex-wrap` +
`.part-head>.part-sub{flex:0 0 100%}` 让副标题独占第二行。

**判据**（`browser_check.py` 可加进 demos）：副标题宽度 > 页宽 60%、
高度 < 4 行。这是几何判据，比截图可靠。

---

### B0e `viewbox` 小写让 SVG 变形（v6 新增）

**症状**：图在窄屏上比例不对，右侧文字被裁掉。宽屏下看不出。

**根因**：纪要生成器把 SVG 属性序列化成全小写。SVG 是 XML 方言，
属性名**大小写敏感**，`viewbox` 直接被浏览器忽略——svg 上只剩
`width`/`height` 生效，叠加 CSS 的 `max-width:100%;height:auto`，
缩放比例就乱了。

**它有欺骗性**：属性**在** DOM 里（拼写不同），`verify.py` 查不到；
接触图也看不出，因为 `height` 还在，只是比例错。
算法七第 10 讲 18 个 figure 里 7 个中招（`catalan-models` 一个文件 5 处）。

**判据**：`browser_check.py` 第 3 组用**屏幕坐标**比对每个 `<text>` 与
`<svg>` 的边界（`r.left < sr.left - .5 || r.right > sr.right + .5`）。
不要用 `getBBox` + CTM，坐标变换容易算错。

**修法**：`extract_figures.py` 落盘时统一改写，并打印改了哪些：

```
修正了大小写写错的 SVG 属性（不改会让图变形，且不报错）：
  catalan-models（viewbox×5）
```

---

### B0f `@media` 外壳被摊平，桌面端布局塌成一条（v7 新增）

**症状**：5 步流程图的五张卡**竖着排成一条**、2×2 的卡片组变成单列。
窄屏（≤680px）下这个布局本来是**对的**——问题是桌面端也这样。

**根因**：`gen_figure_css.py` 早期用一条正则抠规则：

```python
re.finditer(r'([^{}]+)\{([^{}]*)\}', css)     # ← 只匹配「无嵌套」的块
```

它匹配不到 `@media (max-width:680px){ .flow{flex-direction:column} }`
这个整体（里面还有一对花括号），但**能匹配到它的内层规则**，于是内层被
当成顶层规则输出：

```css
@media (max-width:680px){ .flow{flex-direction:column} }
        ↓ 摊平
.flow{flex-direction:column}        /* 变成无条件生效 */
```

**为什么极难发现**：CSS 合法、浏览器照常渲染、`verify.py` 查不到、PDF 也不报错。
它不是「坏了」而是「响应式规则跑到了不该生效的宽度上」。

**判据**：输出里 `@media` 的条数应当等于输入里**命中 class 的** `@media` 规则条数。
更实用的办法是问浏览器实际布局：

```js
getComputedStyle(document.querySelector('.flow')).flexDirection   // 桌面端应为 'row'
getComputedStyle(document.querySelector('.sgrid')).gridTemplateColumns  // 应为两列
```

**修法**：解析时维护一个 `@media` 栈，只存条件本身（`(max-width:680px)`），
出栈规则时把外壳原样补回去。另外**存放时别存整段 `@media …`**，
否则拼回去会变成 `@media @media (…)`，浏览器整条忽略——这比摊平更隐蔽，
因为生成器报告里看不出任何异常。

---

### B0g 纯元素选择器逃出图件作用域，改掉了整页排版（v7 新增）

**症状**：某个讲次之后，`<h1>` 整体变小/变大、吸顶目录的每个链接变成 44px 高、
正文表格的 `padding` 突然被改、所有按钮被拉高。

**根因**：纪要的样式表里有一批**不带动词作用域的纯元素选择器**——
`h1{font-size:…}`、`nav a{min-height:44px!important}`、`th,td{padding:…!important}`、
`button,summary,[role="button"]{min-width:44px}`、`*{box-sizing:…}`。
它们是纪要**整页**的排版规则，被原样搬进 `figure.css` 之后自然作用到成品全页。

**判据**：图件样式表里的**每一条**规则，选择器要么含 `.类` / `#id`，
要么必须以 `figure.dv ` 开头。

```python
def needs_scope(sel):
    # 按逗号切开后，每一段都不含 . 或 # 才需要收窄
    return not any(re.search(r'[.#]', part) for part in sel.split(','))
```

**注意 `[role="button"]`、`nav[data-scrollable]` 这类属性选择器同样没有作用域**，
不能因为「里面有 `[`」就放过——第一版就是这么错的，`button, summary, [role="button"]`
那条漏了，页面所有按钮被拉高 44px。

**修法**：需要收窄的加前缀，**不要直接丢掉**——图件内部的 `pre` / `figcaption` /
`svg` 还要靠这些规则渲染。

---

### B0h JS 动态创建的 class 被裁掉，整块没有样式（v7 新增）

**症状**：网格 Demo 的 25 个格子全部没有边框、没有尺寸、没有颜色；
但生成器报告「figure 用到 85 个 class，纪要已有样式 84 个」，几乎满分。

**根因**：裁剪器靠扫描 `.build/svg/*.html` 里静态的 `class="…"` 收集类名。
而格子是脚本生成的：

```js
var d = document.createElement('div');
d.className = 'cell';          // ← 静态 HTML 里一个 .cell 都没有
d.classList.add('start','fixed');
```

于是 `.cell` / `.cell.start` / `.cell.obs` / `.cell.end` / `.cell.fixed`
整族被判定为「figure 没用到」并丢弃。

**判据**：收类名时同时扫 `<script>`：

```python
for m in re.findall(r"className\s*=\s*'([^']+)'", script_text):
    cls.update(m.split())
for m in re.findall(r'classList\.(?:add|toggle)\(([^)]*)\)', script_text):
    cls.update(re.findall(r"'([\w-]+)'", m))
```

**教训**：「figure 用到了哪些类」不能只看静态 DOM。凡是 `createElement` +
`className` / `classList` 的写法，类名都只存在于脚本里。
这也是 A9 的另一面：**生成器的统计口径不等于页面的实际渲染**。

---

### B0i 两张竖版板书挤在一个 `.multi` 里，中间留空心虚线框（v7 新增）

**症状**：PDF 某页一段代码之后跟着一个**空心的虚线框**，图在下一页；
该页填充率 43%，`pdf_audit` 判「半空页」。

**根因**：两张板书（1240×1715 与 1240×1733）塞进同一个
`<details class="board multi">`。`.multi` 在打印时是 `break-inside:auto`
（本意是「多图块允许跨页」），于是浏览器把图块拆开：边框画在当前页、
第二张图推到下一页——留下空框。

**修法**：**不要给两张竖版板书共用一个 `.multi`**，拆成两个独立的
`<details class="board">`（每块一张图），各自走 `break-inside:avoid`，
谁都不会被劈开，也就不会有空框。

```html
<details class="board">
  <summary>课堂板书 · 第 1 页（点击展开）</summary>
  <div class="board-body">{{IMG_A}}</div>
</details>
<details class="board">
  <summary>课堂板书 · 第 2 页（点击展开）</summary>
  <div class="board-body">{{IMG_B}}</div>
</details>
```

**取舍**：`.multi` 只在「一页放得下两张」时才划算；两张竖版图合计超过
可用高度时，拆开永远更稳。本讲拆开 + 限高 140mm 后，21 页 / 1 个半空页
变成 20 页 / 0 个半空页。

---

### B1 表格某一列被挤成一字一行，页数虚高（v5 新增）

**症状**：14 页的文档忽然变成 20 页，可**每页填充率都在 78% 以上**，
「稀疏页」判据（填充率 < 20%）一条都抓不到。

**根因**：五题对照表最后一列「识别信号」是唯一的长文本列。`table-layout:fixed`
按等分给列宽，那一列只剩约 60px，中文被压成**一字一行**，行高翻三倍，整表跨页。

**判据**：`pdf_audit.py` 新增 `--max-img-frac`（默认 45%）盯的是**图**；
表格这类问题要看**页数**——同样的内容页数突然变多，就是有块被撑开了。

**修法（两个都别做错）**：

- ❌ 不要给所有列写死百分比宽度——会把 `dp[u][1] += min(...)` 这类长代码列压得更惨；
- ✅ 只给**真正需要宽的那一列**加 `min-width`，其余交给自动布局：

```css
@media print{
  .cx-table{font-size:8.2pt !important}
  .cx-table th:nth-child(5),.cx-table td:nth-child(5){min-width:120pt}
}
```

实测：16 页（等分列宽，末列一字一行）→ 20 页（`table-layout:fixed` + 百分比）
→ **14 页**（只给末列 min-width），填充率 78%～94%。

**顺带一条**：`pdf_audit.py` 现在会点名「单张板书图占页高 > 45%」的页。
本次 8 张竖版板书每张占 37.6%，是**健康值**；调到 30% 就会把全部 6 页都报出来——
说明这个阈值适合用来**发现退化**，不适合当硬指标。

---

### B2 一页只剩一个标题 + 一张图（v5 新增）

**症状**：`代码实现` 标题孤零零留在页顶，整段代码在下一页。

**根因**：`.code-wrap` 有 `break-inside:avoid`，一块 31 行的代码放不进本页剩余空间，
整块下推；而标题的 `break-after:avoid` 只保证「标题不和它后面的块分开」，
**标题被一起推走也行**，于是本页只剩标题。

**判据**：`pdf_audit.py` 的填充率表。本次出现过 59%、57%、57%、32% 四页，
其中 32% 那页只有标题 + 一句提示。

**修法**：长代码块（> 28 行）加 `.long` 类并 `break-inside:auto`，
让它在页边界自由断开；`orphans/widows: 3` 保证不会只断出一两行。

```css
.code-wrap.long{break-inside:auto}
.code-wrap.long{orphans:3;widows:3}
```

---

### B3 `<details>` 里的 `loading="lazy"` 永远不加载

折叠区的图在视口外且被 `display` 掉，懒加载不触发，
`naturalWidth` 一直是 0 → PDF 整块空白。

**已修**：`build.py` 生成 `img` 时不写 `loading` 属性。

### B4 无头浏览器没 resize，`innerWidth = 0`

**症状**：所有 `getBoundingClientRect()` 返回 0，
误判「SVG 全挂了 / 图片全 0」。

**判据**：任何几何检查前先 `browser_resize(1280, 900)`，
并打印 `innerWidth` 确认非 0。

### B5 长代码块挤出的半空页

**症状**：19 页里有一页只有一段提示文字（填充率 3%）。

**根因**：代码块 `break-inside: avoid`，65 行的块放不进剩余空间就整块下推。

**判据**：导出后统计每页 `fill = (bottom-top)/height`，
低于 20% 的页要能解释（只能是「大图不跨页」这类主动取舍）。

**已修**：`cpp_code()` 对 > 28 行的块加 `.long`，打印时 `break-inside: auto`。

### B6 一页只剩一行「课堂板书」（v3 新增）

**症状**：18 页里有 1 页只有 `课堂板书 · 知识纲要（点击收起）` 一行，下一整页是图。

**根因**：知识纲要有两张图，塞在同一个 `<details class="board">` 里。
`@media print` 给 `details.board` 设了 `break-inside: avoid`，而两块图合计 262mm
放不进当前页剩余空间，浏览器只好把「摘要」留在原页、图整块下推。

**判据**：导出后跑 `pdf_audit.py`，看有没有「填充率 < 20%、无图、字数 < 200」的页。

**已修**：多图块单独加 `.multi`，打印时放开跨页；单图块仍保持 `avoid`
（否则会出现「摘要留页底、图跑下一页」的倒挂）。同时给摘要加 `break-after:avoid`。

**同族问题**（一次改掉，别等下一讲）：

| 现象 | 补丁 |
| --- | --- |
| 三张 `.oc` 卡片被页边界劈成两半 | `.outline-cards{break-inside:avoid}` |
| `.notes/.pcards/.chain` 半截在上一页 | 同上，卡片组统一 `avoid` |
| `MOD 3-9 · 小结` 标题孤零零留在页底 | `.mod-no,.mod>h3{break-after:avoid}` |

---

### B7 Demo 点数字没反应（v3 新增）

**症状**：吃奶酪试算器里点圆圈上的数字，路线不动；点圆环边缘才有效。

**根因**：纪要脚本先 `appendChild(circle)`、再 `appendChild(text)`，
文字后加、压在上面，`click` 监听却绑在 circle 上。SVG 的 `<text>` 默认是
`pointer-events: auto`，把点击全吃掉了。

**已修**：生成文字时加 `t.style.pointerEvents = 'none'`。

**验证方式**（别只点圆环）：取 `<text>` 的 `getBoundingClientRect()` 中心去
`page.mouse.click(x, y)`，再看读数有没有变。用 `dispatchEvent` 派发是**测不出来的**——
它绕过了命中测试，正好漏掉这个 bug。

---

### B8 卡片组被页边界劈开（v4 新增）

**症状**：`.sum-grid` 的对照卡上半截在上一页，下半截在下一页，中间断在「转移」那一行。

**根因**：`.sum-card` 没设 `break-inside`。上一版只给容器 `.sum-grid` 加了
`avoid`，容器整体挪不动时，浏览器照样从卡片中间切。

**已修**：`figure.css` 的 `@media print` 里同时约束容器与单元：

```css
.sum-grid{gap:5pt !important}
.sum-card{break-inside:avoid !important}
```

**通用判据**：网格容器加了 `break-inside:avoid`，**它的直接子元素也要加**，
否则只是「尽量整块挪，挪不动就切」。

---

### B9 「节级」板书图被静默丢掉：`verify` 报「板书图 5（typ 启用 6）」（v14 新增）

**症状**：`scaffold.py` 生成的骨架，`build` 不报错、学生也看不出，但 `verify.py`
报「板书图 5（typ 启用 6）」——少的那张是知识纲要的整页板书（`知识纲要.png`）。

**根因**：typ 里的图分两类键：题目图（`A1234`）与**小节图**（`section:知识纲要`）。
题目图由 `question_card()` 渲染；小节图只有 `generic_section()` 会画。
而「知识纲要」这个 PART 里既有题目又有小节图 → 走的是 `question_card` 分支，
小节图**没有任何分支去画它**。

更麻烦的是「孤儿图」判据也帮不上：它按「配置键有没有被算作已用」统计，
而 `section:*` 一律被算作已用——所以这条永远不会报。图就这么静默没了。

**判据**：**按页面里真实出现的占位符**算，而不是按配置键：

```python
emitted = set(re.findall(r'<!--__(IMG_\d+)__-->', '\n'.join(chunks)))
orphan = [k for k in all_img_keys if k not in emitted]
```

有孤儿就放进「图解（待归位）」PART（`build.py` 会内联，页面上有 TODO 提醒人搬），
并把「PART 有题目时也要渲染小节图」这一支补上。

**教训**：配置里有 ≠ 页面里有。凡是「清单对不对」的判据，都要落到**输出物**上。

---

## C 类：看起来对但其实没验

### C1 校验判据写死了一次性数字

v1 的 SKILL.md 写：

```
len(soup.select('section.part'))   # 5
len(soup.select('.qid'))           # 5
len(soup.select('pre.code'))       # 6
len(soup.select('figure.dv'))      # 10
```

本讲实际是 `5 / 4 / 7 / 8`。数字全错，但脚本照样「跑完了」——
没有任何一项在真正验证。

**判据**：期望值只能来自 typ 或产物自身。`verify.py` 现在把
`parts`、`questions`、`images`、`codes` 全部从 `typ_skeleton.parse()` 取。

### C2 校验器没红过

一个从没失败过的检查，等于没检查。

**判据**：改一个字符（`dis[v]=dis[u]+w` → `+w+1`），
确认 `verify` 变红并打出 diff。红过再交付。

### C3 `verify` 说「可交互 figure 0 个」，其实有三个（v3 新增）

**症状**：Demo 明明能点，校验器给了一条 `!` 提醒。

**根因**：`verify.py` 判「是不是交互件」用的是 v1 的选择器
（`.demo-shell` / `input[type=range]` / `.cv-tab`）。本讲的交互件外壳是
「深色操作台 `.console` + `button.cbtn`」，一个都不匹配——于是判 0。

这类假警报比漏报更坏：它教人忽略提醒。

**已修**：选择器扩成 `.demo-shell, .console, button.cbtn, button.cv-tab,
input[type=range], [data-visual-type*="Demo"]`。

**顺带补的一条硬判据**：`id` 无重复。拼两段纪要的 figure 时最容易复制出
重复 id（`boBits` 出现两次），浏览器只认第一个，脚本绑到错节点，
页面看起来完全正常。

---

### C4 题名手抄丢半截，题号却是对的（v4 新增）

**症状**：`A0949` 的题卡标题写成「多米诺」，typ 里是「多米诺骨牌」；更常见的是
复制上一讲的卡片时忘了改标题。

**为什么危险**：题号是对的，`verify` 旧版只比对题号序列，一路绿灯。

**已修**：`verify.py` 现在逐字比对 `.qtitle` 与 `info['questions']` 的题名，
不一致时打印 `A0949: '多米诺' ≠ '多米诺骨牌'`。反向测试已确认会红。

---

### C5 新写的判据自己先骗过了自己（v5 新增）

**教训**：给「CSS 变量自引用」写判据时，连踩三次，每次都是判据本身有 bug，
而**被测的产物一直没变**：

| 写出来的判据 | 怎么骗过去 | 症状 |
| --- | --- | --- |
| `props = {}; props.setdefault(name, value)` | `:root` 里已有同名合法定义，先到先得，自引用那条被丢掉 | 真实坏文件判绿 |
| 正则直接扫 `<style>` 全文 | **注释里**那句「不要写 `--amber-soft: var(--amber-soft)`」被判成自引用 | 正确文件判红 |
| 回归脚本多个用例共用一个临时文件 | 后一个用例覆盖前一个，只测到最后一条 | 「跑完了」但三条里两条没测 |

**三条通用判据**：

1. **扫源码之前先摘注释**（`strip_css_noise`：去 `/*…*/`、去引号内内容）。
   否则判据会去判它自己的文档——这次就是被自己写的那段说明判红的。
2. **收集定义要逐条，不按名去重**。同名变量在 `:root` 与组件层各写一次是常态，
   真正出问题的往往正是后面那条。
3. **反向测试必须用独立文件**，且要有一个**反例**（故意写对，确认判绿）。
   只有「坏文件变红」会漏掉「好文件也变红」这种过度敏感的新判据。

**判据**：新判据交付前跑 `scripts/regress.py <产物.html> --typ 课堂笔记.typ`。
它把产物故意改坏六次（代码逐字 / 题名 / 变量自引用 / 孤儿变量 /
图件公共类无样式 / typ 双星），最后一行是**好文件必须判绿**。
每行结果依次应为 `红 / 红 / 红 / 红 / 红 / 提醒 / 绿`。

它内置了两条防呆，都是本讲踩出来的：**每个用例一个独立文件**（共用文件会让
后一个覆盖前一个，最后只测到一条），以及**每个用例先断言替换真的生效**
（否则「改坏没生效」和「判据没红」在输出上完全一样）。

**再加一条：跨讲次跑。** 同一份 `regress.py` 在算法七第 11 讲上七项全对，
换到第 12 讲，「代码逐字」那一格立刻假绿——因为第 12 讲的第一个 `pre.code`
在 `#m32`（知识纲要的示意代码），而 `verify.py` 只比对题卡里的代码块。
改坏了不该管的地方，判据当然不红。**同一份测试在三讲上跑，比在一讲上跑十遍有用**；
而「换一讲就假绿」正是 C1「判据写死了一次性假设」的另一种形态。

---

### C6 判据的覆盖面比被测对象的写法窄，于是稳定报一个偏小的数（v7 新增）

**症状**：`verify.py` 打出两句都带 ✓ 的话，而两句都不对——

```
Demo 脚本引用的 1 个 id 全部存在          ✓     ← 实际有 6 个绑定
可交互 figure 1 个                       ✓     ← 实际有 2 个
```

**根因**：两处判据都只认一种写法，而被测页面用了另一种：

| 判据 | 只认 | 本讲实际写法 |
| --- | --- | --- |
| id 引用 | `getElementById('x')` | 脚本用包装函数 `$id('x')`（内部才调 `getElementById`） |
| 交互件 | `input, button, .demo-shell, .console` | 点格子 `.cell`、可点表格 `td[data-i]`——都没有 `input`/`button` |

**为什么最危险**：**偏小的数看起来总是「通过」**。它不会红，不会提醒，
只会安静地少查几项。校验器一旦进入这个状态，越用越没有安全感。

**判据**：任何「抽取 X 的引用」的判据，都要问一句——
**被测代码还有没有别的等价写法能绕开我的正则？** 常见绕法：

```python
# 短包装函数
r"\$id\(['\"]([\w-]+)['\"]\)"
# 变量间接
r"querySelector\(['\"]#([\w-]+)['\"]\)"
# 数据属性驱动（可点的不是按钮）
'[data-visual-type*="交互"], [data-visual-type*="填表"], td[data-i], .cell'
```

**交叉验证**：把判据数出来的**具体名字**打出来（`['gp','gclear','gans','st','stnote']`），
不要只打个数。个数对不上时，名单能一眼看出漏了哪一族。

---

### C7 包装函数换了个名字，同一条判据又只剩 1 个（v9 新增）

**症状**：算法四第 11 讲，`verify.py` 打出

```
Demo 脚本引用的 1 个 id 全部存在              ✓     ← 实际有 31 个绑定
```

**根因**：C6 修的是「多收一种写法」——把 `$id('x')` 加进正则。但本讲的脚本
用的是**另一个名字**：

```js
function el(id){return document.getElementById(id);}
…
el('sdChips'); el('lbStep'); el('imNext');   // 30 处
```

硬编码 `$id` 只是堵住了一个名字，换个讲次、换个命名习惯，判据又退回「只查了 1 个」。
**这比没修更危险**：C6 修完之后，人已经相信这条判据了。

**修法（两条判据、一个生成器都要）**：不要猜名字，**先认定义、再收调用**：

```python
wrappers = set(re.findall(
    r'function\s+(\w+)\s*\([^)]*\)\s*\{\s*return\s+document\.getElementById',
    scripts))
for w in wrappers:
    want |= set(re.findall(r'\b%s\([\'\"]([\w-]+)[\'\"]\)' % re.escape(w), scripts))
```

同一条逻辑在 `verify.py`（核对 id 存在）、`extract_figures.py`（补 figure 的
`id` 属性）里都要有。**`extract_figures.py` 漏了它的后果更重**：脚本要的 30 个
id 一个都收不到 → figure 上的 `id` 不会被补 → 三个 Demo 全死，而它还会
报告「脚本引用的 0 个 id 全部有归属 ✓」——**空集永远满足「全部存在」**。

**判据**：凡是「抽取 X 的引用」，都要用**定义处**推名字，而不是枚举名字。
任何 `want` 为空却判绿的判据，先问一句「真的是 0 吗」。

---

### C8 代码标记前面多一个中文标签，AC 代码被讲解片段顶掉（v9 新增）

**症状**：`verify.py` 的「代码逐字」这一层**判绿**，页面上代码块也在，
但 A0914 显示的是一段 5 行的转移式子，不是 AC 代码。

**根因**：`typ_skeleton.py` 的标记正则是

```python
CODE_MARK = re.compile(r'^// >>> oiAssist:note:code:(\S+)\s*$')
```

只认「行首紧跟 `oiAssist`」。而老师（或助手）会写成
`// >>> 搜索写法 oiAssist:note:code:A0612`、`// >>> 回溯写法oiAssist:note:code:A0618`
（连空格都可能没有）。这类块被当成**无标记**代码，于是：

1. 它按 `cur_q` 落到同一题号上，**覆盖掉**前面那块真正的 AC 代码；
2. 更隐蔽的是反过来——A0914 的 AC 代码标在 `oiAssist:note:code:A0618`
   （老师复制时没改题号），而正文里那段 5 行片段用 `cur_q` 落到 `A0914` 上。
   两者都不报错。

**修法**：

```python
CODE_MARK = re.compile(r'^// >>>\s*.*?oiAssist:note:code:(\S+)\s*$')
# 并且：标记块优先，无标记块不许覆盖已有标记
if pending_code_name:  marked.add(name); codes[name] = text
elif name not in marked: codes[name] = text
```

**判据**：解析器不要假设「标记行一定以标记开头」。凡是 `^// >>> X` 这类
**前缀里可能夹人写的标签**的语法，正则都要允许中间有任意内容。

**顺带**：题目代码标记写错题号（`A0914` 的代码标成 `A0618`）时，
「代码逐字」会拿错题号的代码去比——它比的是**同一题号**的两份，所以不红。
发现它的方式只有一条：**看页面上那段代码是不是这题的**。

---

### C9 非题目的二级标题被当成题目，凭空造出缺口（v9 新增）

**症状**：`verify.py` 报「题号顺序 ['内容提要','图解',…] ≠ typ 五题」，
`gen_plan.py` 报「内容提要 缺题面卡」「图解 缺题面卡」。

**根因**：`typ_skeleton.py` 把所有 `== xxx` 都当题目：

```python
m2 = H2.match(line)          # ^==\s+(\S+)\s*(.*)$
qid, qname = m2.group(1), m2.group(2).strip()
questions.append((qid, qname, cur_part))
```

而 typ 里 `== 内容提要`、`== 图解`、`== 知识点1` 都是**小节**，不是题。
这不是「多几条提醒」，而是让判据指向不存在的对象：`verify` 要求页面出现
`.qid` 为「内容提要」的题卡，`gen_spec` 被要求生成「内容提要.md」。

**修法**：题号有明确形状（`A0610` / `T0398` / `CF1000A`），拿它判：

```python
QID = re.compile(r'[A-Za-z]+\d{3,4}[A-Za-z0-9]*')
if mq := QID.search(qid):
    …题…  # 顺便把「【拓展】A1424 货车运输」的前缀剥掉
else:
    cur_q = None; sections.append((qid, cur_part))   # 且必须重置 cur_q
```

`cur_q = None` 这一句不能省——否则 `== 图解` 下面的 4 张图会算进上一题。

**判据**：解析器里任何「把标题当实体」的地方，都要问一句
**这个标题可能是别的东西吗**。标题是**人的写法**，不是**数据格式**。

---

### C10 判据的「前提」没跟着产物走，regress 自己先红（v9 新增）

**症状**：`regress.py` 报「与预期不符：['图件代码块 code 未还原']」，
而产物完全正常。

**根因**：`verify.py` 第 5e 组的前提是「图件里真有 `pre > code`」——
纪要用裸 `<pre>` 装代码时这条判据按设计就不该触发。但 `regress.py` 无条件
把这一格加进用例矩阵，于是**改了、但判据本来就该不红**，regress 判定失败。

修的时候还踩了一次：改成 `re.search(r'<figure[^>]*class="dv".*?<pre><code', html, re.S)`
——`.*?` 跨了全文，匹配到**正文**那些 AC 代码块（`<pre class="code"><code>`），
这一格照样加进来、照样假红。必须按 DOM 取：

```python
has_pre_code = bool(BeautifulSoup(html, 'lxml').select('figure.dv pre > code'))
```

**教训**：`regress.py` 里每加一格，都要和 `verify.py` 里那条判据**同一套前提**。
「改了没红」有两种可能——判据不够敏感，或者**判据本来就不该管这个**。
第二种在 regress 里的表现和第一种一模一样。

---

### C11 同一条判据写了两份，修好一处、另一处继续「绿」下去（v9 新增）

**症状**：跨三次修同一个问题，每次都以为修完了。

| 轮次 | 发现 | 修了什么 | 漏了什么 |
| --- | --- | --- | --- |
| 1 | `verify` 说「引用的 1 个 id 全部存在」，实际 6 个 | `verify.py` 补收 `$id('x')` | `extract_figures.py` 里同一条规则 |
| 2 | 下一讲改用 `el('x')`，`verify` 又只剩 1 个 | `verify.py` 改成「从定义处推名字」 | 还是漏 `extract_figures.py` |
| 3 | `extract_figures` 报「**0 个** id 全部有归属 ✓」，三个 Demo 全死 | 两个脚本都改 | — |

**根因**：「从纪要脚本里抽 DOM id 引用」这段逻辑在 `verify.py` 与
`extract_figures.py` 里**各写了一份**。修正只能命中被改的那一份，
另一份继续输出「全部存在」（因为空集恒满足）。

**它的欺骗性极强**：`extract_figures.py` 打印的是
`脚本引用的 0 个 id 全部有归属 ✓` —— 一个 ✓、一个看起来正确的数字，
而实际含义是「我一个都没抽到」。**空集使一切「全部满足 X」的判据恒真。**

**修法**：抽成 `scripts/jsrefs.py`，两个脚本都 import。
并且**`want` 为空时不能判绿**：

```python
if not want:
    print('! 脚本里一个 id 引用都没抽到——要么纪要真的没用 JS，要么抽取规则失效了')
    return 1
```

**判据（可推广的两条）**：

1. **判据只能有一份实现。** 同一段抽取/校验逻辑出现在两个文件里，
   下一次修正必然漏一个。发现重复就抽模块，别「先复制过去以后再说」。
2. **任何「全部满足」的判据，都要单独处理「集合为空」**。
   空集恒真——它是最容易产出假绿的一种输入。同类：`all(...)`、`not any(...)`、
   `sorted(...)` 后直接 `need(not missing, ...)`。

---

### C12 反向测试的用例没跟着修复更新，于是它在空转（v9 新增）

**症状**：想给新增的 `selftest.py` 做反向测试，用例是「把代码标记写成
`// >>> 要点片段 oiAssist:note:code:A0618`」（复刻 C8 的原始形态）。
结果**判据不红，用例空转**——因为 C8 早就修好了，解析器现在认得出那种写法。

**为什么容易犯**：用例是照着**当时的 bug 描述**写的，而不是照着
**当前代码的真实失效面**写的。bug 修掉之后，描述还留在文档里，
照着它写用例就必然空转。

**怎么改对**：问一句「**现在**还有什么情况会让这条判据红？」
C8 修好之后仍然存在的失效面是：某题压根没导出代码（老师漏点「加入笔记」），
正文里那段三五行的转移式子按 `cur_q` 落到该题号上、被当成 AC 代码。
用例改成这个才有效。

**判据**：反向测试跑完，**必须确认那个用例真的让判据红了**——
和 `regress.py` 自己文档里那条「先断言替换真的生效」是同一件事，
只不过这里的「替换生效」升级成了「**该红的红了**」。
一个恒绿的用例比没有用例更糟：它会被当成「这条判据验过了」。

---

### C13 判据全过却「红了」：Windows 控制台 GBK 把 `print('✓')` 带崩（v11 新增）

**症状**：

```
  File "scripts/verify.py", line 60, in need
    print('  %-40s %s' % (msg, '\u2713' if cond else '\u2717'))
UnicodeEncodeError: 'gbk' codec can't encode character '\u2713'
→ 退出码 1
```

**为什么危险**：`verify.py` 是**跑完全部判据之后**才汇总打印的，
所以崩在最后一行时，**所有判据其实都通过了**。但退出码是 1，
`iterate.py` 的 `ok = r.returncode == 0` 判它失败、按「失败即停」直接停住。
人看到「✗ verify」，第一反应是去翻产物找问题——而产物是对的。

**一句话**：判据假红比判据漏报更费时间，因为它**指向了错误的方向**。
本讲实测踩了三次（`extract_figures` / `gen_spec` / `verify` 各一次），
每次都要重读一遍堆栈才想起是编码。

**根因**：Windows 控制台与管道默认是 cp936（GBK），`✓ ✗ → ≥ ×` 与中文
都在它的可编码范围之外。Python 3.13 在 Windows 上对管道仍按 locale 走。

**已修**：新增 `scripts/_console.py`，所有可执行脚本入口调一次
`_console.utf8()`（`sys.stdout.reconfigure(encoding='utf-8', errors='replace')`
+ 给子进程设 `PYTHONIOENCODING`）。`errors='replace'` 是刻意的：宁可把个别
装饰字符打成 `?`，也不要为一个字符让整条判据失败。

**判据**（反向测试，不设环境变量直接跑）：

```bash
python scripts/verify.py <产物.html> --typ 课堂笔记.typ   # 应打印 ✓ 且退出码 0
```

**同一族的判断**：凡是「退出码承载结论」的工具，**输出通道本身也会失败**。
要么把输出通道做成不可失败（本修法），要么把结论从退出码改成结构化文件
（判据结果写 JSON，再由人读）。混着用最危险：结论在退出码、噪声在 stdout。

---

### C14 判据的前提没跟着产物走（第二例）：公共类与匿名包装函数（v11 新增）

`C10` 讲的是「前提没跟着产物走」，本讲同一个病又犯了两次，两次都长得像
「判据坏了」，其实是**判据的适用范围比这一讲的实际写法窄**：

| 判据 | 第一版怎么写的 | 本讲为什么空转 | 现在 |
| --- | --- | --- | --- |
| `regress.py` 的「图件公共类无样式」 | 无条件删 `.fx{…}` 主规则，期望 `verify` 变红 | 本讲图件用的是 `.layers/.duo/.derive`，**一个 `.fx` 都没有**；删掉一条没人用的规则，`verify` 本来就不该红 | 先用 bs4 取 `figure.dv *` 的 class，只有 `.fx/.console/.dcard` 真被用到才加这一格 |
| `jsrefs.py` 抽「脚本引用了哪些 id」 | 认 `document.getElementById('x')`、`querySelector('#x')`、`function F(...){return document.getElementById}` | 纪要用的是 **`var $=function(id){return document.getElementById(id)};`**——匿名函数赋值给 `$`，既不匹配 `function F`，`$` 也不是 `\w`，于是抓到 **0 个**，还打印「引用的 0 个 id 全部有归属 ✓」 | 再收 `(var|let|const) NAME = function(id){return document.getElementById…}` 与箭头函数版；名字含 `$` 时用 `(?<![\w$])` 而不是 `\b` |

**两次的共同点**：**空集永远满足「全部存在」**（C7 已经记过一次）。
所以现在的写法是：抽到的集合为空时**不判绿**，改为告警并列出「我一个都没抽到」。

**判据**：新增/修改任何「全称」判据（∀ x ∈ S，P(x)）时，
必须回答两个问题：**S 会为空吗？**（空集判绿 = 假绿）、
**S 的成员写法只有我想到的这一种吗？**（写法换一个 = 空集）。

---

### C15 「点完一圈再比」被末尾那个重置按钮骗过（v13 新增）

**症状**：算法六第 11 讲，`gen_demos.py` 生成的「控件触发后有反应」一条，
把**滚动数组演示**和**多米诺骨牌演示**双双判红（`点了没反应（事件未绑定？）`），
而人手点一遍两个 Demo 都好好的。

**根因**：判据是「记下 `f.innerText` → 依次点每个按钮 → 再比一次」。
这两个 Demo 的**最后一个按钮都是「重置」**：

```
正序枚举 → 逆序枚举 → 单步 → 自动播放 → 重置     ← 点完回到初始态
骨牌 1/2/3/4 → 重置样例                          ← 点完回到初始态
```

一圈点下来文本正好回到起点，于是「有反应」被判成「没反应」。

**修法**（`assets/demos_template.py`）：**每次点击前后各比一次**，只要有一次变化
就算有反应；顺便把「第几个控件触发的」写进说明，红了就知道从哪查。

**教训**：凡是「前后对比」型判据，都要先问「有没有可能被复原」。
重置 / 撤销 / 暂停这类按钮，天然会把前后状态抹平。

---

### C16 预检比被测对象更严：手写 `.spec` 的讲次被 `iterate` 直接拦下（v13 新增）

**症状**：算法六第 11 讲（周六 1720 班）跑 `iterate.py`，一上来就
`! 缺题面卡 ['A1760','A1761','A0949','A1528'] → exit 1`；可 `build.py` 单独跑
一切正常，产物里 4 张题卡的 `.spec` 全都在——它们是**手写**的。

**根因**：预检写的是 `gaps = [q for q in 题号 if q not in 已有 spec]`，要求**每个题号**
都有 `.build/spec/<题号>.spec.html`；而 `build.py` 只在段文件里出现
`<!--__SPEC_A1760__-->` 占位符时才需要这个文件。SKILL.md 第 4 步明确允许整块手写
`.spec`（`gen_spec.py` 拒绝写盘时就走这条：照 `.spec.html` 的结构手写四行），
这类讲次一个占位符都没有。

**修法**（`iterate.py`，v13）：预检只查**被占位符引用到的**题号——
和 `build.py` 用同一套前提：

```python
refs = set(re.findall(r'<!--__SPEC_([A-Za-z]+\d{3,4})__-->', 每个 part 文件))
gaps = [q for q, _, _ in _questions(root) if q in refs and q not in _specs(bdir)]
```

反向测试：把某张 `.spec.html` 临时改名藏起来 → 立刻报缺并停（exit 1）；
恢复后全绿。说明放宽之后它仍然管用，不是「把判据删掉了」。

**教训**：「提前报错」的预检必须和**真正的消费者**用同一套前提。
预检比 build 更严，会把整轮迭代挡在正确产物外面，而症状是「跑不起来」——
很容易被误判成产物坏了。凡是「提前检查」，都要回头问一句：
**它要求的东西，后面的步骤真的需要吗？**

---

### C17 机器判据全绿，页面上还挂着 15 处 TODO：字面 TODO 没有类名（v14 新增）

**症状**：`scaffold.py` 生成的骨架，`verify.py` 只报「TODO 1 处」，
但把页面打开，首屏写着「ALGO NOTE · 算法六 · **TODO 主题**」，
每个 PART 的副标题、每个题号旁的标签、meta-bar 的时间全都是 `TODO …`——
一数 **15 处**。

**根因**：`verify.py` 的「无残留 TODO」判据按**类名** `.todo` 找
（`<p class="todo">TODO 题意：…</p>`，有黄底）。而 `scaffold` 在
kicker / `part-sub` / `qtag` / meta-bar / 页脚里留的是**纯文本** `TODO …`，
没有类名——判据永远报绿。

**修法**（v14）：`verify.py` 新增「正文无字面 TODO」——只看**文本节点**，
跳过 `.todo` / `<style>` / `<script>`，所以人写的正文里出现「TODO」两个字
仍不会误伤。同时把能推的都推掉：kicker 的主题（typ 标题去掉「第N讲」）、
meta 的时间（typ `date:`）、TOC 首项（第一个 PART 名）、页脚（typ
`author:` / `date:`）、题面卡的「任务」行（typ 的 `*目的*：…`）。

**教训**：判据要按**用户看到的东西**写，不是按生成器的标记写。
「TODO 有黄底」是生成器的实现细节，学生会看到的是那行字。

---

### C18 同一个名字，两种拆法：`splitext('A1.spec.html')[0]` 得到 `'A1.spec'`（v14 新增）

**症状**：`gen_brief.py` 的「缺口」一节报**5 张题面卡全缺**，而
`.build/spec/` 里明明躺着 5 个 `.spec.html`。

**根因**：`os.path.splitext('A1820.spec.html')[0]` 只剥**最后一个**扩展名，
得到 `'A1820.spec'`；拿它去和题号 `'A1820'` 比，永远不等。
同一个仓库里 `iterate.py` 的 `_specs()` 用的是 `.split('.')[0]`——**两种拆法并存**。

**判据**：凡是「文件名 → 题号」的换算，全仓库只用一种写法；
`gen_brief.py` 已改成 `.split('.')[0]`，并在代码里写明理由。

**教训**：`splitext` 听起来像「去掉扩展名」，实际是「去掉**最后一段**扩展名」。
带两段后缀（`X.spec.html` / `X.intro.md`）的命名一多，这个差别就会咬人。

---

### C19 `//` 注释与 `===` 小标题被排进 PART 正文（v14 新增）

**症状**：「知识纲要」这一节的开头是一整行 typ 源码——
`// >>> oiAssist:note:section-image:知识纲要 #image("img/知识纲要.png", width: 95%) // <<< …`；
PART 副标题也是它被截断的前半句；节内的小标题被排成 `<p>=== 容斥原理：…</p>`。

**根因**：`typst_html.parse_sections()` 只认 `=` / `==` 两级标题，`=== 名称` 落进正文；
并且它没有跳过 `//` 注释行与 `#image(...)` 行——而 `= 知识纲要` 底下恰好两样都有
（oiAssist 的图片标记块）。`parse_lesson()`（题目卡那条路）不受影响。

**为什么没判据**：`verify.py` 不查「正文里有没有 typ 源码」。这次是读联系图首屏发现的
——头部那一整行等宽的 `// >>>` 很显眼。

**修法（v14）**：`parse_sections()` 跳过 `//` 与 `#image(` 开头的行；
`blocks()` 把独占一段的 `=== 名称` 转成 `<h4 class="sub">名称</h4>`。

**教训**：`typst_html.py` 的定位是「最小转换器，转不动的原样保留」，
所以它的失败方式是**把 typ 源码摆到页面上**，而不是报错。凡是它接手的文本，
都要在联系图上扫一眼开头几行。

---

### C20 「没样式」有两种：判据不分开，就会一辈子红（v15 新增）

**背景**：v14.1 那三个静默缺陷之后，想给生成器加一条「图件里每个 class 都得有样式」
的判据。第一版直接把「没有任何规则」判红——**结果 11 份历史纪要里有 8 份红**。

**根因**：这些类（`op-x`、`sv-mut`、`d2head`、`gbody`、`fix`、`corner`、`cv-nodes`、
`pass`、`src`）在**纪要自己的 CSS 里也没有规则**——多半是模板 JS 拼出来的钩子。
我们只是没替它补，成品跟源页面一样，判红等于「永远红」，而永远红等于没有判据。

**两种「没样式」必须分开**：

| 情况 | 例子 | 判定 |
| --- | --- | --- |
| 纪要**有**规则、我们的产物里没有 → 裁剪器丢了 | 任何被 `DROP_SELECTORS` / 安全网筛掉的规则 | **硬红**（我们自己的 bug） |
| 纪要**也没有**规则 → 上游缺陷 | `op-x` / `d2head` / `corner` | 只提醒；`--strict` 才红 |

**代价与收益**：11 讲扫一遍 0 假阳性；而 A16 的 `.formula-main` 仍然会出现在
「没有任何样式的类」那一行——真正需要人看一眼的窗口只剩那一行。

**教训**：加判据之前先**在历史产物上跑一遍**。会红一半的判据说明它判的不是
「这件事坏没坏」，而是「这件事跟刚写的这份像不像」。

---

### C21 比 `realpath` 判「是不是同一个解释器」，venv 永远被判成同一个（v15 新增）

**症状**：`doctor.py --use <venv>/bin/python` 记下了路径，但 `iterate.py` 仍然打印
「缺少 playwright」并退出——看起来像「记下来的路径没被读到」。

**根因**：venv 里的 `bin/python` 是**符号链接**，`os.path.realpath()` 会解析回
`/usr/bin/python3`，于是 `realpath(venv) == realpath(sys.executable)` 成立，
「已经装齐的 venv」被判成「和当前是同一个解释器」，`os.execv` 那一步被静默跳过。

**修法**：venv 的身份是**路径**（同级有 `pyvenv.cfg`），比 `os.path.abspath`；
再加 `CNOTE_REEXEC_DONE` 环境变量兜底，防止某些平台换算后仍相等而无限 exec。

**同一个坑当天踩了两次**：`doctor.py` 里也有 `realpath` 判断（决定要不要打印
「会用的解释器」那一栏），表现是那一栏整段消失、最后还给了一个「缺依赖」的结论——
体检脚本自己体检错了。修法一样：比 `abspath`。

**教训**：这属于「判据自己骗自己」那一族（C5 / C7 / C10 的同类）——
**比较什么**比**比较得对不对**更容易出错。凡是「同一性」判断，先问一句
「这两样东西的身份是路径、inode、还是内容」。一处写错，跟着抄的那一处一定也错。

---

### C22 局部变量被后面的赋值整个冲掉：`--auto` 算好的清单白算（v15 新增）

**症状**：`place_figures.py --auto` 打印的归位表显示 12 张全部有去向，但产物里
3 张理论图仍在「图解（待归位）」里，而且它们的**图注**被留在了原地成了孤儿。

**根因**：`to_kg` 先被 `--auto` `extend` 过，几行之后又出现原来的
`to_kg = [x.strip() for x in a.knowledge.split(',') if x.strip()]` ——
**这行是一次重新赋值**，把自动算出来的知识纲要清单整个冲掉了（`--knowledge` 没传时即为空）。

**修法**：改成 `extend`，并在那一行上写明「只能 extend」。

**教训**：给老函数加「前置产物」时，要沿着变量的**全部赋值点**看一遍；
`x = [...]` 和 `x.extend([...])` 在 diff 里长得很像，效果相反。
这类 bug 不会让脚本报错，只会让功能**少做一半**——正好是「结构完整、判据全绿」那一族。

---

### C23 包装函数的第五种写法：`function $(id){…}`（v15.1 新增）

**症状**：`extract_figures.py` 退出码 1，报「脚本里一个 id 引用都没抽到」；7 个 figure
的 `id` 一个没补，4 个可交互件全哑——而页面上看不出任何异常。

**根因**：`jsrefs.py` 的包装函数定义正则写的是 `function\s+(\w+)\s*\(…`。
本讲纪要的写法是 `function $(id){return document.getElementById(id)}`——
**`\w` 不匹配 `$`**，于是「包装函数」一个都没找到，`$('fp-e')` 这类调用也就没人认领。

**修法**：`([\w$]+)`。这一族走到第五种写法了（`getElementById` → `querySelector('#x')`
→ `$id('x')` → `var $=function` → `el = id =>` → 现在是 `function $(id)`），
说明**「枚举写法」这条路必然越走越窄**——判据只能从「定义处」推。

**教训**：`\w` 是 `[A-Za-z0-9_]`，**不含 `$`**。凡是抽「JS 标识符」的正则，
都要先问一句「名字里可能有 `$` 吗」——jQuery 一脉的代码里几乎一定有。

---

### C24 LaTeX 符号表的 `\b` 边界：`$1\le m\le n\le2\times10^6$` 转不出来（v15.1 新增）

**症状**：`gen_spec.py` 对 A0669 **拒绝写盘**，理由是「LaTeX 命令残留 `\le`」，
残留片段是 `1≤ m≤ n\le2×10⁶` —— 前两个 `\le` 转好了，紧贴数字的那个没转。

**根因**：符号表里写的是 `(r'\\le\b', '≤')`。`\b` 是「词边界」，而 `\le` **后面跟着数字 `2`**，
数字也是词字符（`\w`）→ `e` 与 `2` 之间没有边界 → 匹配失败。
同族的 `\ge` / `\lt` / `\gt` / `\ne` / `\mod` / `\in` / `\to` 都中招。

**修法**：边界条件改成**「后面不是字母」**：`\\le(?![a-zA-Z])`。
注意顺序不能乱：`\leqslant` / `\leq` 仍在 `\le` 前面，否则 `\leq` 会被 `\le` 先吃掉一半。

**教训**：`\b` 的真实语义是「`\w` 与非 `\w` 的交界」，而数学记号后面跟数字是**常态**。
凡是「命令后面跟什么」的判据，用**负向前瞻指定字符类**，别用 `\b`。

---

### C25 「裸元素比例」是条常响的警报：7 个 figure 响 5 个（v15.1 新增）

**症状**：`fig_preview.py` 第一版报「43/61 个子元素既无底色也无边框无内边距」之类，
7 个 figure 里响了 5 个——而逐个截图看，只有 1 个是真的（叠字）。

**根因**：统计把 `span` / `p` / `b` / `figcaption` / 布局容器都算进去了。
它们**本来就不该有**底色边框内边距，比例自然很高。判据测的不是「坏没坏」，
而是「元素长什么样」——这类判据一定常响。

**修法**：换成两条**能指名道姓**的几何判据：

| 判据 | 抓什么 |
| --- | --- |
| 子元素越界 | 子盒子的 rect 超出 figure 的 rect >2px（裁切 / 溢出） |
| 文字重叠 | 两个都有文字的叶子节点，rect 交叠超过小的那个 40%（字叠字） |

反向测试：注入 `.bs-term{margin-left:-28px}` → 「7 对文字互相重叠」；
注入 `.step3{transform:translateX(120px)}` → 「内容横向溢出 108px；3 个子元素伸到图框外面」；
干净页面 0 条。**裸元素只统计、不告警。**

**教训**：一条「在好文件上也会响」的判据等于没有判据。加判据时先拿**好文件**跑一遍，
响了就回去改判据，别改文件。

---

### C26 控件初值正好在 `max` 上：`n+1` 被 clamp 回原值 → 假红「点了没反应」（v15.1 新增）

**症状**：`gen_demos.py` 生成的「控件触发后有反应」在「快速幂开销」那张图上判红，
报「每个控件点了都没反应」；人手拖滑块明明会动。

**根因**：判据的触发方式是 `c.value = String(n + 1)`。那张图的滑块默认就停在
**最大值**（10⁹ 档），`n+1` 被浏览器 clamp 回 `max` → 值没变 → 文本没变 → 判红。
与 C15（末尾是「重置」按钮）同一族：**判据假设了「动一下就会变」**。

**修法**：候选值按 `[n+1, min, n-1, max]` 依次试，取第一个**真的改变了 value** 的；
`input` 与 `change` 两个事件都派发。

**教训**：凡是「模拟用户操作」的判据，都要问一句「这个控件在边界上会怎样」——
滑块在两端、按钮是重置、输入框已在上限，三种都是实测踩过的坑。

---

### C27 纪要的「Part 2 快速幂」不是标题：层级读平的，正文就归错题（v15.2 新增）

**症状**：brief 的「纪要原文」里，A0669 拿到了「从区间和到区间最值」「长度维只需 2 的幂」
「模板实现要点」三节（其实是 ST 表那道题的），而 A0687（ST表1）只剩两节；
A0689 / A0669 里有一题干脆显示「没有能对上的小节」。

**根因**：`recap_sections()` 只认 `<h2>` / `<h3>`，而纪要的分节是
`<div class="part-head"><b>Part 2</b><span>快速幂</span></div>` ——**比 h2 高一层**。
层级读平之后，14 个 h2 全是兄弟，「ST 表（稀疏表）」这一组（4 节）没法整组归到
ST 表那道题上，只能靠正文里的词猜；而「区间最值」这个词在 ST 表三节里都有 →
三节全被拉给 A0669。

**修法（三件一起）**：

1. `recap_sections()` 把 `part-head` 认成 `h1`（去掉「Part 2」前缀，只留标题）；
2. `assign_sections()` 改成**层级栈**：有题名就归自己，没有就随最近的上层
   （h1 → h2 → h3），不再只处理「h3 随 h2」这一种；
3. 匹配加一档**规范化后的互相包含**：`ST 表（稀疏表）` 与题名 `ST表1`
   在中文二元组上几乎不中，去掉空格/括号/尾部序号后「st表」是包含关系。

**效果**（12 讲扫一遍）：「没有能对上的小节」从每讲 0~2 处降到 **0**，
也就是 brief 里的纪要原文**每道题都有**——不用再回头读 9 KB 纪要。

**教训**：`h1/h2/h3` 是「写 HTML 的人怎么想」，不是「文档怎么组织」。
解析结构之前，先把**实际用了哪些容器**数一遍（`<div class="part-head">` 这种
语义类名比标签名可靠）。

---

### C28 别名只认字面相等：19 份真实 typ 里 18 份预填 0 字（v15.3 新增）

**症状**：`bootstrap` 打印「预填 0 张卡 —— typ 里没解析出『思路分析』，检查小节名」，
而 typ 里明明有 `=== 关键思路` 和 1200 字的讲解。人会以为「这讲确实没写」，
于是照旧手打 2000 字——**v14/v15 押注的那步提速，在这类讲次上从来没生效过**。

**根因**：`THINK_SECS = ('思路分析', '思路', '解题思路', '分析', '讲解')` 是**精确匹配**，
教师老模板的默认小节名是 `关键思路` —— 一个都不等。v15 加别名时补了「思路」，
恰好绕过了最常见的那一种。

**修法**：先查精确表，再按**规范化后包含关键词**匹配（`THINK_KEYS = ('思路','讲解','题解')`、
`MEAN_KEYS = ('题意','目的','大意','考点')`）。**「分析」不能进包含表**——
`=== 板书分析` 含「分析」，一进包含表就会把 `#image(...)` 那一行顶进正文
（这一轮改到第三版才踩出来，见上面的手工验证）。

**效果**：19 份历史 typ / 76 题，能预填的 **3 题（1 份）→ 45 题（12 份）**；剩下 6 份是还没填内容的空壳 typ，本来就该是 0。

**教训**：一个「省时间」的功能上线后，要**拿真实素材量一次它到底省了多少**。
这次量出来的结论是「一次都没省」——而它已经在 CHANGELOG 里写了两轮「已提速」。

---

### C29 数 TODO 只数了 `.todo` 类：页面上还剩 6 处，脚本说「0 处」（v15.3 新增）

**症状**：`scaffold` 打印「TODO 共 0 处」，`verify` 却红在「正文无字面 TODO → 5 处」；
`qtag`（`TODO 标签`）、`part-sub`、易错点 callout（`<span>TODO 易错点…</span>`）
都没有 `.todo` 类。

**根因**：v14 修 C17 时把**判据**（verify 的字面检查）补齐了，但**脚手架自己那一行汇总**
还在只数类名——同一件事两个实现，修了一个（C11 的老毛病）。

**修法**：两者都数（`class="todo"` + `>TODO`），并减掉重叠（`class="todo">TODO`）；
打印拆成「黄底 / 字面」两项，对不上时一眼能看出是哪一类。

**教训**：判据修好之后，**所有复述这个判据的地方**（汇总行、进度、README 的示例输出）
都要跟着改；否则「机器说 0、页面有 6」会在交付时再骗人一次。

---

### C30 产物名 `课堂笔记_合并版.html` 不在 `*课堂笔记.html` 里（v15.3 新增）

**症状**：`bootstrap` 刚铺完场，`iterate.py` 最后一步 `fig_preview` 报
「没找到 *课堂笔记.html —— 先跑 build.py/iterate.py」——而 build 明明刚跑过，
页面就在眼前。每讲白发一次红，人会开始无视这一行。

**根因**：`scaffold` 生成的 `build.json` 里 `out` 为空；`build.py` 在「目录名不是讲次号」
（比如临时复演目录）时命名成 `课堂笔记_合并版.html`，而 `fig_preview.find_html()`
只 glob `*课堂笔记.html`（结尾必须正好是这四个字 + `.html`）。

**修法**：`fig_preview` 放宽到 `*课堂笔记*.html`；再退一步，根目录只有一个 `.html` 时就用它。

**教训**：**文件名也是接口**。两个脚本各自推导产物名，推导规则不一致时，
报错信息会指向完全无关的方向（「先跑 build」——而 build 已经跑过了）。


### C31 `re.search` 取到的是第一个匹配，不是第一个有值的（v15.4 新增）

**症状**：成品页脚写着「TODO 教师 · TODO 年月」，`verify` 在最后一步红；
而 typ 里明明有 `author: "吴老师"`、`date: "2026年12月"`。

**根因**：`scaffold._typ_field()` 用 `re.search('author: "([^"]*)"', typ)`。
typ 里如果先有一句本地 helper 的默认值——

```typst
#let conf(course: "", title: "", author: "", date: "", type: "", body) = { … }
#show: doc => conf(author: "吴老师", date: "2026年12月", …)
```

——第一个匹配就是那个空的 `""`。**空串也是「有匹配」**，于是页脚拿到空值，
回退成 `TODO 教师 · TODO 年月`。

**修法**：`re.findall` 之后取**第一个非空**值（不是第一个匹配）。

**教训**：从 typ 里抠标量（course / author / date / board_h）时，先把「空默认值」
算进写法里。模板越灵活，这种「先声明后赋值」的写法越多。

---

### C33 `= 作业布置` 里的 `== A1234 …（作业提示）` 被当成题卡（v15.5 新增）

**症状**：成品里「作业布置」这一节多出两张空卡——没有题面卡、没有图、没有代码，
三处全是 TODO；`verify` 却要求它们存在（期望值也来自 `typ_skeleton`，所以一起错）。

**根因**：`typ_skeleton` 把**所有** `== A1234 …` 都当题目。而老师会在
`= 作业布置` 下用同样的写法列作业提示：

```typst
= 作业布置
- 编程作业：A0978 / A0912 …

== A0912 跳高比赛2（作业提示）
#tip[ 与跳高比赛1类似，但要求输出出现次数 … ]
```

19 份历史 typ 里 2 份这么写（算法四/01 迭代版、算法五/01 迭代版）。

**修法**：`HINT_PARTS = ('作业布置', '作业安排')`。这些 PART 里的二级题号标题
降级为小节，正文由 `typst_html.parse_sections` 照原样收进来（在 hint PART 里
`==` 不截断，转成 `<h4 class="sub">`），板书图改挂 `section:作业布置`。
实测：两份 typ 各少 2 张假题卡，图/代码一条没丢。

**教训**：「`== A1234`」这个写法只说明**标题像题号**，不说明它在**讲题**。
解析器要结合它所在的 PART 判断——`作业讲解` 是讲评（要卡片），
`作业布置` 是清单（不要卡片）。

---


### C34 `find_all(string=…)` 连 HTML 注释一起返回（v15.7 新增）

**症状**：新增「正文无『草稿』字样」判据后，所有讲次立刻红在
`['prefill：易错点草稿摘自纪要；改写成 ']`——而页面上根本没有草稿。

**根因**：BeautifulSoup 的 `find_all(string=re)` 会把 **Comment 节点**也当成
匹配的字符串返回。scaffold 的 prefill 注释里正写着「易错点草稿摘自纪要」，
于是判据命中的是注释文本。

**修法**：遍历时 `if isinstance(node, bs4.Comment): continue`。字面 TODO 那条
（1d）也加了同样的守卫——注释里的「TODO」同样不是页面上的 TODO。

**教训**：「文本节点」包括注释。任何按文字扫页面的判据都要显式排除注释，
否则判据会被自己的说明文字绊倒。

---

### D29 草稿要有两道门：判据拦一次，回写再拦一次（v15.7 新增）

预填成「草稿」能省掉从白纸开始，但草稿一旦**回写进 typ**，下一次
`bootstrap` 就会把 typ 的 `#warn` 当成品渲染——「草稿」两个字没了，错内容被洗白。
所以两道门缺一不可：

- `verify.py`：正文出现「草稿」就红（挡住交付）；
- `gen_typ_back.py`：发现 callout 的 ico 是「易错点 · 草稿」就**不写** typ。

配套的是 `scaffold --force` 的备份：覆盖分段前把将被覆盖的文件拷到
`.build/backup/<时间戳>/`。回写循环里 `--force` 是常规动作，而分段里可能还有
**没回写的手改内容**——备份让「覆盖」至少可逆。

**教训**：任何「预填/草稿/中间态」都要同时定义**它怎么变成正式内容**和
**它怎么被拦住**，否则它迟早会以正式内容的身份出现在交付物里。


### C35 同一个依赖，两条路径各推一遍（v15.10 新增）

**症状**：`doctor.py` 显示 chromium ✓、`browser_check` 能跑，而 `iterate.py --pdf`
报「找不到 Chromium」。人在同一台机器上看到两个相反的结论。

**根因**：发现逻辑写了两份——

- 浏览器层用 **playwright 的** `chromium.executable_path`；
- `to_pdf.find_chrome()` 自己按 `~/.cache/ms-playwright/chromium-*/chrome-linux/chrome` 扫。

新版 playwright 的目录是 `chrome-linux64`（多一个 `64`），于是 `to_pdf` 扫不到。
**同一个东西的两种发现方式，迟早会分叉。**

**修法**：优先问 playwright 要路径，拿不到再退回目录扫描（并把新布局加进模式表）。

**教训**：依赖的「位置」只该有一个来源。和 C11（同一条判据写两份）、C4（题名手抄）
是一族：**能推到同一个源的，就不要各写一份**。


### C36 空集判据的两种「零」：判据失效 vs 本来就没有（v15.11 新增）

C7 立过一条：`want` 为空不能判绿，因为空集恒满足「全部存在」。但这条判据
后来误伤了**合法的一讲**：纯文字纪要里没有交互件，脚本引用当然是 0 个。

两种「零」要靠**页面上的证据**区分：

| 证据 | 判 |
| --- | --- |
| 页面上有交互控件（`figure.dv input/button`、`.demo-shell`、`button.cbtn`），却抽不到 id | 红——抽取规则失效 |
| 一个交互控件都没有 | 绿——「本讲没有 Demo」 |

同理，`extract_figures` 的「0 figure」也用证据分：**可见正文 ≥ 400 字**就是
纯文字纪要（正常），几十个字才像空壳页（报错）。

**教训**：「空集不可判绿」是对的，但判绿的条件不该写成「集合非空」，
而是**「该有东西的地方，确实没有吗」**——去找那个能证明「本来就该没有」的证据。


### C37 草稿整块粘贴，会让同一道题出现两次（v15.12 新增）

**症状**：`gen_typ_draft.py` 的草稿贴进 typ 后，`typst compile` 出两遍题、
`verify` 的题号序列变成 7 项（实际 5 题），`selftest` 报「两题代码逐字相同」——
因为同一题的整段内容复制了两份。

**根因**：草稿产物带着 `== A0002 区间最大值` 标题，而用法写的是「贴进对应题号下面」。
人（和模型）自然整块复制，于是 `== A0002` 出现了两次。**说明文字拦不住复制粘贴。**

**修法**：产物里不要放会被误复制的结构。现在草稿用注释标题
（`// ===== A0002 =====`），粘贴段从 `=== 思路分析` 开始；再加 `--apply`
直接插到正确位置（原文件备份、已有思路跳过）。

**教训**：给「给人粘贴」的产物设计格式时，按**最可能的错误操作**来设计——
整块复制是最可能的操作，那就让整块复制也是对的。


### C38 回写把整份 typ 的换行改掉了（v15.13 新增）

**症状**：`git diff` 显示 `课堂笔记.typ` **每一行都改了**，而内容一个字符没变。
老师会以为工具动了他的整份笔记。

**根因**：Python 默认读文件会把 CRLF 归一成 `\n`；写回去时
`newline='\n'` 固定写 LF，默认参数则跟平台走（Linux LF / Windows CRLF）。
教师的 typ 是 Windows 写的，于是「改一段」变成了「改全文件」。

**修法**：`scripts/_typfile.py`——读原始字节判断有没有 `\r\n`，
规范化处理、按原风格写回（`newline=''` + 手动拼 CRLF）。

**验证**：复演的 CRLF 变体断言 `raw.count(b'\n') == raw.count(b'\r\n')`
（没有孤立 LF 行）。

**教训**：**「内容对」不等于「改动对」**。工具改别人的源文件时，
除了语义，还要保住格式细节（换行、BOM、尾随空格）——那些是 `git diff` 的判据，
也是人判断「工具可信不可信」的依据。


### D33 同一句话写两遍：自动合并要按语义相似度（v15.14 新增）

**症状**：每张题卡开头都是同一句话连续出现两次——「题意」段落（typ 里老师复述的）
和「任务」行（班测原文）。单看都不错，放在一起就显得没编辑过。

**根因**：两段来自两个源（typ / 班测），文案几乎一致但从不逐字相同
（`非负序列` vs `非负整数序列`），所以「完全相等」的判据一条都不会命中。

**修法**：规范化（去空白与中文标点）后比——互相包含，或 `difflib` 相似度 ≥ 0.85。
判成同一句就只留题面卡那行，**并且别再补「题意」TODO**（否则从重复变空缺）。

**教训**：多源内容合并时，判据要按**语义**而不是字面。以及：删掉一段内容时，
要检查同一个位置的**兜底/占位逻辑**，它往往还会把空位补回来。


### D34 外部失败要分类：能重试的、不能重试的、要人决定的（v15.15 新增）

抓纪要时三种失败长得一样（都是「抓不到」），但处置完全不同：

| 失败 | 判据 | 处置 |
| --- | --- | --- |
| 链接失效 | HTTP 401/403/404、返回非 JSON | **不重试**，让人换链接 |
| 网络抖动 | URLError / 超时 / 5xx | 退避重试 3 次 |
| 接口返回 `ok:false` / 没正文 | JSON 里的状态字段 | 说清是「还在生成」还是「已删除」 |

一句 `URLError` 把三种揉在一起，人只能猜。**错误信息的价值在于缩小下一步的选择范围**。

同理，`.recap/` 里有多份纪要时，选法（文件名排序最后一份）要**说出来**——
不然选错了，后面每一步都「成功」，只是内容属于另一讲。


### C39 「读得动」不等于「能用」：源文件的三类预检（v15.19 新增）

`typ_skeleton` 解析成功、`bootstrap` 跑完，不代表这份 typ 能用：

| 症状 | 根因 | 什么时候才炸 |
| --- | --- | --- |
| `typst compile` 报找不到图片 | `img/` 没同步过来 / 名字改过 | 编译时 |
| 成品里两张同名卡 | 同一讲出现两个 `== A0001` | `verify` 的题号序列变长 |
| 预填 0 字 | 小节名换了（C28） | 交付时才发现内容空着 |

`selftest.py --scan` 把这三类做成**读一遍 typ 就能判**的预检（外加代码无 `main`、
两题代码相同）。在「铺场 → 写 → 收尾」之前跑一次，比在最后一环发现便宜得多。

**教训**：把「隐式前提」逐条写成预检——图片文件存在、题号唯一、小节名可识别。
它们平时不响，响一次就省一整轮。


### C40 题卡不是「一个思路小节」——一题多节的写法让整讲预填 0 字（v15.20 新增）

**症状**：真实讲次（算法七第 10 讲）`bootstrap` 报「预填 0 张卡 / 0 字」，
而 typ 里每道题下面有 500~1000 字讲解。

**根因**：老师的写法是把一题拆成多个**内容相关**的小节：

```typst
== A0802 栈
=== 题意
=== 卡特兰数：一个数列，五个模型
=== 三套公式，按数据规模挑
=== 板书分析
=== 代码实现
```

旧解析只认「思路类」那一个名字（`思路分析` / `关键思路` / `分析`…），
其余小节全被跳过。C28 的同族问题：这次不是「改名」，是「一题多节」。

**修法**：除 `题意/目的/考点`（→ purpose）与 `代码/板书/图解`（→ 跳过）之外的
每个小节都算正文；标题与内容相关的保留成小标题，通用叫法不重复加。

**连带修的两处**：题号与第一个 `===` 之间的文字（回写插入的 `#warn`）以前直接丢；
`#warn` 写在 `=== 题意` 里时不被识别。现在每节先摘易错块再分类。

---

### C41 `#tbl(...)` 原样排进页面：整段 typst 源码当正文（v15.20 新增）

**症状**：页面上出现 `#tbl(columns: (auto, auto, auto, auto), align: center, …)`，
下面才是真正的表格内容——而表格本身没有。

**根因**：`parse_sections` 只跳过 `#image(`，`#tbl(` 被当成普通行收进正文。
一讲 6 张表全这样（C19「typst 源码摆到页面上」的同族）。

**修法**：按行解析**之前**先把顶层 `#tbl`/`#table` 整块扣出来，转成
`<table class="cx-table">`：`table.header(...)` → `<thead>`、顶层 `[...]` → 单元格、
`columns:` → 列数、`$…$` → `<code>`、`\` → `<br>`。解析失败才留 TODO。

`#mindmap` / `#quote-flow` 这类 figment 示意图不转换（不在 HTML 范围），也**不留 TODO**——
一讲 15 个，逐个 TODO 会把页面逼成作业现场。

---

### C42 回写把 `_` `^` 原样写进 typ：`unclosed delimiter`（v15.20 新增）

**症状**：`finish` 在 `typst compile` 一步红：

```
error: unclosed delimiter
197 │ ① 线性递推写成先除后乘：H_(n-1)·2(2n-1) …
    │                            ^
```

**根因**：HTML 里的易错点是给浏览器看的，`H_(n-1)` 没问题；写回 typ 后，
Typst 把 `_` 当下标、`^` 当上标，`_(` 需要配对的 `]` 或单个记号。

**修法**：`gen_typ_back` 的转义表补 `_` `^` `~`（与已有的 `\ # @ $ < > *` 一起）。
复演的固定文案里放一个 `H_(n-1)`，让 `typst compile` 这条判据每轮都覆盖它。

**教训**：回写不是「把文字搬过去」，是**换一种语法重写**。每种标记语言都要有自己的转义表。


### C43 「首段 ≤ 120 字当题意」会把唯一一段正文吃掉（v15.22 新增）

**症状**：人会往 `== A1756 …` 下面直接写一段 76 字的思路（没有 `===` 标题）。
`scaffold` 却显示 `TODO 思路`，卡片上那段字不见了。

**根因**：purpose 兜底逻辑「没有题意小节时，取正文首段；≤120 字就当作题意」。
当正文**只有一段**时，这段被整段挪去做题意，`body` 变空。

**修法**：只有一段时不当 purpose（`*题意*：` 前缀的除外）；两段以上才允许「首段当题意」。

**教训**：兜底逻辑要问一句「拿走这段之后，还剩什么？」——剩下为空时，宁可不当题意。


### C44 `= 学习目标` 里的 `== 内容提要` 被当成题卡截断（v15.24 新增）

**症状**：页面上「学习目标」整节是空的，只剩一个
`TODO 学习目标：这一段的内容`；而 typ 里那一节明明有一串 bullet。

**根因**：`parse_sections` 用「遇到 `==` 就收尾」区分「PART 正文」与「题目卡」。
但老师会在 PART 下面写 `== 内容提要` / `== 图解` 这类**非题目**的二级小节，
于是一见到就被截断。

**修法**：只有**题号形状**（`== A1234 …`）才结束本节；其余留在本节，降一级成小标题。

**一条附带发现**：同一个 typ 还会把易错点写成 `=== 易错点` 小节（6 个），
旧解析把它当正文排进思路、同时 scaffold 又留一个 `TODO 易错点`。标题含
「易错/常见错误/踩坑」的小节现在直接成为 `.callout.warn`。

**教训**：「`==` 是题卡」只是**一种**约定。解析层级时，先用形状（题号）确认身份，
别拿「几级标题」当类型。


### C45 「字叠字」判据量的是元素盒子，不是字形（v15.26 新增）

**症状**：`fig_preview` 报某图有 1 对文字互相重叠，截图一看两个标签并排、读得好好的。

**根因**：判据用 `el.getBoundingClientRect()` 量文字。`<i>` 这类元素被 CSS 撑到
67px 宽（里面只有一个「5」），盒子盖住了隔壁的 `H=5`，字形其实离得远。

**修法**：用 `document.createRange()` + `selectNodeContents(el)` 取**文本矩形**再比。

**教训**：量的对象要跟判据的意图一致——「字叠字」要量字，不是量盒子。
与 C25（裸元素比例误报）同族：判据的测量口径错了，报警就成了噪音。


### C46 题面里的 `$$…$$` 与没进符号表的 `\cmd`：判红对，拒写不对（v15.27 新增）

**症状**：A1663 的题面卡永远生成不出来，只能手写四行；生成器报「残留物」。

**根因**：题面描述里有块级公式 `$$ … \begin{cases} … $$` 和行内 `\gcd`。
残留判据（`$` 与 `\[a-zA-Z]+`）都命中，于是整张卡拒绝写盘。

**修法**：

- `$$…$$` → `（公式见原题）`：输入/输出/范围都在，卡片可用，公式看原题；
- 符号表没覆盖的 `\cmd` → 去掉反斜杠（`gcd`），函数名本身是通用写法。

**教训**：判据「发现了问题」和「拒绝产出」是两回事。像题面卡这种**部分可用**的东西，
更好的处置是**降级**（占位 + 保留其余三行），而不是整张不要。
和 C5 那条「宁可没有卡，也不要错卡」不冲突：占位不是错内容，它明确说了「见原题」。


### A19 竖版板书图在屏幕上一张占满整屏（v15.29 新增）

**症状**：网课笔记在电脑上打开，点开「课堂板书」一张竖图就是 860px 高，滚半天。

**根因**：`.board-img{width:100%}`。板书图是 1240×1754 的竖版，铺满 612px 正文栏
就接近一屏。

**修法**：屏幕端（`@media screen`）改成 `width:auto; max-height:72vh; margin:0 auto`，
等比缩放并居中；打印端不动（`print.css` 另有 `board_h` 控制整页高度）。

**教训**：同一张图在「读」和「印」两种场景下的合适尺寸不一样。响应式规则要按
**媒介**分开写，不能一条 `width:100%` 管到底。


### C47 依赖写了一个从未发布的版本：本地能编、换机器就炸（v15.29 新增）

**症状**：`figs.typ` 里 `@preview/figment:0.14.0`，旧机器靠 `%LOCALAPPDATA%` 的
本地包缓存能编译；换一台机器 `typst compile` 直接报
「package found, but version 0.14.0 does not exist (latest is 0.19.1)」。

**根因**：0.14.0 是本地开发版本，从未发布到 registry。

**修法**：pin 到 registry 上真实存在的版本（本例 0.19.1，API 兼容），并在文件头
注释里写清「来自 registry，需要联网拉取」。

**教训**：本地包缓存会掩盖「版本不存在」这件事。凡是 `@preview/...:x.y.z`，
交付前用 `typst compile` 在**干净缓存**下验一次；或至少确认 registry 上有这个版本。


## D 类：风格与惯例

### D1 产物命名

仓库既有：`算法四_12课堂笔记.pdf`、`算法六_11课堂笔记.pdf`。
不要产 `第12讲 倍增_课堂笔记.html`——用户会手动改名。

### D2 打印版的交互元素

`INTERACTIVE DEMO` 角标、`.demo-tabs` 在纸上没有意义，`@media print` 隐藏。
但 Demo 的**静态结果**（当前档位的读数）要保留，那是讲解的一部分。

### D3 截图预算

宿主对同一页面约 6 次截图后会给软警告。能用几何判据的绝不截图：

```js
// 文字重叠：两两求交
// 越界：与 viewBox / 容器 rect 比较
// 溢出：scrollWidth - innerWidth
```

---

### D4 回写 typ 时，公式别进数学模式（v3 新增）

想把 HTML 里的讲解补回 `课堂笔记.typ`，很自然会写：

```typst
$ dp[vis][i] = min(dp[pre][j] + dis[j][i]), quad pre = vis ^ (1<<i) $
```

编译直接报 `error: unknown variable: dp`——数学模式把 `dp` 当成两个变量相乘。
还有两个连带的坑：`^` 是上标（不是异或），`<<` 是 `≪`。

**判据**：代码式公式一律用反引号：

```typst
`dp[vis][i] = min(dp[pre][j] + dis[j][i])`，其中 `pre = vis ^ (1<<i)`
```

只有 `$n$`、`$10^8$`、`$2^12$` 这种单字母/纯数值才用 `$...$`。
改完必须真的 `typst compile` 一次，不能只看源码顺眼。

回写时守住两条：不动 `// >>> oiAssist:note:code:<题号>` 之间的 AC 代码；
不新增 `#image` 行（会改变 `typ_skeleton` 的图清单，`verify.py` 立刻对不上）。

---

### D5 两套调色板打架，别硬搬纪要的 CSS（v3 新增）

纪要的 `:root` 是亮蓝系（`--surface / --muted / --accent-soft`），
仓库版式是青蓝系（`--panel / --ink-soft / --accent`）。把纪要整份 CSS 拼进
`base.css` 会出现同名类互相覆盖（`.note`、`.chain`、`.mod` 都会中招）。

**做法**：版式用仓库的 `base + extra`，图件单独一层 `figure.css`，
在 `figure.dv` 上做变量别名桥接（`--surface: var(--panel2)` 之类）。
这样 SVG 里的 `fill="var(--ink)"` 不用改一个字，深浅色和打印自动跟随。

**另一个同名坑**：给要点格写 `.note{...}` 会连 `.callout.note` 一起改掉
（元素同时带 `callout` 和 `note` 两个类）。必须收窄成 `.notes .note`。

---

### D6 复制上一讲的 `.build/` 是省事的，但必须清 `svg/`

四层 CSS（`base/extra/figure/print`）里，前三层跨讲次复用没问题，
但 `figure.css` 承接的是**这一份纪要**的类名与 Demo 外壳，必须按本讲重写。

复制之后第一件事：**删掉 `svg/`**。否则上一讲抠出来的 figure 会混进
`build.json` 的 `svg` 映射里，构建时静默替换进来——页面看起来正常，
但图注讲的是另一节课的内容。

---

### D7 「提醒」要读懂再交付

`verify.py` 的 `!` 项不是噪音，也不是都能无视：

| 提醒 | 含义 | 处理 |
| --- | --- | --- |
| `A1528 无 oiAssist 代码` | 这题课堂上没写 AC 代码 | 正常，交付 |
| `可交互 figure 0 个` | 交互件识别失败 | 查 figure 外壳与 `id` |
| `figure.dv N 个` | 只统计数量 | 正常 |

判断标准：**这条提醒是否可能是「我的脚本没认出来」而不是「页面真没有」**。
是前者就必须查。

---

### D8 `.callout` 的标签写成一整句话，正文被挤成每行六七个字（v7 新增）

**症状**：提示块左栏是「A0751 摆花：一道『有上限的完全背包计数』」，
右栏正文被压成一条又窄又高的列，每行只剩六七个字。**页面不报任何错**——
文字没溢出、没越界，只是没法读。

**根因**：`.callout` 是 `display:flex`，`.ico` 是 `flex:0 0 auto` 且**没有宽度上限**。
短标签（「易错点」「提示」）没问题；一旦写成一句话，它会先占掉自己需要的全部宽度，
剩下的才留给正文。

**判据**：**标签控制在 12 字以内，细节移进正文。** 这是内容纪律，不是 CSS 问题——
本讲 10 个 callout 里，两个超过 20 字的都出现了挤压，其余都正常。

**兜底**（`lesson.css`，公共层不动，因为别的讲次标签都短）：

```css
.callout .ico{max-width:42%;overflow-wrap:anywhere}
.callout>span:last-child{min-width:0}
@media (max-width:520px){
  .callout{flex-direction:column;gap:4px}
  .callout .ico{max-width:none}
}
```

**几何判据**（比截图可靠）：`.callout` 最后一个子元素的宽度，低于 160px 就是被挤了。

```js
[...document.querySelectorAll('.callout')]
  .map(c => c.lastElementChild.getBoundingClientRect().width)
  .filter(w => w > 0 && w < 160)
```

---

### D9 AC 代码不需要再验正确性（v7 修正）

**不要做**：抽出来编译一遍、跑样例、写暴力对拍。

**为什么**：typ 里的代码都是 **OJ 上 AC 过的**——能编译、过样例、算法正确，
这三件事已经成立。再验一遍是重复劳动，而且容易把「验证」的注意力从真正会出错的地方引开。

`verify.py` 该管的只有**搬运错误**：页面上的代码是否**逐字等于** typ 里的代码
（复制粘贴丢行、占位符前缀互相吃掉、着色时吃掉缩进/字符）。代码本身的对错
不在交付链路上——它进 typ 之前就已经被 OJ 验过了。

**唯一值得读代码的时刻是「你要在正文里讲它」**，那时读是为了讲清楚，不是为了查错。
算法七第 11 讲写 A1686 讲解时注意到内层 `k <= i + j` 与数组维度 505 的关系
（`i+j` 最大 1000），实测确认**不影响答案**（`k > n` 的格子从未被写入非零值）。
那是**讲解素材**：写进正文当教学点，**不要改板书代码**，也别把它当成待修的问题。

---

### D10 默认跑完整 PDF 流程，而笔记其实只发 HTML（v7 新增）

**症状**：每轮多花 8–10 s 导 PDF、再 1 s 体检，而交付物只有一份 HTML。
更隐蔽的是：**没人看那个 PDF**，于是「导出成功」成了流程里唯一的意义。

**实测代价**（算法七第 11 讲，1280×18661 px / 21 屏）：

| 方式 | 耗时 | 产出 |
| --- | --- | --- |
| `to_pdf` + `pdf_audit` + 从 PDF 渲染联系图 | ≈ 10.4 s | 1.95 MB PDF + 联系图 |
| `screen_preview.py`（一次全页截图 + 内存裁切） | ≈ 3.1 s | 一张 PNG |

整轮 22.4 s → **13.9 s**。

**但要知道替代品接替了什么**。把真实缺陷注射回去、各出一张联系图：

| 缺陷 | 屏幕层 |
| --- | --- |
| 版面塌陷（`@media` 摊平、多列变单列） | ✅ 一眼可见（总高 21→22 屏） |
| 样式丢失（`.fx` 规则没了 → 裸文本） | ❌ 300px 缩略图分辨不出 |
| 颜色错误（图内文字变纯黑） | ❌ 分辨不出 |
| 分页问题（半空页、空心虚线框） | ❌ **屏幕层不存在这个现象** |

所以：**「样式/颜色」本来就不该靠看图，而该靠 `verify.py` 的静态判据**
（`图件公共类都有样式` / `var() 引用都有定义或兜底` / `CSS 变量无自引用`）。
这几条正是 A7 / A9 的教训——**把「靠肉眼」的项换成「靠判据」的项**，
才是敢跳过 PDF 的前提。

**判据**：`--html-only` 只在**确认不发 PDF、且无人可能打印**时用。
只要有人可能打印就必须跑完整流程——半空页只有打印层看得见。

**顺带一个实现细节**：分屏截图要**一次 `full_page` 再在内存里裁**，
不要逐屏 `scrollTo` + `screenshot`。21 屏逐次截实测 6.5 s，
一次全页只 0.9 s——差的不是渲染，是 21 次滚动等待与 PNG 编码。

### D11 位格子里只靠亮暗表示 0/1，深色主题下看不出（v9 新增）

**症状**：`lowbit` 演示与「取反掩码」演示的位格子是**空方块**，
亮的表示 1、暗的表示 0。浅色主题下勉强能分辨；**深色主题下两者对比极弱**
（`--accent-soft` 与 `--panel2` 都是深绿），一眼看过去全是空格子。

**为什么危险**：这两个 Demo 的教学点**恰恰是「每一位是几」**——
`01100` 取反成 `10011` 这个过程，不写数字就完全看不出来。
而页面结构完整、`browser_check` 全绿（格子确实存在、点击确实有反应），
只有真去读那张图才知道什么都没讲。

**修法**（`app.js`，三处）：

```js
t.textContent = (lbX >> b & 1) ? '1' : '0';   // lowbit 位图
imTV[4-b].textContent = (imVis >> b & 1) ? '1' : '0';      // vis
imTI[4-b].textContent = ((~imVis) >> b & 1) ? '1' : '0';   // ～vis
imTS[4-b].textContent = (state >> b & 1) ? '1' : '0';      // state
```

**判据**：凡是「用颜色编码一个离散值」的图件，都要问一句
**去掉颜色还能读出值吗**。深浅色两套主题各看一眼（`color_scheme='dark'`
传给 Playwright），这是唯一能发现它的方式——静态判据和联系图都看不出来
（300px 缩略图上「空格子」和「写了数字的格子」几乎一样）。

**同一族**：`chess-limit-merge` 的 `vis`/`a[d]`/`禁列`/`可放` 四行本来就是
写了数字的（纪要原生如此），所以它没问题——问题只出在**脚本动态生成**的格子上，
因为脚本只设了 `className` 没设 `textContent`。

---

### D12 从纪要抄 app.js，会抄进一段「把代码块重排」的脚本（v10 新增）

**症状**：代码看起来正常，但 `复制` 按钮点了没反应；把页面里的代码块
和 typ 一对，行号没了、着色乱了。

**根因**：纪要的脚本末尾有一段**给页面上所有 `pre.code` 重新着色**的代码：

```js
Array.prototype.forEach.call(document.querySelectorAll('pre.code'), pre => {
  pre.innerHTML = pre.innerHTML.replace(/(\/\/[^\n<]*)/g, '<span class="cm">$1</span>');
});
```

在纪要里这是对的（它的 `pre.code` 是纯文本）。但成品里的 AC 代码块是
`build.py` 生成的 `<span class="cl"><span class="ln">1</span><span class="ct">…`
结构——再走一遍字符串替换，会把行号节点吃掉、把已有的 `<span>` 打散：

- 复制按钮取 `.cl .ct` 的 textContent，取不到了 → **点了没反应**；
- 行号消失、语法色被纪要那套覆盖。

**为什么危险**：页面**看着还能看**（代码在那儿、颜色也大致对），
`verify.py` 也不红——它比的是**构建时**的 HTML，而这段脚本是**运行时**才改 DOM 的。
`browser_check` 要是不点复制按钮也发现不了。

**修法**：`scaffold.py` 生成 `app.js` 时自动删掉这一段（两种锚点正则各试一遍：
注释包裹的、裸 `Array.prototype.forEach` 的），并把「删了什么、为什么」写进文件头。

**判据**：任何「从纪要继承 JS」的做法，都要问一句
**这段脚本假定纪要的 DOM 长什么样，成品还是那样吗**。
纪要的 `<pre>` 是纯文本，成品的 `<pre>` 是构建出来的结构——
同一段脚本，两边的效果完全不同。

---

### D13 想「10 分钟收工」，得先把机械活从人的关键路径上挪走（v10 新增）

**症状**：一讲笔记从零写到能构建约一小时，而其中**只有约 6 KB 是真正需要人想的**。

算法四第 11 讲的实测账：

| 部分 | 字节 | 性质 |
| --- | --- | --- |
| `base/extra/print.css` | 38.7 KB | 跨讲复用，复制即可 |
| `figure.css` | 30.7 KB | `gen_figure_css.py` 生成 |
| `build.json` | 5.9 KB | 配置，**键全由 typ 决定**，可推 |
| `app.js` | 9.4 KB | 从纪要抄（并删一段，见 D12） |
| 5 个 HTML 分段 | 22.3 KB | 骨架 73%，讲解正文只占 27% |

**修法**：`scaffold.py` 把上面除「讲解正文」以外的全部生成完（`--dry-run` 先看清单）。
留下来的每一处都是 `<p class="todo">`：黄底可见、`verify` 判红、`progress` 可数。

**但要分清两档，别把人骗了**：

| 档位 | 判据 | 实测 | 耗时 |
| --- | --- | --- | --- |
| 草稿档 | 结构完整 + 有思路 + 有易错点 | 约 320 字/卡 | **约 10 分钟** |
| 讲透档 | 草稿档 + 篇幅 ≥ 550 字 | 约 870 字/卡 | 约 40 分钟 |

**判据**：任何「N 分钟完成」的承诺，都要落到**可数的档位**上
（`progress.py` 报两档就是为了这个）。只说「能完成」而不说「完成到哪一档」，
交付出去的一定是争议。

---

### D14 「作业讲解」是**有条件**的一节，不是每讲都有（v11 新增）

**症状**：两种错法，方向相反、都在笔记里——

1. typ 里没有 `= 作业讲解`，成品却硬加了一个 PART「作业讲解」；
2. 那天确实讲了作业，成品却只字不提（把它当「上节课的东西」略写）。

**为什么容易错**：这条信息**不在任何文件里**，只在课堂行为里。
规则是：上一讲布置的作业如果班上完成情况好、大家都做完了，老师就不讲评作业，
那一讲直接以「知识纲要」开头（算法六第 11 讲正是如此，它的 typ 里根本没有这一节）；
只要讲评了，它就是第一个 PART，而且不能略写。

**判据**（两处，缺一不可）：

1. 教师版 `课堂笔记.typ` 里有没有 `= 作业讲解` 这个一级标题；
2. 录音转写 / 纪要开头几分钟有没有真的在讲上一讲的题。

**注意 `verify.py` 抓不到这一类**：它比的是「题号序列与 typ 一致」，
多一个 PART **不会**报错。所以这条只能靠规则本身守住，
`typ_skeleton` 给的 `parts` 就是权威清单——「typ 里没有的一级标题，
正文里也不该出现」，除非纪要明确讲了一整段 typ 漏记的内容（那时先补 typ，再让两边一致）。

**推广**：`学习目标`、`知识纲要` 同样可能缺席或合并。别照抄上一讲的 PART 列表，
每讲都从 typ 重新推一遍。

---

### D15 `.formula` / `.fig-note` 是公共件，别再每讲现写（v11 新增）

算法六第 10 讲正文有 10 来处推导（二项式定理、组合数取模、约分、锯齿区域……），
第一版把公式块样式写进了这一讲的 `lesson.css`。等到第四处才发现：
**这不是这一讲特有的东西**——凡是有推导的讲次都需要它，每讲重写一遍等于每讲
重新踩一次「底色/边框/等宽字体/横向滚动」。

现在两个都沉进 `assets/extra.css`：

| 件 | 用途 | 关键点 |
| --- | --- | --- |
| `.formula` | 一行推导（typ 的 `$...$`） | 等宽 + 左侧色条 + `overflow-x:auto`；`b` 与 `.big` 强调用 |
| `.fig-note` | 紧跟 figure 的一行话 | 左边细线，说明「这张图该看哪一块」 |

**判据**：写完一段 `lesson.css` 之前问一句——「下一讲会不会也要这个？」
会，就沉进 `assets/`，并把这一讲的 `lesson.css` 删到只剩真正的局部修正
（本讲最后只剩**两条**：callout 标签宽度、纪要没给的 `.fix`）。

同一轮里还有第三件被挪走的：**图件变量桥接**（`--soft / --soft2 / --faint /
--line2 / --acc-soft / --accent-ink`）原先写在 `lesson.css` 里手工补，
现在进 `gen_figure_css.py` 的 `VAR_ALIAS`——这六个名字来自**纪要模板自己的**
调色板，换讲次还会再出现一次，属于生成器的活。
判据：`gen_figure_css.py` 末尾那句「有 N 个变量既没桥接、也没有兜底值」
必须是 **0 个**；不是 0 就说明该进 `VAR_ALIAS` 而不是进 `lesson.css`。

`build.py` 用的是 `.build/` 里**复制**过来的 `base/extra/print.css`，
所以往 `assets/` 加件之后要记得重新拷一次：

```bash
Copy-Item <skill>/assets/extra.css .build/extra.css -Force
```

不拷也行——下一次 `scaffold.py` 会覆盖；但**改样式后立刻重建**时容易忘，
表现是「明明加了 `.formula`，页面还是裸文本」。

---

### D16 迭代慢，慢在「启动进程」和「重复解码」，不在计算（v12 新增）

**症状**：改一个错字，`iterate.py` 要 14 s；`--fast` 要 4.2 s；`selftest` 要 16.8 s。
第一反应是「判据太多了」，于是去砍检查——这是**改错了变量**。

**实测账**（算法六第 10 讲，同一份产物、同一台机器，只改流程不改判据）：

| 路径 | 改前 | 改后 | 倍数 |
| --- | --- | --- | --- |
| `--fast` | 4.2 s | **0.9 s** | 4.6× |
| 默认 | 14.0 s | **6.4 s** | 2.2× |
| `--pdf` | 20.0 s | **10.9 s** | 1.8× |
| `selftest`（12 讲） | 16.8 s | **3.2 s** | 5.2× |

**四笔账，每一笔都不是计算**：

1. **进程创建**：Windows 上每次 `CreateProcess` ≈ **0.7 s**（杀毒扫描 + 解释器 +
   `import` site-packages）。一轮 6 步就是 4 s——**比全部真实计算加起来还多**。
   cProfile 里它长得很有辨识度：`_winapi.CreateProcess` 一行占掉半壁。
2. **重复解码**：7 张 1240×1754 板书每次 LANCZOS 缩放 + JPEG 重编码 ~0.5 s，
   而改文案时**图根本没变**。
3. **为了截一张图再启动一次浏览器**：屏幕联系图要的是一张全页 PNG，
   却又要花 1.3 s 启动 chromium + 0.4 s 装载。浏览器层页面早就加载好了。
4. **固定 `sleep`**：`wait_for_timeout(400)` 在快机器上 80% 是白等、在慢机器上还不够；
   真正的条件是 `document.fonts.ready` + `img.decode()`。

**已做**（`iterate.py` / `build.py` / `browser_check.py` / `screen_preview.py` /
`selftest.py`）：本进程 `runpy` 跑各步、图片按 `(路径, mtime, 尺寸, 质量)` 落盘缓存、
`--shot` + `--from-shot` 复用整页截图、`--pdf` 时 `to_pdf` 与浏览器层并行、
`selftest` 的产物层线程池并发、等待改成等真实条件。

**三条纪律**：

- **先量再改**。这一轮是「cProfile → 看见 `CreateProcess` → 才做进程复用」。
  凭感觉优化，十次有八次优化的是已经很快的那一步。
- **进程复用有前提**：脚本无全局状态、无 `chdir`、无信号处理、无 `sys.stdout` 改写，
  且**意外异常要退回干净子进程重跑**（`iterate.py` 就这么兜的），
  否则一次偶发异常会被放大成「这一步失败」。
- **并行只给互不依赖的步骤**。`build → verify` 必须串行；
  `verify` 与 `browser_check` 都吃 CPU、并行收益不稳，留串行；
  `to_pdf` 与 `browser_check` 是两条独立管线，收益确定才并行。

**别把「快」建立在少检查上**：这一轮判据一条没删。删除只能发生在一处——
「这条判据的前提在本讲不成立」（见 C14），那是**适用性**问题，不是速度问题。

---

### D17 教师导出件才是真源时：先复制成 `课堂笔记.typ`，别把两个文件都改（v13 新增）

**症状**：算法六第 11 讲的目录里，`课堂笔记.typ` 只有 1.8 KB——
是 oiAssist 的空模板（`掌握 …… 的原理`、`下讲内容：……` 都还没填）；
真内容在同目录 13.7 KB 的 `算法六_11笔记.typ` 里（5 题、6 图、5 段 AC 代码全在）。
这时直接跑 `scaffold.py` / `build.py` 会得到「0 题」或者一片 TODO。

**做法**（与 `周六/1720算法六/10` 同一套）：

1. `selftest.py --lesson …` 先确认是「空壳 typ」，不是解析器坏了；
2. 把教师导出件**复制**成 `课堂笔记.typ`（保留 `算法六_11笔记.typ` 不动，它是原件）；
3. `build.json` 的 `typ` 指向 `课堂笔记.typ`，整条链（scaffold / build / verify /
   selftest / gen_shell）都以它为真源；
4. 要把新写的内容回写时，**只改 `课堂笔记.typ`**，再 `typst compile` 验证。

**为什么不让 `build.json` 直接指向 `算法六_11笔记.typ`**：仓库惯例是「每讲的
`课堂笔记.typ` 是当前版本」，`selftest.py`、`sed`/`grep` 脚本、以及人找文件时
都按这个名字来。留一个指向另一份的配置，下一个人一定会改错那一份。

**判据**：`selftest.py` 对「空壳 typ」只给提示、不判红（那条判据的用意），
所以这一步**没有机器兜底**——看到 `0 题 / 0 图 / 0 代码` 且带「空壳 typ」提示时，
不要以为「本讲没什么内容」，先去看同目录有没有 `*_NN笔记.typ`。

---

### D18 同目录的 `录音转写.txt` 可能是**别的讲次**的（v14 新增）

**症状**：算法七第 9 讲（数学：斐波那契公约数 + 容斥）的目录里，
`录音转写.txt` 通篇在讲「手套配对」「背包 DP 的 01 / 完全背包回顾」「云朵（并查集 + 01 背包）」
「划分两个等和子集」「多米诺骨牌」「小杨买饮料」——**和 typ、和纪要的主题完全不是一回事**。
如果照着它写，整份笔记会变成另一讲的笔记，而 `verify.py` 一句话都不会说
（它只比题号、代码、图数，不比正文讲得对不对）。

**判断依据**（两条都要）：

1. `.recap/` 里的纪要标题与 typ 的 `title:` 是否同一主题
   （本次：纪要「斐波那契公约数与容斥原理」 ↔ typ「第9讲 数学」+ 四道数论题 ✓）；
2. 纪要用 `createTimeMs` 换算的时间是否落在该班次
   （本次 `1795825942935 → 2026-11-28 08:32`，正是 `周六/0830算法七` 的上课时段 ✓）。

**纪律**：转写文件是**辅助材料，默认不可信**——它可能是上一讲留下的、
也可能是别的班次的。正文一律以 r.qq.com 纪要 + 教师 typ 为准；
只有「纪要打不开、typ 又是空壳」时，才拿转写当线索，并且先核对主题。

**顺带一条**：转写里的 `……` 类残句（「他指的是 X」「比如说 2 的 2022482」）是语音识别噪声，
不要试图把它们写成正文。

---

### D19 有速度问题先量：v15 的账（算法七第 9 讲复跑）

同一讲、同一台机器，**只改流程不改判据**：

| 路径 | v14.1 | v15 | 改了什么 |
| --- | --- | --- | --- |
| `bootstrap.py`（铺场 6 步） | 1.1 s | **0.1 s** | 六步在本进程 `runpy`（Windows 上 4.2 → 1.0 s，进程创建占大头） |
| `iterate.py` 默认 | 2.9 s | 4.4 s | 多了 `fig_preview`（1.4 s，12 个 figure 拼一张图）——**用 1.4 s 换掉 4 次手工截图** |
| `selftest.py --root`（13 讲） | 3.2 s | 2.2 s | 依赖自检换成进程内（不再每步起子进程） |
| 换机器第一次跑 | 卡在缺 playwright，约 **10 分钟** | `doctor.py --fix` 一条命令 | 装完记下解释器，之后全自动切换 |

**人肉那部分才是大头**（同一讲实测）：

| 环节 | v14.1 | v15 |
| --- | --- | --- |
| 读材料 | 纪要 9 KB + 转写 30 KB（其中 30 KB 是**别的讲次**）+ typ 6 KB | 一页 brief（纪要原文已按题归好；转写被明确标为无关） |
| 搬图 | 手写 12 条映射表 | `--auto`，人只核打印出来的那张表 |
| 找 CSS 缺陷 | 截 4 次图、读 4 张 | 生成器硬判据 + `figures.png` 一张图 |
| 写正文 | 从零写约 6 KB | 骨架已预填（`typ` 有讲解时 2580 字直接到位） |

**结论**：机器侧已经不是瓶颈（0.1 s + 4.4 s）。再往上压，压的只能是「人要不要写
1500 字/题」——那是内容，不是流程。

---

### D20 图件联系图：一张图看完所有 figure（v15 新增）

整页联系图（`screen_preview`，16 屏拼一张）能看出「版面塌了」，但**看不出单个
figure 里元素挤成一团**——上一讲为此手工截了 4 次图。`fig_preview.py` 把每个
`figure.dv` 单独截图、等比缩放到 380 px、带编号与 id 拼成一张（12 个图 ≈ 2160×786），
同时算四条几何：尺寸为 0 / 内容横向溢出 / 裸元素占比 / 文字过少。

实测 1.4 s，读图成本从「找坐标 → crop → read_image ×4」变成「read_image ×1」。

---

### D21 「按表搬运」不该让人写表：图件归位自动化（v15 新增）

v14 的流程是「brief 给一列『所在小节』→ 人写一张 `图id=题号` 的映射表 → `--map`」。
那张表 90% 的条目是机械的——**纪要的小节标题里就有题名**：

| 图 | 所在小节 | 归到 |
| --- | --- | --- |
| `prison-complement` | 3.1越狱：正难则反 | A0923 |
| `gcd-lcm-scale` | 3.2GCD 与 LCM：缩放后逐因子计数 | A2005 |
| `mod-trap` | 1.1题意与取模陷阱 | A1663 ← **随 H2**（「作业讲评 · 斐波那契公约数」） |
| `ie-venn` | 2.1从两集合到一般形式 | 知识纲要 ← 归不到题的「理论节」 |

所以 `place_figures --auto` 用 `gen_brief.assign_sections` 的归属结果直接搬，
12/12 全对；`--map` 仍然保留给「表里看出一处不对」的情况。

注意 **H3 要随 H2**：`1.1题意与取模陷阱` 里一个题名都没有，硬按题名匹配会给它
塞一个随机的题号（本讲第一版塞给了 A2005，整段正文就从作业讲评里消失了）。

---

### D22 `scaffold --force` 会把 `lesson.css` 冲掉——人写的文件没做保护（v15.1 新增）

**症状**：给本讲的「二进制拆解」图补了 4 条样式（格子收窄、胶囊换行），
`bootstrap --force` 一跑，页面当场回到旧样子：横向溢出、胶囊压到相邻格子。
而 build / verify 全绿，**什么提示都没有**。

**根因**：`scaffold.py` 把 `lesson.css` 当作「自己生成的文件」写进 `files` 字典，
`--force` 时无条件覆盖。而 skill 的定位恰恰是「`lesson.css` 放**这一讲才需要**的修正」——
那是人写的。

**修法**：已存在就保留（只在缺 `.todo` 基础块时把基础块补在前面）。
`--force` 的含义收窄为「覆盖**生成的**分段与 build.json」，不碰人写的文件。

**教训**：一个目录里同时有「生成物」和「人写物」时，要在代码里**分清楚**，
不能靠「反正 --force 是重来」。判断依据是「删了它会不会丢东西」。

---

### D23 搬图时图注留在原地：块的边界没算上 `<!-- prefill：图注… -->`（v15.1 新增）

**症状**：用 `--map` 把 6 张图搬进题卡，3 张走了之后**图注留在「待归位」PART 里**
——页面上凭空多出一句「起点+终点与起点+长度均需平方级空间…」，却没有图。

**根因**：`place_figures.block_pattern()` 认为一个图块是「注释行 + 占位符 + 可选图注」。
而 `scaffold --prefill` 写 prefilled 图注时会在中间多一行
`<!-- prefill：图注取自纪要的 data-visual-relation -->`，
于是正则匹配到占位符就停了，图注没被算进块里。

**修法**：块的正则加上 `(?:<!-- prefill：[^\n]*-->\n)?`。

**教训**：「一块 HTML」的边界要靠**内容生成器**来定义，不能靠肉眼数标签。
改生成器的输出结构时，所有「按块搬运」的脚本都要跟着看一眼。

---

### D24 回写 typ 时，`i<m` 会被 Typst 当成 label（v15.1 新增）

**症状**：`typst compile` 报 `error: unclosed label`，指着 `#warn[… i<m 时窗口还不满 …]`
里 `i<m` 的那个 `<`。

**根因**：Typst 的行内标记里 `<名称>` 是 **label**（交叉引用用）。正文写 `i<m` 时，
`<m 时窗口还不满…` 被当成一个没闭合的 label 一路吃下去，编译直接失败。

**修法**：转义成 `i \< m`，或者放进反引号 `` `i < m` ``（更推荐：代码式的比较本来就该用反引号）。

**同类**：`>>=`、`<<`、`a<b` 都在代码围栏/反引号里才安全。回写 typ 的三条老规矩
（公式不进数学模式、粗体单星、`_` 不当强调）之外，现在再加一条：**`<` 要么进反引号、
要么转义**。

---

### D25 正文草稿：把「敲 2500 字」换成「改 2500 字」（v15.2 新增）

v15.1 实测一讲 25 分钟，其中**约 15 分钟是在往 typ 里敲正文**。而那些字不是「想」出来的，
是「搬 + 改语气」——brief 里已经按题归好了纪要原文。

`gen_typ_draft.py` 把它转成 typ 草稿（`.build/typ-draft.typ`）：
`<code>` → 反引号、`<b>` → 单星、`<ul>` → `- `、`<table>` → ```text 围栏、
`step` 卡片（`<span>尝试一</span><b>起点+终点</b><p>…</p>`）整块转成一行。
`bootstrap` 自动生成，已经写过 `=== 思路分析` 的题跳过。

本讲实测：5 题一共 **3702 字草稿**（手写约 2500 字），把草稿插进 typ
`typst compile` **一次通过**（1.4 MB PDF、无警告）——这一步必须真的编译一次，
否则「草稿能贴」只是猜的。

**两条纪律**：

- **不自动写进 `课堂笔记.typ`**。草稿是「让人少打字」，不是「替人决定正文」；
  自动写入会让人跳过核对，而讲错的内容 `verify.py` 一句话都不会说。
- **`_inline()` 必须转义 `<` `>` `#` `@`**：Typst 里 `<x>` 是 label、
  `#` 是表达式、`@` 是引用。纪要有 `i<m` 这种写法，不转义直接 `typst compile`
  就报 `unclosed label`（D24 同一个坑）。

---

### D26 「省时间」的功能，先用真实素材量一次（v15.3 新增）

预填、别名、自动归位这类功能有个共同点：**失效时不报错，只是没省下时间**。
v15 的别名表缺了「关键思路」，于是 19 份真实 typ 里 18 份预填 0 字，
而 CHANGELOG 连着两轮写着「预填已提速」。现在的做法：

```bash
# 拿全部真实 typ 量一遍「预填到底给了多少字」（不需要纪要）
python3 - <<'EOF'
import glob, re, sys; sys.path.insert(0, 'scripts'); import typst_html
for f in glob.glob('<笔记根>/**/*笔记*.typ', recursive=True):
    info = typst_html.parse_lesson(open(f, encoding='utf-8').read())
    print(f, sum(len(re.sub(r'<[^>]+>', '', v['body'] + v['purpose'])) for v in info.values()))
EOF
```

数字为 0 而 typ 里明明有正文，就是「名字/结构对不上」——去改解析器，
别急着让人多写。这条与 D19（有速度问题先量）是一对：D19 量**机器**，这条量**省下来的那一步**。


### D27 提速要有可重复的跑道：固定输入 + 硬阈值（v15.4 新增）

「这次快了 3 秒」如果没有固定输入，就只是叙事。v15 的账是拿历史讲次事后算的，
所以 v15.3 才发现「预填从来没生效」。现在每一轮的默认动作：

```bash
python scripts/rehearse.py          # 铺场→代填易错点→build/verify，约 1 s
python scripts/rehearse.py --full   # 动过浏览器层 / 发版前
```

`bench/lecture/` 是固定输入（合成讲次），`rehearse.py` 顶部是硬阈值
（预填字数 / 卡数 / 图件数 / 代填后 TODO）。**改动解析或预填后先跑它**：
数字对不上就是判据变了，不是「差不多」。


### D28 回写完成的标准是「能从 typ 重建」，不是「typ 里有了」（v15.6 新增）

**症状**：`#warn[…]` 确实写进了 `课堂笔记.typ`，`typst compile` 也过，
但页面上的易错点还是空的——因为插到了 `=== 代码实现` 里、或者插在 `==` 上一题的末尾。

**根因**：回写测试的是「写进去了没有」，而真实要求是「页面从 typ 重建出来还是对的样子」。
`typst compile` 只验语法，不验**位置**和**归属**。

**做法**（`gen_typ_back.py --apply` 之后固定两步）：

```bash
python scripts/bootstrap.py --root . --force   # 从 typ 重建
python scripts/iterate.py --fast               # 必须仍全绿
```

`rehearse.py` 已经把这条做成断言：回写后重建，页面上必须还能找到写进去的那句话。

**教训**：单向的「写入」几乎总能用；闭环的「写入 → 从我这里重建」才能证明写对了位置。
和 C2（校验器没红过）是一对：**写入也要有回读**。


### D30 轮数才是墙钟：能批量就别一题一次（v15.8 新增）

**现象**：机器侧一轮 0.5 s，但写 5 道题的易错点要 5 次编辑调用——每次都是一轮
模型往返（20~40 s）。真正花时间的不是命令，是**往返次数**。

**做法**：把「同一类、可枚举」的写入收成一个批量入口：

```bash
python scripts/set_warns.py --root . --check     # 先看清剩几题
cat warns.md | python scripts/set_warns.py --root . --stdin
```

这与 v12 的 `iterate.py`（把四个脚本串成一条）是同一个思路，只是对象从
**命令**换成了**编辑**。判断标准：如果下一步要做 N 次同类调用、而 N 次的输入
互不依赖，就该有批量入口。

**教训**：优化到后面，「少一次往返」比「少一秒命令」值钱两个数量级。


### D31 收尾的顺序本身是判据：先把页面落下来，再回写（v15.9 新增）

`finish.py` 把收尾固定成 `build → 回写 → 重建 → 校验 → 编译`。每一步的顺序都有理由：

| 顺序 | 不这么做会怎样 |
| --- | --- |
| 先 `build` 再回写 | 回写读的是**上一次**的产物：草稿还在，或文案是旧的，而 typ 被写进过期内容 |
| 先回写再 `bootstrap --force` | 只写进 typ、页面没变，看不出插错小节/转义吃字 |
| 重建后再 `verify` | 校验的是「页面」，不是「typ 里有没有」——这才是交付物 |
| 最后 `typst compile` | 回写出来的 `<` `#` `@` 转义错了，只有编译能发现 |

**教训**：多步流程里，「顺序」经常比「每一步做什么」更容易出错，也更容易被漏测。
把顺序固化进一条命令，等于把它变成判据。


### D35 只存在于 HTML 的内容，必须单独存一份（v15.20 新增）

`finish.py` 固定 `bootstrap --force` 从 typ 重建。下面这些**没有 typ 来源**：

- 题卡 `qtag`（纪要小节没命中题名时由人写）
- PART 副标题（typ 里那一节没有正文时）
- 图注（人改过语气的那条）
- 首屏 sub / description

重建一冲就没——真实讲次第一次 `finish` 就红在「qtag 又变回 `TODO 标签`」。

**修法**：`.build/overrides.json`（`scripts/set_texts.py` 写入），`scaffold` 每次重建
都读它并覆盖。原则：**只要某段内容没有「唯一真源」，就给它一个能重建的存储**，
否则「重建」这个动作会悄悄吃掉它。


### D36 「学习目标」可能是模板占位：兜底短文本只认这一种确证（v15.26 新增）

**背景**：`学习目标` 一般由 AI 助手写入（`oiAssist:note:section-ai:学习目标`）。
没重新生成时，它可能是模板：

```
掌握 …… 的原理与适用场景能独立实现 …… 模板并分析复杂度
```

拿它当首屏 sub / 摘要，页面上就是一堆省略号。

**做法**：含 `……` / `...` 就不用它兜底（回落到 `知识纲要`，都没有就留 TODO）。

**一版弯路值得记**：最初写的是「必须提到题名或标题主题的二元组」。
第八讲（算法七第 12 讲）目标写「状压 DP」、标题写「状态压缩」——同义不同字，
好目标被误判、首屏 sub 空着。**没有确证时不要上语义匹配**；
先只拦「模板占位」这种一眼可判的。

配套：整句超过 56 字时取**第一个分句**（`说清状压 DP 的两个硬门槛——…`
→ `说清状压 DP 的两个硬门槛`）。分句是完整语义，不需要省略号。


### C48 `img.decode()` 对懒加载图**永不 settle**：整轮挂死，不报错（v15.33 新增）

**症状**：`browser_check.py` 跑一份历史产物，**25 分钟没有任何输出**，最后手工 `pkill`。
不是报错、不是超时——进程活着，CPU 几乎为 0，就是不动。

**根因**：等待「图片解码完成」写的是

```js
await Promise.all([...document.images].map(i => i.decode().catch(() => {})));
```

而 `loading="lazy"` 的图**只要没进过视口就永远不会开始加载**。对一张没开始加载的图，
`decode()` 返回的 Promise **既不 resolve 也不 reject**——所以 `.catch()` 救不回来，
`page.evaluate` 就一直等下去。`verify.py` 的「无 lazy 板书图」是静态判据，它**报了**，
但浏览器层已经先卡死了（`iterate` 里 verify 排在前面，所以真跑时不会撞上；
手工单跑 `browser_check` 就会）。

**修法**：`scripts/_pagewait.py`，三件事：

1. 先就地 `i.loading = 'eager'`（属性一改，浏览器立刻开始解码）；
2. `Promise.all(decode)` 外面套 `Promise.race(超时 4 s)`；
3. 返回 `{timeout, lazy, undecoded}`，让调用方判红（browser_check）或只提示（截图脚本）。

**为什么做成一个模块**：这段等待原来抄在**五个**脚本里
（`browser_check` / `iterate` / `screen_preview` / `fig_preview` / `to_pdf`），
五份一模一样，于是同一个坑在五处同时存在。与 C35「同一个依赖两条路径各推一遍」同族。

**顺带修的第二个坑**：`browser_check.py` 与 `screen_preview.py` 把
`from playwright.sync_api import ...` 放在**文件顶部**，而 `_deps.ensure()` 在它**下面**——
缺依赖的机器上，先抛 `ModuleNotFoundError`，`ensure()` 的 `os.execv` 换解释器根本轮不上。
实测：`rehearse --full` 用裸解释器起子进程调 `browser_check --selfcheck`，0.08 s 就死在 import。
**凡是「入口会换解释器」的脚本，依赖导入必须排在 `ensure()` 之后。**


### C49 桌面版全绿的图件，在 390px 可能已经塌成一条——判据只在 1280 跑（v15.33 新增）

**症状**（算法四第 10 讲，两个真缺陷）：

- 双指针图在手机上，头/骑士两串格子被压成**一竖条**（每行一个），整张图高 527px（桌面 221px）；
- 选书图 5 张人卡里 `A·书1` 的文字**互相压住**（4 对）。

而 `verify.py` 全绿、`browser_check` 全绿、`fig_preview` 全绿，**桌面版完全正常**。
这两处最后是**手工把视口切到 390 截图**才发现的。

**根因**：`fig_preview` 固定 1280 视口（图件按桌面版式截图）；`browser_check` 的
`移动 390` 那一组只查「整页横向溢出」「板书图解码」「SVG 文字越界」「元素撑破视口」——
**图件自己内部**的挤压与重叠，四条都不管（页面没横向溢出，元素也没超出视口）。

**修法**：`browser_check.geometry()` 新增两条，跟着 `移动 390` 自动跑：

| 判据 | 口径 |
| --- | --- |
| 图件子元素不压出图框 | 参照物是 `figure.dv` 的边框（与 SVG 文字那条同一口径）；跳过 svg 内部、滚动容器、`inline` 与 `absolute` |
| 图件内文字不互相压住 | 按**行**取 `Range.getClientRects()`，丢掉 <8px 碎片，交叠 > 小矩形 40% 才算 |

**校准过程（这步不能省）**：拿仓库 **16 份历史产物**在 1280 / 390 各跑一遍——
压出图框 0/16 命中（只在「剥掉修正」的坏版本上命中 2 个图），说明不是常响的警报；
文字重叠最初 4/16 命中，查下来 **3 份是假阳性**：一段折成两行的文字，
整段包围盒横跨两行、把右边那一列「罩」进了重叠区（`prime-exp-count` 的
「质因子 2，e=2」与右侧式子，其实各在各的行里）。改成**按行**取矩形后 0/16。
最后一份真命中（`operation-demo` 的 `5` 与 `H=5`）用 <8px 碎片过滤掉。

**教训**：C25（裸元素比例误报）、C45（量盒子不量字形）之后的第三例——
**判据的测量口径要跟「人在屏幕上看什么」一致**。一段折行的文字，人看到的是两行，
包围盒看到的是一块；拿包围盒比，就会持续报警。


### C50 浏览器起不来：`launch()` 不读 `OI_CHROME`，也不认非标准目录名（v15.34 新增）

**症状**（同一台机器，三个入口三种说法）：

```
doctor.py         ✗ chromium 缺（…\browsers\chromium-1223\chrome-win64\chrome.exe 不存在）
browser_check.py  Error: Executable doesn't exist at …\chromium_headless_shell-1223\…
to_pdf.py --pdf   找不到 Chromium（请用 --chrome 或设置 OI_CHROME）
```

而磁盘上 `browsers/chromium-1226/` 与 `chromium_headless_shell-1226/` 都完好、
`DEPENDENCIES_VALIDATED` 也在。设 `OI_CHROME` 也没用——`p.chromium.launch()` 根本不读它。

**根因**：playwright 的 `launch()` 按**库里自带的版本号**拼目录，
`browsers/chromium-<rev>/` 与 `chromium_headless_shell-<rev>/`（无头模式优先找后者）。
宿主升过浏览器、或换过 playwright 版本时，`rev` 两边对不上，
`PLAYWRIGHT_BROWSERS_PATH` 指对了目录也白搭。`doctor` 的探针问的是同一个
`executable_path`，所以一起错。`find_chrome()` 里「先问 playwright」这一步（C35）
也因此退化成「永远拿不到」。

**修法**：每个入口一份 `_find_chrome()` + `_launch(p)`，取**第一个真实存在的文件**：

```python
cands = [os.environ.get('OI_CHROME')]
for b in (os.environ.get('PLAYWRIGHT_BROWSERS_PATH'),
          '~/.office-raccoon/agent/browsers', '~/AppData/Local/ms-playwright'):
    for pat in ('chromium-*/chrome-win64/chrome.exe',
                'chromium_headless_shell-*/chrome-headless-shell-win64/chrome-headless-shell.exe'):
        cands += sorted(glob.glob(os.path.join(b, pat)), reverse=True)   # 版本号大的在前
exe = next((c for c in cands if c and os.path.exists(c)), None) or playwright_executable_path()
```

- `browser_check` / `screen_preview` / `iterate` / `fig_preview` 用 `_launch(p)`；
- `to_pdf.find_chrome()` 复用同一套候选（异步 `launch` 前再兜一次）；
- `doctor.probe()` 找不到的时候也按磁盘扫一遍，否则它会**持续误报缺浏览器**。

`reverse=True` 不只是「取最新」：没有排序时 `sorted()` 会拿到 `chromium-1000` 这类
旧目录，一样起得来但版本可能不匹配。

**反向测试**：`env -u OI_CHROME` 跑 `iterate.py` 全绿（9.9 s，含浏览器层与联系图）；
`--pdf` 也跑通（18.1 s，7 张图 / 0 越界 / 半空页 0）。这两个例子说明**不靠环境变量**。

### C51 `console` 事件的 `text` 是属性，不是方法——判据对任何页面都红（v15.34 新增）

**症状**：`browser_check` 第 0 组永远红，但报的不是真错误：

```
无 JS 错误   ✗  ['console: <bound method text of <ConsoleMessage type=error
                  text=Failed to load resource: the server responded with a status of 404 …>>']
```

**根因**：playwright Python 里 `ConsoleMessage.text` 在同步 API 上是**属性**
（`Text` 基类把 JS API 的 `text()` 包成 property），而 `ConsoleMessageImpl.text` 是方法。
写成 `m.text` 得到的是 bound method；字符串化之后就是上面那一串。
这个 404 本身是 `favicon.ico`——服务根没有它是常态，不是页面缺陷。

**修法**：`m.text` 取到值后 `isinstance(t, str)` 才采信；`location.url` 或文本里含
`favicon` 的直接跳过。**别顺手把「所有 404」都忽略**——图片/脚本 404 是真缺陷。

**为什么值得记**：这条判据的失效方式是「永远红、但不是因为页面坏」。
和 C25 / C45 正好相反——那两条是**永远绿**。两种都让「机器全绿」失去意义，
但方向相反，排查时要先问一句「它是从来不响，还是每次都响」。



## E 类：真机/容器里打不开（不是标准浏览器的问题）

### E1 微信打开 .html 只剩纯文字：样式整段被丢掉

**现象**：同一份产物，Chrome 里逐元素比对全部正常，`verify` / `browser_check` 全绿；
发到微信里点开附件，只有文字，配色、卡片、目录全没了。

**根因（对比实验确认，不是推测）**：微信打开 `.html` 附件走的是受限的「文件预览」，
不是完整浏览器。两个因素各自都能让整段样式被丢弃：

| 因素 | 表现 | 处理 |
| --- | --- | --- |
| `<style>` 出现**多份** | 只认第一份，后面的（或整段）被丢掉 | 合并成一份 |
| 样式**注释里出现 `<style>` 之类的标签字样** | 解析器把它当标签，整段样式被吞 | 注释整体去掉 |

典型触发点就在生成器自己身上：`gen_figure_css.py` 的头部注释写着
「来源：`<纪要>.html` 的 `<style>`」。这一行在 Chrome 里完全无害，
在微信里足以让全页失去样式。

**修法（v15.37，落在 `build.py`，不在产物上手工改）**：

- `wechat_safe(page)` 在落盘前把全部 `<style>` 合并成一份；
- CSS 注释用**扫描器**去掉（跟踪 `'` / `"`，跳过 `url("a/*b.css")` 这类字符串），
  不按花括号切分——注释里的 `{` `}` 正是「变量块被当成注释吞掉」的来源；
- HTML 注释一并去掉（对读者没有信息，却可能在受限环境里被误读）；
- `verify.py` 第 5 组新增两条硬判据：**样式块唯一**、**样式内无标签字样**；
  `regress.py` 新增「微信样式」一格（注入第二份 `<style>` + 标签字样，必须判红）。

**踩过的弯路，别再走一遍**：曾怀疑深色模式冲突、`var()` 不被支持、CSS 体积达上限，
逐个实验后全部推翻；其中一次改深色主题还把整页改白了。**先比文件本身的结构
（几份样式、注释里有什么、多大），再谈特性支持。**

**两条纪律**：

1. **校验对象是发出去的那一份**。手边带注释的调试版全绿没有意义——学生拿到的是分发版，
   判据就该盯着分发版（现在 `build.py` 直接产出干净版，两者合一）。
2. **改模板只改内容段**。覆盖 `template.html` 时整份重写会丢 `<head>` 外壳，
   目录、meta、样式入口一起消失。自查两条：页面里有没有 `<head>`、有没有目录。

**同族的几个静默问题**（都表现为「页面不报错、脚本全绿」）：
变量展开顺序写反（写死的浅色盖掉深色主题）、深色样式被注到 `<style>` 之外、
`VAR_ALIAS` 少一批色变量（箭头线 / 代码边框无声消失）、CSS 注释里出现花括号。
处理原则一致：**从生成端修，并在 `verify.py` 里留一条能对坏文件开火的判据。**

### 验证清单补两条

- [ ] 产物里 `<style>` **只有一份**（`verify` 的「样式块唯一（微信预览）」）
- [ ] 样式里没有 `<` 开头的标签字样（`verify` 的「样式内无标签字样（微信预览）」）；
      发微信前用手机实际打开一次附件，确认不是纯文字

## 附录：历史产物怎么救（别急着重建）

### 旧成品就地小修（`.build` 是 v14 之前形态时）

**什么时候走这条路**：`selftest.py` 的 `_build_state()` 判成 `legacy`（`.build/build.json`
里没有 `typ` 键），或者干脆没有 `.build`。想重建得先 `bootstrap --force --accept-legacy`，
而旧页面里**常常有一段正文只存在于页面里**——实测算法四第 12 讲有 1631 字、
算法六第 12 讲有 1841 字，重建就没了。能就地修的缺陷就别为它重造整页。

**三处能就地修、且修完判据真的变绿的**：

| 症状 | 改法 | 实测 |
| --- | --- | --- |
| 标签配平：多了闭合标签 | **删靠前那个，不是末尾那个** | 算法四 12：删第 1024 行的 `</section>` 后 `part3` 恰好容纳 A0687/A0932/A0689 四张卡；删末尾那个则三张卡全部失去 `section.part` 归属 |
| 板书图带 `loading="lazy"` | 全部改 `eager`（打印会缺图） | 算法四 12 的 8 张 |
| 样式块多份、或注释里有标签字样 | `import build` 后调 `build.wechat_safe(page)`——**与 `build.py` 落盘用的是同一个函数**，不要手写正则去注释 | 算法七 10：19 种标签字样清零，CSS 变量链与 390 宽检查全绿 |

**为什么删靠前那个**：多余的闭合标签把 `section.part` 提前关掉，落在其后的题卡
就掉到任何小节之外。末尾那个是"正常的收尾"，删它等于把小节的收尾弄丢。
判断方法不是看行号，而是**数每个 `section.part` 里各有多少张 `.card`**。

**查看器（`板书图可放大`）：先数一眼，再决定，别一律「重建才有」**

| 原件里注入件几份（`verify.viewer_copies(页面所有 script 文本)`） | 处置 | 实测（verify 与浏览器层都跑过） |
| --- | --- | --- |
| `0` —— 真没有 | `python scripts/sanitize.py "<页面>" --zoom --out 修好.html`（v15.59 起一条命令；它顺带合并样式块，写完自己比内容指纹） | 算法四 12（8 张板书）与算法七 10（5 张）：补完两边**全部通过 ✓**，内容指纹（题号 / 板书图数 / 正文可见字数）逐项不变 |
| `1` —— 已经有一份 | **别注**，注了就变成两份（`--zoom` 自己会跳过并说明） | 算法六 12：它本来就有一份**好的**查看器（浏览器层全过，双击 2.40），唯一缺陷是多一份 `<style>`（`.bz-view` 字样有 5 处，是 CSS 规则与运行时字符串，不是五份注入件） |

由此得出一条省事得多的结论：**算法六第 12 讲不需要重建**。它的页面只差「样式块唯一」，
`build.wechat_safe()` 就地合并即可——内容零改动（4 题 / 7 张板书 / 8228 字逐字不变），
verify 与浏览器层双双全过。原先那句「这讲只能重建」只对**把正文搬进 typ** 这件事成立，
对**学生手上那份页面**不成立。

**叠加会怎样（我踩过，记下来免得下一个人再踩）**：往一份已有查看器的页面里再注入
`zoom.html`，注入件从 1 份变 2 份（`.bz-view` 字样 5 → 10）。这时：

```
verify   → 板书图可放大 ✓（它只查「样式里有 .bz-view、脚本里绑了 img.board-img」）
浏览器层 → 双击能放大 ✗ scale=1.00    ← 事件到了，缩放没发生
```

探针抓住的现场（真实 `page.mouse.dblclick` vs 直接派发）：

| 页面 | 真实双击 | 直接派发给 `.bz-view` | hint 文本 |
| --- | --- | --- | --- |
| 叠加两份的页面 | `dblclick@DIV.bz-view` 到了，`scale` 仍 1.00 | `scale(2.4)` 正常 | 「滚轮或双击放大某处」不变 |
| 只有一份的页面 | `scale(2.4)` 正常 | 反而 `fit()` 回 1 | 「240% · 拖动平移…」 |

**判据会绿，学生点上去没反应**——比多一条红还糟。

v15.58 起这条坑由判据守着：`verify` 5f 组新增「查看器只一份」，按注入件特征行
`querySelectorAll('img.board-img')` 数**份数**，≥2 直接红并写明几份。
所以现在「注错了」自己会被抓住，不用靠人记得这段话。

**就地修是一条命令，别再手写脚本**（v15.59）：

```
python scripts/sanitize.py "<这份页面>" --zoom --out 修好.html
```

它自己数份数（已有一份就跳过并说明）、顺带合并样式块、写之前比一次内容指纹
（题卡数 / 板书图数 / 可见字数 / 文字摘要，任何一项变了就拒绝写出）。
`--in-place` 才覆盖原件，且先留 `.bak-YYYYMMDD-HHMMSS`。

两个坑都在这条命令里踩过、也都修进去了：

- **注完必须再合并一次样式**。查看器自己带一个 `<style>`，往「只有一份样式」的
  页面里注完就变成两份——微信文件预览又会整段丢样式。所以「要不要合并」的判断
  必须在注入**之后**再做（实测：按注入前的份数判断，算法四 12 会留下两份）。
- **别按子串数板书图**。`wechat_safe()` 会删 HTML 注释，而注释里常写着
  `board-img`；按子串数就会误判成「少了一张图」而拒绝写出（算法六 12 实测）。
  要数 `<img … board-img …>` 标签。

**这一段的教训比结论值钱**：我连着两轮把审计那一行的第一条红当成了整页结论
（它写的是「样式块唯一」，我据此认定「它连查看器都缺」），于是多做了一步、
把好好的查看器搞坏了。v15.56 起审计结论最多列**两条**红判据，超了写「等 N 条」；
但真要判断「这一讲还差什么」，**跑一遍 `verify` 自己看**，别从摘要推断。

**题名那条不是缺陷，是判据当初太严（v15.55 实测更正）**：一度以为卡名「ST表1 · 区间最大值」
是旧 build 把 qtag 拼进题名，于是它一直被当成「等重建」。翻这份讲次的
`.build/part3b.html` 才看清——**手写分段里就是这么写的**：
`<h3 class="qtitle">ST表1 · 区间最大值</h3>`，同一份里还有「快速幂 | 取余运算」。
后缀是给学生的题面提示，不是错。现在 `verify.title_ok()` 的规则是
「逐字相同，或以 typ 题名开头 + 分隔符（`· ｜ — ： （`）」，截断与换题照旧红。
顺手记一条方法论：**归因也要有据**——「旧构建落后」这四个字能让一条真缺陷
安全地躺很久，而它可能只是判据写窄了。

**两条纪律**：

1. **动手前先备份**：原件复制成 `<文件名>.bak-<YYYYmmdd-HHMMSS>` 放同目录，
   用 SHA256 核对备份与原件一致；改完再核一次「新件 ≠ 原件」。
2. **改完必须两步验收**：`verify.py` 与 `browser_check.py` 都要跑。
   去注释会动到 `@media`、变量块附近的文本，静态判据绿了不等于版面没塌
   ——浏览器层要确认横向溢出 0、板书图全部解码、SVG 文字不越框。

## 验证清单（交付前逐条打勾）

- [ ] typ 启用图 = 页面板书图，一张不差
- [ ] 4 段 AC 代码逐字一致，且取自正确的 `pre.code`
- [ ] 页面无外链、无残留占位符
- [ ] Demo 数值与图注一致，且由边表现算
- [ ] 1280 / 390 两个宽度无横向溢出
- [ ] 所有 `getElementById` 目标在 DOM 中存在，且**是真实 `id` 属性**（不是 `data-visual-id`）
- [ ] 点类 Demo 用**真坐标**点过（`page.mouse.click`），不只用 `dispatchEvent`
- [ ] 题名与 typ 逐字一致
- [ ] typ 里被 `//` 注释掉的图都看过一遍，确认不是数据范围补充
- [ ] PDF 页数、A4 尺寸、图片对象数、0 越界（`pdf_audit.py`）
- [ ] PDF 无填充率 < 20% 的无法解释页
- [ ] 板书图没有黑底（RGBA 已垫白）
- [ ] Demo 的输入数据是题目样例，读数与题面输出一致
- [ ] 点 Demo 里的**文字/数字**也能触发（不只点边缘）
- [ ] 页面无重复 `id`
- [ ] 回写 typ 后 `typst compile` 通过
- [ ] 回写 typ 后 `typst compile` **没有** `no text within stars` 警告（`**` 会静默丢加粗）
- [ ] 样式表里没有 `--x: var(--x)` 自引用（否则 SVG 整条变黑底）
- [ ] PDF **逐页渲染抽看过关键页**（`verify`/`pdf_audit` 全绿也可能有黑底条）
- [ ] PDF 页数与上一讲同量级；同样的内容页数暴涨 = 某块被撑开了（见 B1）
- [ ] `verify.py` 在故意改坏后能变红
- [ ] **标签配平**：产物里 `div/section/table/details` 开闭净差为 0（`verify.py` 第 1 组）
- [ ] **每张题卡自带** `.spec` / `pre.code` / `details.board`（`verify.py` 第 1 组）
- [ ] **半空页 0**（`pdf_audit.py` 的「半空页」一行，末页豁免）
- [ ] 单图板书块是 `break-inside:avoid`，`.multi` 才是 `auto`（见 B0b）
- [ ] 打印时 `.chain` 是**纵向**（`.chain` 在 extra.css 里是 flex，不是 grid，见 B0c）
- [ ] PART 副标题占宽 > 60%、不竖排（见 B0d）
- [ ] 没有 `viewbox=` 小写（`extract_figures.py` 已自动修，见 B0e）
- [ ] `board_h` 是逐讲调过的值，不是直接照抄上一讲
- [ ] `gen_figure_css.py` 带了 `--append assets/figure.css`，且 `.fx` 的 `backgroundColor` 不是 transparent（见 A9）
- [ ] 样式表里没有**跨层成环**（`--a:var(--b)` 配上别处的 `--b:var(--a)`）——`verify.py` 第 5 组「引用链不成环」（见 A13）
- [ ] 图件里**有底色**的容器，字/底对比度 ≥ 2；2~3 的提醒逐条看过（`browser_check.py` 第 6 组，见 A7 / A14）
- [ ] 输出里 `@media all{…}` 的条数不多于纪要原文（`gen_figure_css.py` 末尾自检，见 A11）
- [ ] 脚本**动态建出来**的格子（`.dcell` / `.tile` / `.cell`）有边框和尺寸，不是一行贴着的小字（见 A12）
- [ ] Demo 末尾有「重置」按钮时，「控件触发后有反应」仍是绿的（判据要比每次点击的**前后**，见 C15）
- [ ] 桌面端（1280px）流程图 `flex-direction` 是 `row`、`.sgrid` 是两列——不是竖排/单列（见 B0f）
- [ ] 图件样式表里没有裸的 `h1` / `nav a` / `th,td` / `button` 选择器，都有 `figure.dv ` 前缀（见 B0g）
- [ ] 动态创建的类（`className=` / `classList.add`）在样式表里也有规则（见 B0h）
- [ ] 两张竖版板书**各用一个** `details.board`，不是挤在一个 `.multi` 里（见 B0i）
- [ ] `verify` 打出的 id 名单是**完整的**（不是 1 个），交互 figure 数 ≥ 实际 Demo 数（见 C6）
- [ ] 所有 `.callout` 的标签 ≤ 12 字，正文宽度 > 160px（见 D8）
- [ ] AC 代码**逐字**等于 typ（只查搬运错误；代码本身已在 OJ 验过，见 D9）
- [ ] 确认交付物是 HTML 还是 PDF：只发 HTML 且无人打印 → `--html-only`（见 D10）；
      有人可能打印 → 必须跑完整流程（半空页只有打印层看得见）
- [ ] 从纪要抄来的 `app.js` 删掉了「给所有 `pre.code` 重新着色」那一段，复制按钮能点（见 D12）
- [ ] `progress.py` 报的那一档**写在交付说明里**（草稿档 / 讲透档，见 D13）
- [ ] 图件里没有「浅底浅字」：`browser_check` 的对比度项全绿（见 A17）
- [ ] 题卡开头没有「题意」与「任务」同一句写两遍（见 D33）
- [ ] 手写的 qtag / PART 副标题 / 图注已进 `.build/overrides.json`，重建后还在（见 D35）
- [ ] 回写后 `typst compile` 没有因 `_` `^` 转义报 `unclosed delimiter`（见 C42）
- [ ] 回写 typ 后 `git diff` 没有「整份文件都改了」的换行噪声（见 C38）
- [ ] 用 typ 草稿时没有出现重复题号（`typ_skeleton.py` 的题数没变；见 C37）
- [ ] 纯文字纪要（没有 figure）也能 `bootstrap` + `iterate --fast` 全绿（见 C36）
- [ ] 需要打印时跑过 `iterate.py --pdf`（或 `rehearse.py --full --pdf`），pdf_audit 通过（见 C35）
- [ ] 收尾跑的是 `finish.py`（不用再手敲 4 条命令），且它报「回写 N 题 ｜ 重建 ✓ ｜ 校验 ✓」
- [ ] `gen_typ_back.py --apply` 之后，`bootstrap --force` 重建、`iterate --fast` 仍全绿，
      且页面上能找到回写的那句话（见 D28）
- [ ] `python scripts/rehearse.py` 通过（预填字数 / 图件数 / 代填后 TODO / 易错候选 / 作业提示 / 回写闭环都在阈值内，见 D27）
- [ ] 「作业布置」里的 `== A1234 …（作业提示）` 没被做成空题卡（见 C33）
- [ ] 页脚不是「TODO 教师 · TODO 年月」（见 C31）
- [ ] 页面上没有「草稿」字样（`verify` 的「正文无『草稿』字样」；回写前也拒写草稿，见 D29）
- [ ] `set_warns.py --check` 里每道题都是「成品」或「typ 已有 #warn」（没有「待写/草稿」）
- [ ] `scaffold.py` 报的预填**不是 0 张卡 / 0 字**（0 就说明 typ 的小节名没被认出来，见 C28；
      `python scripts/selftest.py --prefill` 先确认解析器没退化）
- [ ] `scaffold.py` 报的 TODO 行数 = 页面上黄底 + 字面 TODO 的实际条数（见 C29）
- [ ] `iterate.py` 的 `fig_preview` 找到了产物（不是「没找到 *课堂笔记.html」，见 C30）
- [ ] `scaffold.py` 生成的 TODO 已清零（`verify` 的「无残留 TODO」）
- [ ] `verify` 报的 id 数是**两位数量级**（本讲 31 个），不是 1 个——包装函数换名字会退回去（见 C7）
- [ ] `extract_figures.py` 报「引用的 N 个 id 全部有归属」里 **N 不是 0**（空集永远满足「全部存在」，见 C7）
- [ ] 每张题卡的 `pre.code` **是这题的 AC 代码**，不是正文里的讲解片段（见 C8）
- [ ] typ 里非题目的二级标题（`== 图解`、`== 内容提要`）没被算成题目（见 C9）
- [ ] `regress.py` 的每一格都和 `verify.py` 对应判据**同一套前提**（见 C10）
- [ ] `selftest.py --root <笔记根>` 全部课次通过，且**没有一条判据恒绿**（见 C11 / C12）
- [ ] 每题的 AC 代码里都有 `main`（讲解片段一定没有，见 C8 / C11）
- [ ] 没有两题挂同一份代码（题号标错的唯一特征，见 C11）
- [ ] 「全部满足 X」的判据都单独处理了**集合为空**的情况（见 C11）
- [ ] 判据的每一格都按**本讲实际写法**决定测不测（公共类用没用、包装函数叫什么，见 C14）
- [ ] 不设任何环境变量直接跑一次 `verify.py`，能打印 ✓ 且退出码 0（见 C13）
- [ ] typ 里没有 Markdown / LaTeX 残渣：`!\[…\](…)`、`\bmod`、`\frac`（见 A10，`selftest` 会拦）
- [ ] typ 里 0 段代码 / 0 张图时，已核对同班次的 `算法六_NN笔记.typ`，确认是**没讲**而不是**没导出**（见 v11）
- [ ] 「作业讲解」这一节的存在性有依据（typ 的一级标题 + 录音开头在讲），不是凭默认（见 D14）
- [ ] 成品里没有 `scaffold.py` 留下的「图解（待归位）」PART，`parts` 里也没有 `part7.html`
- [ ] 目录顺序与 PART 顺序一致（`scaffold` 自 v15.30 起自动推；没题号重复，也没漏掉无题 PART，见 v15.30）
- [ ] 公式块 / 图解说明用的是公共层 `.formula` / `.fig-note`，`lesson.css` 里没有它们的副本（见 D15）
- [ ] 图件里的位格子 / 状态格**写出了 0 和 1**，不是只靠亮暗色区分（见 D11）
- [ ] `browser_check` 的 `移动 390` 那两组图件判据（压出图框 / 字叠字）没红；红了先看是不是
      `@media` 把某一列压成了竖排，修法写在 `lesson.css`（带 `figure.dv ` 前缀，见 C49）
- [ ] 手工单跑 `browser_check` 时**没有卡住**：卡住就是懒加载图的 `decode()` 在等（见 C48，
      判据里已有 4 s 上限）
