#!/usr/bin/env python3
"""浏览器层核对：几何判据优先，截图只作最后手段。

为什么单独一个脚本：`verify.py` 只看静态 DOM，`pdf_audit.py` 只看打印结果，
而**交互件的失效是静默的**——页面看起来完全正常，点上去没反应。这一类
只有真浏览器里跑一遍才抓得住：

  · `dispatchEvent` 绕过命中测试，测不出「JS 后加的 <text> 盖住 <circle>」
  · 无头模式没 resize 时 `innerWidth = 0`，所有 `getBoundingClientRect()`
    返回 0，会让人误判「图全挂了」

五组判据：
  1. 横向溢出：桌面 1280 与移动 390 各测一次
  2. 板书图真的解码了（naturalWidth > 0）
  3. SVG 文字不越出 svg 边界（用**屏幕坐标**，别用 getBBox + CTM）
  4. 交互 Demo 真操作一遍，比对文案（这是本脚本存在的主要理由）
  5. 没有元素「自己」撑破视口（滚动容器内部不算）
  6. 图件里「有自己底色」的容器，字/底对比度够不够（v13 新增）
  7. 板书图点得开、放得大、关得掉（v15.32 新增，注入件 `assets/zoom.html`）
  8. 图件内部在窄屏上的两类塌陷：子元素压出图框 / 字叠字（v15.33 新增，跟着
     `移动 390` 那一组跑；桌面版完全正常，只有 390 看得见）
  9. 图片解码**有上限**（v15.33）：`loading="lazy"` 的图不进视口就永不解码，
     `img.decode()` 于是永不 settle——没有超时的话整轮挂死（实测卡 25 分钟）

用法：
    python browser_check.py <url> [--html 算法七_10课堂笔记.html]

    # 自己起服务也行（iterate.py 已经把「起/收服务」做掉了，这里只负责测）
    python -m http.server 8765

Demo 的行为断言要按**本讲**的语义写，脚本提供 --demo 钩子文件：
    python browser_check.py <url> --demo .build/check/demos.py
该文件里定义 `CHECKS = [("名字", callable(page) -> (ok, 说明)), ...]`。
不传就只跑几何判据（1~3、5、8）与对比度（6），不需要本讲语义。

判据自己也要能反向测试（C2：没红过一次的判据不算验过）：
    python browser_check.py --selfcheck     # bench/geom 两份夹具：好页面判绿、坏页面变红
"""
import argparse
import os
import sys

try:                                   # Windows 控制台默认 GBK：print("✓") 会把整条判据带崩
    import _console; _console.utf8()    # noqa: E402 —— 见 _console.py 的说明
except ImportError:                    # 单独拷走某个脚本时退化为无操作
    pass

# v15：依赖自检与解释器透明升级。缺 playwright/pillow 时不再抛裸 traceback，
# 而是切到 doctor 记录过的解释器（见 _deps.py），切不过去就打印一条能粘的修法。
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

try:
    import _deps; _deps.ensure(need=('playwright',))
except SystemExit:
    raise
except Exception as _e:      # _deps 自己出问题时别把脚本一起带崩
    print('! _deps 自检异常：%s' % _e)

import _pagewait  # noqa: E402 —— 等图片解码/字体就位，**带超时**（v15.33）

# playwright 必须在 `_deps.ensure()` **之后**导入（v15.33）：
# `ensure()` 会 `os.execv` 换到装齐依赖的解释器，而顶部导入会在换之前就抛
# `ModuleNotFoundError`——那时医保还没生效。本讲实测：`rehearse --full`
# 用裸解释器起子进程调它，就是这么 0.08 s 失败在 import 上的。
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


FAILS = []
WARNS = []


# 对比度判据覆盖的容器：它们都有「自己的底色」，也是历史上真的出过
# 「整段字读不出」的地方（pitfalls A7 变量自引用 / A13 桥接成环 / A14 同名不同义，
# 三者都会让底色或字色退回初始值，一撞就是深底深字）。
# 不去扫页面上每个元素：绝大多数文字继承父级底色，扫了全是噪声。
CONTRAST_SELS = [
    'figure.dv .fx', 'figure.dv .dcell', 'figure.dv .opt', 'figure.dv pre',
    'figure.dv .dcard', 'figure.dv code', 'figure.dv .demomsg',
    'figure.dv .demosum', '.formula',
]


