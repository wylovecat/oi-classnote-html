#!/usr/bin/env python3
"""用浏览器分屏截图拼出联系图 —— **v8 起这是默认路径**，不再产出 PDF。

## 什么时候用它

交付物是自包含 HTML：学生点开链接就能看，深浅色跟随系统，交互 Demo 能点。
A4 PDF 从来不是交付物，它只是「整页渲染检查」的旧载体：

| 用途 | v7 的做法 | v8 的做法 |
| --- | --- | --- |
| 交付物 | HTML + PDF 两份 | **只有 HTML** |
| 整页渲染检查 | 从 PDF 渲染 `contact.png` | 本脚本一次全页截图 |

PDF 只在「确实有人要打印」时才导出（`iterate.py --pdf`），那时才需要
`to_pdf.py` + `pdf_audit.py` 那一套。

## 实测代价（算法七第 11 讲，1280×18661 px，21 屏）

| 方式 | 耗时 | 产出 |
| --- | --- | --- |
| `to_pdf` + `pdf_audit` + 从 PDF 渲染联系图 | ≈ 10.4 s | 1.95 MB PDF + 联系图 |
| 本脚本（分屏截图 + 拼接） | ≈ 3.1 s | 一张 PNG |

省掉约 7 s / 轮。但**便宜是有代价的**，必须说清楚：

## 屏幕层能看见什么、看不见什么（回放实测）

把本讲真实修掉的缺陷「注射」回去，各出一张联系图比对：

| 缺陷 | 屏幕层联系图 | 结论 |
| --- | --- | --- |
| `@media` 摊平 → 流程图竖排成一条 | 第一屏就能看出（5 张卡变一列，总高 21→22 屏） | ✅ 能发现 |
| `.fx` 主规则被删 → 公式块变裸文本 | 300px 宽的缩略图上**分辨不出** | ❌ 必须靠 `verify.py` |
| 图件变量漏桥接 → 图内文字变纯黑 | 同上，**分辨不出** | ❌ 必须靠 `verify.py` |

所以本脚本**不是** PDF 体检的完整替代品：它接替「版面塌陷 / 整块异常」这一类，
而「样式丢了 / 颜色错了」这一类本来就应该由 `verify.py` 的静态判据拦
（`图件公共类都有样式`、`var() 引用都有定义或兜底`、`CSS 变量无自引用`）。

**分页类问题（半空页、空心虚线框）在屏幕层完全不存在**——那是打印才有的现象。
不打印就不必查；但若之后有人要打印，仍应跑一次完整流程。

## 用法

    python screen_preview.py <url> [--out .build/preview] [--width 1280]
                             [--tile 900] [--cols 4] [--thumb 300]
"""
import argparse
import os
import sys

from PIL import Image

try:                                   # Windows 控制台默认 GBK：print("✓") 会把整条判据带崩
    import _console; _console.utf8()    # noqa: E402 —— 见 _console.py 的说明
except ImportError:                    # 单独拷走某个脚本时退化为无操作
    pass

# v15：依赖自检与解释器透明升级。缺 playwright/pillow 时不再抛裸 traceback，
# 而是切到 doctor 记录过的解释器（见 _deps.py），切不过去就打印一条能粘的修法。
try:
    import _deps; _deps.ensure(need=('playwright',))
except SystemExit:
    raise
except Exception as _e:      # _deps 自己出问题时别把脚本一起带崩
    print('! _deps 自检异常：%s' % _e)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _pagewait  # noqa: E402 —— 等图片解码/字体就位，**带超时**（v15.33）

# playwright 放在 `_deps.ensure()` 之后导入：ensure() 可能 `os.execv` 换解释器，
# 顶部导入会在换之前就 ModuleNotFoundError（v15.33，browser_check 同因）。
from playwright.sync_api import sync_playwright  # noqa: E402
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



