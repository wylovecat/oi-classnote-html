#!/usr/bin/env python3
"""把**已经生成**的课堂笔记 HTML 转成「微信友好」的分发版（v15.38 / v15.59）。

## 解决什么

`build.py` 从 v15.37 起直接产出干净版（样式合并成一份、注释全去），新讲次不需要
这个脚本。但**历史上已经发出去的产物**是旧版 build 生成的：样式分成两块、
CSS 注释里还有 `<style>` 字样，在微信的「文件预览」里会整段丢样式、只剩文字。
重跑 `build.py` 当然可以，但那要求源材料（typ / 纪要 / .build）都在手边；
很多时候只剩一份 HTML，这时用它。

v15.59 起它同时管**板书查看器**：`verify` 的「缺 .bz 查看器」一条红，原来一律
建议「重新 build 即可」，而实测三讲里两讲是 v14 旧布局（`build.py` 在 `cfg['typ']`
上 `KeyError`）、一讲根本没有 `.build`——**这三条命令都跑不通**。现在这里加
`--zoom`，就地注一份 `assets/zoom.html`（已有就不注，叠两份会互相挡住），
`verify` 那条红也改成指向这条命令。

## 做什么

1. `--zoom`：缺查看器时注入一份（按 `<style>` 与 `</body>` 位置，不碰正文）；
2. 合并全部 `<style>` 成一份（保持原顺序，级联结果不变）；
3. 去掉 CSS 注释（扫描器实现，跳过 `url("a/*b.css")` 这类字符串）与 HTML 注释；
4. 用 `node --check` 校验页面里的脚本（node 不存在时跳过）；
5. 写文件前比一次**内容指纹**（题卡 / 板书图 / 可见字数 / 摘要），变了就拒绝写出。
6. `--check` 只报告不改文件，非 0 退出表示这份产物发微信有风险。

## 用法

    python scripts/sanitize.py 算法四_12课堂笔记.html            # → 算法四_12课堂笔记_分发.html
    python scripts/sanitize.py 旧.html --out 新.html
    python scripts/sanitize.py 旧.html --zoom --out 修好.html     # 顺带补上板书查看器
    python scripts/sanitize.py 旧.html --in-place                 # 原地替换（先备份 .bak-时间戳）
    python scripts/sanitize.py 旧.html --check                    # 只看要不要处理

不改变任何样式规则的内容与顺序，只去掉注释、合并块——因此浏览器渲染应当逐像素一致。
"""
import argparse
import hashlib
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import build  # noqa: E402 —— 复用 wechat_safe / check_js_syntax，判据只写一份
import verify  # noqa: E402 —— 「注了几份查看器」也只认这一份实现

try:
    import _console; _console.utf8()   # noqa: E402
except ImportError:
    pass

ZOOM_SRC = os.path.join(os.path.dirname(HERE), 'assets', 'zoom.html')
BAK_FMT = '%Y%m%d-%H%M%S'


def report(html):
    styles = len(re.findall(r'<style[^>]*>', html))
    comments = html.count('<!--')
    css = re.search(r'<style[^>]*>(.*?)</style>', html, re.S)
    css_kb = len(css.group(1).encode('utf-8')) / 1024 if css else 0
    taglike = len(re.findall(r'<[a-zA-Z/!][^>]{0,40}>',
                             ''.join(m.group(1) for m in
                                     re.finditer(r'<style[^>]*>(.*?)</style>', html, re.S))))
    return styles, comments, css_kb, taglike


def viewer_count(html):
    return verify.viewer_copies(verify.scripts_of(html))


def inject_zoom(html):
    """把 `assets/zoom.html` 注到**最后**一个 `</body>` 之前。

    为什么是最后一个：正文里可能出现这个字面量（讲 HTML 的课、代码示例），
    `replace(..., 1)` 会把查看器塞进正文中间，页面看起来还正常，
    只是查看器被包在段落里。`build.py` 的 0b) 段也是这么取的。
    """
    head, sep, tail = html.rpartition('</body>')
    if not sep:
        raise SystemExit('! 这份页面里没有 </body>，不是完整成品')
    with open(ZOOM_SRC, encoding='utf-8') as f:
        zoom = f.read()
    return head + zoom.rstrip('\n') + '\n</body>' + tail


def fingerprint(html):
    """内容指纹：题卡数 / 板书图数 / 可见文字长度 / 可见文字摘要。

    加这个是为了**证明**修补没碰正文：脚本跑完自己比一次，比人肉 diff 可靠。

    为什么还要一个摘要：只数数量的话，等长改字（甲乙丙 → 甲乙丁）照样合格。

    题卡按 `class="qtitle"` 数：`verify` 认的也是这个（`.qtitle`），
    而页面里并没有 `class="card"` 这种东西——第一版按它数，只数出 0。
    板书图按 `<img … board-img …>` 标签数，不数子串：`wechat_safe()` 会删 HTML
    注释，而注释里常提到 `board-img`（算法六 12 就这么被误判成「少了一张图」
    而拒绝写出）。注释也先剥掉，免得它进正文摘要。
    """
    html = re.sub(r'<!--.*?-->', ' ', html, flags=re.S)
    body = re.sub(r'<(script|style)\b[^>]*>.*?</\1>', ' ', html, flags=re.S)
    text = re.sub(r'\s+', '', re.sub(r'<[^>]+>', '', body))
    return {'cards': body.count('class="qtitle"'),
            'boards': len(re.findall(r'<img[^>]*\bboard-img\b', body)),
            'chars': len(text),
            'digest': hashlib.sha1(text.encode('utf-8')).hexdigest()[:12]}