def contrast_check(page):
    """图件里「有自己底色」的容器，字与底的对比度够不够。

    这一条补的是 `verify.py` 够不着的一层：静态判据查的是**成因**
    （变量有没有定义、引用链成不成环），而**算出来的颜色**只有浏览器知道。
    A7 / A13 / A14 三个坑的共同症状都是「某个变量失效 → 底色或字色退回初始值」，
    所以这里直接查**结果**。

    两档，理由和 `make_disabled_report` 一样——机器分不清「设计如此」和「坏了」：
      < 2.0   判红：深底深字 / 浅底浅字，实测就是整段读不出来
      2.0~3.0 只提醒：小号标签用浅灰是合理设计，人看一眼再定
    WCAG AA 对大字号的要求是 3:1，所以 3.0 是提醒线的自然位置。
    """
    print('\n=== 图件对比度 ===')
    low = page.evaluate("""(sels) => {
      const parse = c => {
        const m = c && c.match(/rgba?\\(([^)]+)\\)/);
        if (!m) return null;
        const p = m[1].split(',').map(Number);
        return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1};
      };
      const lum = c => {
        const f = v => { v /= 255;
          return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
        return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
      };
      // v15.42：底色必须**按 alpha 合成**，不能「第一个 alpha>0.05 的就当实色」。
      // 误报实测（算法六第 12 讲 `strategy-game-demo`）：内联 <code> 的底色是
      // rgba(14,107,138,.09) —— 9% 的淡染，真实显示是白底上的浅青；
      // 旧写法把这个半透明值当实色拿去比，算出色差 1.37 判红。
      // 截图肉眼一看：字清清楚楚。同一个缺陷也解释了「同一条判据有时红有时绿」
      // 以外的另一种误报来源——判据报的数字和屏幕上看到的东西对不上。
      const bgOf = el => {
        const layers = [];
        for (let e = el; e; e = e.parentElement) {
          const c = parse(getComputedStyle(e).backgroundColor);
          if (c && c.a > 0) layers.push(c);
        }
        let bg = {r: 255, g: 255, b: 255, a: 1};   // 从白纸开始，由外向内叠加
        for (let i = layers.length - 1; i >= 0; i--) {
          const c = layers[i], a = c.a;
          bg = {r: c.r * a + bg.r * (1 - a),
                g: c.g * a + bg.g * (1 - a),
                b: c.b * a + bg.b * (1 - a), a: 1};
        }
        return bg;
      };
      const out = [];
      document.querySelectorAll(sels).forEach(el => {
        if (el.tagName === 'CODE' && el.closest('pre')) return;  // 交给 pre 那条
        if (!el.textContent.trim()) return;
        const r = el.getBoundingClientRect();
        if (r.width < 2 || r.height < 2) return;                 // 不可见
        const fg = parse(getComputedStyle(el).color);
        if (!fg) return;
        const bg = bgOf(el), L1 = lum(fg), L2 = lum(bg);
        const cr = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
        if (cr < 3) out.push([el.tagName.toLowerCase() + '.' +
                              (el.className || ''), Math.round(cr * 100) / 100]);
      });
      return out;
    }""", CONTRAST_SELS)
    hard = [x for x in low if x[1] < 2]
    soft = [x for x in low if x[1] >= 2]
    check(not hard, '字/底对比度 ≥ 2（深底深字会整段读不出）', str(hard[:4]))
    note(None if soft else True, '字/底对比度 ≥ 3（小标签浅灰可接受）',
         str(soft[:4]) if soft else '')


