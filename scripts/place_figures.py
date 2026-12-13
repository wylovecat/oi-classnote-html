#!/usr/bin/env python3
"""把「图解（待归位）」里的图**按一张映射表**搬进题卡（v14）。

## 为什么

`scaffold.py` 不敢猜图的归属（猜错比不猜更糟），所以把没匹配上的图统一放进
「图解（待归位）」PART。这一讲 11 个图里有 10 个落在那里——因为**纪要按概念
组织、typ 按题名组织**，名字比对天然失败。

以前这 10 个图是手工搬的：在 4 个 part 文件里剪切、粘贴、找插入点，再删掉
那个 PART 和 build.json 里对应的项。**这是「完善笔记」里最费手的一段**，
但它其实只是「按表搬运」——正是脚本该干的活。

## 怎么用

`gen_brief.py` 的「所在小节」已经有上下文了，人只需要写一张映射表：

```bash
python scripts/place_figures.py --root . \
    --map "glove-count-structure=a1820,complexity-compare=a1820,count-calculator=a1820" \
    --map "cloud-flow=a1760,cloud-pairing=a1760,dp-transition=a1761" \
    --map "domino-dp-transition=a0949,domino-example=a0949,drinks-atleast-dp=a1528" \
    --knowledge "knapsack-compare,knapsack-order-demo"
```

- `--map "图id=题号"`：搬进那道题的卡（插在「易错点」之前，即 思路 → 图解 → 易错）；
- `--knowledge "图id,…"`：搬进 `知识纲要` 那个 PART（插在板书之前）；
- 全部搬完且「待归位」PART 空了 → 自动删掉该分段文件与 `build.json` 里的那一项。

`--dry-run` 先看会搬哪些、插到哪。搬完照样跑 `iterate.py --fast` 确认。
"""
import argparse
import glob
import json
import os
import re
import sys

try:
    import _console; _console.utf8()      # noqa: E402
except ImportError:
    pass


HERE = os.path.dirname(os.path.abspath(__file__))


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def block_pattern(key):
    """一张图在分段里的完整块：注释行 + 占位符 + 可选图注。

    图注前面可能还有一行 `<!-- prefill：图注取自纪要的 … -->`（`scaffold.py`
    写 prefilled 图注时一定会带）。不把那一行算进块里，搬图之后它会**留在原地**
    变成一条孤零零的图注——正文里凭空多出一句「分治自大向小拆…」却没有图。
    （v15.1 本讲实测：3 张图搬走后，图注全留在了「待归位」PART 里。）
    """
    return re.compile(
        r'[ \t]*<!-- (?:图解|交互)：[^\n]*-->\n'
        r'[ \t]*<!--__%s__-->\n'
        r'(?:[ \t]*\n)?'
        r'(?:[ \t]*<!-- prefill：[^\n]*-->\n)?'
        r'(?:[ \t]*<p class="fig-note">.*?</p>\n)?' % re.escape(key), re.S)


