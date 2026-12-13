#!/usr/bin/env python3
"""把课堂笔记 HTML 导出为适合打印的 A4 PDF。支持**一次导出多份、并发渲染**。

用法：
    # 单份（最常用）
    python to_pdf.py "算法六_12课堂笔记.html" --url http://127.0.0.1:8741/

    # 多份并发：同一浏览器里开多个页面同时出 PDF
    python to_pdf.py a.html b.html c.html --url http://127.0.0.1:8741/ --jobs 3

四个坑（都踩过，别改回去）：

1. **networkidle 等不到**
   页面内联 1MB base64 图片时，网络空闲事件可能永不触发 → 超时。
   改用 wait_until="load"，再显式把图片解码完。

2. **loading="lazy" 导致打印缺图**
   视口外的 <img> 在打印时 naturalWidth 仍是 0，PDF 里就是空白。
   改成 eager 之后**必须真的解码**：只改属性不够，还要 `img.decode()`。

3. **playwright 版本与已装浏览器不符**
   报找不到 chromium-1223 而本机是 1226 时，直接传 executable_path。
   脚本会自动在 browsers 目录里挑一个可用的。

4. **别用「逐屏滚动 + 固定 sleep」来等图**（v5 改）
   老写法是滚一整页、每屏 `setTimeout(120)`，再用 `wait_for_timeout(800)` 兜底。
   实测（算法六第 12 讲，18300px 高）：scroll 2.61s + 固定等待 0.81s，
   而图片其实早就解码完了（`wait_for_images` 只花 0.02s）。
   现在换成 `Promise.all(img.decode())` + `document.fonts.ready`：
   **输出逐像素一致（page1 哈希相同、14 页 / 8 图），耗时从 10.2s 降到 6.7s。**
   固定 sleep 换成「等真实条件」，才是可移植的做法——慢机器上它照样对，
   快机器上不白等。
"""
import argparse
import asyncio
import glob
import os
import sys
import time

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


def _find_chrome():
    """第一个真存在的 Chromium（含 headless shell）。见 _launch 的说明。"""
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
    """p.chromium.launch()，但带上**真存在**的 executable_path。

    playwright 的 launch() 不读 OI_CHROME，也不按 PLAYWRIGHT_BROWSERS_PATH 里的
    非标准目录名找——它按自己的版本号拼 chromium-<rev>/ 与
    chromium_headless_shell-<rev>/。宿主装的 rev 与 playwright 的 rev 不同时
    （实测 1223 vs 1226），启动直接报 Executable doesn't exist。
    """
    exe = _find_chrome()
    if exe and 'executable_path' not in kw:
        kw['executable_path'] = exe
    return p.chromium.launch(headless=headless, **kw)


def find_chrome():
    """优先用环境变量，其次问 playwright，最后在常见 browsers 目录里找最新版。

    v15.10：以前只按 `chromium-*/chrome-linux/chrome` 这类**固定目录名**找。
    新版 playwright 的布局是 `chromium-1255/chrome-linux64/chrome`（多一个 `64`），
    于是 doctor 装好了 chromium、browser_check 也能跑，`--pdf` 却报「找不到 Chromium」——
    同一台机器上两条路径的发现逻辑不一致。现在先用 playwright 自己的
    `executable_path`（它就是浏览器层在用的那个），再退回目录扫描。
    """
    env = os.environ.get('OI_CHROME')
    if env and os.path.exists(env):
        return env

    try:                                  # 与 browser_check 用同一个浏览器，别两套
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            path = pw.chromium.executable_path
        if path and os.path.exists(path):
            return path
    except Exception:                     # noqa: BLE001 —— 没装 playwright 就退回目录扫描
        pass

    bases = [
        os.path.expanduser('~/.office-raccoon/agent/browsers'),
        os.path.expanduser('~/AppData/Local/ms-playwright'),
        os.path.expanduser('~/.cache/ms-playwright'),
    ]
    pats = ['chromium-*/chrome-win64/chrome.exe',
            'chromium-*/chrome-win/chrome.exe',
            'chromium-*/chrome-linux/chrome',
            'chromium-*/chrome-linux64/chrome',      # 新版 playwright 的目录名
            'chromium-*/chrome-mac/Chromium.app/Contents/MacOS/Chromium']
    found = []
    for b in bases:
        for pat in pats:
            found += glob.glob(os.path.join(b, pat))
    if not found:
        return None

    def ver(p):
        import re
        m = re.search(r'chromium-(\d+)', p)
        return int(m.group(1)) if m else 0
    return sorted(found, key=ver)[-1]


