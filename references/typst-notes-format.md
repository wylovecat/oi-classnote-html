# 课堂笔记.typ 格式规范

OI 教学助手维护的课堂笔记格式。理解这份结构是合并的前提。

## 文件头

```typst
// ==================== 使用说明（注释不影响导出） ====================
// 【变体块】三个现成的强调块：
//   #note[内容]   灰底 —— 普通强调：作业信息、重要结论
//   #tip[内容]    浅蓝 —— 提示：思路点拨、补充说明
//   #warn[内容]   浅红 —— 易错点：易错警示、常见错误
//
// 【自动写入】带 `oiAssist:note` 标记的段落由「OI教学助手」维护：
//   · 白板工具栏「导出到笔记」写图片块；
//   · 「把当前题目代码加入课堂笔记」写代码块。
//   标记**之间**会被覆盖，标记**之外**随便写。
// ==================================================================

#import "classnote.typ": conf, note, tip, warn
#show: doc => conf(
  course: "算法四",
  title: "第12讲 倍增",
  author: "吴老师",
  date: "2026年12月",
  type: "课堂笔记",
  doc,
)
```

`title` 字段是判定班次归属的关键依据之一。

## 层级

Typst 用等号数量表示标题层级，对应 HTML 的 PART / 题目 / 小节：

| Typst | 含义 | HTML |
| --- | --- | --- |
| `= 作业讲解` | 一级小节 | `<section class="part">` |
| `== A1487 棋盘挑战` | 题目（含题号） | `.qhead` + `.qtitle` |
| `=== 板书分析` | 图片区 | `<details class="board">` |
| `=== 代码实现` | 代码区 | `.code-wrap` |

## oiAssist 标记块

三个 `// >>> oiAssist:note:*` 开始、`// <<< oiAssist:note:*` 结束，**标记之间的内容会被工具覆盖**，所以合并时只读不写。

### 图片块

```typst
// >>> oiAssist:note:image:A1487
#image("img/A1487_棋盘挑战.png", width: 85%)
// <<< oiAssist:note:image:A1487
```

一张题可能有多张，命名规则 `img/<题号>_<题目名>-p<N>.png`：

```typst
// >>> oiAssist:note:image:A0687
#image("img/A0687_ST表1.png", width: 95%)
#image("img/A0687_ST表1-p2.png", width: 95%)
// <<< oiAssist:note:image:A0687
```

### 小节图片

知识纲要这类跨题区块用 `section-image`：

```typst
// >>> oiAssist:note:section-image:知识纲要
#image("img/知识纲要.png", width: 95%)
#image("img/知识纲要-p2.png", width: 95%)
// <<< oiAssist:note:section-image:知识纲要
```

### 代码块

```typst
// >>> oiAssist:note:code:A1487
```cpp
#include <bits/stdc++.h>
...
```
// <<< oiAssist:note:code:A1487
```

**这是 AC 代码的唯一权威来源。** 抽取用：

```python
re.findall(r'```cpp\n(.*?)```', typ, re.S)
```

注意：代码里可能包含 `//` 注释，`re.S` 必须开，否则跨行匹配失败。

## 强调块

```typst
#note[
- 客观题作业：算法四12
- 编程作业：
  - A0690	ST表2
  - A0669	区间最值
- 截止时间：下次上课前
- 提交方式：爱思创OJ
]
```

映射到 HTML：

| Typst | HTML class | 颜色 |
| --- | --- | --- |
| `#note[...]` | `.callout.note` | 灰底 |
| `#tip[...]` | `.callout.tip` | 浅蓝 |
| `#warn[...]` | `.callout.warn` | 浅红 |

## classnote.typ 版式

被 `#import "classnote.typ": conf, note, tip, warn` 引入，定义：

```typst
// 代码块：行号 + 浅灰底 luma(245)
show raw.where(block: true): code => block(
  fill: luma(245),       // → #F5F5F5
  inset: 8pt,
  radius: 3pt,
  width: 100%,
  grid(
    columns: (auto, auto),
    column-gutter: 1em,
    ..for line in code.lines {
      (text(fill: gray)[#line.number], line.body),   // 行号 gray → #AAAAAA
    },
  ),
)

// 页面：A4、页脚「第 x 页 / 共 y 页」
set page(paper: "a4", margin: 2cm, numbering: "第 1 页 / 共 1 页")

// 字体：Fira Code（西文）+ Sarasa Mono SC（中文）
set text(font: ((name: "fira code", covers: "latin-in-cjk"), "Sarasa Mono SC"),
         size: 13pt, lang: "zh")

// 标题编号：一、(1) 1. i.
set heading(numbering: numbly("{1:一}、", "({2:1})", "{3:1.}", "{3}.{4}"))
```

这些数值（`luma(245)`、`gray`、`3pt`、`8pt`、`13pt`）就是 HTML 版要对齐的目标。

## 典型目录

```
笔记/周日/0830算法四/12/
├── .oi-assist/          # 助手工作区（白板、日志）
├── img/                 # 板书截图 PNG
├── 作业/                # 作业文件
├── 班测/                # 班测文件
├── classnote.typ        # 版式定义
├── 课堂笔记.typ          # ← 骨架来源
├── 课堂笔记.xopp        # 白板源文件
└── 算法四_12课堂笔记.pdf  # typst 导出（配色参考）
```

`算法四_12课堂笔记.pdf` 是取配色基准的最佳样本，见 `SKILL.md` 的打印样式章节。