def auto_map(root, cfg, theory_to_knowledge=True):
    """「图在纪要哪个小节」+「这个小节属于哪道题」→ 图该进哪张卡（v15）。

    v14 的流程是：读 brief 的「所在小节」列 → 人写一张映射表 → `--map`。
    那张表 90% 的条目其实是**机械**的（小节标题里就有题名，或者随它上面的 H2），
    所以这里把它推掉。人只在**打印出来的这张表**上看一眼有没有放错的。

    归属规则（与 `gen_brief.assign_sections` 同一套）：
      · 小节标题里出现题名 → 那道题；
      · H3 标题没有题名，但它上面的 H2 有（「作业讲评 · 斐波那契公约数」）→ 随 H2；
      · 都对不上（「容斥原理」「2.2 例题」这种理论节）→ 知识纲要（可关）。
    """
    sys.path.insert(0, HERE)
    import gen_brief
    import typ_skeleton

    # 这一讲的 typ 名字不一定是 `课堂笔记.typ`（算法七第 10 讲叫
    # `算法七_10笔记.typ`）：先看 `.build/build.json` 的 `typ` 键，它记的就是这件事。
    typ_name = '课堂笔记.typ'
    cfg_p = os.path.join(root, '.build', 'build.json')
    if os.path.exists(cfg_p):
        try:
            typ_name = json.loads(read(cfg_p)).get('typ') or typ_name
        except ValueError:
            pass
    typ = read(os.path.join(root, typ_name))
    questions = typ_skeleton.parse(typ)['questions']
    recaps = sorted(glob.glob(os.path.join(root, '.recap', '*.html')))
    if not recaps:
        print('! --auto 需要 .recap/*.html，跳过自动归位')
        return {}, [], []
    html = read(recaps[-1])
    secs = gen_brief.assign_sections(gen_brief.recap_sections(html), questions)
    by_title = {x['title']: x for x in secs}
    where = gen_brief.figure_sections(html)          # figure id -> 所在小节标题

    to_q, to_kg, table = {}, [], []
    for _key, fid in (cfg.get('svg') or {}).items():
        sec_title = where.get(fid, '')
        sec = by_title.get(sec_title)
        q = sec['q'] if sec else None
        if q:
            to_q[fid] = q.lower()
            table.append((fid, sec_title, q))
        elif theory_to_knowledge:
            to_kg.append(fid)
            table.append((fid, sec_title, '知识纲要'))
        else:
            table.append((fid, sec_title, None))
    return to_q, to_kg, table


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--build-dir', default='.build')
    ap.add_argument('--map', action='append', default=[],
                    help='"图id=题号,图id=题号"（可重复）')
    ap.add_argument('--auto', action='store_true',
                    help='按「纪要小节 → 题号」自动归位（v15），不用写映射表')
    ap.add_argument('--theory-to-knowledge', action='store_true', default=True,
                    help='--auto 时，归不到题的小节（如「容斥原理」）的图进知识纲要'
                         '（默认开；用 --no-theory-to-knowledge 关掉）')
    ap.add_argument('--no-theory-to-knowledge', dest='theory_to_knowledge',
                    action='store_false')
    ap.add_argument('--knowledge', default='', help='搬进「知识纲要」的图 id，逗号分隔')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()

    root = os.path.abspath(a.root)
    bdir = os.path.join(root, a.build_dir)
    cfg = json.loads(read(os.path.join(bdir, 'build.json')))
    svg_map = cfg.get('svg', {})                       # 'SVG_X' -> figure id
    parts = cfg.get('parts', [])

    to_q, to_kg = {}, []
    if a.auto:
        auto_q, auto_kg, table = auto_map(root, cfg, a.theory_to_knowledge)
        to_q.update(auto_q)
        to_kg.extend(auto_kg)
        print('自动归位（按纪要小节）：')
        for fid, sec, tgt in table:
            print('  %-26s %-28s → %s' % (fid, (sec or '—')[:26], tgt or '（不动）'))
    for spec in a.map:
        for pair in spec.split(','):
            if '=' not in pair:
                continue
            fid, qid = pair.split('=', 1)
            to_q[fid.strip()] = qid.strip().lower()
    # 注意：这里**只能 extend**。原来写的是重新赋值，`--auto` 算出来的
    # 知识纲要清单会被这一行整个冲掉——于是 3 张理论图搬不动、它们的图注
    # 还留在「待归位」里成了孤儿（v15 第一版实测）。
    to_kg.extend(x.strip() for x in a.knowledge.split(',') if x.strip())

    # 1) 收集所有分段里的图块，按 figure id 建索引
    texts = {p: read(os.path.join(bdir, p)) for p in parts if
             os.path.exists(os.path.join(bdir, p))}
    found = {}                                          # fid -> (part, block, key)
    for p, s in texts.items():
        for key, fid in svg_map.items():
            m = block_pattern(key).search(s)
            if m:
                found[fid] = (p, m.group(0), key)

    want = set(to_q) | set(to_kg)
    unknown = want - set(found)
    if unknown:
        print('! 这些图在分段里找不到（id 拼错？已搬过？）：%s' % sorted(unknown))

    moved, skipped = [], []
    for fid, (src_part, block, key) in sorted(found.items()):
        if fid not in want:
            skipped.append(fid)
            continue
        # 2) 从源分段里摘掉
        texts[src_part] = texts[src_part].replace(block, '', 1)
        # 3) 找目标位置插入
        target_q = to_q.get(fid)
        if target_q:
            tgt = None
            for p, s in texts.items():
                if 'id="%s"' % target_q in s:
                    tgt = p
                    break
            if tgt is None:
                print('! %s 的目标题卡 %s 不存在，跳过' % (fid, target_q))
                continue
            s = texts[tgt]
            # 目标卡里已经有这张图 → 不要再插一遍。
            # 场景：分段是**手写保留**的（scaffold 不覆盖），图本来就在里面；
            # 早先这里照插不误，于是同一张图在页面上出现两次（id 重复，
            # 浏览器只认第一个，`verify` 会报 id 重复）。算法五第 13 讲复演时
            # 知识纲要从 4 张变 10 张，就是这个原因。
            if '<!--__%s__-->' % key in s:
                skipped.append(fid)
                continue
            start = s.find('id="%s"' % target_q)
            end = s.find('</section>', start)
            anchor = s.find('\n    <div class="callout warn">', start, end)
            if anchor < 0:
                anchor = s.find('\n    <h4 class="sub">代码实现</h4>', start, end)
            if anchor < 0:
                anchor = end
            texts[tgt] = s[:anchor] + '\n' + block.rstrip('\n') + '\n' + s[anchor:]
            moved.append('%s → %s' % (fid, target_q))
        else:
            tgt = None
            for p, s in texts.items():
                if re.search(r'<h2>\s*知识纲要\s*</h2>', s):
                    tgt = p
                    break
            if tgt is None:
                print('! 找不到「知识纲要」PART，%s 没搬' % fid)
                continue
            s = texts[tgt]
            if '<!--__%s__-->' % key in s:
                skipped.append(fid)
                continue
            anchor = s.find('    <details class="board">')
            if anchor < 0:
                anchor = s.rfind('  </section>')
            texts[tgt] = s[:anchor] + block.rstrip('\n') + '\n\n' + s[anchor:]
            moved.append('%s → 知识纲要' % fid)

    if a.dry_run:
        print('会搬 %d 张：' % len(moved))
        for x in moved:
            print('  ' + x)
        print('留在原处 %d 张：%s' % (len(skipped), skipped))
        return 0

    for p, s in texts.items():
        with open(os.path.join(bdir, p), 'w', encoding='utf-8') as f:
            f.write(s)

    # 4) 「待归位」PART 空了就删掉（文件 + build.json 里的项）
    dropped = []
    for p in list(texts):
        if '图解（待归位）' not in texts[p]:
            continue
        if re.search(r'<!--__SVG_[A-Z0-9_]+__-->', texts[p]):
            continue
        os.remove(os.path.join(bdir, p))
        texts.pop(p)
        dropped.append(p)
        cfg['parts'] = [x for x in cfg['parts'] if x != p]
    if dropped:
        with open(os.path.join(bdir, 'build.json'), 'w', encoding='utf-8') as f:
            f.write(json.dumps(cfg, ensure_ascii=False, indent=2) + '\n')

    print('搬了 %d 张：' % len(moved))
    for x in moved:
        print('  ' + x)
    if skipped:
        print('没指定去向、留在原处：%s' % skipped)
    if dropped:
        print('删掉空的「图解（待归位）」分段：%s（build.json 已同步）' % dropped)
    print('\n下一步：iterate.py --fast（约 1s）确认构建与归属')
    return 0


if __name__ == '__main__':
    sys.exit(main())
