#!/usr/bin/env python3
"""把「第 4 步：设计合并结构」从现场想，变成一张可核对的表。

**解决什么**：这一步最耗轮次。以前要同时读三样东西——typ 骨架（谁在前、
谁归哪个 PART）、纪要标题树（每张图/每段讲什么）、班测题面（哪题有 spec）
——再在脑子里拼出「PART → 小节 → 图/代码/题面」的映射。全是搬运工活，
但少看一样就会漏图或放错位置。

本脚本把三份材料**机械对齐**，产出一份 `.build/plan.md`：

  1. **typ 骨架**（权威）：PART 顺序、题号顺序、板书图、AC 代码、题面卡
  2. **纪要标题树**：H2/H3 下按文档顺序挂了哪些 figure
  3. **建议归属**：见下

### 建议归属是怎么算的（以及它为什么只能当起点）

拿 **figure 的 id + 标题**去和 typ 的题名比字符重叠——这条信号很准，
因为纪要生成器给代码卡/演示起的名字就带题目主题：

    code-stack / demo-stack   → A0802 栈
    code-lucas / lucas-split  → A2031 卢卡斯定理
    code-crt / crt-steps      → A2032 中国剩余定理
    code-homework             → A2006 装修报价

一个纪要小节里的 figure 若**一致投票**给同一道题，整节就归那题；
投票分散（比如「逆元失效」那一节同时含 Lucas 与 CRT 的图）就逐张给建议。

**但它拿不准的事必须留给人**：理论性小节（如「卡特兰数：五个模型」）
在 typ 里属于「知识纲要」这个 PART，而它的图投票给 A0802——两者都对，
取决于你怎么组织。所以这类行标 `?`，不替你决定。

用法：
    python gen_plan.py --typ 课堂笔记.typ
    python gen_plan.py --typ 课堂笔记.typ --recap ".recap/xxx.html"
"""
import argparse
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import typ_skeleton  # noqa: E402

try:                                   # Windows 控制台默认 GBK：print("✓") 会把整条判据带崩
    import _console; _console.utf8()    # noqa: E402 —— 见 _console.py 的说明
except ImportError:                    # 单独拷走某个脚本时退化为无操作
    pass

# figure id 的前缀是生成器给的「角色」，不是主题，比对前先剥掉
ROLE_PREFIX = re.compile(r'^(code|demo|fig|board)[-_]', re.I)


def recap_outline(recap_html):
    """按文档顺序返回 [{level, title, figs:[...]}]，figure 归到前面最近的标题。"""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(open(recap_html, encoding='utf-8').read(), 'lxml')
    body = soup.find('body') or soup

    out = []
    cur = None
    for el in body.find_all(['h2', 'h3', 'figure']):
        if el.name == 'figure':
            if cur is not None:
                out[cur]['figs'].append({
                    'id': el.get('data-visual-id') or '?',
                    'title': el.get('data-visual-title') or '',
                    'kind': (el.get('data-visual-type') or ''),
                })
            continue
        cur = len(out)
        out.append({'level': el.name,
                    'title': el.get_text(strip=True), 'figs': []})
    return out


def tokens(s):
    """粗粒度分词：中文按 2 字滑窗，西文按 3 字母以上的词，另存单字。"""
    s = re.sub(r'[（）：:，,。、/／|·\-—_]', ' ', s)
    cjk = re.findall(r'[\u4e00-\u9fff]', s)
    bigrams = {''.join(cjk[i:i + 2]) for i in range(len(cjk) - 1)}
    words = {w.lower() for w in re.findall(r'[A-Za-z]{3,}', s)}
    return bigrams, words, set(cjk)


def overlap(a, b):
    """公共 token 数。中文二元组为主，英文词加权。

    单字题名（典型：「栈」）必须单独照顾：它连一个二元组都凑不出来，
    只靠 bigram 就永远匹配不上「出栈序列题参考代码」。所以对**长度 ≤2 的
    中文候选**改用「字符出现」判据——这是这道题唯一可行的信号。
    """
    ca, wa, _ = tokens(a)
    cb, wb, chars_b = tokens(b)
    sc = len(ca & cb) + 2 * len(wa & wb)
    # 短题名加分：只给**真的凑不出二元组、也没有英文词**的题名用（典型「栈」）。
    # v15 修：原来只要 `chars_b <= 2` 就加 3 分，于是「gcd 与 lcm」靠一个「与」字
    # 拿到 3 分——它会跟任何一段中文正文匹配上（实测把纪要里 3 节正文抢给了 A2005）。
    b = b.strip()
    if len(b) <= 4 and b and b in a:
        sc += 3            # 短题名整串出现（「越狱」「栈」这类凑不出几个二元组的）
    return sc


def match_question(text, questions):
    """在图 id/标题与题名之间找最大重叠。返回 (q, name, 分)。"""
    best = (None, None, 0)
    for q, name, _sec in questions:
        sc = overlap(text, name)
        if sc > best[2]:
            best = (q, name, sc)
    return best


