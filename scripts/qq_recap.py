#!/usr/bin/env python3
"""抓取微信输入法 AI 录音笔的分享页（r.qq.com/wetype/voicerecorder），保存成离线可看的 HTML 与 Markdown。

用法：
    python qq_recap.py "https://r.qq.com/wetype/voicerecorder?share_token=XXXX"
    python qq_recap.py XXXX                    # 只给 share_token
    python qq_recap.py URL -o "笔记/周日/1720算法七/10"

原理：分享页本身是空壳（Nuxt SSR 只渲染标题），正文由内部接口返回：
    GET https://r.qq.com/wetype/api/getVoiceRecorderResult?share_token=XXXX
    -> JSON {ok, status, version, coverUrl, createTimeMs, html}
其中 html 字段就是一份完整的、自包含的总结文档（含样式与交互脚本），
直接落盘即可离线打开；下面的 html2md() 再把它转成 Markdown。
"""
import argparse
import html as H
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

try:                                   # Windows 控制台默认 GBK：print("✓") 会把整条判据带崩
    import _console; _console.utf8()    # noqa: E402 —— 见 _console.py 的说明
except ImportError:                    # 单独拷走某个脚本时退化为无操作
    pass

API = 'https://r.qq.com/wetype/api/getVoiceRecorderResult?share_token='


def fetch(token: str, tries: int = 3, timeout: int = 30) -> dict:
    """取分享页的 JSON。**失败要能重试**：教室里网络抖一下不该让整轮白跑。

    v15.15：以前是一次 `urlopen`，失败就抛裸 traceback——人看到的是
    `URLError: <urlopen error [Errno 111]>`，既不知道是网络还是链接过期，
    也不知道该不该重跑。现在：4xx 直接说「链接失效」；网络错误重试 3 次（1.5 s / 3 s 退避）。

    `tries` / `timeout` 可调（v15.31）：`preflight.py` 只想知道「**现在**能不能取到」，
    用 `tries=1, timeout=8`——预检不该为一次尝等 30 秒，重试是真正抓纪要那一步的事。
    """
    req = urllib.request.Request(
        API + token,
        headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                          '(KHTML, like Gecko) Chrome/120.0 Safari/537.36',
            'Referer': 'https://r.qq.com/wetype/voicerecorder?share_token=' + token,
            'Accept': 'application/json, text/plain, */*',
        },
    )
    last = ''
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read().decode('utf-8')
            try:
                return json.loads(body)
            except ValueError:
                raise SystemExit(
                    '接口返回的不是 JSON（%d 字节），分享链接多半已失效：\n  %s'
                    % (len(body), body[:120].replace('\n', ' ')))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404):
                raise SystemExit('分享链接无效或已过期（HTTP %d）——重新复制 r.qq.com 的分享链接'
                                 % e.code)
            last = 'HTTP %d' % e.code
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = str(getattr(e, 'reason', e))
        if attempt < tries - 1:
            time.sleep(1.5 * (attempt + 1))
    raise SystemExit('抓取纪要失败（重试 %d 次）：%s\n'
                     '  ① 检查网络；② 链接可能过期；③ 也可以手动打开分享页，'
                     '把 HTML 存到 .recap/（bootstrap 会直接用）' % (tries, last))


def token_of(s: str) -> str:
    m = re.search(r'share_token=([A-Za-z0-9_\-]+)', s)
    return m.group(1) if m else s.strip()


LT, GT, AMP = '\x01', '\x02', '\x03'


