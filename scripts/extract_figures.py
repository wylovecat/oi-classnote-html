#!/usr/bin/env python3
"""把纪要 HTML 里的 figure 抠出来，落成 `<课次>/.build/svg/<data-visual-id>.html`。

这一步以前是手写 bs4 片段，每次都要现想三件事，而且踩过坑：

1. **`data-visual-id` 不是 `id`**。纪要里常出现
   `<figure data-visual-id="demo-pair-buy">`，而脚本里写的是
   `document.getElementById('demo-pair-buy')`——figure 上**没有 id 属性**，
   演示点了没反应。更坑的是 `'id="demo-pair-buy"' in html` 会返回 True，
   因为 `data-visual-id="demo-pair-buy"` 里正好含这个子串。
   本脚本会把「脚本要的 id」和「figure 真实有的 id」对一遍，缺的补上并报告。

2. **`figure` 自带 `class="fig-xxx"`，没有 `class="dv"`**。不补就丢边框与图注样式。

3. **纪要自带的 `.demo-tag` 小标签**要和成品外层角标二选一，否则重复。

4. **`viewbox` 必须改成 `viewBox`**（v6 新增）。纪要生成器序列化时
   把 SVG 属性名写成全小写，而 SVG 属性**大小写敏感**：`viewbox` 会被
   浏览器直接忽略，只留 `width`/`height`。配合 CSS 的 `max-width:100%`
   与 `height:auto`，窄屏上图会按错误的宽高比伸缩、右侧文字被裁掉。
   这条不会报错、也不会让任何脚本变红，只能在几何判据里看出来。

用法：
    python extract_figures.py <纪要.html> -o .build/svg
    python extract_figures.py <纪要.html> -o .build/svg --dry-run
"""
import argparse
import os
import re
import sys

from bs4 import BeautifulSoup

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jsrefs  # noqa: E402

try:                                   # Windows 控制台默认 GBK：print("✓") 会把整条判据带崩
    import _console; _console.utf8()    # noqa: E402 —— 见 _console.py 的说明
except ImportError:                    # 单独拷走某个脚本时退化为无操作
    pass


def script_ids(soup) -> set:
    """纪要脚本里 getElementById / querySelector('#x') 会去取的 id。"""
    # 纪要常把取值包一层短函数：`function el(id){return document.getElementById(id);}`
    # 之后通篇写 `el('sdChips')`。只认 `getElementById(...)` 时，脚本要的 id
    # 一个都收不到——于是 figure 上的 `id` 不会被补、对账也报「0 个 id 全部有归属」，
    # 而实际有 30 多个绑定。算法四第 11 讲实测：三个 Demo 的 figure 全都没补 id。
    #
    # 三条绕法（直接调用 / querySelector('#x') / 短包装函数）统一由
    # jsrefs.py 实现——v9 之前这里与 verify.py 各写一份，修一处漏一处，
    # 连续踩了三次同一个坑。
    return jsrefs.ids_from_soup(soup)


