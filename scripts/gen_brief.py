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
    """读文本：先 utf-8，失败再试 GB18030（v15.30）。

    `录音转写.txt` 是微信输入法 / Windows 记事本导出的，**很可能是 GBK**。
    带口音的转写文件在 UTF-8 下读会抛 `UnicodeDecodeError`，把整个
    `bootstrap` 的第六步带崩——而这一步只是「提醒你是不是别的讲次」，
    不该因为编码把铺场打断。
    """
    raw = open(p, 'rb').read()
    for enc in ('utf-8-sig', 'gb18030'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', errors='replace')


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
    # 纪要的「Part 1 / Part 2 …」是 `<div class="part-head"><b>Part 2</b><span>快速幂</span></div>`，
    # **比 h2 高一层**。只认 h2/h3 时整份纪要的层级是平的，于是「ST 表（稀疏表）」
    # 这一组（长度维 / 工作台 / 模板实现要点）没法整组归到 ST 表那道题上，
    # 只能靠正文里的词去猜——而「区间最值」这种词会把整整三节拉到 A0669 去（v15.2 实测）。
    # 纪要生成器有两种分节标记（实测都出现过）：
    #   `<div class="part-head"><b>Part 2</b><span>快速幂</span></div>`（旧）
    #   `<div class="part-label">Part 1 · 作业讲评：上学问题</div>`（新）
    # 只认前者时，算法五第 13 讲的 Part 1/2/3 **整层消失**，所有 h2 都挂在
    # 文档标题下，被第一道题「吸」过去（brief 里三道题的原文全是第一题的）。
    pat = re.compile(r'(<div[^>]*class="[^"]*(?:part-head|part-label)[^"]*"[^>]*>.*?</div>'
                     r'|<h[123][^>]*>.*?</h[123]>)', re.S)
    for chunk in pat.split(recap_html or ''):
        mp = re.match(r'<div[^>]*class="[^"]*part-(?:head|label)[^"]*"[^>]*>(.*?)</div>',
                      chunk, re.S)
        if mp:
            title = re.sub(r'<[^>]+>', ' ', mp.group(1))
            title = re.sub(r'\s+', ' ', title).strip()
            title = re.sub(r'^Part\s*\d+\s*', '', title).strip()   # 去掉「Part 2」前缀
            title = title.lstrip('·-—:：,.、 ').strip()             # 再去掉分隔符
            cur = {'level': 'h1', 'title': title, 'text': '', 'raw': ''}
            out.append(cur)
            continue
        m = re.match(r'<h([123])[^>]*>(.*?)</h\1>', chunk, re.S)
        if m:
            cur = {'level': 'h' + m.group(1),
                   'title': re.sub(r'<[^>]+>', '', m.group(2)).strip(),
                   'text': '', 'raw': ''}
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
        # 原始 HTML 另存一份：纯文本给 brief（给人读），HTML 给 typ 草稿
        # （那里要把 <code> 转成反引号、<b> 转成单星，纯文本已经丢了这两样）。
        if cur is not None:
            cur['raw'] = (cur.get('raw', '') + chunk).strip()
    return out


def norm_q(s):
    """题名 / 小节标题的规范化——匹配只用它，显示仍用原文。

    实测（周五/1720算法四/12）：题名是 `ST表1`，纪要小节叫 `ST 表工作台`。
    只差一个空格和一个尾号，`gen_plan.overlap` 的二元组却几乎不中，
    于是整节正文在 brief 里显示成「没有能对上的小节」，人只好回去读 9 KB 纪要。
    """
    t = re.sub(r'[\s（）()【】\[\]|/:：·、,，.。]+', '', s or '')
    t = re.sub(r'[0-9０-９]+$', '', t)          # 题名尾部的序号（ST表1 → ST表）
    return t.lower()


LEVEL = {'h1': 1, 'h2': 2, 'h3': 3}


def _title_score(title, questions):
    """小节标题与题名的匹配分：二元组重叠 + 「规范化后互相包含」。

    `ST 表（稀疏表）` 与题名 `ST表1` 在二元组上几乎不中，但规范化后
    「st表稀疏表」包含「st表」——这一档补上，整组小节就能随 PART 归到那道题。
    """
    q, _n, sc = gen_plan.match_question(title, questions)
    t = norm_q(title)
    for qq, nm, _s in questions:
        n = norm_q(nm)
        if len(n) >= 2 and (n in t or (len(t) >= 2 and t in n)):
            if sc + 1 > sc:
                q, sc = qq, max(3, sc + 1)
    return q, sc


def assign_sections(sections, questions):
    """节 → 题：有题名就归自己，没有就**随最近的上层**（PART 或 H2）。

    层级是 h1（纪要的「Part 2 快速幂」）/ h2 / h3。纪要常见两种组织方式：
      · 按题组织：「Part 4 三道练习」下面的 h2 各自带题名 → 各归各的；
      · 按概念组织：「Part 3 ST 表（稀疏表）」下面 4 节全都不带题名 →
        只要 PART 标题能对上题名，整组随它。
    """
    stack = []                      # [(层级, 题号, 是否强命中)]
    for sec in sections:
        lv = LEVEL.get(sec['level'], 9)
        while stack and stack[-1][0] >= lv:
            stack.pop()
        # 只有**强命中**（标题里真有题名 / 规范化后互相包含）才向下传。
        # 弱命中（只靠中文二元组）传下去会把「Dijkstra：稳定的单源最短路」
        # 整节判给「单源最短路径」那道题——理论小节连带七八张图全进错卡
        # （算法五第 13 讲实测：8/10 张图落到 A0957）。
        parent = next((q for _lv, q, strong in reversed(stack) if strong and q), None)
        q, sc = _title_score(sec['title'], questions)
        sec['q'] = q if sc >= 2 else parent
        # 向下传题号还要求**标题里真有题名**（规范化后包含）。
        # 只看分数会误传：`Dijkstra：稳定的单源最短路` 与 `单源最短路径（标准版)`
        # 共享「单源 / 最短路」几个二元组，分数够 4，于是整节理论（贪心 / 演示 /
        # 堆优化 / 疏密取舍 + 4 张图）都被判给那道模板题。标题里没有题名 = 这是
        # 概念小节，不该独占某道题。
        strong = sc >= 3 and any(
            len(norm_q(name)) >= 2 and norm_q(name) in norm_q(sec['title'])
            for _q, name, _s in questions)
        stack.append((lv, sec['q'], strong))

    # 第二轮：标题没中、也没有上层可随，就看**正文**里有没有题名。
    qlist = [(q, norm_q(name)) for q, name, _s in questions]
    for sec in sections:
        if sec['q']:
            continue
        body = norm_q(sec.get('text', ''))
        hits = [q for q, n in qlist if len(n) >= 2 and n in body]
        if len(hits) == 1:
            sec['q'] = hits[0]
            sec['why'] = 'body'

    # 第三轮：还没着落的题，**借相邻题的小节**（按 typ 题号顺序）。
    # 典型：A0669「区间最值」的讲解就在上一题 A0689 那一节（「滑动窗口两题」）里，
    # 两题的区间定义写在一起。借来后在 brief 里标「借自相邻题」，人自己删改。
    order = [q for q, _n, _s in questions]
    have = {}
    for sec in sections:
        if sec['q']:
            have.setdefault(sec['q'], []).append(sec)
    for i, q in enumerate(order):
        if q in have:
            continue
        for cand in ([order[i - 1]] if i else []) + \
                    ([order[i + 1]] if i + 1 < len(order) else []):
            if cand in have:
                for sec in have[cand]:
                    sec.setdefault('borrow', []).append(q)
                break
    return sections


def renumber_by_placement(sections, placed):
    """用**页面上的事实**纠正归题（v15.39）。

    算法五第 13 讲实测：纪要整份挂在「最短路：把问题等价转化为单源求解」这一个
    H1 底下、题名只出现在 `**题意：Q 位同学的家 → 同一所学校**` 这种粗体行里
    （不是标题），于是 `assign_sections` 把**所有**节都随 H1 归给了第一道 A1907——
    brief 里 A0957 / A0959 / A0960 的「纪要原文」全是 A1907 的内容。
    这不是「猜错」，是**把人引向写错题**，比空着更糟。

    图在页面上的位置是已核对的事实（`placed_figures`），所以：某节挂着的图
    **全部**落在同一张卡里、而这一节又不在那张卡里 → 按图改正。
    只改「有图且一致」的节：一张图都没有的节不动（没有证据就别猜）。
    """
    for sec in sections:
        cards = {placed[v] for v in re.findall(r'data-visual-id="([^"]+)"',
                                              sec.get('raw') or '') if v in placed}
        if len(cards) == 1:
            q = cards.pop().upper()
            if (sec.get('q') or '').upper() != q:
                sec['why'] = 'placed'
                sec['q'] = q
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


# 「易错候选」的线索词：纪要里老师讲「这里容易错 / 注意边界 / 数组开小」时，
# 那句话往往就是一条易错点的原话。v15.5：在 brief 里按题摘出来，
# 人就不用把 1400 字纪要再扫一遍去找「哪句是在说坑」。
STRONG_PAT = re.compile(
    r'容易错|易错|写错|会错|错了|写反|漏掉|漏了|忘了|别忘了|越界|溢出|'
    r'死循环|多测|初始化|非法|不合法|开小|坑|\bRE\b|\bTLE\b|\bWA\b')
WEAK_PAT = re.compile(r'注意|小心|记得')
# 「注意」单独出现多半是前提（「注意这里的序列是非负的」），不是易错点；
# 只有它和「边界 / 错 / 坑 / 别 / 小心」同时出现时才当候选（v15.5 实测：
# 只看线索词会把「左端点可以二分找边界」这种正常叙述也捡进来）。
WEAK_OK = re.compile(r'边界|错|坑|别|小心')


def _cue_score(sent):
    strong = len(STRONG_PAT.findall(sent))
    weak = len(WEAK_PAT.findall(sent))
    if strong:
        return 2 * strong + weak
    if weak and WEAK_OK.search(sent):
        return weak
    return 0


def warn_candidates(sections, questions, limit=3):
    """从纪要的小节里捡「像易错点」的句子 → {题号: [句子, …]}。

    只捡**陈述句**（长度 ≥ 12、命中线索词），按线索强度排序、去重，每题最多 3 条。
    它只是候选：句子是老师口头讲的，未必是「错在哪 + 怎么发现」，
    但比让人从 1400 字里自己找省时间。typ 里已经有 `#warn` 的题不再给候选。
    """
    by_q = {}
    for sec in sections:
        q = sec.get('q')
        if not q:
            continue
        for sent in re.split(r'(?<=[。！？；])', sec.get('text') or ''):
            sent = re.sub(r'\s+', ' ', sent).strip()
            if len(sent) < 12:
                continue
            score = _cue_score(sent)
            if not score:
                continue
            by_q.setdefault(q, []).append((score, sent))
    out = {}
    for q, items in by_q.items():
        seen, picked = set(), []
        for _score, sent in sorted(items, key=lambda x: -x[0]):
            key = re.sub(r'\s+', '', sent)[:40]
            if key in seen:
                continue
            seen.add(key)
            picked.append(sent.rstrip('。； '))
            if len(picked) >= limit:
                break
        if picked:
            out[q] = picked
    return out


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
    # typ 的名字不一定是 `课堂笔记.typ`：`.build/build.json` 的 `typ` 键才是权威
    # （算法七第 10 讲的叫 `算法七_10笔记.typ`）。没有配置时才退回按名字找。
    typ_name = None
    cfg_p = os.path.join(bdir, 'build.json')
    if os.path.exists(cfg_p):
        try:
            typ_name = json.loads(open(cfg_p, encoding='utf-8').read()).get('typ')
        except ValueError:
            typ_name = None
    if typ_name:
        typ_path = os.path.join(root, typ_name)
    else:
        typ_path = os.path.join(root, '课堂笔记.typ')
        if not os.path.exists(typ_path):
            cand = sorted(glob.glob(os.path.join(root, '*笔记*.typ')))
            if cand:
                typ_path = cand[0]
    if not os.path.exists(typ_path):
        sys.exit('找不到 %s（.build/build.json 没有 typ，同目录也没有 *笔记*.typ）'
                 % typ_path)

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
        gaps.append('typ 里没解析出「思路」小节——这一讲的正文得自己写，'
                    '或检查小节标题（`思路分析` / `关键思路` / `思路` 都认；'
                    '`selftest.py --prefill` 可确认解析器没退化）')

    # ---- 每题：纪要原文（省掉「再读一遍 40 KB 纪要」）----
    if recaps and not a.no_prose:
        secs_all = assign_sections(recap_sections(read(recaps[-1])), info['questions'])
        placed = placed_figures(root, bdir)      # figure id -> 题号（页面上的事实）
        secs_all = renumber_by_placement(secs_all, placed)
        warn_cand = warn_candidates(secs_all, info['questions'])
        by_q = {}
        for sec in secs_all:
            if sec['q'] and sec['text']:
                by_q.setdefault(sec['q'], []).append(sec)
        L.append('## 纪要原文（按题归好，**改写成课堂语气**再贴进 typ）')
        L.append('')
        L.append('> 这几段就是从纪要里截的，公式、样例、数字都在。'
                 '缺什么（课堂原话、易错点）自己补；`$…$` 之类残留要换掉。'
                 '标着「按图落位归到本题」的节，是标题没写题名、'
                 '靠卡里的图认出来的——整段里可能还有别的题的例子，删减后再用。')
        L.append('')
        for q, name, _sec in info['questions']:
            L.append('### %s %s' % (q, name))
            L.append('')
            # 「按页面事实改正」的节要标出来：`G0/G1` 这种出现在多处即「另外讲的」，
            # 人一眼就知道不能整段照抄（算法五第 13 讲踩到）。
            chunks = [(sec['title'] + ('（按图落位归到本题）' if sec.get('why') == 'placed' else ''),
                       sec['text']) for sec in by_q.get(q, [])]
            if not chunks:
                # 兜底零：**借相邻题的小节**（标题和正文都没中时）
                borrowed = [(sec['title'], sec['text']) for sec in secs_all
                            if q in (sec.get('borrow') or []) and sec['text']]
                if borrowed:
                    chunks = borrowed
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
            if any(q in (sec.get('borrow') or []) for sec in secs_all):
                body = ('（下面是**相邻题**的小节。两题常在同一段里讲，'
                        '按本题删掉不属于它的部分）\n\n' + body)
            if len(body) > a.prose_budget:
                body = body[:a.prose_budget].rstrip() + ' …（截断）'
            L.append(body)
            L.append('')
            # typ 里已有 #warn 的题不用候选：那一格已经预填好了（v15.5）
            cands = [] if pre.get(q, {}).get('warns') else warn_cand.get(q, [])
            if cands:
                L.append('**易错候选**（纪要原话；改写成「会怎么错 + 怎么发现」，'
                         '每题 2~4 条）')
                L.extend('- %s' % c for c in cands)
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
    L.append('| 1–2 | 核对 `scaffold` 的预填：题意 / 思路 / 图注 / `qtag` / 首屏 sub '
             '都摘自 typ 与纪要，按课堂语气改一眼 |')
    L.append('| 2–5 | 写易错点：用上面的「易错候选」，每题 2~4 条，'
             '写成「会怎么错 + 怎么发现」 |')
    L.append('| 5–6 | 缺正文的题贴 `typ-draft.typ` 里的草稿（有预填的题不需要） |')
    L.append('| 6–8 | `iterate.py`：build/verify/浏览器层/**图件与屏幕联系图**，按红项改 |')
    L.append('| 8–10 | `typst compile` 回写 typ；`selftest.py --root` 收尾 |')
    L.append('')

    n_cand = 0
    if recaps and not a.no_prose:
        n_cand = sum(1 for q, _, _ in info['questions']
                     if not pre.get(q, {}).get('warns') and warn_cand.get(q))
    if n_cand:
        print('  易错候选 %d 题（brief 里按题列出，改写成「会怎么错 + 怎么发现」）'
              % n_cand)

    out = a.out or os.path.join(bdir, 'brief.md')
    os.makedirs(os.path.dirname(os.path.abspath(out)) or '.', exist_ok=True)
    open(out, 'w', encoding='utf-8').write('\n'.join(L) + '\n')

    print('brief：%s（%d 行）' % (out, len(L)))
    print('  题卡 %d ｜ 图件 %d（待归位 %d）｜ 缺口 %d 条'
          % (len(info['questions']), len(figs), pending, len(gaps)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
