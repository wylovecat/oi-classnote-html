#!/usr/bin/env python3
"""笔记完成度：还剩多少 TODO、每张题卡写到什么程度。

## 为什么单独一个命令

`scaffold.py` 生成骨架后，页面上有 20 处黄底 TODO。这时最需要的不是
「再跑一次 verify」（它只会说「没通过」），而是**一个可数的进度**：

```
题卡   A0612  题意 ✓  思路 ✓  图解 ✗  易错 ✓   正文 812 字   已写
```

有了它，「10 分钟能不能做完」才是个可以回答的问题——而不是靠感觉。
它也是**收尾时的唯一判据**：全部 ✓ 且字数过线，才值得跑完整 iterate。

## 三档判据

| 判据 | 来源 | 说明 |
| --- | --- | --- |
| TODO 清零 | 页面里 `.todo` 的个数 | 硬指标，必须为 0 |
| 每张卡四要素齐 | 题卡内小标题 / 图件 / callout | 题意、思路、图解、易错 |
| 正文过线 | 去题面卡/代码/板书后的字数 | 与 selftest 同一阈值（550） |

用法：

    python scripts/progress.py <产物.html>
    python scripts/progress.py <产物.html> --quiet   # 只打总行（脚本里用）
"""
import argparse
import re
import sys

from bs4 import BeautifulSoup

try:                                   # Windows 控制台默认 GBK：print("✓") 会把整条判据带崩
    import _console; _console.utf8()    # noqa: E402 —— 见 _console.py 的说明
except ImportError:                    # 单独拷走某个脚本时退化为无操作
    pass

# 与 selftest.py 的 THIN_CHARS 保持一致：同一件事只该有一个阈值。
THIN_CHARS = 550
# 草稿档的门槛：只要求「结构完整 + 有思路 + 有易错点」，不要求篇幅。
# 实测（算法四 11）：草稿档约 320 字/卡，讲透档约 870 字/卡。
DRAFT_CHARS = 180


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('html')
    ap.add_argument('--quiet', action='store_true')
    a = ap.parse_args()

    s = open(a.html, encoding='utf-8').read()
    soup = BeautifulSoup(s, 'lxml')

    todos = soup.select('.todo')
    n_todo = len(todos)
    # TODO 落在哪里：题卡内 vs 全局
    todo_in_card = {}
    for t in todos:
        card = t.find_parent('section', id=True)
        key = card.get('id') if card else '(全局)'
        todo_in_card[key] = todo_in_card.get(key, 0) + 1

    cards = []
    for c in soup.select('section.mod[id]'):
        cid = c.get('id') or ''
        if not re.fullmatch(r'[a-z]+\d{3,4}[a-z0-9]*', cid):
            continue
        has_spec = bool(c.select('.spec'))
        has_code = bool(c.select('pre.code'))
        has_board = bool(c.select('details.board'))
        # 「易错点 · 草稿」不算写完：verify 会拦「草稿」字样，进度也不该报 ✓
        # （v15.7：否则进度说「草稿档 2/2 可交付」、verify 却红在草稿上）。
        warn_nodes = c.select('.callout.warn')
        warn_draft = any('草稿' in w.get_text() for w in warn_nodes)
        has_warn = bool(warn_nodes) and not warn_draft
        # 「有图解」有三种合法形态，别只认一种：
        #   · 纪要抠出来的交互/图解  → `<figure class="dv">`
        #   · 丘版排版里并列的图解    → `.board-fig`
        #   · **直接内联的板书图**    → `img.board-img`（不在 details 里）
        # 第三条最容易漏：本讲 A0612/A0914 的图解就是一张裸 `<img>`，
        # 只认前两种会把它们错报成「没有图解」。
        inline_imgs = [im for im in c.select('img.board-img')
                       if not im.find_parent('details')]
        has_fig = bool(c.select('figure.dv, .board-fig') or inline_imgs)
        n_sub = len(c.select('h4.sub'))
        # 字数：去掉题面卡 / 代码 / 板书 / TODO 之后剩下的讲解正文
        clone = BeautifulSoup(str(c), 'lxml')
        for bad in clone.select('.spec, pre.code, details.board, script, .todo'):
            bad.decompose()
        n_chars = len(clone.get_text(' ', strip=True))
        n_this_todo = todo_in_card.get(cid, 0)
        # 「有没有图」只作信息，不作判据：有的题天然不需要图解
        # （本讲 A0612 的思路全在代码里、A0914 是前两题的合并），
        # 硬要求每张卡都有图会稳定误报——和 pitfalls C6「判据比被测对象窄」
        # 是同一族错误，只不过这次是**判据比真实需求宽**。
        # 真正该硬判的是三件所有人写笔记都必须有的：思路、易错点、字数。
        base = n_this_todo == 0 and has_warn and n_sub >= 1
        draft = base and n_chars >= DRAFT_CHARS
        deep = draft and n_chars >= THIN_CHARS
        cards.append({
            'id': cid, 'todo': n_this_todo, 'chars': n_chars, 'sub': n_sub,
            'warn': has_warn, 'warn_draft': warn_draft,
            'fig': has_fig, 'code': has_code,
            'board': has_board, 'spec': has_spec,
            'draft': draft, 'deep': deep,
        })

    n_draft = sum(1 for c in cards if c['draft'])
    n_deep = sum(1 for c in cards if c['deep'])
    total = len(cards)
    print('%s' % a.html)
    # 两档分开报，别含糊成一句「完成」：
    #   草稿档 = 结构完整、有思路、有易错点  → **10 分钟能做到**
    #   讲透档 = 再加篇幅（550 字）          → 约 40 分钟
    # 把两档混为一谈会误导人以为 10 分钟能出讲透版。
    print('  TODO %d 处 ｜ 题卡 %d 张 ｜ 草稿档 %d/%d ｜ 讲透档 %d/%d'
          % (n_todo, total, n_draft, total, n_deep, total))
    if not a.quiet:
        for c in cards:
            flag = lambda b: '✓' if b else '✗'
            print('  %-8s 思路%s 图解%s 易错%s 代码%s 板书%s  %4d 字  %s'
                  % (c['id'],
                     flag(c['sub'] >= 1 and c['todo'] == 0),
                     flag(c['fig']),
                     ('草稿' if c.get('warn_draft') else flag(c['warn'])),
                     flag(c['code']),
                     flag(c['board']),
                     c['chars'],
                     '讲透' if c['deep'] else ('草稿' if c['draft'] else '待补')))
            if c['todo']:
                print('           ↑ 还有 %d 处 TODO' % c['todo'])
        glob_todo = todo_in_card.get('(全局)', 0)
        if glob_todo:
            print('  全局 TODO %d 处（PART 副标题 / 首屏 / 图解说明）' % glob_todo)

    draft_ok = n_todo == 0 and total > 0 and n_draft == total
    deep_ok = draft_ok and n_deep == total
    if deep_ok:
        print('  → 讲透档可交付：TODO 清零，每张卡 %d 字以上 ✓' % THIN_CHARS)
    elif draft_ok:
        print('  → 草稿档可交付（TODO 清零、结构完整）；'
              '想再进一档再补篇幅到 %d 字/卡' % THIN_CHARS)
    else:
        print('  → 还不能交付：先清零 TODO 与待补题卡')
    return 0 if draft_ok else 1


if __name__ == '__main__':
    sys.exit(main())