def fix_viewbox(fragment: str) -> tuple:
    """把 SVG 属性名的大小写别名改对。

    SVG 是 XML 方言，属性名大小写敏感。纪要生成器（以及不少 HTML
    序列化器）会把 `viewBox` 写成 `viewbox`，浏览器静默忽略它，
    于是 svg 只有 width/height 生效；再叠加 CSS 的
    `max-width:100%;height:auto`，比例就完全错了。

    同类问题还有 `preserveAspectRatio`、`gradientUnits` 等，但实际的
    纪要里只出现过 `viewbox` 一个，其余留作扩展。
    """
    hits = []
    for bad, good in (('viewbox', 'viewBox'),
                      ('preserveaspectratio', 'preserveAspectRatio'),
                      ('gradientunits', 'gradientUnits'),
                      ('patternunits', 'patternUnits'),
                      ('textlength', 'textLength'),
                      ('pathlength', 'pathLength')):
        n = len(re.findall(r'\b%s=' % bad, fragment))
        if n:
            fragment = re.sub(r'\b%s=' % bad, '%s=' % good, fragment)
            hits.append('%s×%d' % (bad, n))
    return fragment, hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('recap', help='qq_recap.py 落盘的纪要 HTML')
    ap.add_argument('-o', '--out', default='.build/svg')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--keep-demo-tag', action='store_true',
                    help='保留纪要自带的 .demo-tag（默认删掉，避免与成品角标重复）')
    a = ap.parse_args()

    html = open(a.recap, encoding='utf-8').read()
    soup = BeautifulSoup(html, 'lxml')

    figs = soup.select('figure[data-visual-id]')
    if not figs:
        # 「没有 figure」有两种：**空壳页**（抓到的是 Nuxt 的占位 HTML）和
        # **纯文字纪要**（这讲确实没有图解 / Demo）。前者必须报错，后者是合法的。
        # 用可见正文长度区分：空壳页只有导航和骨架，正文几十个字。
        text = soup.get_text(' ', strip=True) if soup else ''
        if len(text) >= 400:
            if not a.dry_run:
                os.makedirs(a.out, exist_ok=True)
            print('纪要里没有 figure（纯文字纪要，正文 %d 字）—— 继续：题卡不插图' % len(text))
            return 0
        sys.exit('纪要里没有 figure[data-visual-id]，且正文只有 %d 字——'
                 '多半抓到了空壳页，检查 qq_recap.py 的接口返回' % len(text))

    want = script_ids(soup)

    if not a.dry_run:
        os.makedirs(a.out, exist_ok=True)

    patched = []
    vb_fixed = []
    for fig in figs:
        vid = fig['data-visual-id']
        # 1) class: 去掉纪要的 fig-xxx，统一成 dv
        fig['class'] = ['dv']
        # 2) 脚本按 id 找这一整块 figure 时，纪要常常漏写 id —— 补上
        if vid in want and fig.get('id') is None:
            fig['id'] = vid
            patched.append(vid)
        # 3) 去掉重复的角标
        if not a.keep_demo_tag:
            for tag in fig.select('.demo-tag'):
                tag.decompose()
        if not a.dry_run:
            frag, hits = fix_viewbox(str(fig))
            if hits:
                vb_fixed.append('%s（%s）' % (vid, '、'.join(hits)))
            with open(os.path.join(a.out, vid + '.html'), 'w', encoding='utf-8') as f:
                f.write(frag)

    # 补完 id 之后再对账，否则会把自己刚补的 id 报成「找不到」
    figure_ids = set()
    for fig in figs:
        for el in [fig] + fig.select('[id]'):
            if el.get('id'):
                figure_ids.add(el['id'])
    orphans = sorted(want - figure_ids)

    print('figure：%d 个%s' % (len(figs), '' if a.dry_run else ' → %s' % a.out))
    # 清单里带上 data-visual-title：写正文时要按标题决定「这张图放在哪一段」，
    # 只给 id 会逼着人再逐个打开文件读一遍（本讲实测为此多花了 8 次读文件）。
    # 属性和字节数一次给全，后续就不用回读 .build/svg/。
    for fig in figs:
        title = fig.get('data-visual-title') or ''
        has_demo = '（含交互）' if fig.select_one('input, button') else ''
        print('  %-26s %5d 字节  id=%-4s %s%s'
              % (fig['data-visual-id'], len(str(fig)),
                 fig.get('id') and '有' or '无', title, has_demo))
    if patched:
        print('\n补上了脚本需要、但纪要没写的 id：%s' % patched)
    if vb_fixed:
        print('\n修正了大小写写错的 SVG 属性（不改会让图变形，且不报错）：')
        for h in vb_fixed:
            print('  %s' % h)
    if orphans:
        print('\n以下 id 被脚本引用，但整页都找不到（演示会静默失效）：\n  %s'
              % '\n  '.join(orphans))
        return 1
    # want 为空不能判绿：空集恒满足「全部有归属」，真实含义是「一个都没抽到」。
    # 算法四第 11 讲实测过这种状态——脚本用 `el(...)` 包装取值，正则一个都抓不到，
    # 于是它打印「0 个 id 全部有归属 ✓」，而 figure 上的 id 一个都没补、三个 Demo 全死。
    if not want:
        print('\n! 脚本里一个 id 引用都没抽到——要么纪要真的没用 JS，要么'
              '\n  抽取规则失效了（见 scripts/jsrefs.py）。别把这一行当成「全部有归属」。')
        return 1
    print('\n脚本引用的 %d 个 id 全部有归属 ✓' % len(want))
    return 0


if __name__ == '__main__':
    sys.exit(main())
