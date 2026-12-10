#!/usr/bin/env python3
"""一页纸的「本讲做完要写什么」（v14）——把三份长材料压成 60 行。

## 为什么

「完善笔记」原来要顺序读三份东西：教师 typ（400+ 行）、录音转写（300+ 行）、
纪要 Markdown（250+ 行），还常常要翻同班次上一讲的 `.build/` 找写法。
**读材料是纯上下文开销**，占掉的时间不比写正文少，而且读完还要自己在脑子里
把「哪个图属于哪道题」拼起来。

`gen_brief.py` 把这三件事机械地做完，输出 `.build/brief.md`：

| 段落 | 内容 |
| --- | --- |
| 课次 | 课程 / 讲次 / 日期 / 教师 / 题号序列 |
| 每题 | 题名、板书图数、AC 代码行数、typ 里的一句话「目的」、易错点条数 |
| 图件 | 每个 figure 的 id、标题、类型（交互 / 图解）、**建议归属题号** |
| 缺口 | 哪些题没题面卡、哪些图没归属、哪些内容 typ 没写 |

人只需要读这 60 行就能动笔，不用再从头读三份文档。

## 建议归属是怎么算的

复用 `gen_plan.py` 的匹配（figure id 去掉 `demo-`/`code-` 前缀后与题名比中文二元组）。
**它只给建议**：标 `≈` 的是「子项一致推断」，标 `?` 的是没信号——都得人定，
但至少不用人把 11 个图逐个对一遍。
"""
import argparse
import html as htmlmod
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import typ_skeleton        # noqa: E402
import typst_html          # noqa: E402
import gen_plan            # noqa: E402

try:
    import _console; _console.utf8()      # noqa: E402
except ImportError:
    pass


def cell(x):
    """Markdown 表格单元转义：题名里可能有 `|`（「快速幂 | 取余运算」实测），
    裸竖线会把一行拆成多列，整张表错位——而 brief 是给人读的，错位比没有更糟。"""
    return str(x).replace('|', '\\|')


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def figures(bdir):
    """`.build/svg/*.html` → [{id, title, type, interactive}]。"""
    out = []
    for p in sorted(glob.glob(os.path.join(bdir, 'svg', '*.html'))):
        s = read(p)
        vid = re.search(r'data-visual-id="([^"]+)"', s)
        if not vid:
            continue
        t = re.search(r'data-visual-title="([^"]*)"', s)
        ty = re.search(r'data-visual-type="([^"]*)"', s)
        out.append({'id': vid.group(1),
                    'title': (t.group(1) if t else vid.group(1)),
                    'type': (ty.group(1) if ty else ''),
                    'interactive': bool(re.search(r'<(button|input)\b', s))})
    return out


def figure_sections(recap_html):
    """每个 figure 在纪要里「落在哪个小节」——**这是最有用的归属信号**。

    纪要按**概念**组织（「捆绑云朵：并查集 + 01 背包」「等和划分：计数型背包」），
    而 typ 用**题名**（搭配购买、集合 Subset Sums）。两边中文二元组几乎不重合，
    所以按名字匹配会大面积失败（本讲 11 个图只中 1 个）——但**人一眼就能对上**。

    这一列等于把「读纪要全文」换成「读一列小节名」：有了它，搬图从
    「逐个点开看」变成「照着这一列对号入座」。
    """
    out, h2, h3 = {}, '', ''
    pat = re.compile(r'<h([23])[^>]*>(.*?)</h\1>|<figure[^>]*data-visual-id="([^"]+)"',
                     re.S)
    for m in pat.finditer(recap_html or ''):
        if m.group(3):
            out[m.group(3)] = h3 or h2
        elif m.group(1) == '2':
            h2, h3 = re.sub(r'<[^>]+>', '', m.group(2)).strip(), ''
        else:
            h3 = re.sub(r'<[^>]+>', '', m.group(2)).strip()
    return out


