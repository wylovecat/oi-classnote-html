#!/usr/bin/env python3
"""短文本的持久化覆盖：qtag / PART 副标题 / 图注 / 首屏 sub / 摘要（v15.21）。

## 为什么需要

`finish.py` 会 `bootstrap --force` 从 typ 重建页面。但有几处内容**只有 HTML 里有**：
`qtag`、PART 副标题、图注、首屏 sub / description。重建时它们会被冲掉——
真实讲次第一次跑就踩到了：`finish` 重建后 qtag 又变回 `TODO 标签`。

这些内容没有 typ 来源，又不能塞进 typ。于是单独存一份
`.build/overrides.json`：`scaffold` 每次重建时读它并覆盖，重建就无损了。

## 用法

```bash
python scripts/set_texts.py --root . --check
python scripts/set_texts.py --root . --qtag A2032=五步构造 \
    --part-sub "知识纲要=卡特兰数 · 卢卡斯 · CRT · 前缀异或" \
    --fig-note demo-prefix="固定右端点后，左端点在前缀和上二分"
```

键：`--qtag <题号>=<文字>`、`--part-sub <PART名>=<文字>`、
`--fig-note <figure id>=<文字>`、`--sub <文字>`、`--description <文字>`。
"""
import argparse
import json
import os
import sys

try:
    import _console; _console.utf8()
except ImportError:
    pass

KEYS = ('qtag', 'part_sub', 'fig_note', 'sub', 'description')

KIND = {'qtag': 'qtag', 'part-sub': 'part_sub', 'fig-note': 'fig_note'}


def load(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--build-dir', default='.build')
    ap.add_argument('--check', action='store_true', help='只打印当前覆盖')
    ap.add_argument('--qtag', action='append', default=[])
    ap.add_argument('--part-sub', action='append', default=[])
    ap.add_argument('--fig-note', action='append', default=[])
    ap.add_argument('--sub', default=None)
    ap.add_argument('--description', default=None)
    a = ap.parse_args()

    path = os.path.join(os.path.abspath(a.root), a.build_dir, 'overrides.json')
    ov = load(path)

    def show():
        if not ov:
            print('（没有覆盖）')
            return
        for k in KEYS:
            v = ov.get(k)
            if not v:
                continue
            if isinstance(v, dict):
                for kk, vv in v.items():
                    print('%-12s %-24s %s' % (k, kk, vv))
            else:
                print('%-12s %s' % (k, v))

    if a.check or not (a.qtag or a.part_sub or a.fig_note or a.sub
                       or a.description):
        print('覆盖文件：%s' % path)
        show()
        if not a.check:
            sys.exit('\n没给内容：--qtag/--part-sub/--fig-note/--sub/--description')
        return 0

    n = 0
    for opt, kind in (('qtag', 'qtag'), ('part_sub', 'part_sub'),
                      ('fig_note', 'fig_note')):
        for item in getattr(a, opt):
            if '=' not in item:
                sys.exit('%s 需要 `键=值`：%s' % (opt, item))
            k, v = item.split('=', 1)
            ov.setdefault(kind, {})[k.strip()] = v.strip()
            n += 1
    if a.sub is not None:
        ov['sub'] = a.sub.strip()
        n += 1
    if a.description is not None:
        ov['description'] = a.description.strip()
        n += 1

    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(ov, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print('写入 %d 条 → %s' % (n, path))
    print('下一步：bootstrap.py --force 或 finish.py（重建时会自动套用）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
