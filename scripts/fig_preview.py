#!/usr/bin/env python3
"""把所有图件拼成**一张**联系图 + 逐图几何告警（v15）。

## 为什么

v14.1 实测：整页联系图（16 屏）能看出「版面塌了」，但看不出「某一个 figure 里
元素挤成一团 / 一整块没有底色」——那需要**逐图放大**。上一讲为了确认三个缺陷，
手工截了 4 次图、读了 4 张：先在整页图上找坐标、再 crop、再 read_image。
这段成本每讲都会重复一次，而它完全机械。

`fig_preview.py` 做两件事：

1. **每个 `figure.dv` 元素单独截图**，按网格拼成 `.build/preview/figures.png`
   （12 个图 ≈ 一张 1440 px 宽的图，一眼看完），带编号与 `题号/图 id` 标签；
2. **逐图算几何**：尺寸为 0、内容横向溢出、文字层数与高度之比异常、控件个数。
   这些都是「页面不报错、verify 全绿」那一类。

它不判断「好不好看」（那靠人看这张图），只把**看图的成本**从「找坐标 + 裁图 + 读图」
压成「读一张」。

## 用法

    # 独立跑（自己起浏览器）
    python scripts/fig_preview.py --root . --out .build/preview/figures.png

    # 由 iterate.py 自动带出（默认开，--no-figs 关掉）
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

try:
    import _console; _console.utf8()
except ImportError:
    pass

try:
    import _deps; _deps.ensure(need=('playwright', 'PIL'))
except SystemExit:
    raise
except Exception:
    pass

import _pagewait  # noqa: E402 —— 等图片解码/字体就位，**带超时**（v15.33）


def find_html(root):
    """默认取本讲产物：`*课堂笔记*.html`（也认 `课堂笔记_合并版.html`）。

    v15.3 修：以前只认 `*课堂笔记.html` 结尾。而 `scaffold.py` 生成的 build.json
    里 `out` 是空的，`build.py` 在「目录名不是讲次号」时会把产物命名成
    `课堂笔记_合并版.html`——于是 bootstrap 刚铺完场，`iterate.py` 最后一步
    `fig_preview` 必然报「没找到 *课堂笔记.html」，每讲白发一次红。
    现在放宽到「含课堂笔记」；再退一步，根目录只有一个 .html 时就用它。
    """
    import glob
    cand = [p for p in glob.glob(os.path.join(root, '*课堂笔记*.html'))
            if not os.path.basename(p).startswith('.')]
    if not cand:
        htmls = [p for p in glob.glob(os.path.join(root, '*.html'))
                 if not os.path.basename(p).startswith('.')]
        if len(htmls) == 1:
            return htmls[0]
        sys.exit('没找到产物 HTML（*课堂笔记*.html）—— 先跑 build.py/iterate.py')
    return sorted(cand, key=os.path.getmtime)[-1]


CHECK_JS = r"""
() => {
  const out = [];
  const figs = [...document.querySelectorAll('figure.dv')];
  figs.forEach((f, i) => {
    const r = f.getBoundingClientRect();
    const cs = getComputedStyle(f);
    const txt = (f.innerText || '').trim();
    // 内容溢出：figure 自己横向滚了，说明里面的网格/表格比图框还宽
    const overflow = f.scrollWidth - f.clientWidth;
    // ① 子元素**越界**：有子节点的盒子伸到 figure 外面 → 裁切 / 溢出（真缺陷）
    let spill = 0;
    for (const el of f.querySelectorAll('*')) {
      const s = getComputedStyle(el);
      // inline 元素（sup / span / i）探出父盒子是排版常态，不算溢出。
      if (s.display === 'none' || s.display === 'inline' ||
          s.position === 'absolute') continue;
      const b = el.getBoundingClientRect();
      if (b.width < 2 || b.height < 2) continue;      // 空盒子 / SVG 文字不动
      if (b.right > r.right + 2 || b.left < r.left - 2 ||
          b.bottom > r.bottom + 2 || b.top < r.top - 2) spill++;
    }
    // ② 文本**重叠**：两个都有文字的兄弟，矩形交叠超过小的那个 40% → 字叠字
    // 与 browser_check 的 `图件内文字不互相压住` 同一套口径（v15.33 对齐）：
    //   · 用 **文本 Range** 而不是元素盒子：`<i>` 之类可能被撑成 67px 宽，
    //     盒子和隔壁的 `H=5` 重叠，而字形离得远（真实讲次实测的假阳性）；
    //   · 按**行**取矩形（`getClientRects()`），丢掉 <8px 的碎片：整段包围盒
    //     会把折成两行的文字罩到右边邻居头上（3/16 份历史产物踩过）。
    const rects = [];
    [...f.querySelectorAll('*')].filter(el => {
      const s = getComputedStyle(el);
      return s.display !== 'none' && el.children.length === 0 &&
             (el.textContent || '').trim().length >= 1 && !el.closest('svg');
    }).slice(0, 240).forEach(el => {
      const rg = document.createRange();
      rg.selectNodeContents(el);
      [...rg.getClientRects()].filter(r => r.width >= 8 && r.height >= 8)
        .forEach(r => rects.push([el, r]));
    });
    let overlap = 0;
    for (let a = 0; a < rects.length; a++) {
      for (let b2 = a + 1; b2 < rects.length; b2++) {
        if (rects[a][0] === rects[b2][0]) continue;      // 同一段字的不同行
        const A = rects[a][1], B = rects[b2][1];
        const w = Math.min(A.right, B.right) - Math.max(A.left, B.left);
        const h = Math.min(A.bottom, B.bottom) - Math.max(A.top, B.top);
        if (w > 3 && h > 3 && (w * h) > 0.4 * Math.min(A.width * A.height, B.width * B.height)) overlap++;
      }
    }
    // ③ 子元素**溢出自己的父盒子**（父盒子裁不掉它时就会压到邻居上）。
    //    典型：胶囊里「位=1 · 乘入」是 nowrap，比 52px 的格子还宽 → 压到右边一格。
    let spillParent = 0;
    for (const el of f.querySelectorAll('*')) {
      const s = getComputedStyle(el);
      if (s.display === 'none' || s.display === 'inline' ||
          s.position === 'absolute') continue;
      // SVG 内部是矢量坐标系，text 超出 viewBox 是图自己的设计问题；
      // 可见性由浏览器层的「不越出图件」判据兜（v15.25，overflow:visible）。
      if (el.closest('svg')) continue;
      const p = el.parentElement;
      if (!p || p === f) continue;
      const b = el.getBoundingClientRect(), pb = p.getBoundingClientRect();
      if (b.width < 2 || pb.width < 2) continue;
      if (b.right > pb.right + 2 || b.left < pb.left - 2 ||
          b.bottom > pb.bottom + 2 || b.top < pb.top - 2) spillParent++;
    }
    // ④ figure 内部自己的横向滚动区（内容比可视宽）。这类不算「越界」——
    //    浏览器会给你一根滚动条——但在 612px 的正文栏里就是「链子被切掉」，
    //    打印与窄屏更糟。本讲实测：8 个格子 + 7 个箭头 725px 挤进 586px。
    let scrollers = 0, scrollOver = 0;
    for (const el of f.querySelectorAll('*')) {
      const s = getComputedStyle(el);
      if (!/auto|scroll/.test(s.overflowX)) continue;
      const ov = el.scrollWidth - el.clientWidth;
      if (ov > 2) { scrollers++; scrollOver = Math.max(scrollOver, ov); }
    }
    // （「裸元素」只统计、不告警：span / p / 布局容器本来就不带底色边框，
    //   按比例判红在 7 个 figure 里会响 5 个 —— 一条常响的警报等于没有警报。）
    let bare = 0, kids = 0;
    for (const el of f.querySelectorAll('*')) {
      const s = getComputedStyle(el);
      if (s.display === 'none' || s.display === 'inline') continue;
      kids++;
      const bg = s.backgroundColor;
      const hasBg = bg && bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent';
      const bw = parseFloat(s.borderTopWidth) + parseFloat(s.borderLeftWidth);
      const pad = parseFloat(s.paddingTop) + parseFloat(s.paddingLeft);
      if (!hasBg && !bw && !pad) bare++;
    }
    out.push({
      i, id: f.dataset.visualId || ('fig' + i),
      title: f.dataset.visualTitle || '',
      w: Math.round(r.width), h: Math.round(r.height),
      overflow: Math.round(overflow),
      kids, bare, spill, overlap, spillParent, scrollers, scrollOver,
      controls: f.querySelectorAll('button, input, select').length,
      textLen: txt.replace(/\s+/g, ' ').length,
      bg: cs.backgroundColor,
    });
  });
  return out;
}
"""


def compose(shots, labels, out, cols=4, pad=10, label_h=18, bg=(245, 246, 250)):
    """拼图：shots 是 PIL Image 列表。统一缩放到同一宽度。"""
    from PIL import Image, ImageDraw
    if not shots:
        return None
    W = max(1, min(i.width for i in shots))
    W = min(W, 520)
    scaled = []
    for im in shots:
        ratio = W / im.width
        scaled.append(im.resize((W, max(1, int(im.height * ratio))), Image.LANCZOS))
    rows = (len(scaled) + cols - 1) // cols
    cell_w = W + pad * 2
    row_hs = []
    for r in range(rows):
        hs = [im.height + label_h + pad for im in scaled[r * cols:(r + 1) * cols]]
        row_hs.append(max(hs) if hs else 0)
    canvas = Image.new('RGB', (cell_w * cols, sum(row_hs) + pad), bg)
    d = ImageDraw.Draw(canvas)
    try:
        from PIL import ImageFont
        font = ImageFont.load_default(size=13)
    except Exception:
        font = None
    y = pad
    for r in range(rows):
        for c in range(cols):
            k = r * cols + c
            if k >= len(scaled):
                break
            x = c * cell_w + pad
            d.text((x, y), labels[k], fill=(40, 70, 60), font=font)
            canvas.paste(scaled[k], (x, y + label_h))
        y += row_hs[r]
    os.makedirs(os.path.dirname(os.path.abspath(out)) or '.', exist_ok=True)
    canvas.save(out)
    return canvas.size


# ---- Chromium 定位：每个入口一份（skill 的纪律是「脚本可见」，不新增共享模块）----
# 根因（2026-12 实测）：playwright 的 chromium.launch() 不读 OI_CHROME，也不按
# PLAYWRIGHT_BROWSERS_PATH 里的非标准目录名找——它按**自己的版本号**拼
# browsers/chromium-<rev>/ 与 chromium_headless_shell-<rev>/。本机 playwright 的
# rev 是 1223、实际装的是 1226，于是启动直接报 Executable doesn't exist。
# 取「第一个真存在的文件」：OI_CHROME → 磁盘上的 playwright 目录（版本号大的在前）
# → 问 playwright 自己；全都没有才让它自己报错。
def _find_chrome():
    import glob
    cands = []
    env = os.environ.get('OI_CHROME')
    if env:
        cands.append(env)
    bases = [os.environ.get('PLAYWRIGHT_BROWSERS_PATH'),
             os.path.expanduser('~/.office-raccoon/agent/browsers'),
             os.path.expanduser('~/AppData/Local/ms-playwright')]
    pats = ['chromium-*/chrome-win64/chrome.exe', 'chromium-*/chrome-linux64/chrome',
            'chromium-*/chrome-linux/chrome',
            'chromium_headless_shell-*/chrome-headless-shell-win64/chrome-headless-shell.exe',
            'chromium_headless_shell-*/chrome-headless-shell-*/chrome-headless-shell']
    for b in bases:
        for pat in pats:
            if b:
                cands += sorted(glob.glob(os.path.join(b, pat)), reverse=True)
    for c in cands:
        if c and os.path.exists(c):
            return c
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            pth = pw.chromium.executable_path
        if pth and os.path.exists(pth):
            return pth
    except Exception:                     # noqa: BLE001
        pass
    return None


def _launch(p, headless=True, **kw):
    exe = _find_chrome()
    if exe and 'executable_path' not in kw:
        kw['executable_path'] = exe
    return p.chromium.launch(headless=headless, **kw)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--html', default=None)
    ap.add_argument('--out', default=None, help='默认 .build/preview/figures.png')
    ap.add_argument('--cols', type=int, default=4)
    ap.add_argument('--width', type=int, default=1280, help='视口宽（图件按桌面版式截图）')
    ap.add_argument('--only', default='', help='只截这些 id（逗号分隔）')
    ap.add_argument('--json', default=None, help='逐图几何写到这里（默认不写）')
    a = ap.parse_args()

    from playwright.sync_api import sync_playwright
    import pathlib
    root = os.path.abspath(a.root)
    html = a.html or find_html(root)
    url = 'file://' + str(pathlib.Path(html).resolve())
    out = a.out or os.path.join(root, '.build', 'preview', 'figures.png')

    with sync_playwright() as p:
        b = _launch(p)
        pg = b.new_page(viewport={'width': a.width, 'height': 900})
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(url, wait_until='load')
        # 图件里可能有 SVG 依赖字体度量：等字体与图片解码，别用固定 sleep。
        # v15.33：带超时（懒加载图永不解码 → 原写法会挂死）。
        _pagewait.wait_ready(pg)
        # details 里的板书图不参与（那是照片，不是要看的图件）
        info = pg.evaluate(CHECK_JS)
        want = [x for x in info if not a.only or x['id'] in set(a.only.split(','))]
        shots, labels = [], []
        for k, x in enumerate(want):
            el = pg.query_selector('figure[data-visual-id="%s"]' % x['id'])
            if el is None:
                continue
            try:
                el.screenshot(path='/tmp/_fp_%02d.png' % k)
            except Exception as e:
                print('  ! %s 截图失败：%s' % (x['id'], e))
                continue
            from PIL import Image
            shots.append(Image.open('/tmp/_fp_%02d.png' % k).convert('RGB'))
            labels.append('%02d  %s' % (k + 1, x['id']))
        b.close()

    size = compose(shots, labels, out, cols=a.cols)
    print('图件 %d 个 ｜ 拼图 %s%s' % (len(shots), out,
                                      ('（%dx%d）' % size) if size else ''))
    if a.json:
        json.dump(info, open(a.json, 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1)
    if errs:
        print('! 页面 JS 报错 %d 条：%s' % (len(errs), errs[:2]))

    # 逐图告警：只报「机器能确定是异常」的，其余交给这张图
    bad = 0
    for x in want:
        msgs = []
        if not x['w'] or not x['h']:
            msgs.append('尺寸为 0')
        if x['overflow'] > 1:
            msgs.append('内容横向溢出 %dpx' % x['overflow'])
        if x.get('spill'):
            msgs.append('%d 个子元素伸到图框外面（裁切 / 溢出）' % x['spill'])
        if x.get('overlap'):
            msgs.append('%d 对文字互相重叠（字叠字）' % x['overlap'])
        if x.get('spillParent'):
            msgs.append('%d 个子元素压出父盒子（会盖到邻居上）' % x['spillParent'])
        if x.get('scrollers'):
            msgs.append('图内有 %d 个横向滚动区（最多超出 %dpx，窄屏/打印会被切）'
                        % (x['scrollers'], x['scrollOver']))
        if x['textLen'] < 40 and not x['controls']:
            msgs.append('文字只有 %d 字（空图？）' % x['textLen'])
        if msgs:
            bad += 1
            print('  ! %-24s %s' % (x['id'], '；'.join(msgs)))
    if not bad:
        print('  ✓ 逐图几何无异常（尺寸/溢出/裸元素/空图）')
    print('提示：这张图上「某个 figure 明显不对」就是真缺陷；'
          '它验不了「样式丢了」——那由 verify.py 的静态判据管。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