def recap_sections(recap_html):
    """按文档顺序切出 `[{level, title, text}]`（去标签后的纯文本）。

    和 `figure_sections()` 同一套切分（`<h2>/<h3>` 之间就是这一节），
    所以「图落在哪个小节」与「这段正文属于哪个小节」永远对得上。

    为什么要它：v14.1 实测，写完一讲要读 **40 KB 纪要**才知道「这段讲解对应哪道题」——
    而 brief 里已经有「图在哪个小节」，把那些节的正文一并摘出来，读一页 brief
    就能动笔，不必再翻纪要原文。
    """
    out = []
    cur = None
    for chunk in re.split(r'(<h[23][^>]*>.*?</h[23]>)', recap_html or '', flags=re.S):
        m = re.match(r'<h([23])[^>]*>(.*?)</h\1>', chunk, re.S)
        if m:
            cur = {'level': 'h' + m.group(1),
                   'title': re.sub(r'<[^>]+>', '', m.group(2)).strip(),
                   'text': ''}
            out.append(cur)
            continue
        if cur is None:
            continue
        txt = re.sub(r'<(script|style)[^>]*>.*?</\1>', ' ', chunk, flags=re.S)
        txt = re.sub(r'<br\s*/?>', '\n', txt)
        txt = re.sub(r'</(p|div|li|tr|h\d|blockquote|figure)>', '\n', txt)
        txt = re.sub(r'</t[dh]>', ' | ', txt)
        txt = re.sub(r'<[^>]+>', ' ', txt)
        txt = htmlmod.unescape(txt)
        txt = re.sub(r'[ \t]+', ' ', txt)
        txt = re.sub(r'\n\s*\n+', '\n', txt).strip()
        if txt:
            cur['text'] = (cur['text'] + '\n' + txt).strip()
    return out


def assign_sections(sections, questions):
    """节 → 题：自己的标题匹配得上就归自己；H3 匹配不上就随 H2。

    H2 常是「PART 1 作业讲评 · 斐波那契公约数」这种**带题名的大节**，
    而它下面的 H3（「1.1题意与取模陷阱」）一个题名都没有——所以 H3 要继承 H2。
    反过来，H2 是「容斥应用 · 两道课堂练习」时它自己匹配不上，
    两个 H3（越狱 / GCD 与 LCM）各自匹配各自的题，互不干扰。
    """
    parent, psc = None, 0
    for sec in sections:
        q, _name, sc = gen_plan.match_question(sec['title'], questions)
        if sec['level'] == 'h2':
            parent, psc = (q, sc) if sc >= 2 else (None, 0)
            sec['q'] = parent
            continue
        # H3：自己的信号**强于** H2 才另立门户，否则随 H2。
        # 这一条是实测出来的：「1.1题意与取模陷阱」这种标题里没有任何题名，
        # 硬按 2 分阈值判会给它随便塞一个题号（本讲原先是 A2005），
        # 于是它那一节正文从「作业讲评」里整段消失。
        if sc >= 2 and sc > psc:
            sec['q'] = q
        else:
            sec['q'] = parent
    return sections


def placed_figures(root, bdir):
    """从**分段文件**里读「每个 figure 最终落进了哪个题卡」（v15）。

    `suggest()` 是按名字猜（纪要按概念组织，常常猜不中）；而 `place_figures --auto`
    之后，图在**页面上**的位置就是权威事实。brief 的「纪要原文」按这个事实去取，
    就不会出现「图明明在这张卡里，正文却对不上」的情况。
    """
    try:
        cfg = json.loads(read(os.path.join(bdir, 'build.json')))
    except OSError:
        return {}
    svg2fid = {k: v for k, v in (cfg.get('svg') or {}).items()}
    out = {}
    for p in glob.glob(os.path.join(bdir, 'part*.html')) + \
            glob.glob(os.path.join(bdir, 'template.html')):
        txt = read(p)
        # 逐题卡切开：卡内出现的 SVG 占位符就是这道题的图
        parts = re.split(r'<section class="mod" id="([a-zA-Z]+\d+)"', txt)
        for i in range(1, len(parts) - 1, 2):
            qid, body = parts[i], parts[i + 1]
            for key in re.findall(r'<!--__((?:SVG)_[A-Z0-9_]+)__-->', body):
                fid = svg2fid.get(key)
                if fid:
                    out[fid] = qid.lower()
    return out