def camera_check(page):
    """板书放大：点得开、放得大、关得掉、关掉后页面复原。

    为什么要有这一条：注入丢了、事件绑在被图片盖住的节点上、某个浏览器上
    脚本抛错——三种失效**都不报错**，页面完全正常，只是点了没反应。
    与「交互件失效是静默的」同一族，只有真点一下才看得见。

    用真实坐标点击（`page.mouse`），不用 `dispatchEvent`：后者绕过命中测试，
    恰好测不出「有东西盖在上面」这类失效（本脚本开头那段说明的老坑）。
    """
    n = page.evaluate("() => document.querySelectorAll('img.board-img').length")
    if not n:
        note(None, '板书放大（本讲无板书图，跳过）', '')
        return
    print('\n=== 板书放大 ===')
    st = page.evaluate("""() => {
      const d = document.querySelector('details.board');
      const was = !!(d && d.open);
      if (d && !d.open) d.open = true;
      const im = document.querySelector('img.board-img');
      if (!im) return {none: true};
      im.scrollIntoView({block: 'center'});
      const r = im.getBoundingClientRect();
      return {x: r.left + r.width / 2, y: r.top + r.height / 2, was: was};
    }""")
    if st.get('none'):
        note(None, '板书放大（找不到 img.board-img）', '')
        return

    page.mouse.click(st['x'], st['y'])
    page.wait_for_timeout(120)
    opened = page.evaluate("""() => {
      const o = document.querySelector('.bz');
      const i = document.querySelector('.bz-img');
      return {on: !!o && o.hasAttribute('data-on'),
              img: !!i && i.naturalWidth > 0,
              ov: document.documentElement.style.overflow};
    }""")
    if not opened['on']:
        check(False, '板书图点得开（放大查看器）',
              '点上去没有反应——注入的 zoom.html 丢了，或事件没绑上')
        return
    check(opened['img'], '查看器里的图已解码', '' if opened['img'] else 'naturalWidth=0')
    note(opened['ov'] == 'hidden', '打开时锁住背景滚动', opened['ov'])

    # 双击放大：这一条同时证明「缩放中心跟着鼠标走」没写成「总是放大到左上角」
    v = page.evaluate("""() => {
      const r = document.querySelector('.bz-view').getBoundingClientRect();
      return {x: r.left + r.width * 0.3, y: r.top + r.height * 0.4};
    }""")
    page.mouse.dblclick(v['x'], v['y'])
    page.wait_for_timeout(120)
    tr = page.evaluate("() => document.querySelector('.bz-img').style.transform")
    import re as _re
    m = _re.search(r'scale\(([0-9.]+)\)', tr or '')
    sc = float(m.group(1)) if m else 1.0
    check(sc > 1.5, '双击能放大', 'scale=%.2f %s' % (sc, tr))

    page.keyboard.press('Escape')
    page.wait_for_timeout(120)
    closed = page.evaluate("""() => {
      const o = document.querySelector('.bz');
      return {on: !!o && o.hasAttribute('data-on'),
              ov: document.documentElement.style.overflow};
    }""")
    check(not closed['on'], 'Esc 关得掉', '')
    check(closed['ov'] == '', '关闭后页面滚动恢复', closed['ov'])

    # 复原：details 的展开状态是页面状态，别把后面的判据带偏
    if not st['was']:
        page.evaluate("""() => {
          const d = document.querySelector('details.board');
          if (d) d.open = false;
        }""")


def check(cond, msg, detail=''):
    print('  %-44s %s %s' % (msg, '✓' if cond else '✗', detail))
    if not cond:
        FAILS.append(msg)


def note(cond, msg, detail=''):
    """只提醒，不判红。用于「机器判断不了该不该这样」的场合。

    典型：Demo 有控件初始就是 disabled。可能合理（撤销栈空），
    也可能把教学点藏起来了（本讲栈 Demo 的空栈 POP）。
    用 `!` 而不是 `✓`，这样扫输出时不会被当成「已通过」漏掉。
    """
    if cond is None:
        print('  %-44s ! %s' % (msg, detail))
        WARNS.append(msg)
        return
    check(cond, msg, detail)


