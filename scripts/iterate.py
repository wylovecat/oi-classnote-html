#!/usr/bin/env python3
"""一条命令走完「构建 → 校验 → 浏览器层 → 联系图」，替代手工敲四五个脚本。

## 默认不出 PDF（v8 起）

交付物是**自包含 HTML**：学生点开链接就能看，深浅色跟随系统，交互 Demo 能点。
A4 PDF 从来不是交付物，它只是「整页渲染检查」的载体——而那个检查已经被
`screen_preview.py` 用一次全页截图替代，**省 7 秒且不需要 print.css 正确**。

所以 v8 把默认路径改成 build → verify → browser_check → screen_preview，
PDF 降级为 `--pdf` 显式开启（有人确实要打印时才用）。

为什么需要它（实测数据，算法六第 12 讲）：

    build.py      1.5 s
    verify.py     1.8 s
    to_pdf.py    10.2 s
    pdf_audit.py  5.0 s
    ----------------------
    一轮           18.5 s

机器时间并不长，**慢在轮数**：那次为了两个缺陷（公式条黑底、表格末列被压扁）
导出并逐页看 PDF 跑了 5 轮，每轮还要手写一段 pymupdf 渲染代码、再逐张读图。
真正吃掉时间的是「敲命令 → 看输出 → 写渲染脚本 → 读图」这些来回，不是 CPU。

用法：

    # 快循环：只构建 + 校验（约 3 s），改版式时用这个
    python iterate.py --fast

    # 完整（默认）：构建 → 校验 → 浏览器层 → 屏幕联系图（约 14 s）
    python iterate.py

    # 要打印时：额外导出 A4 PDF 并跑分页体检（约 22 s）
    python iterate.py --pdf

产物：
    <out>.html                     交付物
    .build/preview/contact.png     全部屏幕拼一张，**一眼看颜色与版面**
    <out>.pdf                      仅 --pdf 时产出（打印用，非交付物）

三条设计取舍：

1. **服务由本脚本起、本脚本收**。`to_pdf.py` 用 http 取页面（file:// 下相对资源会失败），
   以前每次都要手工起 `python -m http.server`，忘了关就占着端口。
2. **默认出联系图而不是逐页 PNG**。低 DPI 拼接足够发现「整块变黑 / 表格被压扁 /
   图片没解码 / 版面塌成单列」这类缺陷——这正是肉眼看图才能抓到的那一类。
   要读正文细节时再 `--pages`。
3. **失败即停**。build 报错就不必导 PDF；verify 红就先修，别浪费时间排版。
   加 `--keep-going` 才会跑完全部步骤。
"""
import argparse
import glob
import json
import os
import socket
import subprocess
import sys
import threading
import time
import contextlib
import io
import runpy
import traceback
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

try:                                   # Windows 控制台默认 GBK：print("✓") 会把整条判据带崩
    import _console; _console.utf8()    # noqa: E402 —— 见 _console.py 的说明
except ImportError:                    # 单独拷走某个脚本时退化为无操作
    pass

# v15：依赖自检与解释器透明升级。缺 playwright/pillow 时不再抛裸 traceback，
# 而是切到 doctor 记录过的解释器（见 _deps.py），切不过去就打印一条能粘的修法。
try:
    import _deps; _deps.ensure()
except SystemExit:
    raise
except Exception as _e:      # _deps 自己出问题时别把脚本一起带崩
    print('! _deps 自检异常：%s' % _e)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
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

import _pagewait  # noqa: E402 —— 等图片解码/字体就位，**带超时**（v15.33）

PY = sys.executable
# 进程复用开关：默认开；出怪问题时用 --no-inproc / CNOTE_NO_INPROC=1 退回旧行为
_NO_INPROC = os.environ.get('CNOTE_NO_INPROC', '') not in ('', '0', 'false')


def find_free_port(start=8760):
    for port in range(start, start + 40):
        with socket.socket() as s:
            if s.connect_ex(('127.0.0.1', port)) != 0:
                return port
    raise RuntimeError('找不到空闲端口')


