#!/usr/bin/env python3
"""反向测试矩阵：把交付产物故意改坏，确认 `verify.py` **真的会变红**。

## 为什么需要它

一个从没失败过的检查，等于没有检查（pitfalls C2）。但「随手改一个字符」很容易
变成**假测试**——被测产物其实是好的，红/绿差异来自测试自己写错。算法七第 11 讲
实测连踩三次，全都是测试的问题：

| 写出来的「改坏」 | 为什么是空转 |
| --- | --- |
| `html.replace('dp[i][j]=(dp[i-1][j]+dp[i][j-1])%M;', …)` | 着色后的代码被切成 `<span class="ct">` 片段，**整句根本不存在** |
| `re.sub(r'\\.fx\\{[^}]*\\}', '', html, count=1)` | `count=1` 命中的是 `@media print` 里那条**覆盖**规则，主规则还在 |
| `typ.replace('*归类*：题目问', '**归类**：题目问')` | typ 里没有这个片段，替换空转 |

所以本脚本对每个用例都**先断言替换真的生效**（`subn` 的 `n == 1`、
或对比替换前后确实不同），再断言退出码。这两步缺一不可。

## 用例（现为 11 格）

覆盖 `verify.py` 的各层判据，另加一个「好文件必须判绿」——只测「坏文件变红」
会漏掉「好文件也变红」这种过度敏感的新判据。

| 用例 | 改什么 | 期望 |
| --- | --- | --- |
| 代码逐字 | **第一道有 AC 代码的题卡**里，最后一段 `pre.code` 插一行 | 红（`Axxxx 代码不一致`） |
| 题名 | 第一个 `.qtitle` 去掉两字 | 红（`题名与 typ 一致`） |
| 变量自引用 | `figure.dv{--amber-soft:var(--amber-soft)}` | 红（`CSS 变量无自引用`） |
| 变量成环 | `figure.dv{--cyc-a:var(--cyc-b);--cyc-b:var(--cyc-a)}` | 红（`CSS 变量引用链不成环`） |
| 孤儿变量 | 正文插 `fill:var(--nope)` | 红（`var() 引用都有定义或兜底`） |
| 字面 TODO | 正文插 `<p class="sub">TODO 注入用例</p>`（**不带** `.todo` 类） | 红（`正文无字面 TODO`） |
| 图件公共类无样式 | 删掉 `.fx{…}` 主规则、**故意保留 `.fx .w{…}` 后代规则** | 红（`图件公共类都有样式`） |
| 板书放大注入件 | 整段删掉注入的 `assets/zoom.html` | 红（`板书图可放大`） |
| typ 双星 | 挑一处单星粗体改成 `**` | **WARN 不是 FAIL**：退出码 0 且有 `!` |
| 好文件 | 不改 | 绿 |

### 「代码逐字」必须按题号定位，不能拿第一个 `pre.code`

第一版取「文档里第一个 `</code></pre>`」开刀，在**算法七第 11 讲**上对了
（第一个 `pre.code` 恰好在 `#a1683` 里），换到**第 12 讲**就假绿：
那里的第一个 `pre.code` 属于 `#m32`（知识纲要里一块示意代码），
而 `verify.py` 只比对 `#a0919/#a1680/#a1681` 三张题卡。
**改坏了不该管的地方，判据当然不红**——测试自己制造了一个假绿。

现在按 typ 的题号序列逐个试，找到第一个**卡片内真有 `pre.code`** 的才动手；
切的又是该卡片**最后一段**（讲思路的片段排在 AC 代码前面，见 pitfalls A3）。

> 这条是「跨讲次回归」才暴露的。**同一份测试在三讲上跑，比在一讲上跑十遍有用。**

## 用法

    python regress.py 算法七_11课堂笔记.html --typ 课堂笔记.typ

退出码 0 表示「六个都按预期」，非 0 表示**判据或测试本身**有问题。
临时文件落在 `.build/regress/`，**每个用例一个独立文件**——共用临时文件会让
后一个用例覆盖前一个，最后只测到一条（pitfalls C5 第 3 条）。
"""
import argparse
import os
import re
import subprocess
import sys

try:                                   # Windows 控制台默认 GBK：print("✓") 会把整条判据带崩
    import _console; _console.utf8()    # noqa: E402 —— 见 _console.py 的说明
except ImportError:                    # 单独拷走某个脚本时退化为无操作
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
VERIFY = os.path.join(HERE, 'verify.py')