def geometry(page, label):
    print('\n=== %s ===' % label)
    ov = page.evaluate('document.documentElement.scrollWidth - innerWidth')
    check(ov <= 1, '横向溢出 ≤ 1', 'got %s' % ov)

    imgs = page.evaluate('''[...document.querySelectorAll('img.board-img')]
        .map(i => [i.naturalWidth, i.naturalHeight])''')
    if imgs:
        check(all(w > 0 and h > 0 for w, h in imgs),
              '板书图全部解码（naturalWidth > 0）', str(imgs))

    # 判据的参照物是**图件卡片**，不是 svg 自己的 viewBox（v15.25）：
    # 纪要的图按它自己的字体排，换成成品的字体栈后可能宽出几像素；`svg` 默认
    # `overflow:hidden` 会把那几个像素裁掉（真实讲次：转移式末尾的 `])` 没了）。
    # figure.css 已把 svg 设为 overflow:visible，卡片内边距能吸收这点溢出；
    # 真的伸到卡片外，才说明这张图排不下。
    bad = page.evaluate('''() => {
      const out = [];
      document.querySelectorAll('figure.dv').forEach((fig, k) => {
        const fr = fig.getBoundingClientRect();
        if (!fr.width) return;
        const svg = fig.querySelector('svg');
        if (!svg) return;
        [...svg.querySelectorAll('text')].forEach(t => {
          const r = t.getBoundingClientRect();
          if (!r.width) return;
          if (r.left < fr.left - .5 || r.right > fr.right + .5)
            out.push([k, t.textContent.trim().slice(0, 16)]);
        });
      });
      return out;
    }''')
    check(not bad, 'SVG 文字不越出图件', str(bad[:5]))

    # v15.42：这条判据一直在**误报**，实测抓到了。改动前后同一份产物：
    #   ✗ ['board-body', 'board-body', 'board-body']
    #   而把数值打出来是 right=361 / innerW=390 —— 根本没越界。
    # 原因是 evaluate 里 `filter()` 逐个读 rect 时，视口刚改过（1280 → 390）、
    # 布局还是脏的，前几次读取拿的是**旧布局**（1280 那套，right≈958），
    # 于是元素被判红；等 `.map()` 再读一次时布局已经重排完，数值变成 361——
    # 判据与被报的数值互相矛盾，人也无从判断。`--shot` 时会先截全页图，
    # 那一步顺手把布局冲干净了，所以同一条判据「有时绿有时红」（更坏）。
    # 现在先强制一次布局（读 body 的 rect），再一次性把 rect 快照进数组，
    # filter 与 map 用**同一份**数值：判红的那几个数字必须真的越界。
    wide = page.evaluate('''() => {
      const scrollable = e => {
        for (let p = e.parentElement; p; p = p.parentElement) {
          const ox = getComputedStyle(p).overflowX;
          if (ox === 'auto' || ox === 'scroll') return true;
        }
        return false;
      };
      document.body.getBoundingClientRect();          // 冲掉脏布局
      const snap = [...document.querySelectorAll('.page *')].map(e => {
        const r = e.getBoundingClientRect();
        return { e: e, right: r.right };
      });
      const vw = innerWidth;
      return snap
        .filter(x => x.right > vw + 1 && !scrollable(x.e))
        .slice(0, 6)
        .map(x => (((x.e.className && x.e.className.baseVal !== undefined
                     ? x.e.className.baseVal : x.e.className) || x.e.tagName)
                   + ' right=' + Math.round(x.right) + '/' + vw));
    }''')
    check(not wide, '无元素撑破视口（滚动容器内不计）', str(wide))

    # 图件**内部**在窄屏上的两类塌陷（v15.33）。
    #
    # 为什么不是 `fig_preview`：那个脚本固定 1280 视口（图件按桌面版式截图），
    # 而这两类缺陷**只在窄屏出现**。本讲实测（算法四第 10 讲，390px）：
    #   · 双指针图的两个 `.tp-row` 被 `@media(max-width:480px){.tp-lab{width:100%}}`
    #     压成竖排，头/骑士两串格子挤成一条，14 个格子压出图框 2~3px；
    #   · 选书图 5 张人卡里 `.ab button` 的 `A·书1` 文字互相压住（4 对）。
    # 两者都**页面不报错、verify 全绿、桌面版完全正常**——只有把视口切到 390
    # 才看得见，而人不会每讲都手切一次视口截图。所以放在几何判据里，跟着
    # `移动 390` 那一组自动跑。
    #
    # 参照物是**图件卡片**（与上面那条 SVG 判据同一个口径）：图框能吸收几像素，
    # 真的伸出卡片才会盖到正文上。
    #   · 跳过 svg 内部：矢量坐标系里 text 超出 viewBox 是图自己的设计问题，
    #     已由上面「SVG 文字不越出图件」单独管；
    #   · 跳过滚动容器里的元素：那是**故意**给的横向滚动条；
    #   · 跳过 inline / absolute：inline 探出父盒子是排版常态（实测假阳性大户），
    #     absolute 的角标（`DEMO` / 序号）本来就骑在边框上。
    spill = page.evaluate('''() => {
      const out = [];
      document.querySelectorAll('figure.dv').forEach(f => {
        const fr = f.getBoundingClientRect();
        if (!fr.width) return;
        let n = 0, worst = 0, who = '';
        f.querySelectorAll('*').forEach(e => {
          if (e.closest('svg')) return;
          const s = getComputedStyle(e);
          if (s.display === 'none' || s.display === 'inline' ||
              s.position === 'absolute') return;
          for (let p = e.parentElement; p && p !== f; p = p.parentElement) {
            const ox = getComputedStyle(p).overflowX;
            if (ox === 'auto' || ox === 'scroll') return;   // 故意可滚，不算
          }
          const r = e.getBoundingClientRect();
          if (r.width < 2 || r.height < 2) return;
          const dx = Math.max(fr.left - r.left, r.right - fr.right);
          if (dx > 1.5) { n++; if (dx > worst) { worst = dx;
            who = (e.className || e.tagName).toString().slice(0, 20); } }
        });
        if (n) out.push([f.getAttribute('data-visual-id') || '?', n,
                         Math.round(worst), who]);
      });
      return out;
    }''')
    check(not spill, '图件子元素不压出图框（窄屏塌陷）', str(spill[:4]))

    # 文字重叠：两个叶子文字节点用 **Range** 量（不是元素盒子——`<i>` 之类
    # 会被撑宽，盒子重叠而字形离得远，实测假阳性大户），交叠超过小的那个 40%
    # 才算「字叠字」。与 `fig_preview` 第 ② 条同一算法，只是那边跑桌面版。
    # 历史产物实测：16 份里 3 份在 390px 命中（`subtree-count-code` 的
    # 代码行与右对齐注释压在一起），桌面版 0 命中——确实只在窄屏发生。
    overl = page.evaluate('''() => {
      const out = [];
      document.querySelectorAll('figure.dv').forEach(f => {
        // 按**行**取矩形（`Range.getClientRects()` 每行一个），不是整段一个包围盒：
        // 一段折成两行的文字，包围盒会横跨两行、把右边那列的邻居「罩」进来——
        // 旧写法在 3/16 份历史产物上报了这种假阳性（本讲实测：`prime-exp-count`
        // 的「质因子 2，e=2」与右边式子，其实各在各的行里）。
        // 再丢掉 <8px 的碎片：那是上标 / 折行残留，不是一段字。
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
        let n = 0;
        for (let a = 0; a < rects.length; a++) {
          for (let b = a + 1; b < rects.length; b++) {
            if (rects[a][0] === rects[b][0]) continue;   // 同一段字的不同行
            const A = rects[a][1], B = rects[b][1];
            const w = Math.min(A.right, B.right) - Math.max(A.left, B.left);
            const h = Math.min(A.bottom, B.bottom) - Math.max(A.top, B.top);
            if (w > 3 && h > 3 &&
                (w * h) > 0.4 * Math.min(A.width * A.height, B.width * B.height)) n++;
          }
        }
        if (n) out.push([f.getAttribute('data-visual-id') || '?', n]);
      });
      return out;
    }''')
    check(not overl, '图件内文字不互相压住', str(overl[:4]))


