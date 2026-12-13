# bench：可重复的「完善笔记」复演

这里放一份**从零写的合成讲次**，给 `scripts/rehearse.py` 用：

```
bench/lecture/
├── 课堂笔记.typ          2 题（A0001 两数之和 / A0002 区间最大值）
├── img/                  3 张板书图（2 张题卡 + 1 张知识纲要的节级图）
├── 复演纪要.html         合成纪要（part-head / h2 小节 / 2 个 figure / 1 段脚本）
├── 班测/复演卷/           2 份题面 md（gen_spec 的输入）
└── （.recap 由 rehearse 临时拷贝，仓库里不放）
```

写法和真实 typ 一致：`= PART`、`== A1234 题名`、`=== 关键思路`、
整段讲解写在 `#tip[…]` 里、易错点写在 `#warn[…]` 里、代码用
`// >>> oiAssist:note:code:A1234` 标记。**不是真实课堂笔记**，别当模板抄。

## 为什么不用真实讲次

真实讲次含教师手写内容，不适合进公开仓库；而且内容会变，测出来的数字不可比。
合成夹具的意义是**固定输入**：同一份 typ + 同一份纪要，每次复演的数字才能逐轮对比。

## 怎么跑

```bash
python scripts/rehearse.py          # 铺场 + 代填易错点 + build/verify，约 1 s
python scripts/rehearse.py --full   # 再加浏览器层与联系图，约 3 s
python scripts/rehearse.py --keep   # 保留临时目录，产物可打开看
```

## 反向测试夹具（判据「会不会红」的证据）

`bench/lecture/` 是**输入**夹具（给 `rehearse.py` 铺场）；
下面这几个是**判据**夹具，给 `browser_check.py --selfcheck` 用：

```
bench/geom/good.html        正常图件：一条都不该红
bench/geom/bad.html         子元素压出图框 + 字叠字（rc=1）
bench/geom/wide.html        900px 容器在 390 视口下真撑破（rc=1，报 right=924/390）
bench/contrast/bad.html     深底深字，对比度约 1.2（rc=1）
bench/contrast/good.html    深底浅字（绿）+ 9% 淡染底的内联 code（绿）
```

为什么对比度那两条要成对存在：v15.42 查出这条判据把 9% 的淡染底当实色，
报了 1.37 的假红；修法是按 alpha 合成。`contrast/good.html` 里第二张图就是
**误报现场**——它必须是绿的，否则「修掉误报」很容易变成「再也不报」；
`contrast/bad.html` 是反方向的证据：真正的深底深字必须仍然红。

```bash
python scripts/browser_check.py --selfcheck   # 5 条夹具，约 12 s
```

## 阈值策略

`scripts/rehearse.py` 顶部的常量是**这一轮实测**的结果：

| 常量 | 值 | 含义 |
| --- | --- | --- |
| `PREFILL_MIN_CHARS` | 400 | typ 里两题的题意 + `#tip` 讲解，实测 477 字 |
| `PREFILL_MIN_CARDS` | 2 | 两张卡都要有预填 |
| `TODO_AFTER_FILL` | 0 | 代填易错点后必须清零 |
| `WARN_CAND_MIN` | 1 | brief 里至少要摘出一条「易错候选」 |
| `N_FIGURES` | 2 | 纪要里 2 个 figure |
| `N_BOARD_IMAGES` | 3 | 2 张题卡板书 + 1 张节级图 |

改了解析或预填规则，就按新实测更新这些数字——**改小要有理由**，别为了让复演变绿
把阈值往下调；那正是 C28 那类「预填静默变 0」重新长出来的方式。

## 夹具也吃到了这些坑

- typ 里先写 `#let conf(author: "", …)` 再写真正的 `author: "复演"`：
  `scaffold` 的页脚取值因此变成「TODO 教师」——复演第一次跑就红（已修，见 v15.4）。
- 知识纲要里那张节级 `#image` 必须被渲染：复演把「板书图 = 3」写成硬阈值，
  少一张就红（对应 v14 的 B9）。
