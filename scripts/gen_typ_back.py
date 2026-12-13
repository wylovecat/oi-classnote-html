#!/usr/bin/env python3
"""把成品 HTML 里写好的「易错点」回写成 typ 的 `#warn[…]`（v15.6）。

## 为什么

预填之后，**只有易错点是「页面里有、typ 里没有」的内容**：题意 / 思路 / 图注 / 标签
全部来自 typ 或纪要，只有人补的 `#warn` 需要回写。而回写这一步以前是手工的：
从 HTML 里抄出来，再补成 typ 语法——`<`、`#`、`@` 一个没转义就编译失败（D24），
抄漏一条 `]` 也是同一个结果。

本脚本做三件事：

1. 读成品 HTML，把每张卡 `.callout.warn` 里的文字转成 Typst（行内代码 / 粗体 /
   列表 / 转义）；
2. 跳过 typ 里**已经有** `#warn` 的题（那本来就是从 typ 预填过去的，别写第二遍）；
3. 输出 `.build/typ-warns.typ`（可直接看的片段），`--apply` 再插进 `课堂笔记.typ`：
   插在该题 `=== 关键思路` 这一节的末尾，原文件先备份到 `.build/typ-backup/`。

## 用法

    python scripts/gen_typ_back.py --root .            # 只出片段
    python scripts/gen_typ_back.py --root . --apply    # 回写进 typ（带备份）
    python scripts/gen_typ_back.py --root . --apply --dry-run
"""
import argparse
import glob
import html as htmllib
import os
import re
import shutil
import sys
import time

from bs4 import BeautifulSoup

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import typst_html  # noqa: E402
import _typfile    # noqa: E402 —— 回写时保留 typ 原来的 CRLF/LF

try:
    import _console; _console.utf8()
except ImportError:
    pass


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def find_html(root, explicit=None):
    if explicit:
        return explicit
    cand = [p for p in glob.glob(os.path.join(root, '*课堂笔记*.html'))
            if not os.path.basename(p).startswith('.')]
    if not cand:
        sys.exit('没找到成品 HTML（*课堂笔记*.html）—— 传一个路径，或先跑 iterate.py')
    return sorted(cand, key=os.path.getmtime)[-1]


# ---------------- HTML → Typst ----------------

TYPST_SPECIAL = re.compile(r'([\\#@$<>*_^~])')


def _text(s):
    """纯文本的转义：`#` 代码、`@` 引用、`<x>` label、`$` 公式、`*` 粗体、
    `_`/`^` 上下标、`~` 不换行空格。**真实讲次踩过**：`H_(n-1)` 写进 typ
    直接 `unclosed delimiter`。"""
    return TYPST_SPECIAL.sub(r'\\\1', s)


def to_typst(node):
    """把一个 callout 的内层 HTML 转成 Typst 源码（只覆盖笔记里真会出现的几种）。"""
    out = []
    for child in getattr(node, 'children', []):
        name = getattr(child, 'name', None)
        if name is None:
            out.append(_text(str(child)))
            continue
        if name in ('script', 'style'):
            continue
        if 'ico' in (child.get('class') or []):
            continue
        if name == 'code':
            body = child.get_text()
            out.append('`%s`' % body.replace('`', "'"))
        elif name in ('b', 'strong'):
            out.append('*%s*' % to_typst(child).strip())
        elif name == 'br':
            out.append('\n')
        elif name in ('ul', 'ol'):
            items = [to_typst(li).strip() for li in child.find_all('li', recursive=False)]
            out.append('\n' + '\n'.join('- %s' % it for it in items) + '\n')
        elif name == 'p':
            out.append('\n\n' + to_typst(child).strip() + '\n\n')
        else:
            out.append(to_typst(child))
    return ''.join(out)


def warn_blocks(card):
    """一张卡里的所有 `.callout.warn` → (每个一段 Typst 文本, 是否还是草稿)。"""
    blocks, is_draft = [], False
    for c in card.select('.callout.warn'):
        ico = c.select_one('.ico')
        if ico is not None and '草稿' in ico.get_text():
            # 草稿不能回写：回写之后 bootstrap 会把 typ 里的 #warn 当成品渲染，
            # 「草稿」标记就丢了——错内容悄悄变成正式内容（v15.7）。
            is_draft = True
            continue
        txt = to_typst(c)
        txt = re.sub(r'[ \t]+\n', '\n', txt)
        txt = re.sub(r'\n{3,}', '\n\n', txt).strip()
        # scaffolds 留的占位不算内容
        if not txt or re.match(r'^TODO\b', txt):
            continue
        blocks.append(txt)
    return blocks, is_draft


# ---------------- 插进 typ ----------------


