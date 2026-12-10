// ============================================================
// 复演用合成讲次（scripts/rehearse.py 的夹具）
// 内容按真实 typ 的写法裁小：一级 PART、二级题号、=== 关键思路、
// #tip[…] 整段讲解、#warn[…] 易错点、oiAssist 代码标记、板书图。
// 不是真实课堂笔记，别拿它当模板抄。
// tip/warn 在这里就地定义，好让 `typst compile` 也能过（真实讲次里由 classnote 提供）。
// ============================================================
#let tip(body) = block(inset: 6pt, body)
#let warn(body) = block(inset: 6pt, body)
#let conf(course: "", title: "", author: "", date: "", type: "", body) = {
  set text(size: 10pt)
  body
}

#show: doc => conf(
  course: "复演",
  title: "第01讲 区间问题",
  author: "复演",
  date: "2026年12月",
  type: "课堂笔记",
  doc,
)

= 学习目标

- 掌握用前缀和把区间求和降到 O(1)，并能在单调前缀和上二分找答案。
- 理解 ST 表的倍增预处理与 O(1) 查询，能写出 `st[i][j]` 的递推。

= 知识纲要

区间问题有两类常见问法：求和与最值。求和可以用前缀和相减，把 `sum(l..r)` 变成 `pre[r] - pre[l-1]`；最值不能相减，要靠 ST 表用倍增预处理、每次 O(1) 查询。

#image("img/A0001_前缀和.png", width: 80%)

= 课堂练习

== A0001 两数之和

// >>> audio-sync:idea:A0001
=== 关键思路

*题意*：给定长度为 n 的非负序列和目标 S，求有多少个子区间的和不超过 S。

#tip[
最直接的做法是枚举左右端点再求和，复杂度 O(n^3)；用前缀和把求和降成 O(1) 之后是 O(n^2)，n = 2×10^5 时仍然不够。
关键观察是序列非负，前缀和单调不减。于是固定右端点 r，左端点可以二分：找最后一个满足 `pre[r] - pre[l-1] <= S` 的 l，复杂度 O(n log n)。
]
// <<< audio-sync:idea:A0001

=== 板书分析

#image("img/A0001_前缀和.png", width: 95%)

=== 代码实现

// >>> oiAssist:note:code:A0001
```cpp
#include <bits/stdc++.h>
using namespace std;
int main() {
  int n; long long S;
  cin >> n >> S;
  vector<long long> pre(n + 1, 0);
  for (int i = 1; i <= n; ++i) {
    long long x; cin >> x;
    pre[i] = pre[i - 1] + x;
  }
  long long ans = 0;
  for (int r = 1; r <= n; ++r) {
    int lo = 1, hi = r, pos = 0;
    while (lo <= hi) {
      int mid = (lo + hi) / 2;
      if (pre[r] - pre[mid - 1] <= S) { pos = mid; hi = mid - 1; }
      else lo = mid + 1;
    }
    if (pos) ans += r - pos + 1;
  }
  cout << ans << "\n";
  return 0;
}
```
// <<< oiAssist:note:code:A0001

== A0002 区间最大值

// >>> audio-sync:idea:A0002
=== 关键思路

*题意*：给定序列，q 次询问区间最大值，要求单次查询 O(1)。

#tip[
求和可以相减，最值不行：`max(l..r)` 没法由两个前缀答案推出来。
改用倍增：`st[i][j]` 表示从 i 开始、长度 `2^j` 的区间最大值，`st[i][0] = a[i]`，`st[i][j] = max(st[i][j-1], st[i + 2^(j-1)][j-1])`。
查询 `[l, r]` 时取 `k = __lg(r - l + 1)`，答案是 `max(st[l][k], st[r - 2^k + 1][k])`：两个长度 `2^k` 的块一定盖住整个区间，允许重叠。
]

#warn[
边界：`k` 用 `__lg(len)` 求，别把 `len` 写成 `r - l`；数组要开到 `n log n`，n = 1e5 时约 1.7e6。
]
// <<< audio-sync:idea:A0002

=== 板书分析

#image("img/A0002_ST表.png", width: 95%)

=== 代码实现

// >>> oiAssist:note:code:A0002
```cpp
#include <bits/stdc++.h>
using namespace std;
const int N = 100005, K = 18;
int st[N][K], lg[N];
int main() {
  int n, q; cin >> n >> q;
  for (int i = 1; i <= n; ++i) cin >> st[i][0];
  lg[1] = 0;
  for (int i = 2; i <= n; ++i) lg[i] = lg[i / 2] + 1;
  for (int j = 1; j < K; ++j)
    for (int i = 1; i + (1 << j) - 1 <= n; ++i)
      st[i][j] = max(st[i][j - 1], st[i + (1 << (j - 1))][j - 1]);
  while (q--) {
    int l, r; cin >> l >> r;
    int k = lg[r - l + 1];
    cout << max(st[l][k], st[r - (1 << k) + 1][k]) << "\n";
  }
  return 0;
}
```
// <<< oiAssist:note:code:A0002

= 作业布置

- 把两题的思路各写 3 行，交到 OJ。
- 预习树状数组。

== A0003 作业提示（选做）

提示：如果 `S` 很大，二分里的 `pre` 要用 `long long`；A0002 的 `lg` 数组可以预处理到 n，省掉每次的 `log2` 调用。

= 下节预告

下节课讲树状数组：单点修改、区间查询，以及和前缀和的取舍。