def serve(root, port):
    handler = lambda *a, **kw: SimpleHTTPRequestHandler(*a, directory=root, **kw)
    httpd = ThreadingHTTPServer(('127.0.0.1', port), handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd


def run(step, cmd):
    """跑一个步骤，返回 (ok, stdout, stderr)。

    ## 为什么默认在**本进程**里跑（v12，算法六第 10 讲实测）

    Windows 上每次 `CreateProcess` 实测约 **0.7 s**（杀毒软件扫描 + 解释器启动 +
    site-packages 导入），而一轮完整流程有 6 步：build / progress / verify /
    browser_check / screen_preview / pdf_audit。光进程创建就 ~4 s，
    **比所有真实计算加起来还多**——`iterate.py` 报的 14 s 里有一半是它。

    这些脚本本来就是「一次性、无全局状态、无 chdir、无信号处理」的小工具，
    在同一个进程里 `runpy.run_path` 跑一遍完全等价；输出用 `redirect_stdout`
    接住，行为和 subprocess 的 `capture_output` 一致。

    留了两条退路：
      · `--no-inproc` 或环境变量 `CNOTE_NO_INPROC=1` → 退回 subprocess；
      · 任何一步抛的不是 `SystemExit`（说明有意外状态），也立刻退回 subprocess 重跑，
        不让「进程复用」把一次偶发失败放大成整轮失败。
    """
    if (not _NO_INPROC and len(cmd) >= 2 and cmd[0] == PY
            and cmd[1].endswith('.py') and os.path.exists(cmd[1])):
        return _inproc(step, cmd[1], cmd[2:], cmd)
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    dt = time.time() - t0
    ok = r.returncode == 0
    print('%s %-22s %5.1fs' % ('✓' if ok else '✗', step, dt))
    return ok, r.stdout, r.stderr


def typ_of(root):
    """这一讲的 typ 路径：`.build/build.json` 的 `typ` → `课堂笔记.typ` → `*笔记*.typ`。

    为什么不能写死（v15.47 实测）：算法七第 10 讲的 typ 叫 `算法七_10笔记.typ`，
    而 `iterate` 有三处直接拼 `root/课堂笔记.typ`——verify 因此对着一个**不存在**
    的 typ 跑，报出来的是一句进程内异常，看起来像「这页坏了」。
    """
    cfg_p = os.path.join(root, '.build', 'build.json')
    if os.path.exists(cfg_p):
        try:
            name = json.loads(open(cfg_p, encoding='utf-8').read()).get('typ')
        except ValueError:
            name = None
        if name:
            return os.path.join(root, name)
    p = os.path.join(root, '课堂笔记.typ')
    if os.path.exists(p):
        return p
    cand = sorted(glob.glob(os.path.join(root, '*笔记*.typ')))
    return cand[0] if cand else p


def _inproc(step, script, argv, cmd=None, quiet=False):
    """在同一个解释器里跑 `script`，省掉 ~0.7 s 的进程创建。"""
    t0 = time.time()
    buf = io.StringIO()
    old_argv = sys.argv
    sys.argv = [script] + list(argv)
    code, crashed = 0, None
    try:
        with contextlib.redirect_stdout(buf):
            runpy.run_path(script, run_name='__main__')
    except SystemExit as e:
        code = 0 if e.code in (None, 0) else (e.code if isinstance(e.code, int) else 1)
    except BaseException as e:                # noqa: BLE001 —— 意外状态：退回 subprocess
        crashed = traceback.format_exc()
        code = 1
    finally:
        sys.argv = old_argv
    dt = time.time() - t0
    if crashed is not None and cmd:
        # 进程复用不该把一次偶发异常放大成「这一步失败」：换干净进程重跑一次
        r = subprocess.run(cmd, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        if not quiet:
            # 把原因打出来：这句以前只说「进程内异常」，看不出是脚本真崩了、
            # 还是（更常见）参数指错了文件——改名讲次的 typ 就踩过这个坑。
            why = (crashed or '').strip().splitlines()[-1:] or ['']
            print('%s %-22s %5.1fs（进程内异常：%s → 已退回子进程）'
                  % ('✓' if r.returncode == 0 else '✗', step, time.time() - t0,
                     why[0].strip()[:90]))
        return r.returncode == 0, r.stdout, r.stderr
    ok = code == 0
    if not quiet:
        print('%s %-22s %5.1fs' % ('✓' if ok else '✗', step, dt))
    out = buf.getvalue()
    return ok, out, (crashed or '')


def _questions(root):
    """typ 里的题号序列。解析失败就返回空——别因为辅助判据把主流程拦下。"""
    try:
        sys.path.insert(0, HERE)
        import typ_skeleton
        typ = typ_of(root)
        if not os.path.exists(typ):
            return []
        info = typ_skeleton.parse(open(typ, encoding='utf-8').read())
        return info['questions']
    except Exception:                        # noqa: BLE001
        return []


def _specs(build_dir):
    """已有题面卡的题号集合。"""
    d = os.path.join(build_dir, 'spec')
    if not os.path.isdir(d):
        return set()
    return {os.path.basename(p).split('.')[0]
            for p in glob.glob(os.path.join(d, '*.spec.html'))}


def _spec_refs(build_dir, cfg_path='build.json'):
    """分段文件里**真正引用到**的题面卡占位符（`<!--__SPEC_A1295__-->`）。

    为什么不能要求「每个题号都必须有 spec 文件」：SKILL.md 第 4 步明确允许
    **整块手写 `.spec`**（`gen_spec.py` 拒绝写盘时就走这条：照 `.spec.html`
    的结构手写四行）。这类讲次的 part 文件里根本没有占位符，`build.py` 也不需要
    spec 文件——而预检要是按「所有题号」查，就会把整轮迭代拦下。

    算法六第 11 讲（1720 班，v13 实测）就是这一档：4 道题的 `.spec` 全是手写的，
    `iterate.py` 报「缺题面卡」直接 exit 1，而 `build.py` 单独跑一切正常，
    连 verify 都找不到问题——**预检比被测对象更严**，属于判据自己制造的红。

    预检的意义只是「比 build 的报错早一步说清缺哪张」，所以按占位符查就够。
    """
    import json
    import re
    try:
        cfg = json.load(open(os.path.join(build_dir, cfg_path), encoding='utf-8'))
    except (OSError, ValueError):
        return set()
    refs = set()
    for p in cfg.get('parts', []):
        fp = os.path.join(build_dir, p)
        if os.path.exists(fp):
            with open(fp, encoding='utf-8') as f:
                refs |= set(re.findall(r'<!--__SPEC_([A-Za-z]+\d{3,4})__-->',
                                       f.read()))
    return refs


def guess_out(root, cfg_path):
    """与 build.py 的 guess_out 同一条规则，但不需要先跑 build。"""
    import json
    cfg = json.load(open(os.path.join(root, '.build', cfg_path), encoding='utf-8'))
    if cfg.get('out'):
        return cfg['out']
    course = ''
    typ = os.path.join(root, cfg.get('typ', '课堂笔记.typ'))
    if os.path.exists(typ):
        import re
        m = re.search(r'course:\s*"([^"]+)"', open(typ, encoding='utf-8').read())
        course = m.group(1) if m else ''
    lesson = os.path.basename(os.path.abspath(root))
    # 与 build.py 的 guess_out 同一条规则：讲次目录必须是纯数字，
    # 否则 `regression3` 会被读成第 3 讲。
    if course and lesson.isdigit():
        return '%s_%02d课堂笔记.html' % (course, int(lesson))
    return '课堂笔记_合并版.html'


def _screen_pages(root, out_html, port, specs, outdir, width, dpi):
    """屏幕层按「屏」取图（`--pages` 在没有 PDF 时的对应实现）。

    屏幕层没有分页，只有视口；把 `--pages 3,7` 读成「第 3、7 屏」。
    一屏 = 一个视口高（默认 900px），与 screen_preview 拼联系图时的切分一致，
    所以「联系图上第 N 格」和 `--pages N` 指的是同一块画面。
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print('! 没有 playwright，跳过 --pages')
        return
    tile = 900
    os.makedirs(outdir, exist_ok=True)
    url = 'http://127.0.0.1:%d/%s' % (port, out_html)
    with sync_playwright() as p:
        b = _launch(p)
        pg = b.new_page(viewport={'width': width, 'height': tile})
        pg.goto(url, wait_until='load')
        # v15.33：带超时的等待。懒加载图不进视口就永不解码，`decode()` 永不 settle
        # → 整段 evaluate 挂死（真实产物实测卡 25 分钟）。_pagewait 先叫醒懒加载。
        _pagewait.wait_ready(pg)
        for spec in specs.split(','):
            try:
                i = int(spec.strip())
            except ValueError:
                continue
            if i < 1:
                continue
            pg.evaluate('y => scrollTo(0, y)', (i - 1) * tile)
            pg.wait_for_timeout(120)
            p = os.path.join(outdir, 's%02d.png' % i)
            pg.screenshot(path=p)
            print('屏图：%s（第 %d 屏，y=%d）' % (p, i, (i - 1) * tile))
        b.close()


def render_contact(pdf, outdir, dpi=72, cols=4):
    """把每一页拼成一张联系图：颜色与版面缺陷一眼可见。"""
    try:
        import pymupdf
    except ImportError:
        print('! 没有 pymupdf，跳过联系图')
        return None
    from PIL import Image
    os.makedirs(outdir, exist_ok=True)
    doc = pymupdf.open(pdf)
    thumbs = []
    for pg in doc:
        pix = pg.get_pixmap(dpi=dpi)
        im = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
        thumbs.append(im)
    if not thumbs:
        return None
    w, h = thumbs[0].size
    rows = (len(thumbs) + cols - 1) // cols
    gap = 6
    sheet = Image.new('RGB', (cols * w + (cols + 1) * gap,
                              rows * h + (rows + 1) * gap), (235, 238, 240))
    for i, im in enumerate(thumbs):
        r, c = divmod(i, cols)
        sheet.paste(im, (gap + c * (w + gap), gap + r * (h + gap)))
    p = os.path.join(outdir, 'contact.png')
    sheet.save(p)
    print('联系图：%s（%d 页 → 1 张 %dx%d）' % (p, len(thumbs), *sheet.size))
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--config', default='build.json')
    ap.add_argument('--build-dir', default='.build')
    ap.add_argument('--fast', action='store_true', help='只 build + verify')
    ap.add_argument('--pdf', action='store_true',
                    help='额外导出 A4 PDF 并跑分页体检（有人要打印时才用；'
                         '默认不出 PDF，交付物是 HTML）')
    ap.add_argument('--pdf-only', action='store_true',
                    help='跳过 build/verify，只重出 PDF + 体检（改了 print.css 时用）')
    ap.add_argument('--pages', default='', help='额外渲染这些页，如 7,13')
    ap.add_argument('--dpi', type=int, default=72, help='联系图 DPI（默认 72）')
    ap.add_argument('--detail-dpi', type=int, default=105)
    ap.add_argument('--width', type=int, default=1280,
                    help='屏幕层视口宽度（--pages 按屏取图时用）')
    ap.add_argument('--jobs', type=int, default=0,
                    help='并发导出份数（默认自动）；单份时无效果')
    ap.add_argument('--keep-going', action='store_true', help='某步失败也继续')
    ap.add_argument('--demo', default=None,
                    help='浏览器层 Demo 断言文件（含 CHECKS）；默认取 '
                         '<root>/.build/check/demos.py，不存在则只跑几何判据')
    ap.add_argument('--no-figs', action='store_true',
                    help='不生成图件联系图（.build/preview/figures.png）')
    ap.add_argument('--no-browser', action='store_true',
                    help='跳过浏览器层（只想快速出 PDF 时用）')
    ap.add_argument('--html-only', action='store_true',
                    help='（兼容旧用法，现已是默认行为，无需再传）')
    ap.add_argument('--no-inproc', action='store_true',
                    help='每步都用子进程跑（旧行为；排查「进程复用」引起的问题时用）')
    a = ap.parse_args()

    # `--pdf` 还要 pymupdf（pdf_audit）。放在参数解析之后查，这样不带 --pdf 的
    # 日常循环不会因为「没装 pymupdf」而拒绝跑。
    if a.pdf or a.pdf_only:
        _deps.ensure(pdf=True, script=os.path.abspath(__file__))
    global _NO_INPROC
    if a.no_inproc:
        _NO_INPROC = True

    # --pdf-only 隐含要出 PDF；--html-only 是旧的默认行为，忽略即可
    want_pdf = a.pdf or a.pdf_only

    root = os.path.abspath(a.root)
    os.chdir(root)
    out_html = guess_out(root, a.config)
    out_pdf = os.path.splitext(out_html)[0] + '.pdf'
    bdir = os.path.join(root, a.build_dir)
    t_all = time.time()

    if not a.pdf_only:
        # 题面卡是 build 的输入：缺一张 build 会直接 exit。
        # 提前在这里查，比在 build 的报错信息里倒推快。
        # **只查被占位符引用到的**：整块手写 `.spec` 的讲次一个占位符都没有，
        # 按「所有题号」查会把它们整轮拦下（见 _spec_refs 的说明）。
        refs = _spec_refs(bdir, a.config)
        gaps = [q for q, _, _ in _questions(root)
                if q in refs and q not in _specs(bdir)]
        if gaps:
            print('! 缺题面卡 %s —— 跑 gen_spec.py，或手写 .build/spec/%s.spec.html'
                  % (gaps, gaps[0]))
            if not a.keep_going:
                sys.exit(1)

        ok, o, e = run('build', [PY, os.path.join(HERE, 'build.py'),
                                 '--root', root, '--config', a.config,
                                 '--build-dir', a.build_dir])
        if not ok:
            print(e or o)
            if not a.keep_going:
                sys.exit(1)

        # 完成度先报：`scaffold.py` 生成的骨架里 TODO 还没清零时，
        # verify 只会说「没通过」，而这时人真正想知道的是「还剩几处」。
        # 放在 verify 之前打印，失败时也能看到进度。
        # 两档（草稿 / 讲透）也在这里报——10 分钟流程靠它判断能不能收工。
        _, prog_out, _ = _inproc('progress', os.path.join(HERE, 'progress.py'),
                                 [out_html, '--quiet'], quiet=True)
        for ln in prog_out.strip().split('\n'):
            if ln.strip():
                print('  %s' % ln.strip())

        ok, o, e = run('verify', [PY, os.path.join(HERE, 'verify.py'),
                                  out_html, '--typ', typ_of(root)])
        if not ok:
            print(o)
            if not a.keep_going:
                sys.exit(1)
        else:
            # 提醒不等于通过，得让它们露出来
            warns = [ln.strip() for ln in o.split('\n')
                     if ln.rstrip().endswith('!')]
            for w in warns:
                print('  ! %s' % w)

    if a.fast:
        print('\n快循环完成：%.1fs（只 build + verify；改文案用这个）'
              % (time.time() - t_all))
        return

    port = find_free_port()
    httpd = serve(root, port)
    try:
        # --pdf 时把 to_pdf 先**后台起跑**，与浏览器层并行。
        # 两者互不依赖（一个出 PDF、一个点 Demo），但各自要启动一次 chromium：
        # 串行 ~3.2 + ~6.0 s，并行后总时长≈较慢的那个（实测省 2.5~3 s）。
        # to_pdf 走的是**子进程**而不是进程内：同步 playwright 跑在线程里
        # 和主线程的浏览器会抢 driver 的 stdio，出过偶发的挂起。
        pdf_job = None
        if want_pdf:
            pdf_cmd = [PY, os.path.join(HERE, 'to_pdf.py'), out_html,
                       '--url', 'http://127.0.0.1:%d/' % port, '--out', out_pdf]
            if a.jobs:
                pdf_cmd += ['--jobs', str(a.jobs)]
            _t_pdf = time.time()
            pdf_job = (subprocess.Popen(pdf_cmd, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True,
                                        encoding='utf-8', errors='replace'),
                       _t_pdf)
        # 浏览器层排在导出之前：交互坏了就没必要再花 8 秒排版。
        # 几何判据（溢出 / 图片解码 / SVG 文字越界）与 Demo 行为一起跑，
        # 这正是「静态脚本全绿、点上去没反应」那类缺陷唯一能拦住的地方。
        if not a.no_browser:
            demo = a.demo
            if demo is None:
                cand = os.path.join(bdir, 'check', 'demos.py')
                demo = cand if os.path.exists(cand) else None
            # 顺手把全页截图带出来（见 browser_check.py --shot）：
            # 后面那张屏幕联系图就不用再启动一次 chromium 了。
            shot = None if want_pdf else os.path.join(bdir, 'preview',
                                                      '_screen_full.png')
            cmd = [PY, os.path.join(HERE, 'browser_check.py'),
                   'http://127.0.0.1:%d/%s' % (port, out_html)]
            if demo:
                cmd += ['--demo', demo]
            if shot:
                cmd += ['--shot', shot]
            ok, o, e = run('browser_check', cmd)
            bad = [ln.strip() for ln in o.split('\n')
                   if ln.strip().endswith('✗') or '✗ ' in ln]
            for ln in bad:
                print('  %s' % ln)
            if not ok:
                print(e.strip() or '\n'.join(o.strip().split('\n')[-3:]))
                if not a.keep_going:
                    sys.exit(1)

        # 默认路径：屏幕联系图（不出 PDF）。
        # 交付物是 HTML，PDF 只是「整页渲染检查」的旧载体；而那个检查
        # 用一次全页截图就够（约 3 s，对比 to_pdf+audit 的 10.4 s）。
        # 代价见 screen_preview.py：分页类问题屏幕层看不到，
        # 样式丢失/颜色错误本来也不靠看图，而是靠 verify.py 的静态判据。
        if want_pdf:
            # 这一步早在浏览器层之前就已经后台起跑了，这里只是收尾
            if pdf_job is None:                     # --no-browser 且后台没起：兜底
                cmd = [PY, os.path.join(HERE, 'to_pdf.py'), out_html,
                       '--url', 'http://127.0.0.1:%d/' % port, '--out', out_pdf]
                if a.jobs:
                    cmd += ['--jobs', str(a.jobs)]
                ok, o, e = run('to_pdf', cmd)
            else:
                proc, t_start = pdf_job
                o, e = proc.communicate()
                ok = proc.returncode == 0
                print('%s %-22s %5.1fs（与浏览器层并行）'
                      % ('✓' if ok else '✗', 'to_pdf', time.time() - t_start))
            print(o.strip())
            if not ok:
                print(e.strip())
                if not a.keep_going:
                    sys.exit(1)
        else:
            prev = os.path.join(bdir, 'preview')
            shot = os.path.join(prev, '_screen_full.png')
            # 浏览器层刚截好的那张图，直接拿来切屏；只有它不存在（--no-browser、
            # 或者浏览器层在截图前就失败了）时才自己启动浏览器补一张。
            if not a.no_browser and os.path.exists(shot):
                cmd = [PY, os.path.join(HERE, 'screen_preview.py'),
                       '--from-shot', shot, '--out', prev]
            else:
                cmd = [PY, os.path.join(HERE, 'screen_preview.py'),
                       'http://127.0.0.1:%d/%s' % (port, out_html),
                       '--out', prev]
            ok, o, e = run('screen_preview', cmd)
            print(o.strip())
            if not ok:
                print(e.strip())
                if not a.keep_going:
                    sys.exit(1)
            # 屏幕层没有「页」的概念，`--pages` 按屏取：把对应屏单独截出来。
            # 不给这个分支的话，默认路径下传 --pages 会静默什么都不做。
            # 图件联系图：12 个 figure 拼一张，替代「找坐标 → 裁图 → 读图」。
            # 整页联系图看的是「版面塌了没有」，图件联系图看的是「某一个图里
            # 元素挤成一团 / 一整块没底色」。两者互补，都不该靠人手工截。
            if not a.no_figs:
                ok, o, e = run('fig_preview', [PY,
                               os.path.join(HERE, 'fig_preview.py'),
                               '--root', root])
                for ln in o.strip().split('\n'):
                    if ln.strip().startswith('!') or ln.strip().startswith('✓'):
                        print('  %s' % ln.strip())
                if not ok:
                    print(e.strip() or o.strip())
                    if not a.keep_going:
                        sys.exit(1)
            if a.pages:
                _screen_pages(root, out_html, port, a.pages,
                              os.path.join(bdir, 'preview'), a.width, a.detail_dpi)
    finally:
        # 提前退出（比如浏览器层判红）时，后台那份 to_pdf 不能留在系统里继续跑：
        # 它会占用一个 chromium、并且在 cwd 里留半截 PDF。
        if pdf_job is not None and pdf_job[0].poll() is None:
            try:
                pdf_job[0].terminate()
                pdf_job[0].communicate(timeout=5)
            except Exception:                  # noqa: BLE001 —— 收尾失败不该盖住原错误
                pass
        httpd.shutdown()

    if not want_pdf:
        print('交付物：%s（未出 PDF —— 需要打印时加 --pdf）' % out_html)
        print('说明：分页类问题（半空页 / 空心框）只有 PDF 层看得见；'
              '确认不会打印就可以不管。')
    else:
        # 图片数从 typ 推，不写死。
        #
        # 但**优先用 build.json 的 images 条数**：typ 里被 `//` 注释掉的图
        # 按规则不进清单，而其中有些是老师有意内联的（数据范围补充），
        # build.json 里补了占位符就会真的进产物。此时若仍按 typ 的启用数
        # 去比对，`pdf_audit` 会稳定报「图片对象 9 ≠ 期望 7」——
        # 一条永远在响的 FAIL，比没有判据更糟（会训练人忽略红色）。
        # 真源是「产物里到底内联了几张」，而 build.json 的 images 就是它。
        expect = None
        try:
            import json
            cfg = json.load(open(os.path.join(root, a.build_dir, a.config),
                                 encoding='utf-8'))
            if cfg.get('images'):
                expect = len(cfg['images'])
        except Exception:
            pass
        if expect is None:
            try:
                sys.path.insert(0, HERE)
                import typ_skeleton
                info = typ_skeleton.parse(open(typ_of(root),
                                               encoding='utf-8').read())
                expect = len(typ_skeleton.all_images(info))
            except Exception:
                pass
        cmd = [PY, os.path.join(HERE, 'pdf_audit.py'), out_pdf, '--quiet']
        if expect:
            cmd += ['--expect-images', str(expect)]
        ok, o, e = run('pdf_audit', cmd)
        print(o.strip())
        # 半空页 / 大图独占这两条是「软」判据：退出码仍是 0，但它们是**唯一**
        # 能发现「单图板书整块被推到下一页、前一页只剩一段代码」的信号。
        # 以前它们混在一堆 [WARN] 里，容易被一句「通过 ✓」盖过去——
        # 算法七第 10 讲第 13 页 fill 34% 就是这么漏掉、又靠逐页读图找回来的。
        # 现在单独抽出来，一行一条，直接告诉你哪页、多少填充率。
        for ln in o.split('\n'):
            t = ln.strip()
            if t.startswith('[WARN] 半空页'):
                print('  ! %s' % t)

        outdir = os.path.join(bdir, 'preview')
        render_contact(out_pdf, outdir, dpi=a.dpi)
        if a.pages:
            import pymupdf
            doc = pymupdf.open(out_pdf)
            for spec in a.pages.split(','):
                i = int(spec) - 1
                if 0 <= i < len(doc):
                    p = os.path.join(outdir, 'p%02d.png' % (i + 1))
                    doc[i].get_pixmap(dpi=a.detail_dpi).save(p)
                    print('详图：%s' % p)

    print('\n完成：%.1fs ｜ 下一轮只改文案可用 --fast（约 1s）'
          % (time.time() - t_all))


if __name__ == '__main__':
    main()