# 只 WARN 不 FAIL 的用例：期望「退出码 0 + 有 ! 提醒」
WARN_ONLY = {'typ 双星'}


def _changed(before, after, label):
    """断言替换真的生效——否则这个用例等于没跑。"""
    if before == after:
        raise AssertionError('替换没生效：%s' % label)
    return after


def _question_ids(typ):
    """typ 里的题号序列（`== A1234 题名`）。

    **必须按题号找卡片**，不能拿「文档里第一个 `pre.code`」开刀：
    算法七第 12 讲的第一个 `pre.code` 在 `#m32`（一块知识纲要的示意代码），
    而 `verify.py` 只比对 `#a0919/#a1680/#a1681` 三张题卡里的最后一段。
    往 `#m32` 里插一行，判据当然不会红——**测试改坏了不该管的地方**。
    """
    return [m.group(1) for m in
            re.finditer(r'^==\s+(\S+)\s', typ, re.M)
            if re.match(r'^[A-Z]\d+$', m.group(1))]


def _inject_into_last_code(html, qid):
    """在 `#<qid>` 卡片内的**最后一段** `pre.code` 末尾插一行。

    取最后一段，是因为题卡里讲思路的片段排在 AC 代码前面，
    `verify.py` 比对的就是最后那一段（pitfalls A3）。

    **「最后一段」必须真的取最后一段。** 第一版只找卡片起始之后的
    *第一个* `</code></pre>`，函数名与注释都写着「last」——而算法五第 11 讲
    的 A1403 卡里，AC 代码之前还排着 `maketag` / `pushdown` / `show` 三段
    示意代码，注入就落进了第一段，`verify.py` 比对的是最后一段，于是
    **判据不红**，`regress.py` 报「与预期不符」。

    这恰恰是它自己文档里警告的那类假测试：改坏了不该管的地方。
    现在先框出卡片范围（到下一个 `</section>` 或下一个 `id="` 为止），
    再在范围内取最后一个 `</code></pre>`。
    """
    start = html.find('id="%s"' % qid.lower())
    if start < 0:
        return None
    # 卡片范围：下一个 </section> 就是这张卡的结尾（题卡是 <section class="mod">）
    end = html.find('</section>', start)
    if end < 0:
        end = len(html)
    at = html.rfind('</code></pre>', start, end)
    if at < 0:
        return None
    return html[:at] + ('<span class="cl"><span class="ln">99</span>'
                        '<span class="ct">// injected by regress.py</span></span>'
                        + html[at:])


