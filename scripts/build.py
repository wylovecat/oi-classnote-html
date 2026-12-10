#!/usr/bin/env python3
"""组装自包含 HTML 课堂笔记：模板 + 分段 + 内联资源。

由 build.json 驱动。与 v1 的差别（都是实战踩出来的）：

1. **图片清单以 typ 为真源**（v1 手工维护 images 字典，漏过一张 -p2.png，
   而那恰好是数据范围约束「c_i ≤ 10^9、可能有重边」——不是装饰，是题面）。
   现在 build 会解析 typ 里所有「启用」的 #image，逐个检查是否被某个占位符
   消费；漏一张就报错退出，不再静默少图。

2. **代码同样以 typ 为真源**，按 `oiAssist:note:code:<题号>` 标记取；
   build.json 的 `codes` 可省略（省略即取全部），拿不到标记才退回索引。

3. **产物命名沿用仓库惯例** `算法X_NN课堂笔记.html`，不再自造
   「第12讲 XX_课堂笔记.html」。out 留空时自动推导。

用法：
    python build.py [--config build.json] [--build-dir .build] [--allow-missing-images]
"""
import argparse
import base64
import hashlib
import html
import io
import json
import os
import re
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cpp_highlight  # noqa: E402
import typ_skeleton  # noqa: E402

try:                                   # Windows 控制台默认 GBK：print("✓") 会把整条判据带崩
    import _console; _console.utf8()    # noqa: E402 —— 见 _console.py 的说明
except ImportError:                    # 单独拷走某个脚本时退化为无操作
    pass

# v15：依赖自检与解释器透明升级。缺 playwright/pillow 时不再抛裸 traceback，
# 而是切到 doctor 记录过的解释器（见 _deps.py），切不过去就打印一条能粘的修法。
try:
    import _deps; _deps.ensure(need=('PIL',))
except SystemExit:
    raise
except Exception as _e:      # _deps 自己出问题时别把脚本一起带崩
    print('! _deps 自检异常：%s' % _e)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.getcwd()          # 课次目录：由 --root 覆盖


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def cpp_code(text, lang='cpp'):
    """带行号的 C++ 代码块；超过 28 行标记 .long，打印时允许跨页。"""
    lines = text.rstrip('\n').split('\n')
    rows = []
    for i, line in enumerate(lines, 1):
        rows.append('<span class="cl"><span class="ln">%d</span>'
                    '<span class="ct">%s</span></span>'
                    % (i, cpp_highlight.highlight(line)))
    cls = 'code-wrap long' if len(lines) > 28 else 'code-wrap'
    return ('<div class="%s"><div class="code-bar">'
            '<span class="code-lang">%s</span>'
            '<button class="copy-btn" type="button">复制</button></div>'
            '<pre class="code"><code>%s</code></pre></div>'
            % (cls, lang, ''.join(rows)))


def img_tag(path, alt, max_w=1080, quality=86, cache_dir=None):
    """压缩并内联为 data URI。

    两个坑：

    1. 不写 loading="lazy"：板书图在 <details> 折叠区里，lazy 永远不会解码，
       打印时整块空白。
    2. **必须先垫白再转 RGB**：板书导出（xopp / 白板工具）常带透明通道，
       `Image.open(p).convert('RGB')` 会把透明处压成纯黑，整张板书变黑板。
       实测 5 张里 4 张是 RGBA，只有 RGB 的那张看起来「正常」——
    所以这个 bug 很容易被当成「某几张图坏了」而不是代码问题。

    v12：结果按「源文件 + 修改时间 + 尺寸 + 质量」落盘缓存。
    7 张 1240×1754 的板书重编码一次约 0.3 s（LANCZOS 缩放 + JPEG 编码），
    而改文案时**图根本没变**——`iterate --fast` 每轮都白付这笔钱。
    缓存键带 `st_mtime_ns`，图一改就自动失效，不会留旧图。
    """
    st = None
    if cache_dir:
        try:
            st = os.stat(path)
            key = hashlib.sha1(
                ('%s|%d|%d|%d|%d' % (os.path.abspath(path), st.st_mtime_ns,
                                     st.st_size, max_w, quality)).encode('utf-8')
            ).hexdigest()
            cf = os.path.join(cache_dir, key + '.jpg')
            if os.path.exists(cf):
                b64 = base64.b64encode(open(cf, 'rb').read()).decode('ascii')
                return ('<img class="board-img" src="data:image/jpeg;base64,%s"'
                        ' alt="%s">' % (b64, html.escape(alt, quote=True)))
        except OSError:
            pass
    im = Image.open(path)
    if im.mode in ('RGBA', 'LA', 'P'):
        im = im.convert('RGBA')
        bg = Image.new('RGB', im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1])
        im = bg
    else:
        im = im.convert('RGB')
    if im.width > max_w:
        im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=quality, optimize=True, progressive=True)
    raw = buf.getvalue()
    if cache_dir and st is not None:
        try:
            os.makedirs(cache_dir, exist_ok=True)
            tmp = os.path.join(cache_dir, key + '.tmp')
            with open(tmp, 'wb') as f:
                f.write(raw)
            os.replace(tmp, os.path.join(cache_dir, key + '.jpg'))
        except OSError:
            pass
    b64 = base64.b64encode(raw).decode('ascii')
    return ('<img class="board-img" src="data:image/jpeg;base64,%s" alt="%s">'
            % (b64, html.escape(alt, quote=True)))