def insert_into_typ(typ_text, qid, block):
    """把 `#warn[…]` 插到该题 `=== 关键思路` 一节的末尾。返回 (新文本, 是否插入)。"""
    lines = typ_text.split('\n')
    start = None
    qpat = re.compile(r'^==\s+%s\b' % re.escape(qid))
    for i, ln in enumerate(lines):
        if qpat.match(ln):
            start = i
            break
    if start is None:
        return typ_text, False
    # 找到该题下第一个 === 小节，直到下一个 == / = / 文件尾
    sec_start = None
    for i in range(start + 1, len(lines)):
        if re.match(r'^=\s', lines[i]) or re.match(r'^==\s', lines[i]):
            break
        if re.match(r'^===\s', lines[i]):
            sec_start = i
            break
    if sec_start is None:
        return typ_text, False
    end = len(lines)
    for i in range(sec_start + 1, len(lines)):
        if re.match(r'^=\s', lines[i]) or re.match(r'^==\s', lines[i]) \
                or re.match(r'^===\s', lines[i]):
            end = i
            break
    # 已有 #warn 就不重复插
    if any('#warn[' in ln for ln in lines[sec_start:end]):
        return typ_text, False
    ins = [''] + block.split('\n') + ['']
    new = lines[:end] + ins + lines[end:]
    return '\n'.join(new), True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--build-dir', default='.build')
    ap.add_argument('--html', default=None, help='成品 HTML；默认最新一份 *课堂笔记*.html')
    ap.add_argument('--apply', action='store_true', help='把 #warn 写进 课堂笔记.typ（带备份）')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()

    root = os.path.abspath(a.root)
    bdir = os.path.join(root, a.build_dir)
    # typ 的文件名不一定是 `课堂笔记.typ`（算法七第 10 讲叫 `算法七_10笔记.typ`），
    # 写死会让回写在第一步就「找不到」，而 rebuild 那一步认得出（v15.49）。
    typ_path = _typfile.typ_of(root, a.build_dir)
    if not os.path.exists(typ_path):
        sys.exit('找不到 %s' % typ_path)
    typ, typ_crlf = _typfile.read_typ(typ_path)
    have_warns = {q for q, v in typst_html.parse_lesson(typ).items() if v.get('warns')}

    html_path = find_html(root, a.html)
    soup = BeautifulSoup(read(html_path), 'lxml')

    # 按题聚合：一张卡可能有两个 `.callout.warn`（比如「易错点 + 复杂度提醒」），
    # 一次插进去，别让第二段被「已有 #warn」的防重判据挡掉。
    by_q = {}
    skipped = []
    drafts = []
    for card in soup.select('section.mod[id]'):
        qid = (card.get('id') or '').upper()
        if not re.fullmatch(r'[A-Z]+\d{3,4}[A-Z0-9]*', qid):
            continue
        if qid in have_warns:
            skipped.append(qid)
            continue
        bs, is_draft = warn_blocks(card)
        if is_draft:
            drafts.append(qid)
            continue
        if bs:
            by_q.setdefault(qid, []).extend(bs)
    blocks = [(q, b) for q, bs in by_q.items() for b in bs]

    if drafts:
        print('! %d 张卡的易错点还是草稿，**不回写**（先改写成「会怎么错 + 怎么发现」'
              '再删掉「草稿」）：%s' % (len(drafts), ' '.join(drafts)))
    if not blocks:
        if drafts:
            print('没有可回写的内容：先把上面的草稿改写成「会怎么错 + 怎么发现」。')
        else:
            print('没有要回写的易错点（typ 里已有 #warn，或页面上还没写）')
        if skipped:
            print('  已有 #warn 的题：%s' % ' '.join(skipped))
        return 0

    out = os.path.join(bdir, 'typ-warns.typ')
    os.makedirs(bdir, exist_ok=True)
    snippet = ['// 回写草稿：把下面每题的 #warn 贴到 课堂笔记.typ 对应题的「=== 关键思路」里',
               '// 由 scripts/gen_typ_back.py 从 %s 生成' % os.path.basename(html_path), '']
    for qid, b in blocks:
        snippet.append('// %s' % qid)
        snippet.append('#warn[')
        snippet.extend('  ' + ln if ln.strip() else '' for ln in b.split('\n'))
        snippet.append(']')
        snippet.append('')

    if a.apply:
        n = 0
        new = typ
        for qid, bs in by_q.items():
            block = '\n\n'.join(
                '\n'.join(['#warn['] + ['  ' + ln if ln.strip() else ''
                           for ln in b.split('\n')] + [']']) for b in bs)
            new, ok = insert_into_typ(new, qid, block)
            n += 1 if ok else 0
        if a.dry_run:
            print('会插入 %d 题（--dry-run 不写盘）' % n)
        elif n:
            bak = os.path.join(bdir, 'typ-backup')
            os.makedirs(bak, exist_ok=True)
            # 带时分秒：`gen_typ_draft --apply` 也往这里备份，别互相覆盖
            stamp = time.strftime('%H%M%S')
            bak_p = os.path.join(bak, '课堂笔记.%s.typ' % stamp)
            shutil.copy2(typ_path, bak_p)
            _typfile.write_typ(typ_path, new, typ_crlf)
            print('已回写 %d 题 → %s（备份 %s）' % (n, typ_path,
                                                os.path.relpath(bak_p, root)))
        else:
            print('! 一段都没插进去：检查每题是否已有「=== 关键思路」且没有 #warn')

    open(out, 'w', encoding='utf-8').write('\n'.join(snippet) + '\n')
    print('片段：%s（%d 题）' % (out, len({q for q, _ in blocks})))
    if skipped:
        print('  跳过（typ 已有 #warn）：%s' % ' '.join(skipped))
    print('\n下一步：`typst compile 课堂笔记.typ`；然后 `bootstrap --force` 让页面与 typ 一致')
    return 0


if __name__ == '__main__':
    sys.exit(main())