def build_cases(html, typ):
    cases = []

    # 1) 代码逐字：挑第一道**有 AC 代码的题卡**，在它最后一段 pre.code 里插一行
    injected = None
    for q in _question_ids(typ):
        cand = _inject_into_last_code(html, q)
        if cand is not None:
            injected = cand
            break
    if injected:
        cases.append(('代码逐字', injected, None))

    # 2) 题名：第一个 qtitle 去掉末尾两个字符
    m = re.search(r'(<h3 class="qtitle">)(.+?)(</h3>)', html)
    if m and len(m.group(2)) > 2:
        cases.append(('题名',
                      _changed(html,
                               html[:m.start(2)] + m.group(2)[:-2] + html[m.end(2):],
                               'qtitle'), None))

    # 3) CSS 自引用：往 figure.dv 里插一条 --x: var(--x)
    if 'figure.dv{' in html:
        cases.append(('变量自引用',
                      _changed(html,
                               html.replace('figure.dv{',
                                            'figure.dv{--amber-soft:var(--amber-soft);',
                                            1),
                               'figure.dv{'), None))

    # 4) 孤儿变量：正文用了、样式表没定义
    if '</body>' in html:
        cases.append(('孤儿变量',
                      _changed(html,
                               html.replace('</body>',
                                            '<div style="fill:var(--nope)"></div>'
                                            '</body>', 1),
                               '</body>'), None))

    # 4b) **字面** TODO（v14）：scaffold 在 kicker / part-sub / qtag 里留的
    #     `TODO …` 没有 `.todo` 类，旧的「无残留 TODO」判据看不见它。
    #     这一格单独测新判据「正文无字面 TODO」：注入一句不带类的 TODO 文本。
    if '</body>' in html:
        cases.append(('字面 TODO',
                      _changed(html,
                               html.replace('</body>',
                                            '<p class="sub">TODO 注入用例</p>'
                                            '</body>', 1),
                               '</body>'), None))

    # 4c) 微信「文件预览」兼容（v15.37）：多一个 <style> 且注释里有标签字样。
    #     微信打开 .html 附件时会把整段样式丢掉、只剩纯文字；Chrome 完全正常，
    #     所以这一格只能靠结构判据。两条判据一起注入，缺一不可。
    if '</head>' in html:
        cases.append(('微信样式',
                      _changed(html,
                               html.replace('</head>',
                                            '<style>/* 来源：<style> */ .x{color:red}'
                                            '</style>' + chr(10) + '</head>', 1),
                               '</head>'), None))

    # 5) 图件公共类无样式：删主规则、**保留后代规则**（最刁的一档）
    #
    #    这一格的前提是「产物**真的用了** .fx / .console / .dcard 之一」。
    #    verify.py 那边是 `need_rules = {'fx','console','dcard'} & body_cls`——
    #    只要求**用到的**那几类有主规则。若本讲的图件一个都没用（比如全是
    #    .layers / .duo / .derive 这类卡片图），删掉 .fx 只是删了一条没人用的
    #    规则，判据当然不红；无条件加进来这一格永远「改了但不该红」，
    #    regress 于是报「与预期不符」。算法六第 10 讲实测踩到这一条。
    used_pub = set()
    try:
        from bs4 import BeautifulSoup
        _soup_pub = BeautifulSoup(html, 'lxml')
        for _el in _soup_pub.select('figure.dv *'):
            used_pub |= set(_el.get('class') or [])
    except Exception:                      # noqa: BLE001 —— 解析失败就不测这一格
        used_pub = set()
    for _cls in ('fx', 'console', 'dcard'):
        if _cls not in used_pub:
            continue
        no_rule = re.sub(r'(?<![\w-])\.%s\s*\{[^}]*\}' % _cls, '', html)
        if no_rule != html:
            cases.append(('图件公共类无样式', no_rule, None))
            break

    # 5b) 图件深色代码块里的 `code` chip 没被还原（v8 新增）。
    #     base.css 的 `code{background:...}` 是给正文行内代码的浅底胶囊；
    #     它落进图件的深色 <pre> 后会按行盒铺成一排浅色横条，
    #     字色又是浅色 → 整段代码读不出内容，而 verify 全绿、PDF 不报错。
    #
    #     **这一格必须按产物的实际结构决定要不要测**：verify.py 的判据前提是
    #     「图件里真有 `pre > code`」——本讲的纪要 figure 用的是裸 `<pre>`
    #     （代码是纯文本，没包 `<code>`），那条判据按设计就不该触发。
    #     无条件加进来，这个用例永远是「改了但不该红」，于是 regress 报
    #     「与预期不符」——那不是产物有问题，是测试自己没跟上判据的前提。
    #     算法四第 11 讲实测踩到（它的图件全是 `<div class="mrg">` 表格，没有 pre）。
    #     ⚠ 判据必须**限定在 figure 内部**：用 `.*?` 跨全文找 `<pre><code`
    #     会匹配到正文里那些 AC 代码块（`<pre class="code"><code>`），
    #     于是这一格照样被加进来、照样假红。按 DOM 取才可靠。
    has_pre_code = False
    try:
        from bs4 import BeautifulSoup
        _soup = BeautifulSoup(html, 'lxml')
        has_pre_code = bool(_soup.select('figure.dv pre > code'))
    except Exception:                      # noqa: BLE001 —— 解析失败就不测这一格
        has_pre_code = False
    no_reset = re.sub(r'figure\.dv\s+pre\s+code\s*\{[^}]*\}', '', html, count=1)
    if has_pre_code and no_reset != html:
        cases.append(('图件代码块 code 未还原', no_reset, None))

    # 5c) 变量引用链**成环**（v13 新增）：两条声明互相引用，谁都不是**字面**自引用。
    #     `--cyc-a:var(--cyc-b); --cyc-b:var(--cyc-a)`
    #     「无自引用」判据看不见它（各自的 value 里没有自己的名字），
    #     只有「引用链不成环」那条能抓。
    #
    #     这一格存在的意义就是**单独测那条判据**：如果只靠「变量自引用」用例
    #     顺带触发（注入 `--x:var(--x)` 恰好也成环），那么成环判据哪天失效了
    #     也看不出来——两个判据同时红，谁在起作用分不清（pitfalls C11 的邻居）。
    if 'figure.dv{' in html:
        cyc = html.replace(
            'figure.dv{',
            'figure.dv{--cyc-a:var(--cyc-b);--cyc-b:var(--cyc-a);', 1)
        cases.append(('变量成环', _changed(html, cyc, 'figure.dv{'), None))

    # 6) typ 双星：挑第一处「成对的单星粗体」改成双星。
    #    **必须跳过 `//` 注释行与 ```cpp 围栏**——判据本身就这么跳的。
    #    第一版直接在全文里搜 `\*([^*\n]+)\*`，命中的是文件头注释里的
    #    `**之间**`，改它是空转（判据压根不看注释），于是这一格永远判绿。
    target = None
    in_code = False
    for ln in typ.split('\n'):
        if ln.strip() == '```cpp':
            in_code = True
            continue
        if in_code and ln.strip() == '```':
            in_code = False
            continue
        if in_code or ln.lstrip().startswith('//'):
            continue
        m2 = re.search(r'\*([^*\n]{2,20})\*', ln)
        if m2:
            target = m2.group(0)
            break
    if target:
        cases.append(('typ 双星', html,
                      _changed(typ, typ.replace(target, '**%s**' % target[1:-1], 1),
                               'typ 粗体')))

    # 8) 板书放大注入件：整段删掉，模拟「拿旧版 build.py 重建过」。
    #    这一格必须存在：注入件缺了之后页面**完全正常**，只是点板书图没反应，
    #    而 `verify` 的静态判据只能看「样式里有 .bz-view、脚本里绑了 board-img」
    #    这对标记——不单独测一次，它随时会退化成永远绿。
    #    v15.37 起不能再用 `<!-- 板书放大` 那段注释定位：`build.py` 为了微信兼容
    #    会把 HTML 注释整体删掉，锚点找不到时这一格会**静默消失**——测试自己
    #    不测了，比测出假绿更难发现。现在按「哪一个 <script> 里建了 .bz-view」
    #    定位，这也正是 verify 判据依赖的东西。
    for m in reversed(list(re.finditer(r'<script[^>]*>.*?</script>', html, re.S))):
        if '.bz-view' in m.group(0):
            zoomless = html[:m.start()] + html[m.end():]
            cases.append(('板书放大注入件', zoomless, None))
            break

    # 7) 好文件：必须判绿
    cases.append(('好文件', html, None))
    return cases


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('html')
    ap.add_argument('--typ', default='课堂笔记.typ')
    ap.add_argument('--out', default='.build/regress')
    a = ap.parse_args()

    html0 = open(a.html, encoding='utf-8').read()
    typ0 = open(a.typ, encoding='utf-8').read()
    os.makedirs(a.out, exist_ok=True)
    cases = build_cases(html0, typ0)

    print('%-24s %-6s %s' % ('用例', '退出码', '命中的判据'))
    print('-' * 78)
    problems = []
    for i, (name, h, t) in enumerate(cases):
        hp = os.path.join(a.out, 'c%d.html' % i)
        open(hp, 'w', encoding='utf-8').write(h)
        tp = a.typ
        if t is not None:
            tp = os.path.join(a.out, 'c%d.typ' % i)
            open(tp, 'w', encoding='utf-8').write(t)
        r = subprocess.run([sys.executable, VERIFY, hp, '--typ', tp],
                           capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        red = [ln.strip() for ln in r.stdout.split('\n')
               if ln.rstrip().endswith('✗')]
        red = [x.split('  ')[0].strip() for x in red
               if '结果' not in x and '项未通过' not in x]
        warned = [ln.strip() for ln in r.stdout.split('\n')
                  if ln.rstrip().endswith('!')]
        if name in WARN_ONLY:
            ok = (r.returncode == 0) and bool(warned)
        else:
            ok = (r.returncode != 0) == (name != '好文件')
        if not ok:
            problems.append(name)
        shown = red or warned
        print('%-24s %-6d %s' % (name, r.returncode,
                                 ('; '.join(shown))[:46] if shown else '（无红项）'))

    print('-' * 78)
    if problems:
        print('✗ 与预期不符：%s（判据或本脚本有问题，别当成「产物没问题」）'
              % problems)
        sys.exit(1)
    print('✓ 全部按预期：坏文件变红 / 双星只提醒 / 好文件判绿')


if __name__ == '__main__':
    main()
