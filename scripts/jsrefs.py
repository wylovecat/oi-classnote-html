#!/usr/bin/env python3
"""纪要脚本引用哪些 DOM id —— **判据的唯一实现**。

## 为什么要单独一个模块

同一段「从脚本里抽 id 引用」的逻辑，v9 之前在 `verify.py` 与
`extract_figures.py` 里各写了一份。结果的教训很典型：

1. 先发现「脚本用 `$id('x')` 包装函数取值，正则一个都抓不到」→ 修了 `verify.py`；
2. `extract_figures.py` 那一份**没跟着修**，于是它报「脚本引用的 0 个 id
   全部有归属 ✓」（空集永远满足「全部存在」），figure 上的 `id` 一个都没补，
   三个 Demo 全死；
3. 再下一讲，包装函数换了个名字（`el` 而不是 `$id`），`verify.py` 里硬编码的
   那条正则**又**只剩 1 个可查。

三次都是同一个根因：**判据被复制成两三个副本，修正只能命中一个。**
所以这里合成一处，两个脚本都 `import jsrefs`，别再各写一遍。

## 三条绕法都要收

| 写法 | 例子 | 为什么容易漏 |
| --- | --- | --- |
| 直接调用 | `document.getElementById('gp')` | 基准写法 |
| CSS 选择器 | `querySelector('#gp')` | 换了个 API |
| **短包装函数** | `function el(id){return document.getElementById(id)}` 之后 `el('gp')` | 名字由人起，枚举不完 |

第三条不要猜名字，**从定义处推**：凡是 `function F(...){return document.getElementById`
就是包装函数，`F('x')` 的实参都算 id 引用。

## 一个必须小心的边界

`want` 为空时**不能判绿**。「脚本引用的 0 个 id 全部存在」在逻辑上恒真，
但它真实含义是「我一个都没抽到」。调用方要自己判空并在 `want` 为空时
改成告警（`extract_figures.py` 现在会直接列出来）。
"""
import re

RE_ID_DIRECT = re.compile(r"getElementById\(['\"]([\w-]+)['\"]\)")
RE_ID_SELECTOR = re.compile(r"querySelector\(['\"]#([\w-]+)['\"]\)")
# 包装函数的**定义**：返回值就是 getElementById(...)
# 名字也可能是 `$`——`function $(id){return document.getElementById(id)}` 是
# 纪要里最常见的一种（v15.1 实测：`\w+` 匹配不到 `$`，于是「包装函数」一个都没找到，
# 7 个 figure 的 id 全部没补，而脚本还能打印出「0 个 id 全部有归属」）。
RE_WRAPPER_DEF = re.compile(
    r'function\s+([\w$]+)\s*\([^)]*\)\s*\{\s*return\s+document\.getElementById')
# 匿名函数赋值也要收：`var $=function(id){return document.getElementById(id)};`
# （纪要常这么写，名字往往是 `$` 这种非单词字符，`\b\$\\(` 匹配不到）
RE_WRAPPER_ASSIGN = re.compile(
    r'(?:var|let|const)\s+(\w+|\$)\s*=\s*function\s*\([^)]*\)\s*\{\s*'
    r'return\s+document\.getElementById')
# 箭头函数版：`const el = id => document.getElementById(id)`
RE_WRAPPER_ARROW = re.compile(
    r'(?:var|let|const)\s+(\w+|\$)\s*=\s*\(?\s*[\w$]*\s*\)?\s*=>\s*'
    r'document\.getElementById')


def wrapper_names(scripts):
    """脚本里定义的那些「getElementById 包装函数」的名字。"""
    return set(RE_WRAPPER_DEF.findall(scripts)) \
        | set(RE_WRAPPER_ASSIGN.findall(scripts)) \
        | set(RE_WRAPPER_ARROW.findall(scripts))


def _call_pattern(name):
    """`NAME('x')` 的正则。名字可能是 `$` 这类非单词字符，`\b` 会失效。"""
    if re.fullmatch(r'\w+', name):
        return r'\b%s\([\'\"]([\w-]+)[\'\"]\)' % re.escape(name)
    return r'(?<![\w$])%s\([\'\"]([\w-]+)[\'\"]\)' % re.escape(name)


def ids_from_scripts(scripts):
    """脚本会去取的 DOM id 集合。

    直接调用、CSS 选择器、短包装函数三条路都收。
    """
    want = set(RE_ID_DIRECT.findall(scripts))
    want |= {m.lstrip('#') for m in RE_ID_SELECTOR.findall(scripts)}
    for w in wrapper_names(scripts):
        want |= set(re.findall(_call_pattern(w), scripts))
    return want


def ids_from_html(html):
    """整份 HTML 里 `<script>` 内的 id 引用（verify.py 用）。

    用正则抠 `<script>` 而不是解析 DOM：注释掉的脚本、`<script src>` 都不会
    误伤，而且 verify 已经在做纯文本判据，保持一致。
    """
    scripts = '\n'.join(re.findall(r'(?s)<script[^>]*>(.*?)</script>', html))
    return ids_from_scripts(scripts)


def ids_from_soup(soup):
    """同上，入参是 BeautifulSoup（extract_figures.py 已经解析过 DOM）。"""
    return ids_from_scripts('\n'.join(s.get_text() for s in soup.find_all('script')))


# 属性/类选择器驱动的绑定：`querySelectorAll('td[data-i]')`、`.cell` 这些
# 不经过 id，id 判据天然覆盖不到。列出来不是为了判红，而是为了让
# 「引用的 1 个 id」这个数字**可解释**——本讲实测：某讲只报了 1 个 id，
# 而它真正的绑定全走 `td[data-i]`，那个 1 是正确的，但看数字的人会以为判据失效。
RE_ATTR_SELECTOR = re.compile(r"""querySelectorAll?\(\s*['"]([^'"]+)['"]""")


def selector_bindings(scripts):
    """脚本里用到的非 id 选择器（属性 / 类 / 标签）。

    返回排序后的列表，供 `verify.py` 在 id 数很小时补一行说明。
    """
    out = set()
    for sel in RE_ATTR_SELECTOR.findall(scripts):
        sel = sel.strip()
        if sel and not sel.startswith('#') and not sel.startswith('.'):
            out.add(sel)
    return sorted(out)