def section_assignments(outline, questions):
    """先给每个 H3 定归属，再让 H2 汇总。

    H2（大节）通常不出现题名（「逆元失效怎么办：Lucas 与 CRT 两件装备」
    不含任何题名），所以 H2 的归属由它下面 H3 的归属**投票**得出。
    """
    cur_h2 = None
    for sec in outline:
        if sec['level'] == 'h2':
            cur_h2 = sec
            sec['parent'] = None
            sec['own'] = None
        else:
            sec['parent'] = cur_h2

    # H3 自己的归属
    for sec in outline:
        if sec['level'] == 'h2':
            continue
        votes = {}
        for f in sec['figs']:
            if f['score']:
                votes[f['q']] = votes.get(f['q'], 0) + f['score']
        # 标题本身也给一票（「Lucas 定理：p 进制…」→ 题名里有 Lucas）
        q, name, sc = match_question(sec['title'], questions)
        if sc:
            votes[q] = votes.get(q, 0) + sc
        if not votes:
            sec['own'] = None
            continue
        total = sum(votes.values())
        top = max(votes, key=votes.get)
        sec['own'] = top if votes[top] / total >= 0.6 else None
        sec['votes'] = votes

    # H2 汇总（含标题自身的弱信号）
    for sec in outline:
        if sec['level'] != 'h2':
            continue
        agg = {}
        for sub in outline:
            if sub.get('parent') is sec and sub.get('own'):
                agg[sub['own']] = agg.get(sub['own'], 0) + 2
        q, name, sc = match_question(sec['title'], questions)
        if sc:
            agg[q] = agg.get(q, 0) + sc
        sec['votes'] = dict(agg)
        if agg:
            total = sum(agg.values())
            top = max(agg, key=agg.get)
            sec['agg'] = top if agg[top] / total >= 0.6 else None
        else:
            sec['agg'] = None

        # 子项是否分裂：一个 H2 底下如果同时有图指向两道不同的题
        # （「逆元失效」那节同时含 Lucas 与 CRT 的图），整节就**不该**
        # 被并成某一道题。这时宁可显示「混合」，让人按 H3 拆。
        child_qs = {sub.get('own') for sub in outline
                    if sub.get('parent') is sec and sub.get('own')}
        sec['mixed'] = len(child_qs) >= 2

        # H2 自己「是某道题」的判据：**标题本身**要命中题名，且子项不分裂。
        # 只看图投票是不够的：理论小节（「卡特兰数：五个模型」）的图
        # 全是理论图，投出来的票只会指向例题，把它整节判给 A0802 是错的
        # ——那一节在 typ 里属于「知识纲要」。
        sec['own'] = q if (sc >= 2 and not sec['mixed']) else None
    return outline


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--typ', default='课堂笔记.typ')
    ap.add_argument('--recap', default=None,
                    help='纪要 HTML；省略时取 .recap/ 下最新的一份')
    ap.add_argument('-o', '--out', default='.build/plan.md')
    a = ap.parse_args()

    if not os.path.exists(a.typ):
        sys.exit('找不到 %s' % a.typ)
    info = typ_skeleton.parse(open(a.typ, encoding='utf-8').read())
    questions, parts = info['questions'], info['parts']

    recap = a.recap
    if not recap:
        cands = sorted(glob.glob('.recap/*.html'), key=os.path.getmtime)
        if not cands:
            sys.exit('没有 .recap/*.html —— 先跑 qq_recap.py，或用 --recap 指定')
        recap = cands[-1]

    outline = recap_outline(recap)
    specs = {os.path.basename(p).split('.')[0]
             for p in glob.glob('.build/spec/*.spec.html')}

    # 每张图先算一次建议（用 id 去角色前缀 + 标题）
    for sec in outline:
        for f in sec['figs']:
            key = ROLE_PREFIX.sub('', f['id'])
            q, name, sc = match_question(key + ' ' + f['title'], questions)
            # 另试标题本身（有些 id 是全英文、和题名对不上）
            q2, name2, sc2 = match_question(f['title'], questions)
            if sc2 > sc:
                q, name, sc = q2, name2, sc2
            f['q'], f['qname'], f['score'] = q, name, sc

    outline = section_assignments(outline, questions)

    L = ['# 段落计划（机器对齐，人工确认）\n',
         '> 由 `gen_plan.py` 生成，**不是最终稿**。标 `?` 的行必须人定。',
         '> typ=`%s` ｜ 纪要=`%s`\n' % (a.typ, os.path.basename(recap))]

    # ---------- 1. typ 骨架 ----------
    L.append('\n## 1. typ 骨架（权威，顺序不可改）\n')
    L.append('| # | PART（一级小节） | 题号 | 题名 | 板书图 | AC 代码 | 题面卡 |')
    L.append('| --- | --- | --- | --- | --- | --- | --- |')
    for i, p in enumerate(parts):
        qs = [(q, n) for q, n, sec in questions if sec == p]
        if not qs:
            L.append('| %d | **%s** | — | — | — | — | — |' % (i + 1, p))
            continue
        for j, (q, n) in enumerate(qs):
            imgs = info['images'].get(q, [])
            L.append('| %d | %s | %s | %s | %s | %s | %s |'
                     % (i + 1, p if j == 0 else '',
                        q, n, len(imgs),
                        '有' if q in info['codes'] else '—',
                        '有' if q in specs else '**缺**'))

    sec_imgs = {k: v for k, v in info['images'].items()
                if k.startswith('section:')}
    if sec_imgs:
        L.append('\n小节图（不属任何题）：')
        for k, v in sec_imgs.items():
            L.append('- `%s` → %s'
                     % (k.split(':', 1)[1],
                        ', '.join(os.path.basename(x) for x in v)))
    if info.get('disabled_images'):
        L.append('\n被注释掉的图（**逐张确认**，常是数据范围补充）：')
        for path, where in info['disabled_images']:
            L.append('- `%s`（%s）' % (os.path.basename(path), where))

    # ---------- 2. 纪要结构 ----------
    L.append('\n## 2. 纪要结构 → 建议归属\n')
    L.append('| 纪要小节 | figure | 建议 |')
    L.append('| --- | --- | --- |')
    pending = []

    for sec in outline:
        figs = sec['figs']
        sec_q = sec.get('own')
        # 所属大节的弱结论，给「自身无信号」的图当参照
        parent_agg = None
        if sec.get('parent') is not None:
            parent_agg = sec['parent'].get('agg')
            if sec['parent'].get('mixed'):
                parent_agg = None
        head = '%s %s' % ('#' * int(sec['level'][1]), sec['title'][:30])
        if not figs:
            if sec_q:
                L.append('| %s | — | %s ✓ |' % (head, sec_q))
            elif sec.get('mixed'):
                L.append('| %s | — | 混合（按 H3 拆） |' % head)
            elif sec.get('agg'):
                L.append('| %s | — | ≈ %s（子项一致） |' % (head, sec['agg']))
            else:
                L.append('| %s | — | ? 待定 |' % head)
            continue
        for k, f in enumerate(figs):
            if sec_q:
                sug = '%s ✓' % sec_q
            elif sec.get('mixed') and sec['level'] == 'h2':
                sug = '混合：看子节'
            elif f['score']:
                sug = '%s ?' % f['q']
            elif parent_agg:
                # 这张图自身没有可比的信号（理论图），就标「随大节」并
                # 附上大节的弱结论。不写进 pending——真正要人定的是
                # 大节那一行，逐图重复「?」只会制造噪声。
                sug = '随大节（≈%s）' % parent_agg
            else:
                sug = '? 待定'
                if f['id'] not in pending:
                    pending.append(f['id'])
            L.append('| %s | `%s` %s | %s |'
                     % (head if k == 0 else '', f['id'], f['title'][:16], sug))
        # 整节没有归属才提醒
        if (sec_q is None and figs and sec['level'] == 'h2'
                and not sec.get('mixed')):
            tag = '（整节）%s' % sec['title'][:18]
            if tag not in pending:
                pending.append(tag)

    if pending:
        L.append('\n**必须人定的**：%s' % '、'.join(pending))

    # ---------- 3. 缺口 ----------
    L.append('\n## 3. 缺口\n')
    gaps = 0
    for q, n, _ in questions:
        if q not in specs:
            L.append('- ⚠ `%s %s` 没有题面卡（缺 `.build/spec/%s.spec.html`）'
                     % (q, n, q))
            gaps += 1
    if not info['codes']:
        L.append('- ⚠ typ 里没有 AC 代码')
        gaps += 1
    n_demo = sum(1 for s in outline for f in s['figs'] if '交互' in f['kind'])
    if not n_demo:
        L.append('- ⚠ 纪要里没识别出可交互 figure')
        gaps += 1
    if not gaps:
        L.append('- 无缺口 ✓')

    L.append('\n## 4. 下一步\n')
    L.append('1. 逐行确认 `?` 的归属；补齐缺口')
    L.append('2. 按表写 `template.html` / `part*.html`，每题固定顺序：')
    L.append('   题意 → 思路 → 图解 → 交互 → 易错点 → 代码 → 板书')
    L.append('3. 跑 `iterate.py`（build→verify→browser→pdf→audit，约 20 s）')

    out = '\n'.join(L) + '\n'
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or '.', exist_ok=True)
    open(a.out, 'w', encoding='utf-8').write(out)

    n_fig = sum(len(s['figs']) for s in outline)
    print('→ %s' % a.out)
    print('  typ：%d PART ｜ %d 题 ｜ %d 板书图 ｜ %d 段代码 ｜ 缺题面卡 %d'
          % (len(parts), len(questions),
             len(typ_skeleton.all_images(info)), len(info['codes']),
             sum(1 for q, _, _ in questions if q not in specs)))
    print('  纪要：%d 小节 ｜ %d figure ｜ %d 可交互'
          % (len(outline), n_fig, n_demo))
    if pending:
        print('  待人工确认 %d 项：%s' % (len(pending), '、'.join(pending[:5])))
    else:
        print('  全部 figure 都有建议归属 ✓')


if __name__ == '__main__':
    main()