def _shoot(url, width, tile, full):
    """自己启动浏览器截一张全页图（**没有** browser_check 的截图可复用时走这条）。"""
    with sync_playwright() as p:
        b = _launch(p)
        pg = b.new_page(viewport={'width': width, 'height': tile})
        pg.goto(url, wait_until='load')
        # 给图片解码与字体留时间：板书是内联 base64，解码要几十毫秒。
        # v15.33：改用带超时的 _pagewait——懒加载图不会自己解码，`decode()`
        # 对它们永不 settle，整段 evaluate 会挂死。
        _pagewait.wait_ready(pg)
        h = pg.evaluate('document.documentElement.scrollHeight')
        # **一次全页截图，再用 PIL 裁成屏**，不要逐屏滚动截。
        # 逐屏方案实测 6.5 s（21 屏 × 50 ms 滚动等待 + 21 次编码），
        # 全页一次只要 0.6~0.9 s，裁切在内存里几乎不花时间。
        pg.screenshot(path=full, full_page=True)
        b.close()
    return h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('url', nargs='?', default=None)
    ap.add_argument('--from-shot', default=None, metavar='PNG',
                    help='直接吃 browser_check.py --shot 产出的全页图，'
                         '**不再启动 chromium**（省 1.3 s 启动 + 0.6 s 装载）')
    ap.add_argument('--out', default='.build/preview')
    ap.add_argument('--width', type=int, default=1280)
    ap.add_argument('--tile', type=int, default=900, help='每屏高度（px）')
    ap.add_argument('--cols', type=int, default=0,
                    help='联系图列数；0 = 按屏数自动选（约 5~6 列，接近 A4 长宽比）')
    ap.add_argument('--thumb', type=int, default=300, help='每屏缩略宽度')
    ap.add_argument('--max-tiles', type=int, default=40)
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    if a.from_shot:
        # 复用 browser_check 已经截好的整页图：本轮 iterate 里的浏览器只启动一次。
        full = a.from_shot
        keep = True
        h = Image.open(full).height
    elif a.url:
        full = os.path.join(a.out, '_screen_full.png')
        keep = False
        h = _shoot(a.url, a.width, a.tile, full)
    else:
        ap.error('要么给 url，要么给 --from-shot')

    sheet_img = Image.open(full).convert('RGB')
    ims = []
    y, n = 0, 0
    while y < sheet_img.height and n < a.max_tiles:
        box = (0, y, sheet_img.width, min(y + a.tile, sheet_img.height))
        ims.append(sheet_img.crop(box))
        y += a.tile
        n += 1
    if not keep:
        os.remove(full)

    ims = [im.resize((a.thumb, round(im.height * a.thumb / im.width)))
           for im in ims]
    # 列数自动选：目标是「整体接近竖版 A4 的长宽比」。
    # 固定 4 列时，28 屏会排成 4×7（很高很瘦），缩略图小到看不出版面；
    # 5~6 列时同样 28 屏排成 5×6 / 6×5，每格能大一圈。
    cols = a.cols or max(4, min(7, round(len(ims) ** 0.5) + 1))
    rows = (len(ims) + cols - 1) // cols
    th = max(i.height for i in ims)
    gap = 6
    sheet = Image.new('RGB',
                      (cols * a.thumb + (cols + 1) * gap,
                       rows * th + (rows + 1) * gap),
                      (235, 238, 240))
    for i, im in enumerate(ims):
        r, c = divmod(i, cols)
        sheet.paste(im, (gap + c * (a.thumb + gap), gap + r * (th + gap)))
    out = os.path.join(a.out, 'contact.png')
    sheet.save(out)

    print('屏幕联系图：%s（%d 屏 → %d 列 × %d 行，%dx%d）'
          % (out, len(ims), cols, rows, *sheet.size))
    print('页面总高 %d px ｜ 视口 %d ｜ 未导出 PDF' % (h, a.width))
    print('提示：分页类问题（半空页 / 空心框）屏幕层看不到 —— '
          '确认不会打印就可以不管；要打印时加 --pdf 跑一次分页体检。')


if __name__ == '__main__':
    main()