def fix(html, do_zoom=False):
    """合并样式（按需）+ 注入查看器（按份数）。返回 (新页面, 说明行列表)。

    纯函数，不碰文件系统（除了读 `assets/zoom.html`），自检直接对着它写用例。
    份数在**注入之后**再数：注入件自己带一个 `<style>`，先数的话会报出
    「样式块 1 → 1」这种看着像没干活的行（算法四 12 实测）。
    """
    notes = []
    n_view = viewer_count(html)
    if do_zoom:
        if n_view >= 1:
            # 已有就别叠：叠两份时 verify 反而全绿，而真实双击不缩放（v15.56 实测）。
            notes.append('查看器已有 %d 份，跳过注入（叠上去会互相挡住）' % n_view)
        else:
            html = inject_zoom(html)
            notes.append('注入查看器 1 份')
            n_view = 1
    styles, comments, _css_kb, taglike = report(html)
    need_merge = styles > 1 or comments > 0 or taglike > 0
    if need_merge:
        html, n_style, css_len = build.wechat_safe(html)
        notes.append('样式块 %d → 1（CSS %.1f KB）' % (styles, css_len / 1024.0))
    return html, notes


def out_name(src, out=None, in_place=False, zoom=False):
    """写到哪儿。默认名按用途分：只转分发版叫 `_分发`，补查看器叫 `_修好`。

    为什么分开：`verify` 那条红给的命令是 `sanitize.py "<页面>" --zoom`，
    人照着敲就不会带 `-o`。默认名要是还叫 `_分发.html`，讲次目录里会多出一份
    名字与用途对不上的文件（而且「分发版」是发给微信的那份，不是修好的那份）。
    两条路都**只新建、不覆盖**：覆盖得显式 `--in-place`，且先留时间戳备份。
    """
    if in_place:
        return src
    if out:
        return out
    stem, ext = os.path.splitext(src)
    return stem + ('_修好' if zoom else '_分发') + (ext or '.html')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('html')
    ap.add_argument('--out', default=None, help='默认 <名字>_分发.html')
    ap.add_argument('--in-place', action='store_true',
                    help='原地替换（先备份 .bak-时间戳）')
    ap.add_argument('--zoom', action='store_true',
                    help='缺板书查看器时注入一份（不越权：已有一份就不注）')
    ap.add_argument('--check', action='store_true', help='只报告，不写文件')
    a = ap.parse_args()

    src = os.path.abspath(a.html)
    with open(src, encoding='utf-8') as f:
        html = f.read()
    styles, comments, css_kb, taglike = report(html)
    n_view = viewer_count(html)
    need_merge = styles > 1 or comments > 0 or taglike > 0
    need_zoom = a.zoom and n_view == 0
    need = need_merge or need_zoom
    print('%s' % os.path.basename(src))
    print('  <style> %d 份 ｜ HTML 注释 %d 处 ｜ CSS %.1f KB ｜ 样式内标签字样 %d 处'
          ' ｜ 查看器 %d 份' % (styles, comments, css_kb, taglike, n_view))
    if not need:
        print('  ✓ 已经是分发版（单一样式块、无注释），不需要处理')
        return 0

    before = fingerprint(html)
    clean, notes = fix(html, do_zoom=a.zoom)
    errs = build.check_js_syntax(clean)
    if errs:
        print('  ! 脚本有语法错误（页面里所有 Demo 会静默失效）：')
        for i, e in errs[:3]:
            print('    第 %d 段：%s' % (i, e))
    if a.check:
        if notes:
            print('  → 需要处理：%s' % '；'.join(notes))
        else:
            print('  → 需要处理')
        return 1 if (need or errs) else 0

    after = fingerprint(clean)
    if before != after:
        # 内容指纹变了就是碰了正文，宁可不出门也不悄悄改学生的页面。
        raise SystemExit('! 内容指纹变了，拒绝写出：%s → %s' % (before, after))
    for n in notes:
        print('  · ' + n)
    print('  内容指纹不变：%s' % before)

    out = out_name(src, a.out, a.in_place, a.zoom)
    if a.in_place:
        # 带时间戳：反复就地修时不能把**唯一**那份原始备份覆盖掉。
        bak = src + '.bak-' + time.strftime(BAK_FMT)
        shutil.copy2(src, bak)
        print('  备份：%s' % os.path.basename(bak))
    with open(out, 'w', encoding='utf-8', newline='') as f:
        f.write(clean)
    print('  写入：%s' % out)
    print('  体积 %.2f → %.2f MB'
          % (os.path.getsize(src) / 1048576, os.path.getsize(out) / 1048576))
    print('  → 微信里打开这一份；浏览器渲染与原件一致（只去注释、合并样式块）。')
    return 1 if errs else 0


if __name__ == '__main__':
    sys.exit(main())