# 关掉懒加载、展开折叠区，并**真的把图解码完**。
# 只把 loading 属性改成 eager 是不够的：属性变了不等于解码了。
PREP_JS = """async () => {
    document.querySelectorAll('img[loading="lazy"]').forEach(i => { i.loading = 'eager'; });
    document.querySelectorAll('details').forEach(d => { d.open = true; });
    // v15.33：**要超时**。`decode()` 对一张没开始加载的图永不 settle（不 resolve
    // 也不 reject，`.catch()` 救不回来），整段 evaluate 于是挂死——
    // 真实产物（8 张懒加载板书图）实测让上一层卡了 25 分钟没输出。
    const dec = Promise.all([...document.images].map(i =>
        (i.decode ? i.decode().catch(() => {}) : Promise.resolve())));
    await Promise.race([dec, new Promise(r => setTimeout(r, 8000))]);
    if (document.fonts && document.fonts.ready) {
        await Promise.race([document.fonts.ready.catch(() => {}),
                            new Promise(r => setTimeout(r, 4000))]);
    }
    return [...document.images].filter(i => i.complete && i.naturalWidth > 0).length;
}"""


async def export_one(browser, url, out, sem):
    async with sem:
        t0 = time.time()
        page = await browser.new_page(viewport={'width': 1200, 'height': 1400})
        try:
            await page.goto(url, wait_until='load', timeout=90000)
            loaded = await page.evaluate(PREP_JS)
            total = await page.evaluate('() => document.images.length')
            if loaded < total:
                print('！%s：%d / %d 张图片未解码，PDF 可能缺图'
                      % (os.path.basename(out), loaded, total))
            # 404 页面也会「成功」导出成一份几 KB 的 PDF，不会报错。
            # 这种情况必须拦下来：服务根与 HTML 的实际位置对不上是最常见的原因。
            title = (await page.title()) or ''
            body_len = await page.evaluate('() => document.body.innerText.length')
            if total == 0 and body_len < 200:
                raise ExportError(
                    '页面几乎是空的（图片 0 张、正文 %d 字、标题 %r）。\n'
                    '  → URL 大概率是 404：检查 --url 指向的目录是不是 HTML 所在目录，'
                    '以及路径里有没有子目录被丢掉。' % (body_len, title))
            await page.pdf(
                path=out,
                format='A4',
                print_background=True,
                prefer_css_page_size=True,
                margin={'top': '16mm', 'bottom': '18mm',
                        'left': '14mm', 'right': '14mm'},
                display_header_footer=False,
            )
        finally:
            await page.close()
        return out, time.time() - t0


class ExportError(Exception):
    """可预期的失败（404、空页），打印成人话，不甩 traceback。"""


async def run(args, chrome):
    from playwright.async_api import async_playwright
    from urllib.parse import quote

    url_root = args.url.rstrip('/')
    targets = []
    for h in args.html:
        out = args.out if (args.out and len(args.html) == 1) else None
        out = out or os.path.splitext(os.path.join(os.getcwd(), h))[0] + '.pdf'
        # 必须保留子路径：只取 basename 会请求错文件（服务根下没有同名文件时
        # 拿到 404 页面，导出一份 0.04MB 的「空白 PDF」——实测踩过）。
        rel = os.path.relpath(os.path.abspath(h), os.getcwd()).replace('\\', '/')
        targets.append((url_root + '/' + quote(rel), out))

    sem = asyncio.Semaphore(max(1, args.jobs))
    t0 = time.time()
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            executable_path=chrome or _find_chrome(),
            args=['--font-render-hinting=none', '--disable-lcd-text'],
        )
        try:
            results = await asyncio.gather(
                *[export_one(browser, u, o, sem) for u, o in targets],
                return_exceptions=True)
        finally:
            await browser.close()

    failed = [(t, r) for t, r in zip(targets, results) if isinstance(r, Exception)]
    ok = [r for r in results if not isinstance(r, Exception)]
    for out, dt in ok:
        size = os.path.getsize(out) / 1024 / 1024 if os.path.exists(out) else 0
        print('生成：%s  %.2f MB  （%.1fs）' % (out, size, dt))
    if len(ok) > 1:
        print('合计 %.1fs（%d 份并发，串行约需 %.1fs）'
              % (time.time() - t0, len(ok), sum(d for _, d in ok)))
    for (url, out), exc in failed:
        # 半截 PDF 不能留：它看起来「成功」了，却是一张白纸。
        if os.path.exists(out) and os.path.getsize(out) < 200 * 1024:
            try:
                os.remove(out)
            except OSError:
                pass
        print('✗ %s\n  %s' % (out, exc))
    if failed:
        sys.exit(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('html', nargs='+', help='一个或多个 HTML 文件名（相对工作区根）')
    ap.add_argument('--url', default='http://127.0.0.1:8741/',
                    help='本地服务根地址，默认 http://127.0.0.1:8741/')
    ap.add_argument('--out', default=None,
                    help='输出 PDF 路径（仅单份时有效），默认同名 .pdf')
    ap.add_argument('--chrome', default=None, help='Chromium 可执行文件路径')
    ap.add_argument('--jobs', type=int, default=0,
                    help='并发份数，默认 min(份数, 4)')
    a = ap.parse_args()

    if a.jobs <= 0:
        a.jobs = min(len(a.html), 4)

    chrome = a.chrome or find_chrome()
    if not chrome or not os.path.exists(chrome):
        sys.exit('找不到 Chromium。请用 --chrome 指定，或设置 OI_CHROME。')

    asyncio.run(run(a, chrome))


if __name__ == '__main__':
    main()
