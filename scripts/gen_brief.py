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
                 % (q, name, len(imgs), len(code.split('\n')) if code else 0,
                    purpose or '（typ 没写）', len(p.get('warns', []))))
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
    # 注意：`f['q']` 是 (题号, 分) 二元组，`(None, 0)` 是**真值**——
    # 用 `not f['q']` 判「没归属」会把所有没匹配上的图都当成匹配了（实测踩到）。
    node = [f['id'] for f in figs if f['q'][0] is None]
    if node:
        gaps.append('没解析出归属的图 %d 个：%s' % (len(node), ' '.join(node)))
    if not typst_html.parse_lesson(typ):
        gaps.append('typ 里没解析出「思路分析」——这一讲的正文得自己写，'
                    '或检查小节标题是否为 `=== 思路分析`')

    L.append('## 缺口（动笔前先看这一节）')
    L.append('')
    L.extend('- %s' % g for g in gaps) if gaps else L.append('- 无缺口')
    L.append('')

    L.append('## 动笔顺序（10 分钟预算）')
    L.append('')
    L.append('| 分钟 | 做什么 |')
    L.append('| --- | --- |')
    L.append('| 0–1 | 读这一页；`iterate.py --fast` 确认骨架能构建 |')
    L.append('| 1–4 | 把 `.build/svg` 的图按上表搬进题卡 / 知识纲要（搬完删掉'
             '「图解（待归位）」PART 与 build.json 里那一项） |')
    L.append('| 4–6 | 每张卡补 1~2 句「课堂原话」（易错点/顺序/为什么），'
             '改掉 TODO 小标题 |')
    L.append('| 6–7 | 首屏 sub、各 PART 副标题、学习目标（typ 有就抄，没有就写 3 条） |')
    L.append('| 7–8 | 题面卡的「任务」行（gen_spec 的占位句要自己改成一句话） |')
    L.append('| 8–9 | `iterate.py`（含浏览器层与联系图），按红项修 |')
    L.append('| 9–10 | `typst compile` 回写 typ；`selftest.py --root` 收尾 |')

    out = a.out or os.path.join(bdir, 'brief.md')
    os.makedirs(os.path.dirname(os.path.abspath(out)) or '.', exist_ok=True)
    open(out, 'w', encoding='utf-8').write('\n'.join(L) + '\n')

    print('brief：%s（%d 行）' % (out, len(L)))
    print('  题卡 %d ｜ 图件 %d（%d 个没归属）｜ 缺口 %d 条'
          % (len(info['questions']), len(figs),
             len([f for f in figs if f['q'][0] is None]), len(gaps)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