def html2md(src: str) -> str:
    body = src[src.index('<body'):]
    for tag in ('script', 'style', 'template', 'svg'):
        body = re.sub(r'(?is)<%s.*?</%s>' % (tag, tag), '', body)
    body = body.replace('&lt;', LT).replace('&gt;', GT).replace('&amp;', AMP)

    def inline(s):
        for pat, rep in (
            (r'<span class="k">(.*?)</span>', r'\1'),
            (r'<span class="c">(.*?)</span>', r'\1'),
            (r'<span class="term">(.*?)</span>', r'`\1` '),
            (r'<span class="hl">(.*?)</span>', r'**\1**'),
            (r'<b>(.*?)</b>', r'**\1**'),
            (r'<i class="cx">(.*?)</i>', r'~~\1~~'),
            (r'<i>(.*?)</i>', r'*\1*'),
            (r'<code>(.*?)</code>', r'`\1`'),
            (r'<sub>(.*?)</sub>', r'\1'),
        ):
            s = re.sub(r'(?is)' + pat, rep, s)
        s = re.sub(r'(?is)<sup>(.*?)</sup>',
                   lambda m: '^' + (m.group(1) if len(m.group(1)) == 1 else '(' + m.group(1) + ')'), s)
        s = re.sub(r'(?is)<[^>]+>', '', s)
        return re.sub(r'[ \t]+', ' ', H.unescape(s)).strip()

    codes = []

    def code_block(m):
        codes.append(H.unescape(re.sub(r'(?is)<[^>]+>', '', m.group(1))).replace(LT, '<').replace(GT, '>').replace(AMP, '&').rstrip('\n'))
        return '\n@@CODE%d@@\n' % (len(codes) - 1)
    body = re.sub(r'(?is)<pre class="code"><code>(.*?)</code></pre>', code_block, body)

    def table(m):
        grid = []
        for r in re.findall(r'(?is)<tr.*?>(.*?)</tr>', m.group(1)):
            cells = []
            for attrs, content in re.findall(r'(?is)<t[hd]([^>]*)>(.*?)</t[hd]>', r):
                cells.append(inline(content))
                span = re.search(r'colspan="(\d+)"', attrs)
                cells += [''] * (int(span.group(1)) - 1 if span else 0)
            grid.append(cells)
        width = max(len(r) for r in grid)
        out = []
        for i, cells in enumerate(grid):
            out.append('| ' + ' | '.join(cells + [''] * (width - len(cells))) + ' |')
            if i == 0:
                out.append('|' + '|'.join([' --- '] * width) + '|')
        return '\n' + '\n'.join(out) + '\n'
    body = re.sub(r'(?is)<table.*?>(.*?)</table>', table, body)

    def exgrid(m):
        cells = re.findall(r'(?is)<button[^>]*><span class="e">(.*?)</span><span class="v">(.*?)</span>', m.group(0))
        if not cells:
            return '\n'
        return '\n| 表达式 | 结果 |\n| --- | --- |\n' + '\n'.join('| %s | %s |' % (inline(a), inline(b)) for a, b in cells) + '\n'
    body = re.sub(r'(?is)<div class="ex-grid".*?</div>', exgrid, body)
    body = re.sub(r'(?is)<div class="ex-detail".*?</div>', '', body)
    body = re.sub(r'(?is)<div class="ex-total">(.*?)</div>', lambda m: '\n' + inline(m.group(1)) + '\n', body)
    body = re.sub(r'(?is)<div class="cancel-sum">(.*?)</div>', lambda m: '\n\n**合计：**' + inline(m.group(1)) + '\n', body)
    body = re.sub(r'(?is)<div class="terms">(.*?)</div>', lambda m: '\n' + inline(m.group(1)) + '\n', body)

    def flow(m):
        nodes = re.findall(r'(?is)<div class="fnode[^"]*"><b>(.*?)</b><span>(.*?)</span>', m.group(0))
        return '\n' + '\n'.join('%d. **%s** — %s' % (i + 1, inline(b), inline(s)) for i, (b, s) in enumerate(nodes)) + '\n'
    body = re.sub(r'(?is)<div class="flow">.*?(?=<figcaption|</figure)', flow, body)

    def kv(classes, join=' — '):
        pat = r'(?is)<div class="(?:%s)">\s*<b>(.*?)</b>\s*<span>(.*?)</span>' % classes
        return lambda m: '\n- **%s**%s%s' % (inline(m.group(1)), join, inline(m.group(2)))

    body = re.sub(r'(?is)<div class="model">\s*<b>(.*?)</b><span>(.*?)</span>', kv('model'), body)
    body = re.sub(r'(?is)<div class="gseg[^"]*">\s*<b>(.*?)</b>\s*<span>(.*?)</span>', kv('gseg', ' → '), body)
    body = re.sub(r'(?is)<div class="czn">\s*<b>(.*?)</b>\s*<span>(.*?)</span>', kv('czn'), body)
    body = re.sub(r'(?is)<span class="cpar">(.*?)</span>', '', body)
    body = re.sub(r'(?is)<div class="cstep">\s*<span class="snum">(\d+)</span>\s*<div>\s*<b>(.*?)</b>\s*(?:<p>(.*?)</p>)?',
                  lambda m: '\n%s. **%s** — %s' % (m.group(1), inline(m.group(2)), inline(m.group(3) or '')), body)
    body = re.sub(r'(?is)<div class="crow2[^"]*">\s*<div class="cond">(.*?)</div>\s*<span class="method">(.*?)</span>\s*</div>',
                  lambda m: '\n- %s → **%s**' % (inline(m.group(1)), inline(m.group(2))), body)
    body = re.sub(r'(?is)<div class="prow">\s*<span class="plabel">(.*?)</span>(.*?)</div>',
                  lambda m: '\n- **%s**：%s' % (inline(m.group(1)), inline(m.group(2))), body)

    def crow(m):
        inner = m.group(2)
        exprs = [inline(x) for x in re.findall(r'(?is)<span class="cexpr">(.*?)</span>', inner)]
        tags = [inline(x) for x in re.findall(r'(?is)<span class="ctag">(.*?)</span>', inner)]
        return '\n- ' + ' ／ '.join(exprs) + ('　→ ' + ' '.join(tags) if tags else '')
    body = re.sub(r'(?is)<div class="crow([^"]*)">(.*?)</div>', crow, body)

    body = re.sub(r'(?is)<h1>(.*?)</h1>', lambda m: '\n# ' + inline(m.group(1)) + '\n\n', body)
    body = re.sub(r'(?is)<h2>(.*?)</h2>', lambda m: '\n## ' + inline(m.group(1)) + '\n\n', body)
    body = re.sub(r'(?is)<h3>(.*?)</h3>', lambda m: '\n### ' + inline(m.group(1)) + '\n\n', body)
    body = re.sub(r'(?is)<span class="pnum">(.*?)</span>', lambda m: '\n@@' + inline(m.group(1)) + '@@\n', body)
    body = re.sub(r'(?is)<div class="eyebrow">(.*?)</div>', lambda m: '\n' + inline(m.group(1)) + '\n\n', body)

    for cls, fmt in (('formula', '> %s'), ('feature', '> %s'), ('insight', '> %s')):
        body = re.sub(r'(?is)<div class="%s">(.*?)</div>' % cls, lambda m: '\n' + fmt % inline(m.group(1)) + '\n\n', body)
    body = re.sub(r'(?is)<div class="flabel">(.*?)</div>', lambda m: '\n**' + inline(m.group(1)) + '**\n\n', body)
    body = re.sub(r'(?is)<figcaption[^>]*>(.*?)</figcaption>', lambda m: '\n*' + inline(m.group(1)) + '*\n', body)
    body = re.sub(r'(?is)<p class="[a-z\-]+">(.*?)</p>', lambda m: '\n' + inline(m.group(1)) + '\n\n', body)
    body = re.sub(r'(?is)<p>(.*?)</p>', lambda m: '\n' + inline(m.group(1)) + '\n\n', body)
    body = re.sub(r'(?is)<li>(.*?)</li>', lambda m: '\n- ' + inline(m.group(1)), body)
    body = re.sub(r'(?is)</div>|</section>|</figure>|</header>|</ul>', '\n', body)
    body = re.sub(r'(?is)<div[^>]*>|<span[^>]*>|</span>|<[^>]+>', '', body)
    body = H.unescape(body).replace(LT, '<').replace(GT, '>').replace(AMP, '&')

    res, blank = [], 0
    for line in (l.strip() for l in body.split('\n')):
        if not line:
            blank += 1
            continue
        if blank and res:
            res.append('')
        blank = 0
        res.append(line)
    md = re.sub(r'\n{3,}', '\n\n', '\n'.join(res))

    for i, code in enumerate(codes):
        md = md.replace('@@CODE%d@@' % i, '```cpp\n' + code + '\n```')
    md = re.sub(r'@@(PART \d+)@@\s*\n+#+\s*(.+)', r'## \1 · \2', md)
    md = re.sub(r'@@(?!PART \d+@@)([^@\n]+)@@\s*\n+#+\s*(.+)', r'## \1 · \2', md)
    md = re.sub(r'@@[^@\n]*@@\s*\n*', '', md)
    return re.sub(r'\n{3,}', '\n\n', md).strip() + '\n'