def guess_out(cfg, info, build_dir):
    """按仓库惯例推导产物名：算法五_12课堂笔记.html

    讲次必须来自**纯数字**的目录名。以前用 `re.search(r'(\\d+)')`，
    `regression3` 这种目录会被读成第 3 讲，产物名变成 `算法六_03课堂笔记`——
    文件名错了不会影响页面，但会让人拿着错文件去交付。
    """
    if cfg.get('out'):
        return cfg['out']
    course = info.get('course') or ''
    lesson = os.path.basename(os.path.dirname(build_dir))
    if course and lesson.isdigit():
        return '%s_%02d课堂笔记.html' % (course, int(lesson))
    return '课堂笔记_合并版.html'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', default='build.json')
    ap.add_argument('--build-dir', default='.build')
    ap.add_argument('--root', default=None,
                    help='课次目录（含 课堂笔记.typ 与 img/），默认当前目录')
    ap.add_argument('--allow-missing-images', action='store_true',
                    help='typ 里有图未被占位符消费时不报错（仅调试用）')
    a = ap.parse_args()

    global ROOT
    if a.root:
        ROOT = os.path.abspath(a.root)

    bdir = os.path.join(ROOT, a.build_dir)
    cfg = json.loads(read(os.path.join(bdir, a.config)))
    typ = read(os.path.join(ROOT, cfg['typ']))
    info = typ_skeleton.parse(typ)

    # ---- 1) 代码：优先按 oiAssist 标记取，退回索引 ----
    blocks = re.findall(r'```cpp\n(.*?)```', typ, re.S)
    # codes 可以完全省略：给了就按它取，没给就取 typ 里所有 oiAssist 代码。
    # v2 的写法是「cfg 的键 ⊆ typ 的键」才取，于是 build.json 一旦不写 codes
    # 就静默得到空字典，三块代码全留在页面上变成未替换占位符。
    wanted = list(cfg.get('codes', {})) or list(info['codes'])
    code_src = {k: info['codes'][k] for k in wanted if k in info['codes']}
    if not code_src:
        idx = cfg.get('codes', {})
        assert len(blocks) >= (max(idx.values()) + 1 if idx else 0), \
            'typ 里只有 %d 段代码，配置要求更多。先核对再继续。' % len(blocks)
        code_src = {k: blocks[i] for k, i in idx.items()}

    page = ''.join(read(os.path.join(bdir, p)) for p in cfg['parts'])
    page = page.replace('/*__CSS__*/',
                        '\n'.join(read(os.path.join(bdir, f)) for f in cfg['css']))
    page = page.replace('/*__JS__*/', read(os.path.join(bdir, cfg['js'])))

    # ---- 0a) 板书限高：本讲唯一需要逐讲调的排版参数 ----
    # 为什么要参数化：它同时影响两件相互拉扯的事——限得越小，一张图占页高
    # 越少、页数越紧，但板书上的字也越糊；限得越大越清晰，可单图块
    # （break-inside:avoid）放不下就整块下推，前一页变成半空页。
    #
    # 实测（同一份内容，算法七第 10 讲，6 张 1240×1754 竖版）：
    #   160mm（公共默认）→ 24 页，第 10、14 页半空（43% / 34%）
    #   150mm            → 22 页，无半空页            ← 取这个
    #   132mm            → 图片占比合格，但板书正文读不清
    #
    # 以前这件事靠各讲手写一份 print-lesson.css 覆盖，结果每讲都要重新
    # 发现一遍规律；现在写进 build.json 的 `board_h`。
    board_h = cfg.get('board_h')
    if board_h:
        # 板书限高是**打印专用**的旋钮。v8 起交付物是 HTML、print.css 默认
        # 不加载，此时再注入这条 @media print 规则既没用、又会让人误以为
        # 打印链路还活着。所以先确认 print.css 在 css 列表里。
        if 'print.css' not in cfg.get('css', []):
            print('提示：build.json 写了 board_h=%s，但 css 里没有 print.css'
                  '（交付物是 HTML，无需打印限高）——已忽略' % board_h)
        else:
            print('板书限高：%s（覆盖 print.css 的 160mm）' % board_h)
            page = page.replace(
                '</style>',
                '@media print{.board-img{max-height:%s !important}}\n</style>'
                % board_h, 1)

    # ---- 0b) 板书放大：注入 assets/zoom.html（每讲都带，不设开关）----
    # 为什么在 build 里注入、而不是让每讲抄一份：它是**公共件**，与图件 CSS 一样
    # 每讲都要、又每讲都相同。抄进模板的后果是「历史讲次没有、新讲次才有」，
    # 而学生打开的是历史产物。注入到 `</body>` 之前还顺带解决了层叠顺序——
    # 它只用自己那套 `.bz*` 类，放在最后不会和 lesson.css 抢优先级。
    if '</body>' in page:
        zoom_src = os.path.join(os.path.dirname(HERE), 'assets', 'zoom.html')
        # 取**最后**一个 `</body>`：正文里万一出现这个字面量（讲 HTML 的课、
        # 或某段代码示例），`replace(..., 1)` 会把查看器塞进正文中间，
        # 页面看起来仍然正常，只是查看器被包在段落里。
        head, _, tail = page.rpartition('</body>')
        page = head + read(zoom_src).rstrip('\n') + '\n</body>' + tail

    # ---- 0) 骨架：首屏 / meta / 目录由 shell 段生成 ----
    # 这三块的文字每讲都不同，结构却完全一样；手抄最容易出「TOC 锚点拼错」
    # 与「标题还留着上一讲」。目录直接由 typ 的题号表推，从根上不会错。
    if cfg.get('shell') and '<!--__SHELL__-->' in page:
        import gen_shell
        frag, _c, _t, _tp = gen_shell.build_shell(cfg, info)
        page = page.replace('<!--__SHELL__-->', frag.rstrip('\n'))
        # <title> 与 description 也从同一处真相生成
        page = page.replace('<!--__TITLE__-->',
                            '%s · 课堂笔记（%s）' % (info.get('title', ''), info.get('course', '')))
        if cfg['shell'].get('description'):
            page = page.replace('<!--__DESC__-->', cfg['shell']['description'])

    # ---- 2) SVG / Demo 结构 ----
    for key, vid in cfg.get('svg', {}).items():
        page = page.replace('<!--__%s__-->' % key,
                            read(os.path.join(bdir, 'svg', vid + '.html')))

    # ---- 2.5) 题面卡：gen_spec.py 的产物，按题号引用 ----
    # 占位符写 <!--__SPEC_A1295__-->，正文里就不用抄那 4 行 spec。
    # 卡里删掉「任务」行是允许的（它本来就该人写），但**不能整张缺**：
    # 缺了就在构建阶段报出来，而不是等 verify 说「信息不全」。
    spec_dir = os.path.join(bdir, cfg.get('spec_dir', 'spec'))
    # 「任务」行是题面卡里唯一**必须人写**的一行：生成器只能取描述的末句
    # 兜底，而末句常常是「输出格式」那类条件句（A1310 的末句就是
    # 「如果无法找到…则输出 -1」），读起来完全不是「这题让你做什么」。
    # 直接手改 .build/spec/ 会在下次生成时被覆盖，所以给一个 build.json
    # 里的覆盖入口：`spec_task: {"A1310": "一句话的任务概括"}`。
    spec_task = cfg.get('spec_task') or {}
    spec_used, spec_missing = [], []
    for q, _, _ in info['questions']:
        ph = '<!--__SPEC_%s__-->' % q
        if ph not in page:
            continue
        fp = os.path.join(spec_dir, q + '.spec.html')
        if not os.path.exists(fp):
            spec_missing.append(q)
            continue
        card = read(fp).rstrip('\n')
        if q in spec_task:
            card = re.sub(
                r'(<span class="spec-k">任务</span><span class="spec-v">).*?(</span>)',
                lambda m: m.group(1) + spec_task[q] + m.group(2),
                card, count=1, flags=re.S)
        page = page.replace(ph, card)
        spec_used.append(q)
    if spec_missing:
        sys.exit('页面引用了题面卡，但 %s 里没有：%s\n'
                 '→ 先跑 gen_spec.py，或把占位符换成手写卡片。'
                 % (spec_dir, spec_missing))


    # ---- 3) 代码块：按 key 长度倒序，避免 CODE_A0687 吃掉 CODE_A0687P2 ----
    for k in sorted(code_src, key=len, reverse=True):
        page = page.replace('<!--__CODE_%s__-->' % k, cpp_code(code_src[k]))
    for k, v in cfg.get('snippets', {}).items():
        page = page.replace('<!--__%s__-->' % k, cpp_code(v))

    # ---- 4) 图片：先查漏，再替换 ----
    img_dir = os.path.join(ROOT, cfg.get('img_dir', 'img'))
    alts = cfg.get('alts', {})
    images = cfg.get('images', {})

    used = set(images.values())
    missing = [p for p in typ_skeleton.all_images(info)
               if os.path.basename(p) not in used]
    if missing:
        msg = ('typ 里有 %d 张板书图没有被任何占位符引用（会被静默丢弃）：\n  %s\n'
               '→ 在 build.json 的 images 里补上，或确认它们是备用图。'
               % (len(missing), '\n  '.join(missing)))
        if a.allow_missing_images:
            print('警告：' + msg)
        else:
            sys.exit(msg)

    absent = [n for n in images.values() if not os.path.exists(os.path.join(img_dir, n))]
    if absent:
        sys.exit('build.json 引用了不存在的图片：%s' % absent)

    for key, name in images.items():
        page = page.replace(
            '<!--__%s__-->' % key,
            img_tag(os.path.join(img_dir, name), alts.get(key, name),
            cache_dir=os.path.join(bdir, '.cache', 'img')))

    # ---- 5) 兜底 ----
    left = re.findall(r'<!--__[A-Z0-9_]+__-->', page)
    if left:
        sys.exit('未替换的占位符：%s' % sorted(set(left)))
    if cfg.get('shell'):
        # 骨架启用时，标题必须已经从 typ 生成过，不能还留着手写的旧标题
        if '<title>' in page and '<!--__TITLE__-->' in page:
            sys.exit('页面里的 <!--__TITLE__--> 没被替换：shell 段缺 title？')

    out = os.path.join(ROOT, guess_out(cfg, info, bdir))
    with open(out, 'w', encoding='utf-8') as f:
        f.write(page)

    print('生成：%s' % out)
    print('大小：%.2f MB' % (os.path.getsize(out) / 1024 / 1024))
    print('代码块：%d 段（来自 typ）' % len(code_src))
    if spec_used:
        print('题面卡：%d 张（来自 %s）' % (len(spec_used), spec_dir))
    enabled_n = len(typ_skeleton.all_images(info))
    print('板书图：内联 %d 张（typ 启用 %d 张，全部已引用）'
          % (len(images), enabled_n))
    if len(images) > enabled_n:
        print('        其中 %d 张来自 typ 里被 // 注释掉的行（见下）'
              % (len(images) - enabled_n))

    # 被注释掉的 #image 不进板书清单，但常常是「数据范围补充」这类题面信息。
    # 只提示、不代用户决定：要么在 build.json 里补占位符，要么确认是有意隐藏。
    for path, where in info.get('disabled_images', []):
        base = os.path.basename(path)
        if base in used:
            print('提示：%s 在 typ 里被注释掉了，但 build.json 引用了它（已内联）' % base)
        else:
            print('提示：%s 在 typ 里被注释掉，未内联 —— 确认它不是数据范围补充 [%s]'
                  % (base, where))

    # typst 的粗体是单星 *…*。写成 **…** 只会得到一个空 strong 区段，
    # 编译器只给 `warning: no text within stars`，加粗静默丢失。
    # 这是「回写 typ 时最容易踩且最难发现」的一条（HTML 侧完全看不出来）。
    bad = []
    in_code = False
    for i, ln in enumerate(typ.split('\n'), 1):
        if ln.strip() == '```cpp':
            in_code = True
            continue
        if in_code and ln.strip() == '```':
            in_code = False
            continue
        # Typst 的 `//` 注释不参与渲染：文件头「使用说明」里就有
        # 「标记**之间**会被覆盖」这样的说明文字，不跳过会每讲都报假警报。
        if not in_code and not ln.lstrip().startswith('//') and '**' in ln:
            bad.append(i)
    if bad:
        print('提示：typ 第 %s 行用了 ** 双星粗体 —— Typst 的粗体是单星 *…*，'
              '** 会静默丢失加粗（只报 warning: no text within stars）'
              % bad[:8])


if __name__ == '__main__':
    main()
