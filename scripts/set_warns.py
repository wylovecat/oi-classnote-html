#!/usr/bin/env python3
"""一次写入整讲的「易错点」：一份 Markdown → 所有题卡（v15.8）。

## 为什么

改稿阶段最费**轮数**的不是想内容，是「一题一次编辑」：5 道题就是 5 次工具调用，
每次一轮模型往返。内容其实可以在一次回复里想好——缺的是一个批量的入口。

用法：

    python scripts/set_warns.py --root . --check        # 先看每题现在是什么状态
    python scripts/set_warns.py --root . --file warns.md
    cat warns.md | python scripts/set_warns.py --root . --stdin

`warns.md` 的格式（题号必须是 `## A1234`，其余行按条算）：

    ## A0612
    ① 取反后忘了和 all 相与，高位全变 1。
    ② 位置算成 log2(value)，差一位。

    ## A0816
    ① 把 vis 和 row 相与而不是相或，可选列直接变空。

规则：

- **typ 里已经有 `#warn` 的题直接跳过**——那些是预填过去的，不要写第二遍；
- 每题的条目用 `<br>` 连起来（页面上换行、不新增段落）；
- `--check` 只读不写：把每题标成「typ 已有 / 草稿 / 待写 / 成品」，
  一眼看出还剩几题要写。

写完之后照常 `iterate.py --fast`；回写 typ 用 `gen_typ_back.py --apply`。
"""
import argparse
import glob
import html as htmllib
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import typst_html  # noqa: E402
import _typfile    # noqa: E402 —— typ 文件名的唯一实现（v15.49）

try:
    import _console; _console.utf8()
except ImportError:
    pass

SECTION = re.compile(r'<section class="mod" id="([a-z]+\d{3,4}[a-z0-9]*)">(.*?)</section>',
                     re.S)
WARN = re.compile(r'[ \t]*(?:<!-- prefill：易错点草稿[^\n]*-->\n)?'
                  r'[ \t]*<div class="callout warn">.*?</div>\n?', re.S)


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def parse_md(text):
    """`## A1234` 分段 → {A1234: [条, …]}。也接受全角/半角的 `：` 说明行。"""
    out, cur = {}, None
    for raw in text.split('\n'):
        line = raw.strip()
        m = re.match(r'^#{1,3}\s*([A-Za-z]+\d{3,4}[A-Za-z0-9]*)\s*$', line)
        if m:
            cur = m.group(1).upper()
            out.setdefault(cur, [])
            continue
        if not line or line.startswith('<!--'):
            continue
        if cur:
            out[cur].append(line)
    return {q: items for q, items in out.items() if items}


def warn_callout(items):
    body = '<br>'.join(htmllib.escape(x) for x in items)
    return ('<div class="callout warn">\n'
            '      <span class="ico">易错点</span>\n'
            '      <span>%s</span>\n'
            '    </div>\n' % body)


def fragments(root, bdir):
    return ([os.path.join(root, bdir, 'template.html')] +
            sorted(glob.glob(os.path.join(root, bdir, 'part*.html'))))


def card_state(frag_html, qid, typ_warn):
    if typ_warn:
        return 'typ 已有 #warn'
    m = SECTION.search(frag_html)
    if not m:
        return '没这张卡'
    body = m.group(2)
    w = re.search(r'<div class="callout warn">(.*?)</div>', body, re.S)
    if not w:
        return '待写'
    inner = w.group(1)
    if '草稿' in inner:
        return '草稿'
    if 'TODO' in inner:
        return '待写'
    return '成品'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--build-dir', default='.build')
    ap.add_argument('--file', default=None, help='warns.md（`## A1234` + 条目）')
    ap.add_argument('--stdin', action='store_true', help='从标准输入读同一格式')
    ap.add_argument('--check', action='store_true', help='只报告每题状态，不写盘')
    a = ap.parse_args()

    root = os.path.abspath(a.root)
    bdir = a.build_dir
    # 写死 `课堂笔记.typ` 时，叫 `算法X_NN笔记.typ` 的讲次连 `--check` 都跑不了，
    # 而 typ 里已有 #warn 的题正是靠它来判的（v15.49）。
    typ_path = _typfile.typ_of(root, bdir)
    if not os.path.exists(typ_path):
        sys.exit('找不到 %s' % typ_path)
    typ_warns = {q for q, v in typst_html.parse_lesson(read(typ_path)).items()
                 if v.get('warns')}

    frags = [p for p in fragments(root, bdir) if os.path.exists(p)]
    if not frags:
        sys.exit('没有 .build 分段——先跑 bootstrap.py')

    if a.check or not (a.file or a.stdin):
        print('%-8s %s' % ('题号', '易错点状态'))
        for p in frags:
            s = read(p)
            for m in SECTION.finditer(s):
                qid = m.group(1).upper()
                print('%-8s %s' % (qid, card_state(m.group(0), qid,
                                                   qid in typ_warns)))
        if a.check:
            return 0
        sys.exit('\n没给内容：用 --file warns.md 或 --stdin（格式：`## A1234` + 条目）')

    text = open(a.file, encoding='utf-8').read() if a.file else sys.stdin.read()
    wants = parse_md(text)
    if not wants:
        sys.exit('没解析出任何题（格式要 `## A1234` 单独一行，下面每行一条）')

    done, skipped, missing = [], [], []
    for qid, items in wants.items():
        if qid in typ_warns:
            skipped.append(qid)
            continue
        hit = False
        for p in frags:
            s = read(p)
            m = SECTION.search(s)
            if not m:
                continue
            # 在该文件里找这个题号的 section
            sm = re.search(r'<section class="mod" id="%s">.*?</section>'
                           % qid.lower(), s, re.S)
            if not sm:
                continue
            block = sm.group(0)
            w = WARN.search(block)
            if w:
                new_block = block[:w.start()] + warn_callout(items) + block[w.end():]
            else:
                anchor = '<h4 class="sub">代码实现</h4>'
                if anchor not in block:
                    missing.append(qid)
                    break
                new_block = block.replace(anchor, warn_callout(items) + '    ' + anchor, 1)
            s = s[:sm.start()] + new_block + s[sm.end():]
            open(p, 'w', encoding='utf-8').write(s)
            done.append(qid)
            hit = True
            break
        if not hit and qid not in missing and qid not in skipped:
            missing.append(qid)

    print('写入 %d 题%s' % (len(done), '：' + ' '.join(done) if done else ''))
    if skipped:
        print('跳过（typ 已有 #warn）：%s' % ' '.join(skipped))
    if missing:
        print('! 没找到题卡（或没有「代码实现」小节可插）：%s' % ' '.join(missing))
    print('\n下一步：iterate.py --fast；回写 typ 用 gen_typ_back.py --apply')
    return 0 if done or not missing else 1


if __name__ == '__main__':
    sys.exit(main())
