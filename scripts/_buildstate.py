"""这一讲的 `.build` 属于哪种形态——审计与 verify 共用同一份判断。

为什么要单独成模块：v15.49 记过一次教训——「这一讲叫什么 typ」有 8 份实现，
其中 4 份写死，于是同一讲 `bootstrap` 能跑、`finish` 报找不到。
`.build` 形态现在是第二个这样的判断点：审计靠它排「下一步动作」，
`verify` 靠它决定「缺查看器」这条红该怎么说（能不能「重跑 build」）。
两处各写一份，迟早会出现「审计说能重建、verify 说没 .build」。
"""

import io
import json
import os


def build_state(lesson_dir):
    """这讲的 `.build` 属于哪种形态：'ok' / 'legacy' / 'none'。

    为什么要分三种而不是两种：审计给出的「下一步动作」全靠它。
    'ok' 可以原地重跑 build；'legacy' 不能（键名对不上）；'none' 得先 bootstrap
    接手。分错一档，使用者就会照着一个跑不通的命令行去试。

    为什么判据是「build.json 里有没有 typ」而不是「有没有 build.json」：
    v15.42 初版只认「没有 build.json」，于是漏了第二类——算法六第 12 讲的
    `.build` 里 build.json 在，但只有 css/js/out/parts/zoom 五个键、没有 `typ`
    （当年那份配置只描述怎么拼装，不记 typ 源），旁边还躺着它自己那份
    build.py 与 part2.html。这类讲次照样进「只差重建」档，照着一跑就在
    `build.py` 的 `cfg['typ']` 上 `KeyError` 崩掉。build.json 有没有 `typ`，
    才是「这份配置是不是现在这套工具写的」的可判定特征。
    """
    b = os.path.join(lesson_dir, '.build')
    if not os.path.isdir(b):
        return 'none'
    p = os.path.join(b, 'build.json')
    if not os.path.exists(p):
        return 'legacy'
    try:
        with io.open(p, encoding='utf-8') as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        return 'legacy'
    return 'ok' if isinstance(cfg, dict) and cfg.get('typ') else 'legacy'


def legacy_build(lesson_dir):
    """这讲的 .build 是不是 v14 之前的布局（不能原地重建）。"""
    return build_state(lesson_dir) == 'legacy'