def safe(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', '_', name).strip() or 'recap'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('target', help='分享链接或 share_token')
    ap.add_argument('-o', '--outdir', default='.', help='输出目录')
    ap.add_argument('--name', default='', help='文件名（默认用标题）')
    args = ap.parse_args()

    token = token_of(args.target)
    data = fetch(token)
    if not data.get('ok'):
        sys.exit('接口返回失败：%s' % data)
    if not data.get('html'):
        sys.exit('没有正文（status=%s resultStatus=%s），可能还在生成或已被删除'
                 % (data.get('status'), data.get('resultStatus')))

    html = data['html']
    title = re.search(r'<title>(.*?)</title>', html, re.S)
    title = H.unescape(title.group(1)).strip() if title else '录音总结'
    name = safe(args.name or title)

    os.makedirs(args.outdir, exist_ok=True)
    html_path = os.path.join(args.outdir, name + '.html')
    md_path = os.path.join(args.outdir, name + '.md')
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html)
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write(html2md(html))

    print('标题：%s' % title)
    print('状态：%s  版本：%s  创建：%s' % (data.get('status'), data.get('version'), data.get('createTimeMs')))
    print('HTML：%s (%d 字节)' % (html_path, len(html.encode('utf-8'))))
    print('MD  ：%s' % md_path)


if __name__ == '__main__':
    main()