SELFCHECK = [
    # (相对 bench 的路径, 期望退出码, 必须出现的判据名, 说明)
    ('geom/good.html', 0, [], '正常图件：一条都不该红'),
    ('geom/bad.html', 1, ['图件子元素不压出图框', '图件内文字不互相压住'],
     '子元素压出图框 + 字叠字'),
    # v15.42：这条判据曾被查出「一直在误报」（脏布局下的旧 rect），修完之后
    # 必须证明它**仍然会红**——否则「不再误报」就可能只是「再也不会报」。
    ('geom/wide.html', 1, ['无元素撑破视口'],
     '900px 容器在 390 视口下真撑破'),
    # 对比度这条同理：底色改成按 alpha 合成后，深底深字必须仍红；
    # good.html 里第二张图是误报现场（9% 淡染底），必须仍绿。
    ('contrast/bad.html', 1, ['字/底对比度'],
     '深底深字（对比度约 1.2）'),
    ('contrast/good.html', 0, [],
     '深底浅字 + 淡染底都该绿'),
]


def selfcheck():
    """反向测试判据自己：拿 `bench/geom/` 的两份夹具跑一遍。

    为什么必须有：这两条判据是「浏览器里算出来的几何」，**没法用静态用例覆盖**，
    而它们的历史教训正是「判据存在，但从来不对坏页面开火」（C2：
    校验器没红过一次，就不算验过）。反向用例要同时证明两件事：
      · 坏页面**必须红**，而且红的正是这两条（不是被别的判据顺带拦住）；
      · 好页面**必须绿**（否则判据只会误报，早晚被训练成视而不见）。
    """
    import subprocess
    bench = os.path.join(os.path.dirname(HERE), 'bench')
    bad = []
    for rel, want_rc, must, why in SELFCHECK:
        url = 'file://' + os.path.join(bench, rel)
        try:
            # 必须显式给 encoding：`text=True` 不给编码时按**本地码页**解码
            # （中文 Windows = GBK），而子进程已经 `_console.utf8()` 把 stdout
            # 改成 UTF-8 了——`✓`/`✗` 那几个字节 GBK 解不了，异常抛在
            # `subprocess` 的读线程里，`r.stdout` 变成 None，
            # 于是 must 里的判据名一个都匹配不上：**好判据被判成「没开火」**，
            # `rehearse.py --full` 在中文 Windows 上永远红（v15.42 实测）。
            r = subprocess.run([sys.executable, os.path.abspath(__file__), url],
                               capture_output=True, text=True, timeout=180,
                               encoding='utf-8', errors='replace')
        except subprocess.TimeoutExpired:
            # 超时本身就是一条判据：`_pagewait` 没超时上限时，一个懒加载图
            # 能把整个脚本挂死 25 分钟（v15.33 实测，真实产物）。
            print('  %-14s ✗  180 s 超时——有元素/图把判据挂死了' % rel)
            bad.append(rel)
            continue
        out = (r.stdout or '') + (r.stderr or '')
        ok_rc = (r.returncode == want_rc)
        missing = [m for m in must if m not in out]
        ok = ok_rc and not missing
        print('  %-14s %s  rc=%d（期望 %d）%s'
              % (rel, '✓' if ok else '✗', r.returncode, want_rc,
                 '' if not missing else '  缺判据：%s' % missing))
        if not ok:
            bad.append(rel)
            tail = '\n'.join(out.strip().splitlines()[-8:])
            print(tail)
    if bad:
        print('\n✗ 反向测试未通过：%s' % bad)
        return 1
    print('\n✓ 反向测试按预期：坏页面变红、好页面判绿')
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('url', nargs='?', default=None)
    ap.add_argument('--selfcheck', action='store_true',
                    help='反向测试判据自己（bench/geom 两份夹具），不需要 url')
    ap.add_argument('--demo', default=None,
                    help='定义本讲 Demo 行为断言的 .py（含 CHECKS 列表）')
    ap.add_argument('--shot', default=None,
                    help='顺手把桌面版全页截到这个路径（.png）。'
                         'screen_preview.py --from-shot 可以直接吃它，省掉第二次启动 chromium')
    a = ap.parse_args()
    if a.selfcheck:
        return selfcheck()
    if not a.url:
        sys.exit('缺少 url（或用 --selfcheck 反向测试判据自己）')

    with sync_playwright() as p:
        b = _launch(p)
        pg = b.new_page(viewport={'width': 1280, 'height': 900})

        # JS 运行时错误必须单独收：脚本一旦抛异常，**后面所有 Demo 都死了**，
        # 但页面看起来完全正常（HTML 在、样式在，只是点不动）。
        # 必须挂在 goto **之前**才能抓到加载期的错。
        # 本讲实测：把 POP 改回纪要原版后 if 判断没错，但 `$id('stk-pop')`
        # 若取不到就会抛 TypeError，这条判据能直接指出是哪一行。
        js_errors = []
        pg.on('pageerror', lambda e: js_errors.append(str(e)))
        def _on_console(m):
            # m.text 在本版 playwright 里是**属性**（Text 基类的 property），
            # 早先按方法调用会抓成「<bound method ...>」字符串——判据永远红，
            # 报的还不是真错误。两种形态都接。
            if m.type != 'error':
                return
            t = m.text
            if not isinstance(t, str):
                return
            loc = getattr(m, 'location', None) or {}
            if 'favicon' in (loc.get('url') or '') or 'favicon' in t:
                return          # 服务根没有 favicon.ico 是常态，不是页面缺陷
            js_errors.append('console: %s' % t)
        pg.on('console', _on_console)

        pg.goto(a.url, wait_until='load')
        # 别用固定 sleep 等「图解码 / 字体就位」：`load` 之后真正的条件就是
        # 这两件事完成。实测固定 400 ms 里 80% 是白等，而慢机器上 400 ms 又不够
        # （v12：改成等真实条件，判据更稳、还快 ~0.3 s）。
        #
        # v15.33：**必须有超时**。`loading="lazy"` 的图不进视口就永不解码，
        # `img.decode()` 于是永不 settle——整段 evaluate 挂死，脚本 25 分钟没输出
        # （真实产物：周日/0830算法四/12 的 8 张懒加载板书图）。_pagewait 里
        # 先把懒加载叫醒，再套 Promise.race。
        rd = _pagewait.wait_ready(pg)
        print('=== 0) JS 运行时 ===')
        check(not rd['timeout'], '图片解码完成（懒加载先叫醒，4 s 上限）',
              _pagewait.describe(rd))

        check(not js_errors, '无 JS 错误',
              '' if not js_errors else js_errors[:2])

        geometry(pg, '桌面 1280')
        # 对比度只测一次：它由配色决定，与视口宽度无关（深/浅主题各是一套
        # :root，这里测的是浏览器当前选中的那套）。
        contrast_check(pg)

        # 顺手截一张全页图：屏幕联系图本来要**再启动一次 chromium**才拿得到，
        # 而那一次要 1.3 s 启动 + 0.3 s 装载 + 0.3 s 等图片解码。
        # 这里页面已经加载好、图片已经解码，截一张只要 ~0.6 s。
        # 截图放在 Demo 之前：Demo 会往页面里写输出、还会 reload，
        # 截到「被点过」的页面就不好当版面检查的底图了。
        if a.shot:
            d = os.path.dirname(os.path.abspath(a.shot))
            if d:
                os.makedirs(d, exist_ok=True)
            _pagewait.wait_ready(pg)
            pg.screenshot(path=a.shot, full_page=True)
            print('  （顺带全页截图 → %s）' % a.shot)

        camera_check(pg)

        if a.demo:
            import importlib.util
            spec = importlib.util.spec_from_file_location('demos', a.demo)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            print('\n=== 交互 Demo ===')
            for name, fn in mod.CHECKS:
                try:
                    ok, detail = fn(pg)
                except Exception as ex:          # noqa: BLE001 —— 断言失败就当红
                    ok, detail = False, '%s: %s' % (type(ex).__name__, ex)
                # ok is None → 只提醒（见 note 的说明）
                note(ok, name, str(detail)[:70])

        # 移动端要重设 viewport 再测：390px 下表格常比视口宽 20px
        pg.set_viewport_size({'width': 390, 'height': 844})
        # 等两帧：viewport 改变后的重排/重绘完成即可，不需要固定 300 ms
        pg.evaluate('() => new Promise(r => requestAnimationFrame('
                    '() => requestAnimationFrame(r)))')
        geometry(pg, '移动 390')

        b.close()

    print('\n' + '=' * 50)
    for w in WARNS:
        print('! %s' % w)
    if FAILS:
        print('未通过 %d 项：%s' % (len(FAILS), FAILS))
        sys.exit(1)
    print('浏览器层全部通过 ✓'
          + ('（%d 项待人工判断）' % len(WARNS) if WARNS else ''))


if __name__ == '__main__':
    main()