def strong_hit(txt, q, name):
    """转写里到底有没有这道题（判据要经得起「同一个老师、同一门课」的噪声）。

    实测：只按 `gen_plan.overlap` 判会**假命中**——另一讲的转写里出现「公约数」
    就带着「约数」「个数」「数和」三个二元组，于是「约数个数与约数和」
    拿到 2 分；而「gcd 与 lcm」全靠那个「与」字拿到短名加分。
    所以这里只认三种强信号：题号字面出现 / 题名过半二元组命中 / 纯双字题名整串出现。
    """
    if q in txt:
        return True
    ca, wa, _ = gen_plan.tokens(txt)
    cb, wb, chars = gen_plan.tokens(name)
    common = len(ca & cb) + 2 * len(wa & wb)
    total = len(cb) + 2 * len(wb)
    if total and common >= 2 and common * 2 >= total:
        return True
    if not cb and not wb and 1 < len(chars) <= 2 and chars <= ca:
        return True
    return False


def transcript_note(root, info):
    """`录音转写.txt` 到底是不是这一讲的？——0 命中就明确警告（D18）。

    实测教训：算法七第 9 讲的目录里那份转写通篇在讲「手套配对 / 背包 DP / 云朵」，
    是别的讲次留下的。**照着它写会把整份笔记变成另一讲的**，而 `verify.py`
    只比题号、代码和图数，一句都不会说。
    """
    p = os.path.join(root, '录音转写.txt')
    if not os.path.exists(p):
        return None
    txt = read(p)
    hits = [q for q, name, _sec in info['questions'] if strong_hit(txt, q, name)]
    if hits:
        return ('`录音转写.txt` 命中本讲 %d/%d 题（%s）——可以当补充材料'
                % (len(hits), len(info['questions']), ' '.join(hits)))
    return ('! `录音转写.txt` **一处都没命中本讲的题名 / 题号**'
            '（多半是别的讲次留下的）：正文请以纪要 + typ 为准，别照它写（D18）')


