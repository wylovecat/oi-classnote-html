#!/usr/bin/env python3
"""把**已经生成**的课堂笔记 HTML 转成「微信友好」的分发版（v15.38）。

## 解决什么

`build.py` 从 v15.37 起直接产出干净版（样式合并成一份、注释全去），新讲次不需要
这个脚本。但**历史上已经发出去的产物**是旧版 build 生成的：样式分成两块、
CSS 注释里还有 `<style>` 字样，在微信的「文件预览」里会整段丢样式、只剩文字。
重跑 `build.py` 当然可以，但那要求源材料（typ / 纪要 / .build）都在手边；
很多时候只剩一份 HTML，这时用它。

## 做什么

1. 合并全部 `<style>` 成一份（保持原顺序，级联结果不变）；
2. 去掉 CSS 注释（扫描器实现，跳过 `url("a/*b.css")` 这类字符串）与 HTML 注释；
3. 用 `node --check` 校验页面里的脚本（node 不存在时跳过）；
4. `--check` 只报告不改文件，非 0 退出表示这份产物发微信有风险。

## 用法

    python scripts/sanitize.py 算法四_12课堂笔记.html            # → 算法四_12课堂笔记_分发.html
    python scripts/sanitize.py 旧.html --out 新.html
    python scripts/sanitize.py 旧.html --in-place                # 原地替换（先备份 .bak）
    python scripts/sanitize.py 旧.html --check                   # 只看要不要处理

不改变任何样式规则的内容与顺序，只去掉注释、合并块——因此浏览器渲染应当逐像素一致。
"""
import argparse
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import build  # noqa: E402 —— 复用 wechat_safe / check_js_syntax，判据只写一份

try:
    import _console; _console.utf8()   # noqa: E402
except ImportError:
    pass


def report(html):
    styles = len(re.findall(r'<style[^>]*>', html))
    comments = html.count('<!--')
    css = re.search(r'<style[^>]*>(.*?)</style>', html, re.S)
    css_kb = len(css.group(1).encode('utf-8')) / 1024 if css else 0
    taglike = len(re.findall(r'<[a-zA-Z/!][^>]{0,40}>',
                             ''.join(m.group(1) for m in
                                     re.finditer(r'<style[^>]*>(.*?)</style>', html, re.S))))
    return styles, comments, css_kb, taglike


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('html')
    ap.add_argument('--out', default=None, help='默认 <名字>_分发.html')
    ap.add_argument('--in-place', action='store_true', help='原地替换（先备份 .bak）')
    ap.add_argument('--check', action='store_true', help='只报告，不写文件')
    a = ap.parse_args()

    src = os.path.abspath(a.html)
    html = open(src, encoding='utf-8').read()
    styles, comments, css_kb, taglike = report(html)
    need = styles > 1 or comments > 0 or taglike > 0
    print('%s' % os.path.basename(src))
    print('  <style> %d 份 ｜ HTML 注释 %d 处 ｜ CSS %.1f KB ｜ 样式内标签字样 %d 处'
          % (styles, comments, css_kb, taglike))
    if not need:
        print('  ✓ 已经是分发版（单一样式块、无注释），不需要处理')
        return 0

    clean, n_style, css_len = build.wechat_safe(html)
    errs = build.check_js_syntax(clean)
    if errs:
        print('  ! 脚本有语法错误（页面里所有 Demo 会静默失效）：')
        for i, e in errs[:3]:
            print('    第 %d 段：%s' % (i, e))
    if a.check:
        print('  → 需要处理：%d 份样式 → 1，CSS %.1f → %.1f KB'
              % (styles, css_kb, css_len / 1024))
        return 1 if (need or errs) else 0

    stem, ext = os.path.splitext(src)
    out = a.out or (src if a.in_place else stem + '_分发' + (ext or '.html'))
    if a.in_place:
        shutil.copy2(src, src + '.bak')
        print('  备份：%s.bak' % os.path.basename(src))
    with open(out, 'w', encoding='utf-8') as f:
        f.write(clean)
    print('  写入：%s' % out)
    print('  样式 %d → 1 份 ｜ CSS %.1f → %.1f KB ｜ 体积 %.2f → %.2f MB'
          % (styles, css_kb, css_len / 1024,
             os.path.getsize(src) / 1048576, os.path.getsize(out) / 1048576))
    print('  → 微信里打开这一份；浏览器渲染与原件一致（只去注释、合并样式块）。')
    return 1 if errs else 0


if __name__ == '__main__':
    sys.exit(main())
