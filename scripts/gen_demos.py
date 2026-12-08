#!/usr/bin/env python3
"""从 figure 的交互外壳反推出一份可运行的 `demos.py` 骨架。

**解决什么**：`browser_check.py --demo` 要一份本讲的 `demos.py`，
里面是该讲 Demo 的行为断言。以前每讲都要现写——先翻纪要认出哪个
figure 是可交互的、再逐个查它的控件 id、然后想断言。全是机械活。

现在把机械的部分生成出来，人只补「期望值」：

    python gen_demos.py -o .build/check/demos.py

生成四类判据（都能直接跑，不需要人填）：

  1. **控件存在且可用**      —— figure 里有 button/input，且不是全 disabled
  2. **初始读数非空**        —— 一加载就该有字，空的就是初始化没跑
  3. **点一下有反应**        —— 按顺序触发每个控件，figure 文本必须变化
                                （不变 = 事件没绑上，是本讲最常见的静默失效）
  4. **初始被禁用的按钮清单** —— 只报告不断言。本讲实测：栈 Demo 的空栈
                                POP 被 disabled 后，「空栈不能 POP」这条
                                教学约束就再也演示不出来了。

第 3 条在当前状态上接着点、不重载页面，所以对「有状态」的 Demo 也成立。
人的补充断言应当另起一条，别插进这四条中间。

用法：
    python gen_demos.py -o .build/check/demos.py
    python gen_demos.py -o ... --svg-dir .build/svg --force
"""
import argparse
import glob
import os
import re
import sys

try:                                   # Windows 控制台默认 GBK：print("✓") 会把整条判据带崩
    import _console; _console.utf8()    # noqa: E402 —— 见 _console.py 的说明
except ImportError:                    # 单独拷走某个脚本时退化为无操作
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, '..', 'assets', 'demos_template.py')

HEADER = '''"""本讲 Demo 行为断言（由 gen_demos.py 生成，可以手改）。

用法：
    python <skill>/scripts/browser_check.py <url> --demo .build/check/demos.py

生成器只做了**机械**的部分：控件存在、初始读数非空、点一下有反应、
初始禁用的按钮清单。**期望值必须人补**——比如「公式法算出来应该是 11」
「CRT 的解应该是 16」，那是题目语义，机器猜不出来。

在文件末尾的 TODO 区补断言即可；生成的四类判据会一直帮你守着
「点了没反应」这类静默失效。
"""
'''


def interactive_figures(svg_dir):
    """挑出可交互的 figure：有 button/input，或 data-visual-type 标了交互。"""
    out = []
    for path in sorted(glob.glob(os.path.join(svg_dir, '*.html'))):
        s = open(path, encoding='utf-8').read()
        vid = re.search(r'data-visual-id="([^"]+)"', s)
        if not vid:
            continue
        title = re.search(r'data-visual-title="([^"]*)"', s)
        kind = re.search(r'data-visual-type="([^"]*)"', s)
        has_ctrl = bool(re.search(r'<(button|input)\b', s))
        flagged = '交互' in (kind.group(1) if kind else '')
        if not (has_ctrl or flagged):
            continue
        ids = sorted(set(re.findall(r'\sid="([\w-]+)"', s)))
        buttons = re.findall(r'<button[^>]*>(.*?)</button>', s, re.S)
        out.append({
            'id': vid.group(1),
            'title': (title.group(1) if title else vid.group(1)),
            'ids': ids,
            'buttons': [re.sub(r'<[^>]+>', '', b).strip()[:12] for b in buttons],
        })
    return out


def build(figs):
    template = open(TEMPLATE, encoding='utf-8').read()
    lines = [HEADER, '', template.rstrip('\n'), '', '', 'CHECKS = [']
    for f in figs:
        vid, title = f['id'], f['title']
        lines.append('    make_present(%r, %r),' % (vid, title))
        lines.append('    make_readout(%r, %r),' % (vid, title))
        lines.append('    make_reactive(%r, %r),' % (vid, title))
        lines.append('    make_disabled_report(%r, %r),' % (vid, title))
        lines.append('')
    lines.extend([
        '    # ---- TODO：题目语义断言，必须人补 ----',
        '    # 下面两条是「公式/答案对不对」，机器只能生成空壳。',
        '    # 补好之后把注释去掉、把 _TODO() 换成真正的断言。',
        '    #',
        "    # ('试算器：公式法 = 枚举法', lambda pg: _TODO()),",
        "    # ('CRT：改余数后解得 16',   lambda pg: _TODO()),",
        ']',
        '',
    ])
    return '\n'.join(lines) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('-o', '--out', default='.build/check/demos.py')
    ap.add_argument('--svg-dir', default='.build/svg')
    ap.add_argument('--force', action='store_true', help='覆盖已存在的文件')
    a = ap.parse_args()

    if not os.path.isdir(a.svg_dir):
        sys.exit('没有 %s —— 先跑 extract_figures.py' % a.svg_dir)
    if os.path.exists(a.out) and not a.force:
        sys.exit('%s 已存在（可能已补过语义断言），别覆盖；'
                 '确实要重建请加 --force' % a.out)

    figs = interactive_figures(a.svg_dir)
    if not figs:
        sys.exit('没找到可交互的 figure（既没有 button/input，'
                 'data-visual-type 里也没写「交互」）')

    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or '.', exist_ok=True)
    open(a.out, 'w', encoding='utf-8').write(build(figs))

    print('可交互 figure：%d 个 → %s' % (len(figs), a.out))
    for f in figs:
        print('  %-22s %-20s 按钮 %d 个，id %d 个'
              % (f['id'], f['title'], len(f['buttons']), len(f['ids'])))
    print('\n生成 %d 条判据（每个 figure 4 条）＋ 2 个 TODO 桩'
          % (len(figs) * 4))
    print('下一步：补 TODO 区的期望值，然后跑')
    print('  python scripts/browser_check.py <url> --demo %s' % a.out)


if __name__ == '__main__':
    main()