def suggest(figs, questions):
    """给每个 figure 一个「建议归属题号」，与 gen_plan 同一套匹配。"""
    for f in figs:
        key = gen_plan.ROLE_PREFIX.sub('', f['id'])
        q, _n, sc = gen_plan.match_question(key + ' ' + f['title'], questions)
        q2, _n2, sc2 = gen_plan.match_question(f['title'], questions)
        if sc2 > sc:
            q, sc = q2, sc2
        f['q'] = (q, sc) if sc >= 2 else (None, sc)
    return figs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--build-dir', default='.build')
    ap.add_argument('--out', default=None, help='默认 <build-dir>/brief.md')
    ap.add_argument('--no-prose', action='store_true',
                    help='不把纪要正文摘进 brief（默认摘，省掉读 40 KB 纪要）')
    ap.add_argument('--prose-budget', type=int, default=1400,
                    help='每题摘多少字（默认 1400）')
    a = ap.parse_args()

    root = os.path.abspath(a.root)
    bdir = os.path.join(root, a.build_dir)
    typ_path = os.path.join(root, '课堂笔记.typ')
    if not os.path.exists(typ_path):
        sys.exit('找不到 %s' % typ_path)

    typ = read(typ_path)
    info = typ_skeleton.parse(typ)
    pre = typst_html.parse_lesson(typ)

    probs = []
    for p in glob.glob(os.path.join(root, '班测', '*', '*.md')):
        probs.append(os.path.splitext(os.path.basename(p))[0])

    figs = suggest(figures(bdir), info['questions'])
    # 注意 `.split('.')[0]`：`os.path.splitext('A1820.spec.html')[0]` 得到
    # `'A1820.spec'`，拿它去和题号比会**永远不等**——于是 brief 报「5 张题面卡全缺」，
    # 而文件其实都在（本讲实测踩到）。口径要和 iterate.py 的 `_specs()` 一致。
    specs = {os.path.basename(p).split('.')[0]
             for p in glob.glob(os.path.join(bdir, 'spec', '*.spec.html'))}
    recaps = sorted(glob.glob(os.path.join(root, '.recap', '*.html')))
    secs = figure_sections(read(recaps[-1])) if recaps else {}

    L = []
    L.append('# 本讲 brief · %s / %s' % (info.get('course', '?'),
                                        info.get('title', '?')))
    L.append('')
    L.append('> 由 `scripts/gen_brief.py` 生成。**只读这一页就能动笔**；'
             '机器侧已经跑完（figure / spec / figure.css / 骨架）。')
    L.append('')
    L.append('## 课次')
    L.append('')
    L.append('| 项 | 值 |')
    L.append('| --- | --- |')
    L.append('| 课程 / 讲次 | %s / %s |' % (info.get('course', ''),
                                            info.get('title', '')))
    m = re.search(r'date:\s*"([^"]+)"', typ)
    m2 = re.search(r'author:\s*"([^"]+)"', typ)
    L.append('| 日期 / 教师 | %s / %s |' % (m.group(1) if m else '?',
                                             m2.group(1) if m2 else '?'))
    L.append('| PART 顺序 | %s |' % ' → '.join(info['parts']))
    L.append('| 题号序列 | %s |' % ' / '.join(q for q, _, _ in info['questions']))
    L.append('')

    L.append('## 每题：typ 里已经有什么')
    L.append('')
    L.append('| 题 | 题名 | 板书图 | 代码 | typ 一句话目的 | typ 易错块 |')
    L.append('| --- | --- | --- | --- | --- | --- |')
    for q, name, _sec in info['questions']:
        imgs = info['images'].get(q, [])
        code = info['codes'].get(q, '')
        p = pre.get(q, {})
        purpose = re.sub(r'<[^>]+>', '', p.get('purpose', ''))[:46]
        L.append('| `%s` | %s | %d | %d 行 | %s | %d 块 |'
                 % (q, cell(name), len(imgs),
                    len(code.split('\n')) if code else 0,
                    cell(purpose or '（typ 没写）'), len(p.get('warns', []))))
    L.append('')

    L.append('## 图件：所在小节 + 建议归属')
    L.append('')
    L.append('「所在小节」是纪要给它的上下文（纪要按概念组织，不按题名），'
             '**照这一列对号入座最快**；建议放只作参考。')
    L.append('')
    L.append('| figure id | 所在小节 | 标题 | 类型 | 建议放 |')
    L.append('| --- | --- | --- | --- | --- |')
    for f in figs:
        q, sc = f['q']
        where = ('%s%s' % ('≈' if sc < 3 else '', q)) if q else '? 待定'
        L.append('| `%s` | %s | %s | %s | %s |'
                 % (f['id'], secs.get(f['id'], '—'), f['title'],
                    f['type'] or ('交互' if f['interactive'] else '图解'), where))
    L.append('')

    # 图件**到底归位了没有**——按分段里真实的占位符统计。
    # v15：`place_figures --auto` 会在 bootstrap 里自动搬完，所以「名字没匹配上」
    # 不再是缺口；再看「图在不在待归位 PART 里」才是缺口。
    pending = 0
    for p in glob.glob(os.path.join(bdir, 'part*.html')) + \
            glob.glob(os.path.join(bdir, 'template.html')):
        try:
            s = read(p)
        except OSError:
            continue
        if '图解（待归位）' in s:
            pending += len(re.findall(r'<!--__SVG_[A-Z0-9_]+__-->', s))

    gaps = []
    if probs:
        gaps.append('班测题面 %d 份：%s' % (len(probs), ' '.join(probs)))
    for q, _, _ in info['questions']:
        if q not in specs:
            cand = (glob.glob(os.path.join(root, '班测', '**', q + '*.md'),
                              recursive=True) +
                    glob.glob(os.path.join(root, '作业', '**', q + '*.md'),
                              recursive=True))
            hint = ('能从 `%s` 生成：'
                    '`python scripts/gen_spec.py "%s" --out .build/spec`'
                    % (os.path.relpath(cand[0], root),
                       os.path.relpath(cand[0], root))) if cand else \
                '（连 .md 都没有，手写四行 `.spec`）'
            gaps.append('`%s` 没有题面卡 —— %s' % (q, hint))
    if not figs:
        gaps.append('`.build/svg/` 为空 —— 先 extract_figures')
    if pending:
        gaps.append('**还有 %d 张图在「图解（待归位）」**——'
                    '`python scripts/place_figures.py --root . --auto`（或写 --map）'
                    % pending)
    # 名字没匹配上但已归位的不算缺口（`--auto` 按纪要小节归位）。
    # `f['q']` 是 (题号, 分) 二元组，`(None, 0)` 是**真值**，判空要用 [0]（实测踩到）。
    if not typst_html.parse_lesson(typ):
        gaps.append('typ 里没解析出「思路分析」——这一讲的正文得自己写，'
                    '或检查小节标题是否为 `=== 思路分析`')

    # ---- 每题：纪要原文（省掉「再读一遍 40 KB 纪要」）----
    if recaps and not a.no_prose:
        secs_all = assign_sections(recap_sections(read(recaps[-1])), info['questions'])
        placed = placed_figures(root, bdir)      # figure id -> 题号（页面上的事实）
        by_q = {}
        for sec in secs_all:
            if sec['q'] and sec['text']:
                by_q.setdefault(sec['q'], []).append(sec)
        L.append('## 纪要原文（按题归好，**改写成课堂语气**再贴进 typ）')
        L.append('')
        L.append('> 这几段就是从纪要里截的，公式、样例、数字都在。'
                 '缺什么（课堂原话、易错点）自己补；`$…$` 之类残留要换掉。')
        L.append('')
        for q, name, _sec in info['questions']:
            L.append('### %s %s' % (q, name))
            L.append('')
            chunks = [(sec['title'], sec['text']) for sec in by_q.get(q, [])]
            if not chunks:
                # 兜底一：**图上真实的落位**（place_figures --auto 的结果）——
                # 比名字匹配可靠，A2006 这种「小节标题里没有题名」的题靠它才捞得到。
                titles = []
                for f in figs:
                    if placed.get(f['id']) == q.lower():
                        t = secs.get(f['id'])
                        if t and t not in titles:
                            titles.append(t)
                # 兜底二：名字匹配的建议（没有落位信息时）
                if not titles:
                    titles = [secs.get(f['id']) for f in figs
                              if f['q'][0] == q and secs.get(f['id'])]
                chunks = [(t, sec['text']) for t in titles for sec in secs_all
                          if sec['title'] == t and sec['text']]
            if not chunks:
                L.append('（纪要里没有能对上的小节——这一题的讲解要自己写）')
                L.append('')
                continue
            body = '\n\n'.join('**%s**\n%s' % c for c in chunks)
            if len(body) > a.prose_budget:
                body = body[:a.prose_budget].rstrip() + ' …（截断）'
            L.append(body)
            L.append('')

    L.append('## 缺口（动笔前先看这一节）')
    L.append('')
    L.extend('- %s' % g for g in gaps) if gaps else L.append('- 无缺口')
    L.append('')

    note = transcript_note(root, info)
    if note:
        L.append('## 材料核对')
        L.append('')
        L.append('- %s' % note)
        L.append('')

    L.append('## 动笔顺序（v15：机器侧已做掉归位与摘录，人只写正文）')
    L.append('')
    L.append('| 分钟 | 做什么 |')
    L.append('| --- | --- |')
    L.append('| 0–1 | 读这一页；`iterate.py --fast` 确认骨架能构建 |')
    L.append('| 1–6 | 按上面「纪要原文」写每题的 `=== 思路分析`（**改写语气**，不要照抄）；'
             '骨架已预填 `scaffold` 能给的部分 |')
    L.append('| 6–7 | 首屏 sub、各 PART 副标题（`scaffold` 生成的是 TODO） |')
    L.append('| 7–8 | 题面卡的「任务」行（typ 里 `*目的*：…` 有就自动搬了，没有自己写） |')
    L.append('| 8–9 | `iterate.py`：build/verify/浏览器层/**图件与屏幕联系图**，按红项改 |')
    L.append('| 9–10 | `typst compile` 回写 typ；`selftest.py --root` 收尾 |')
    L.append('')

    out = a.out or os.path.join(bdir, 'brief.md')
    os.makedirs(os.path.dirname(os.path.abspath(out)) or '.', exist_ok=True)
    open(out, 'w', encoding='utf-8').write('\n'.join(L) + '\n')

    print('brief：%s（%d 行）' % (out, len(L)))
    print('  题卡 %d ｜ 图件 %d（待归位 %d）｜ 缺口 %d 条'
          % (len(info['questions']), len(figs), pending, len(gaps)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
