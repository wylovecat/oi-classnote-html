#!/usr/bin/env python3
"""一条命令生成 `.build/` 的**机械骨架**，人只写讲解。

## 解决什么

算法四第 11 讲实测：手写产物约 61 KB，其中

| 部分 | 字节 | 性质 |
| --- | --- | --- |
| `base/extra/print.css` | 38.7 KB | 跨讲复用，复制即可 |
| `figure.css` | 30.7 KB | `gen_figure_css.py` 生成 |
| `build.json` | 5.9 KB | **配置，可推**（图/代码/题面卡的键全由 typ 决定） |
| `app.js` | 9.4 KB | **从纪要脚本抄**，只删一段 |
| 5 个 HTML 分段 | 22.3 KB | 其中**机械骨架 73%**，讲解正文只占 27% |
| `lesson.css` | 2.3 KB | 大部分讲次为空 |

也就是说「从零写到能构建」这一小时里，**只有约 6 KB 是真正需要人想的**。
本脚本把那 73% 一次生成完，留下的每一处都是显式 `TODO`。

## 产物

```
.build/build.json        图/代码/题面卡的键全部按 typ 推好
.build/template.html     head + shell + PART 1
.build/part2.html …      其余 PART，一 PART 一个文件
.build/app.js            纪要脚本（自动删掉「给 pre.code 重新着色」那段）
.build/lesson.css        .todo 高亮 + 本讲修正的位置
.build/base.css 等       从 assets 复制
```

生成完**立刻能构建**（`iterate.py --fast`），只是页面上到处是黄色 TODO。

## TODO 是可见的、可数的

标记统一写成 `<p class="todo">TODO 题意：…</p>`：

- **可见**：`.todo` 有黄色底，联系图上一眼看出还剩多少没写；
- **可数**：`verify.py` 会报「残留 TODO N 处」，`iterate.py` 把它单独列出来。

比 `<!-- 注释 -->` 好在「人不会忘」，比留空好在「机器数得清」。

## 用法

```bash
python scripts/scaffold.py --root <课次目录>          # 生成
python scripts/scaffold.py --root . --force          # 覆盖已有
python scripts/scaffold.py --root . --dry-run        # 只看会写哪些文件
```

前置：`.recap/*.html`（抓过纪要）、`.build/svg/*.html`（`extract_figures.py`）、
`.build/spec/*.spec.html`（`gen_spec.py`）。缺哪个会明确说，并给出该跑的命令。
"""
import argparse
import glob
import html as htmllib
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import typ_skeleton  # noqa: E402
import gen_plan  # noqa: E402
import typst_html  # noqa: E402  —— v14：把 typ 的「思路分析」预填进题卡

try:                                   # Windows 控制台默认 GBK：print("✓") 会把整条判据带崩
    import _console; _console.utf8()    # noqa: E402 —— 见 _console.py 的说明
except ImportError:                    # 单独拷走某个脚本时退化为无操作
    pass

ASSETS = os.path.join(HERE, '..', 'assets')
# 跨讲复用的四份样式（figure.css 由 gen_figure_css.py 生成，不在这里）
COPY_CSS = ('base.css', 'extra.css', 'print.css')


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def write(p, s):
    os.makedirs(os.path.dirname(os.path.abspath(p)) or '.', exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        f.write(s)


def todo(kind, hint):
    """统一 TODO 标记。可见（.todo 有底色）、可数（verify 扫这个类名）。"""
    return '<p class="todo">TODO %s：%s</p>' % (kind, hint)


# ---------------- 素材收集 ----------------


def load_figures(svg_dir):
    """`.build/svg/*.html` → [{id, title, type, interactive}]，保持文档顺序不可得，
    就按文件名字典序（与 extract_figures 的落盘顺序一致，够用）。"""
    out = []
    for p in sorted(glob.glob(os.path.join(svg_dir, '*.html'))):
        s = read(p)
        vid = re.search(r'data-visual-id="([^"]+)"', s)
        if not vid:
            continue
        out.append({
            'id': vid.group(1),
            'title': (re.search(r'data-visual-title="([^"]*)"', s) or
                      re.match(r'', '')).group(1) if re.search(
                          r'data-visual-title="([^"]*)"', s) else vid.group(1),
            'type': (re.search(r'data-visual-type="([^"]*)"', s).group(1)
                     if re.search(r'data-visual-type="([^"]*)"', s) else ''),
            'interactive': bool(re.search(r'<(button|input)\b', s)),
            # v14：图注预填用——纪要把它写成「这张图想说明什么」
            'relation': ((re.search(r'data-visual-relation="([^"]*)"', s) or
                          re.match(r'()', '')).group(1)
                         if re.search(r'data-visual-relation="([^"]*)"', s) else ''),
        })
    return out


def assign_figures(figs, questions):
    """figure → 题号（或 None）。复用 gen_plan 的匹配逻辑，理由见那个文件。"""
    for f in figs:
        key = gen_plan.ROLE_PREFIX.sub('', f['id'])
        q, _n, sc = gen_plan.match_question(key + ' ' + f['title'], questions)
        q2, _n2, sc2 = gen_plan.match_question(f['title'], questions)
        if sc2 > sc:
            q, sc = q2, sc2
        # 分数太低就当没匹配上：宁可留给「图解」汇总区，也别硬塞进错题卡
        f['q'] = q if sc >= 2 else None
    return figs


# ---------------- app.js ----------------


def build_app_js(recap_html):
    """从纪要里抠脚本，并删掉「给所有 pre.code 重新着色」那一段。

    那一段在纪要里是对的（纪要的 pre.code 是纯文本），但成品里的 AC 代码块是
    `build.py` 生成的 `<span class="cl"><span class="ln">…` 结构，再过一遍字符串
    替换会把行号、着色、复制按钮依赖的 DOM 全打散——页面看着还行，复制按钮废了。
    这是「页面正常、功能静默失效」，只能从源头删。
    """
    scripts = re.findall(r'(?s)<script[^>]*>(.*?)</script>', recap_html)
    if not scripts:
        return None, '纪要里没有 <script>（这一讲可能没有交互 Demo）'
    js = max(scripts, key=len)
    # 去掉 pre.code 着色块：从 Array.prototype.forEach.call(document.querySelectorAll('pre.code')
    # 开始，到与之配对的 }); 结束
    pat = re.compile(
        r'/\*[^*]*pre\.code[^*]*\*/.*?\n\}\);\s*', re.S)
    js2, n = pat.subn('', js)
    if n == 0:
        # 换个锚点再试：没有注释包裹的写法
        pat = re.compile(r'Array\.prototype\.forEach\.call\(document\.querySelectorAll'
                         r"\('pre\.code'\).*?\n\}\);\s*", re.S)
        js2, n = pat.subn('', js)
    header = (
        '\n/* ===== 从录音纪要继承的交互脚本（scaffold.py 自动生成）=====\n'
        '   与纪要原脚本的唯一差别：删掉了末尾「给所有 pre.code 重新着色」那一段。\n'
        '   纪要里的 pre.code 是纯文本，这么做没问题；成品里的代码块是\n'
        '   `<span class="cl"><span class="ln">…` 结构，再走一遍字符串替换会把行号、\n'
        '   着色、复制按钮依赖的 DOM 打散——页面看着正常、复制按钮静默失效。 */\n')
    note = ('' if n else
            '\n/* 注意：没找到 pre.code 着色块（纪要这一版可能没有），原样保留。 */\n')
    return header + note + js2, None


# ---------------- HTML 生成 ----------------


def _norm_text(html_or_text):
    """比「题意是否重复」用：去标签、去空白与中文标点。"""
    t = re.sub(r'<[^>]+>', '', html_or_text or '')
    t = htmllib.unescape(t)
    return re.sub(r'[\s，。、；：·（）()【】"“”‘’\'.,;:]+', '', t)


def _same_meaning(a, b):
    """两句话是不是在说同一件事：互相包含，或字符级相似度 ≥ 0.85。

    用 `difflib` 而不是「完全相等」：题面卡的任务行来自班测原文，教师 typ 的
    「题意」是自己复述的，两者几乎不会逐字相同（本讲：`非负序列` vs
    `非负整数序列`），但显然是同一句。
    """
    import difflib
    na, nb = _norm_text(a), _norm_text(b)
    if not na or not nb:
        return False
    if na in nb or nb in na:
        return True
    return difflib.SequenceMatcher(None, na, nb).ratio() >= 0.85


def qhead(qid, qname, tag=None):
    """题头。`tag` 是那句「这题考什么」的短标签（v15.3 预填）。

    v15.3 之前永远是 `TODO 标签`：五道题五处手写，而纪要的小节标题里
    往往已经写着那句（`3.1越狱：正难为反`）。预填只取**直接命中题名**的
    小节标题，拿不准仍然留 TODO——标签写在卡片最显眼的位置，填错比空着显眼。
    """
    if tag:
        return ('    <div class="qhead">\n'
                '      <!-- prefill：qtag 取自纪要小节标题，按课堂语气改一眼 -->\n'
                '      <span class="qid">%s</span>\n'
                '      <h3 class="qtitle">%s</h3>\n'
                '      <span class="qtag">%s</span>\n'
                '    </div>\n' % (qid, htmllib.escape(qname), htmllib.escape(tag)))
    return ('    <div class="qhead">\n'
            '      <span class="qid">%s</span>\n'
            '      <h3 class="qtitle">%s</h3>\n'
            '      <span class="qtag">TODO 标签</span>\n'
            '    </div>\n' % (qid, htmllib.escape(qname)))


def img_details(img_keys, imgs_by_key):
    """一个 details.board 装这张题的全部板书图。"""
    body = '\n'.join('<!--__%s__-->' % k for k in img_keys)
    return ('\n    <details class="board">\n'
            '      <summary>课堂板书（点击展开）</summary>\n'
            '      <div class="board-body">\n%s\n      </div>\n'
            '    </details>\n' % body)


def question_card(qid, qname, figs, codes, img_keys, spec_ok, pre=None, tag=None,
                  warn_draft=None, spec_task=None, fig_notes=None):
    """一张题卡的完整骨架：题意 → 思路 → 图解 → 易错 → 代码 → 板书。

    `pre` 是 `typst_html.parse_lesson()` 里这道题的那一项（v14）：
    题型/思路/易错**直接从教师 typ 预填**，人只剩「核对 + 补课堂原话 + 搬图」。
    填不出内容的格子仍然留黄底 TODO——它比空白好，比错内容更好。
    """
    pre = pre or {}
    L = []
    L.append('\n  <section class="mod" id="%s">' % qid.lower())
    L.append(qhead(qid, qname, tag))
    purpose = pre.get('purpose')
    # 题面卡的「任务」行和 typ 的「题意」往往是同一句话（班测原文 vs 老师复述）。
    # 两段挨着出现时，页面上就是同一句写两遍；能判成同一句就只留题面卡那一行，
    # 并且**不再留一个「题意」TODO**——任务行已经把这句写了。
    merged = bool(purpose and spec_task and _same_meaning(purpose, spec_task))
    if merged:
        purpose = ''
    if purpose:
        L.append('    <!-- prefill：以下三段摘自 typ 的「思路分析」，交付前核对一遍 -->')
        L.append('    %s' % purpose)
    elif not (merged or spec_task):
        # 有题面卡时，「任务」行已经写清这题让你做什么；再留一个「题意 TODO」
        # 只会让人抄一遍题面（v15.20 真实讲次：A2031/A2032 没有「题意」小节）。
        L.append('    ' + todo('题意', '一句话说清这题让你做什么（1~2 句，别抄题面）'))
    if spec_ok:
        L.append('\n<!--__SPEC_%s__-->\n' % qid)
    else:
        L.append('\n    <div class="callout note"><span class="ico">缺题面卡</span>'
                 '<span>先跑 <code>gen_spec.py</code> 生成 <code>%s.spec.html</code>，'
                 '再把本行换成 <code>&lt;!--__SPEC_%s__--&gt;</code>。</span></div>\n'
                 % (qid, qid))

    # 思路：多数题是「怎么做 / 为什么对」两段
    if pre.get('body'):
        # typ 里这道题的第一个讲解小节**自带小标题**时，别再叠一层「思路分析」：
        # 页面上会连出两个 h4（`思路分析` 紧接 `旧解法：搜索逐位确定`），
        # 看着像两个同级小节套在一起（v15.30 实测算法四第 10 讲 5 张卡全中）。
        if not pre['body'].lstrip().startswith('<h4'):
            L.append('    <h4 class="sub">思路分析</h4>')
        L.append(pre['body'])
    else:
        L.append('    <h4 class="sub">TODO 思路小标题</h4>')
        L.append('    ' + todo('思路', '写进 typ 这道题下面（写在这里会在 finish 重建时被覆盖）：'
                                   '讲清「怎么想到的」，不是复述题面'))

    # 图解 / 交互：按匹配到的顺序放
    for f in figs:
        tag = '交互' if f['interactive'] else '图解'
        L.append('\n    <!-- %s：%s -->' % (tag, f['title']))
        L.append('<!--__SVG_%s__-->\n' % f['id'].upper().replace('-', '_'))
        if not f['interactive']:
            # 图注预填：纪要自己给的 `data-visual-relation` 就是「这张图想让人看见什么」。
            # 它比空白强得多，也比 TODO 强——人只需删半句、改语气（v14）。
            rel = ((fig_notes or {}).get(f['id'])
                   or (f.get('relation') or '')).strip()
            if rel:
                L.append('    <!-- prefill：图注取自纪要的 data-visual-relation，改口语 -->')
                L.append('    <p class="fig-note">%s</p>' % htmllib.escape(rel))
            else:
                L.append('    ' + todo('图解说明', '一句话点出这张图想让人看见什么'))

    if pre.get('warns'):
        L.extend('\n    ' + w for w in pre['warns'])
    elif warn_draft:
        # v15.7：typ 里没有 #warn、纪要里却有「像坑」的句子时，先填成**草稿**。
        # 草稿带「草稿」两个字，`verify.py` 会判红——必须先改写成
        # 「会怎么错 + 怎么发现」并删掉「草稿」，否则交付不了。
        # 为什么不直接当成品：这些句子是老师口头讲的，未必是「错在哪」。
        L.append('    <!-- prefill：易错点草稿摘自纪要；改写成 ①②③ 后删掉「草稿」二字 -->')
        L.append('    <div class="callout warn">')
        L.append('      <span class="ico">易错点 · 草稿</span>')
        L.append('      <span>%s</span>'
                 % '；'.join(htmllib.escape(c) for c in warn_draft))
        L.append('    </div>')
    else:
        L.append('\n    <div class="callout warn">\n'
                 '      <span class="ico">易错点</span>\n'
                 '      <span>TODO 易错点：2~4 条，用 ①②③ 编号，写「会怎么错 + 怎么发现」</span>\n'
                 '    </div>\n')

    L.append('    <h4 class="sub">代码实现</h4>')
    # **变体块排在 AC 代码前面**。verify.py 取该卡片**最后**一段 pre.code 与
    # typ 比对——把 A0612DFS（回溯版）放在 AC 代码之后，比对对象就变成了回溯版，
    # 「代码逐字」立刻全红（scaffold 第一版就这么错的，实测 A0612/A0618 两题报红）。
    # 这个顺序同时也是讲课顺序：先看旧写法，再看优化版。
    # codes 的排列是 [题号, 变体1, 变体2…]，所以「最后那个」是变体，
    # 要把它提到前面去——不能靠切片顺序，得显式拿「题号同名那一段」当 AC 代码。
    main = [k for k in codes if not any(k != x and k.startswith(x) for x in codes)]
    variants = [k for k in codes if k not in main]
    for k in variants:
        L.append('    <p class="code-note"><b>变体</b> · %s</p>' % k)
        L.append('<!--__CODE_%s__-->\n' % k)
    for k in main:
        L.append('<!--__CODE_%s__-->' % k)
    L.append('')
    L.append(img_details(img_keys, None))
    L.append('  </section>')
    return '\n'.join(L)


def _first_sentence(html_text, limit=44):
    """取第一句当副标题（v14：预填节能省一句是一句）。

    v15 修：`= 学习目标` 这类小节正文是 `<ul><li>…</li>…</ul>`，直接去标签会把
    三条目标首尾粘成一句，副标题变成「掌握 容斥原理：…掌握 矩阵…掌握 欧拉…」
    （算法七第 9 讲实测）。**列表要只看第一条**。
    """
    src = html_text or ''
    li = re.search(r'<li[^>]*>(.*?)</li>', src, re.S)
    if li:
        src = li.group(1)
    # 先把 HTML 实体还原再当纯文本：`&` 在 typ 里写成 `& all`，typst_html 转义成
    # `&amp;`；这里若不再还原，part_section 会二次转义成 `&amp;amp;`，
    # 副标题上直接显示「&amp; all」（v15.3 实测算法四第 11 讲「知识纲要」）。
    t = htmllib.unescape(re.sub(r'<[^>]+>', '', src))
    t = re.sub(r'\s+', ' ', t).strip()
    # 只用句号 / 问号 / 叹号断句：分号是句子内部的分隔（「…；优化方向是…」），
    # 拿它断会得到一句以「；」结尾的副标题（v15.3 实测）。断不出来就按标点截，
    # 并补省略号——旧写法 `t[:limit]` 会留下「…知道 13!」这种看着像句子的半句。
    m = re.match(r'.{6,%d}?[。！？]' % limit, t)
    return (m.group(0) if m else _clip(t, limit)).strip()


def _clip(t, limit, ellipsis='…'):
    """截到 `limit` 字，尽量断在标点上——别把「知道 13!」这种半句当首屏副标题。"""
    t = re.sub(r'\s+', ' ', (t or '')).strip().strip('。；;')
    if len(t) <= limit:
        return t
    head = t[:limit]
    m = re.search(r'[，、：；,;][^，、：；,;]*$', head)
    if m and m.start() >= limit * 0.5:
        head = head[:m.start()]
    return head.rstrip('，、：；,; ') + ellipsis


def _plain(html_text):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html_text or '')).strip()


def _is_placeholder(text):
    """这段「学习目标」是不是模板占位。

    真实讲次（算法五第 12 讲）里 AI 写入的段落是
    `掌握 …… 的原理与适用场景能独立实现 …… 模板并分析复杂度` —— 整句都是模板，
    拿它当首屏 sub / 摘要，页面上就是一堆省略号。

    只认这**一种**证据（`……` / `...` 占位），不做主题词匹配：
    v15.26 试过「必须提到题名或标题二元组」，结果把「状压 DP」vs「状态压缩」
    这种同义写法误判成「不是本讲」，把好目标也跳过了。
    """
    t = re.sub(r'<[^>]+>', '', text or '')
    return '……' in t or '...' in t


def lesson_short_texts(pre_secs, questions=None, title=''):
    """首屏 sub 与 description：typ 的「学习目标 / 知识纲要」里本来就有。

    v15.3：这两处以前永远是 `TODO 一句话概括这一讲的主线`——而同一句话，
    老师已经在 typ 的 `= 学习目标` / `= 知识纲要` 里写过了。

    两条纪律（都来自「宁可空着，也别填半句」）：
      · **整句才填**：sub 只取长度 ≤ 56 字的整句，超了就退回 TODO。
        按字数硬截会在首屏留下「…理解方案数为 n!…」这类断在半句的副标题。
      · description 用整句拼到 110 字以内，不按字符切。
    """
    goal = pre_secs.get('学习目标') or pre_secs.get('教学目标') or ''
    outline = pre_secs.get('知识纲要') or ''
    # 学习目标可能是模板占位（AI 写入的段落没更新）：占位就不用来兜底。
    if goal and _is_placeholder(goal):
        goal = ''

    def first_item(html_text):
        li = re.search(r'<li[^>]*>(.*?)</li>', html_text or '', re.S)
        src = li.group(1) if li else (html_text or '')
        return _plain(src)

    def sentences(text):
        return [x.strip() for x in re.findall(r'[^。！？；]+[。！？；]?', text or '')
                if x.strip()]

    sub = ''
    for src in (first_item(goal), first_item(outline)):
        for sent in sentences(src):
            clean = sent.strip('。；; ')
            if 12 <= len(clean) <= 56:
                sub = clean
                break
        if sub:
            break
    if not sub:
        # 整句太长时退一步取**第一个分句**：`说清状压 DP 的两个硬门槛——数量少…`
        # 的 `说清状压 DP 的两个硬门槛` 本身就是一句合格的副标题（真实讲次：
        # 算法七第 12 讲 / 算法五第 11 讲都是这种写法）。分句是完整语义，不加省略号。
        for src in (first_item(goal), first_item(outline)):
            for clause in re.split(r'[——，,；;：:]', src):
                clause = clause.strip('。；; ')
                if 12 <= len(clause) <= 50:
                    sub = clause
                    break
            if sub:
                break

    desc = ''
    for src in (_plain(outline), _plain(goal)):
        acc = ''
        for sent in sentences(src):
            if not acc and len(sent) > 120:
                acc = _clip(sent, 120)
                break
            if len(acc) + len(sent) > 120:
                break
            acc += sent
        desc = acc.strip()
        if desc:
            break
    return sub, desc


def qtag_map(recap_html, questions, secs=None):
    """题号 → 「这题考什么」短标签：只取**标题直接命中题名**的纪要小节。

    纪要的小节标题常常就是那句考点（`3.1越狱：正难为反`、`1.2 还是全排列：
    每行还有限制`），而 qtag 以前固定是 `TODO 标签`。规则三条：
      1. 这个小节必须**直接**归到该题（不是随 PART 继承来的）；
      2. 去掉序号与题名后剩下的那段才是标签（冒号后面的部分）；
      3. 剩下的与题名同义、或长到 24 字，就不填——宁可空着。
    """
    import gen_brief
    out = {}
    if not recap_html:
        return out
    if secs is None:
        secs = gen_brief.assign_sections(gen_brief.recap_sections(recap_html), questions)
    names = {q: nm for q, nm, _s in questions}
    for sec in secs:
        q = sec.get('q')
        if not q or q in out:
            continue
        qq, sc = gen_brief._title_score(sec['title'], questions)
        if qq != q or sc < 2:
            continue
        # 去掉前缀序号 / 题号 / 「Part 2」：`3.1越狱：正难为反`、`A0612 全排列`、
        # `Part 2 快速幂` 都要剥干净，否则标签会变成「A0612 全排列」这种没信息量的串。
        t = re.sub(r'^\s*(?:Part\s*\d+|[A-Za-z]\d{3,4}|\d+(?:\.\d+)*)'
                   r'[\s、.．:：\-]*', '', sec['title'], flags=re.I)
        segs = [x.strip() for x in re.split(r'[：:]', t) if x.strip()]
        cand = segs[-1] if len(segs) > 1 else t
        cand = cand.strip(' ·-—')
        if not cand or len(cand) > 24:
            continue
        nc = gen_brief.norm_q(cand)
        if nc and nc == gen_brief.norm_q(names.get(q, '')):
            continue
        out[q] = cand
    return out


def part_section(idx, name, body, sub=''):
    """一个 PART。副标题必须包在 .part-txt 里（否则会被挤成竖排，见 pitfalls B0d）。"""
    return ('\n<!-- ==================== PART %d · %s ==================== -->\n'
            '<section class="part" id="part%d">\n'
            '  <div class="part-head">\n'
            '    <span class="part-no">PART %d</span>\n'
            '    <div class="part-txt">\n'
            '      <h2>%s</h2>\n'
            '      <p class="part-sub">%s</p>\n'
            '    </div>\n'
            '  </div>\n'
            '%s\n'
            '</section>\n' % (idx, name, idx, idx, htmllib.escape(name),
                              htmllib.escape(sub or 'TODO 一句话概括这一段讲什么'),
                              body))


def generic_section(name, figs, img_keys, pre_body='', fig_notes=None):
    """非题目的 PART（学习目标 / 知识纲要 / 作业布置 / 下节预告）。

    `pre_body`（v14）：教师 typ 里这一节已经有正文时直接预填，
    人只改语气——「学习目标 / 作业布置 / 下节预告」这三节以前每次都要重打一遍。
    """
    L = ['  <section class="mod">']
    if pre_body.strip():
        L.append('    <!-- prefill：本节正文取自 typ 的「= %s」 -->' % name)
        L.append(pre_body)
    elif not (figs or img_keys):
        # 只有真的什么都没有才留 TODO：`= 知识纲要` 常常就是一张图，
        # 图本身就是这一节的内容（v15.20 实测：这里多出一个「知识纲要：这一段的内容」）。
        L.append('    ' + todo(name, '这一段的内容'))
    for f in figs:
        L.append('\n    <!-- 图解：%s -->' % f['title'])
        L.append('<!--__SVG_%s__-->\n' % f['id'].upper().replace('-', '_'))
        if not f['interactive']:
            rel = ((fig_notes or {}).get(f['id'])
                   or (f.get('relation') or '')).strip()
            if rel:
                L.append('    <!-- prefill：图注取自纪要的 data-visual-relation -->')
                L.append('    <p class="fig-note">%s</p>' % htmllib.escape(rel))
            else:
                L.append('    ' + todo('图解说明', '一句话点出这张图想让人看见什么'))
    if img_keys:
        L.append(img_details(img_keys, None))
    L.append('  </section>')
    return '\n'.join(L)


# ---------------- build.json ----------------


def derive_toc(info, questions):
    """目录由 typ 的 PART 顺序推（v15.30）。

    旧行为只有「首项 → 全部题号 → 附加项」三段，而 typ 的 PART 里
    **没有题号的那几节**（学习目标 / 知识纲要 / 作业布置 / 下节预告）
    从来没进过目录——页面上五六个 PART，目录里只有 PART 1 与题号，
    学生点不到「知识纲要」。lecture 11/12 是手写 `toc_extra_before` 补的，
    每讲都要补一遍，漏一讲就静默少几条。

    规则（按文档顺序，题号整体只能放在一个块里）：
      · 最后一个「有题目的 PART」之前的无题 PART → `toc_extra_before`，
        再补上那个 PART 自己的链接（它后面紧跟着它的题号）；
      · 它之后的无题 PART → `toc_extra`；
      · 首项的题号若在别处也列了，就从题号列表里去掉（`toc_skip`）——
        条件是「首项只占一部分题」，全讲只有这些题时不能跳（否则目录里一个题都没有）。

    两个已知边界（都是「不报错、只难看」，所以在这里写死，别让下一个人重踩）：
      · 题**全在首项**时（`last_q == 0`），首项已经由 `toc_first` 链过一次，
        不能再往 `toc_extra_before` 里放同一个 PART——否则目录里同名两条；
      · 题**分散在不相邻的多个 PART** 时只能保住最后那个 PART 的名字，
        中间那几个 PART 的标题进不了目录（题号仍按文档顺序列）。
        `gen_shell` 的目录是「一个题号块」，要支持多块得连它一起改。
    """
    parts = info.get('parts') or []
    q_by_part = {}
    for q, _name, part in questions:
        q_by_part.setdefault(part, []).append(q)
    qidx = [i for i, p in enumerate(parts) if q_by_part.get(p)]
    if not parts or not qidx:
        return [], [], []
    last_q = qidx[-1]
    before = [{'href': 'part%d' % (i + 1), 'label': p}
              for i, p in enumerate(parts) if 0 < i < last_q
              and not q_by_part.get(p)]
    # last_q == 0：题目全在首项，首项已由 toc_first 链过，别再加一条同名的。
    if last_q > 0:
        before.append({'href': 'part%d' % (last_q + 1), 'label': parts[last_q]})
    after = [{'href': 'part%d' % (i + 1), 'label': p}
             for i, p in enumerate(parts) if i > last_q]
    skip = []
    first_qs = q_by_part.get(parts[0], [])
    if first_qs and len(first_qs) < len(questions):
        skip = list(first_qs)
    return before, after, skip


def typ_path_of(root):
    """这一讲的 typ：优先 `课堂笔记.typ`，否则取同目录 `*笔记*.typ`。

    为什么不能写死 `课堂笔记.typ`（v15.45 实测）：算法七第 10 讲的 typ 叫
    `算法七_10笔记.typ`（当年手写页面时就是这么命名的），于是「已有成品、
    没有 .build」的接手路径在第一步就 `找不到 …\\课堂笔记.typ`——
    而 `.build/build.json` 里本来就有 `typ` 键专门记这件事。
    取不到时仍返回默认路径，让后面的报错保持原来的点名方式。
    """
    p = os.path.join(root, '课堂笔记.typ')
    if os.path.exists(p):
        return p
    c = sorted(glob.glob(os.path.join(root, '*笔记*.typ')))
    return c[0] if c else p


def build_json(info, figs, questions, spec_ids, cfg_path, shell_text,
               sh_sub='', sh_desc='', old=None, typ_name='课堂笔记.typ'):
    title = info.get('title') or ''
    course = info.get('course') or ''
    m = re.match(r'^(第\s*\d+\s*讲)\s*[·:： ]?\s*(.*)$', title)
    lesson_no, topic = (m.group(1), m.group(2)) if m else ('', title)
    # 日期直接取 typ 的 `date: "…"`（`shell_text` 就是 typ 全文）
    md = re.search(r'date:\s*"([^"]+)"', shell_text or '')
    shell_date = md.group(1).strip() if md else ''

    svg_map, imgs, alts = {}, {}, {}
    for f in figs:
        svg_map['SVG_%s' % f['id'].upper().replace('-', '_')] = f['id']
    for key, path, alt in cfg_path:
        imgs[key] = os.path.basename(path)
        alts[key] = alt

    # 题号 → 图/代码 的键全部按 typ 推，不手抄
    parts = ['template.html'] + ['part%d.html' % (i + 2)
                                 for i in range(len(info['parts']) - 1)]
    toc_before, toc_after, toc_skip = derive_toc(info, questions)
    # 首屏图形（glyph_svg）是**这一讲自己的画**，没有推导来源；
    # 重建时若不沿用旧值就会被 `glyph: false` 抹掉（v15.30）。
    old_shell = ((old or {}).get('shell') or {})
    glyph_svg = old_shell.get('glyph_svg')
    shell = {
        # 能推的一律推掉（v14）：kicker 的主题就是 typ 标题去掉「第N讲」，
        # 时间就是 typ 的 date 字段，目录首项就是第一个 PART 的名字。
        # 以前这三处也是 `TODO …`，人得回头翻 typ 再填一遍。
        'kicker': 'ALGO NOTE · %s · %s' % (course, topic or 'TODO 主题'),
        # v15.3：能从 typ 的「学习目标 / 知识纲要」里取到就不留 TODO
        'sub': sh_sub or 'TODO 一句话概括这一讲的主线（30~50 字）',
        'description': sh_desc or 'TODO 给搜索引擎 / 分享卡片看的摘要（80~120 字）',
        'meta': {'教师': '吴老师'},
        'date': shell_date or 'TODO 年月',
        'toc_first': (info['parts'][0] if info.get('parts') else 'TODO 首项'),
        'toc_extra_before': toc_before,
        'toc_skip': toc_skip,
        'toc_extra': toc_after,
        'glyph': False,
    }
    if glyph_svg:
        shell['glyph_svg'] = glyph_svg
    return {
        'typ': typ_name,
        'img_dir': 'img',
        'out': '',
        'spec_dir': 'spec',
        'parts': parts,
        'css': ['base.css', 'extra.css', 'lesson.css', 'figure.css', 'print.css'],
        'js': 'app.js',
        'board_h': '140mm',
        'shell': shell,
        'svg': svg_map,
        'images': imgs,
        'alts': alts,
    }


def lesson_css():
    return """/* ===== lesson.css —— 本讲专有的版式修正 =====
   只放「这一讲才需要」的东西；公共层（base/extra）不动，图件层（figure）不动。
   顺序：base → extra → lesson → figure → print。 */

/* ---------- TODO 高亮（scaffold.py 生成）----------
   还没写的段落标成黄色底。联系图上一眼看出还剩多少没写，
   交付前必须清零：verify.py 会报「残留 TODO N 处」。 */
.todo{background:var(--amber-soft);border:1px dashed var(--amber-strong);
  border-radius:6px;padding:7px 11px;margin:8px 0;font-size:13.5px;
  color:var(--amber-deep);font-weight:700}
.qtag{font-family:var(--font-mono)}
@media print{.todo{background:#fff !important;border:1px dashed #999 !important}}
"""


# ---------------- 主流程 ----------------


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--build-dir', default='.build')
    ap.add_argument('--force', action='store_true', help='覆盖已存在的分段文件')
    ap.add_argument('--force-hand', action='store_true',
                    help='连「手写正文」也覆盖（默认拒绝，见 hand 判据的注释）')
    ap.add_argument('--accept-legacy', action='store_true',
                    help='承认这讲的 .build 是 v14 之前的布局：把它整目录改名为 '
                         '.build.legacy-<时间戳> 后，从 typ 重新铺场（不删除旧文件）')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--prefill', action='store_true',
                    help='把 typ 的「思路分析」正文与 #warn 块预填进题卡（v14）。'
                         '不传就只有黄底 TODO——旧行为，留给「typ 里本来没有讲解」的课次')
    a = ap.parse_args()

    root = os.path.abspath(a.root)
    bdir = os.path.join(root, a.build_dir)

    # ---- 旧布局护栏（v15.42）----
    # v14 之前的讲次，`.build/` 里没有 `build.json`，而自带一份 `build.py` +
    # `part1_head.py` + `part3a/b/c.html`（算法四第 12 讲就是）。这类目录**不能**
    # 用现在的 `build_json()` 重新描述：分段用的是当年那套按题命名的键
    # （`IMG_A1487` / `SVG_BOARD`），新配置只会生成 `IMG_01` / `SVG_<figure-id>`，
    # 于是 `bootstrap --force` 跑完，页面从「能用」变成「构建不出」——
    # 而且报错只说「未替换的占位符」，像是使用者做错了什么。
    # 这里先说清楚，并给一条不丢数据的路（整目录改名保留，不删）。
    #
    # 判据是「build.json 里有没有 typ」，不是「有没有 build.json」：
    # 还有第二类旧形态——build.json 在，但只有 css/js/out/parts/zoom 五个键
    # （算法六第 12 讲就是），旁边同样自带 build.py 与旧分段。初版判据漏了它，
    # 于是这一讲通过了护栏，然后在 `build.py` 的 `cfg['typ']` 上 KeyError 崩掉。
    legacy_why = None
    if os.path.isdir(bdir):
        bjson = os.path.join(bdir, 'build.json')
        if not os.path.exists(bjson):
            legacy_why = '没有 build.json'
        else:
            try:
                _cfg = json.loads(read(bjson))
            except ValueError:
                _cfg = None
            if not (isinstance(_cfg, dict) and _cfg.get('typ')):
                legacy_why = 'build.json 里没有 typ（旧 schema）'
    if legacy_why:
        legacy = sorted(f for f in os.listdir(bdir)
                        if f.endswith('.html') or f in ('build.py', 'part1_head.py'))
        if legacy or legacy_why != '没有 build.json':
            if not a.accept_legacy:
                sys.exit(
                    '这讲的 .build 是 v14 之前的布局（%s）：\n'
                    '  %s\n'
                    '当前工具链无法原地重建它——分段里的键名（IMG_A1487 / SVG_BOARD）\n'
                    '与现在的配置（IMG_01 / SVG_<figure-id>）对不上，硬跑只会把它变成\n'
                    '「构建不出来」。两条路：\n'
                    '  ① 不重建：这一讲的成品 HTML 已经是好的，改正文用 gen_typ_body.py 或直接改页面；\n'
                    '  ② 真要重建：加 --accept-legacy（旧 .build 会改名为 .build.legacy-<时间戳> 保留，\n'
                    '     不会删），再从 typ 铺一次场——只存在于旧分段里的正文需要自己搬过去。'
                    % (legacy_why, '\n'.join('  ' + x for x in (legacy or ['(无旧分段文件名)'])[:8])))
            stamp = __import__('time').strftime('%Y%m%d-%H%M%S')
            kept = os.path.join(root, '.build.legacy-' + stamp)
            os.rename(bdir, kept)
            print('! 旧布局 .build 已整目录改名保留：%s（没有删除）'
                  % os.path.basename(kept))
            os.makedirs(bdir, exist_ok=True)

    # 短文本的持久化覆盖（v15.21）：qtag / PART 副标题 / 图注 / 首屏 sub / 摘要
    # 只有 HTML 里有，`bootstrap --force` 重建会冲掉；存在这里就不会丢。
    ov_path = os.path.join(bdir, 'overrides.json')
    ov = {}
    if os.path.exists(ov_path):
        try:
            ov = json.loads(read(ov_path))
        except ValueError:
            print('! overrides.json 不是合法 JSON，忽略：%s' % ov_path)
    typ_path = typ_path_of(root)
    if not os.path.exists(typ_path):
        sys.exit('找不到 %s（也没有别的 *笔记*.typ）' % typ_path)
    info = typ_skeleton.parse(read(typ_path))
    # v14：教师 typ 里已经写好的「思路 / 易错点」直接预填，人不再重打一遍。
    # 这是「完善笔记」从 20+ 分钟压到 10 分钟内的主要一步（见 brief 的说明）。
    pre = typst_html.parse_lesson(read(typ_path)) if a.prefill else {}
    pre_secs = typst_html.parse_sections(read(typ_path)) if a.prefill else {}

    # ---- 前置检查：缺什么就明确说，别让人从报错里倒推 ----
    svg_dir = os.path.join(bdir, 'svg')
    spec_dir = os.path.join(bdir, 'spec')
    recaps = sorted(glob.glob(os.path.join(root, '.recap', '*.html')))
    missing = []
    if not glob.glob(os.path.join(svg_dir, '*.html')):
        # 纯文字纪要（没有 figure）是合法的：extract_figures 正常退出、svg 目录为空。
        # 只有「纪要里有 figure 却一张都没抽出来」才算前置不足。
        has_figs = bool(recaps) and 'data-visual-id' in read(recaps[-1])
        if has_figs or not recaps:
            missing.append('  .build/svg/ 空 —— 先跑 extract_figures.py')
    if not recaps:
        missing.append('  .recap/ 空 —— 先跑 qq_recap.py 抓纪要')
    # typ 引用的图必须真的在：云盘漏同步 / 改名时解析照样成功，`build.py` 才炸。
    # 在铺场这一步就点名，省得写完文案才发现。
    absent = sorted({p for paths in info['images'].values() for p in paths
                     if not os.path.exists(os.path.join(root, p))})
    if absent:
        missing.append('  图片不存在：%s —— 检查 img/ 是否同步完整'
                       % '、'.join(absent))
    if missing:
        sys.exit('前置材料不足：\n' + '\n'.join(missing))
    if not info['questions']:
        sys.exit('typ 里没解析出题号 —— 先看 selftest.py 是不是报「空壳 typ」')

    figs = assign_figures(load_figures(svg_dir), info['questions'])
    spec_ids = {os.path.basename(p).split('.')[0]
                for p in glob.glob(os.path.join(spec_dir, '*.spec.html'))}
    # 题面卡的「任务」行：用来判断它和 typ 的「题意」是不是同一句话（v15.14）
    spec_tasks = {}
    for p in glob.glob(os.path.join(spec_dir, '*.spec.html')):
        qid = os.path.basename(p).split('.')[0]
        m = re.search(r'<span class="spec-k">任务</span>\s*'
                      r'<span class="spec-v">(.*?)</span>', read(p), re.S)
        if m:
            spec_tasks[qid] = m.group(1)
    recap_html = read(recaps[-1])
    app_js, app_note = build_app_js(recap_html)
    if a.prefill:
        import gen_brief
        rec_secs = gen_brief.assign_sections(
            gen_brief.recap_sections(recap_html), info['questions'])
        tags = qtag_map(recap_html, info['questions'], rec_secs)
        tags.update({q.upper(): v for q, v in (ov.get('qtag') or {}).items()
                     if q.upper() in {qq for qq, _n, _s in info['questions']}})
        warn_draft = gen_brief.warn_candidates(rec_secs, info['questions'])
    else:
        tags, warn_draft = {}, {}

    # ---- 图：typ 里每张图 → 一个键；题卡的进板书，section 的进对应 PART ----
    cfg_path = []
    img_keys_by_q, img_keys_by_sec = {}, {}
    n = 0
    for key, paths in info['images'].items():
        keys = []
        for p in paths:
            n += 1
            k = 'IMG_%02d' % n
            base = os.path.basename(p)
            # alt 用文件名去掉扩展名与题号前缀，可读即可；人工可再改
            alt = re.sub(r'\.\w+$', '', base).replace('_', ' ')
            cfg_path.append((k, p, alt))
            keys.append(k)
        if key.startswith('section:'):
            img_keys_by_sec[key.split(':', 1)[1]] = keys
        else:
            img_keys_by_q[key] = keys

    # ---- 分段：PART 1 进 template，其余一个 PART 一个文件 ----
    parts = info['parts']
    questions = info['questions']
    code_keys = {q: [q] for q, _, _ in questions if q in info['codes']}
    # 变体代码块（A0612DFS 之类）挂到题号前缀相同的那道题后面
    for k in info['codes']:
        if k in code_keys or k in {q for q, _, _ in questions}:
            continue
        for q, _, _ in questions:
            if k.startswith(q):
                code_keys.setdefault(q, []).append(k)
                break

    # 未匹配到题目的 figure：**统一丢进一个显式的「图解（待归位）」PART**。
    #
    # 不猜。「猜名字最像的 PART」试过两版，都错：
    #   · 挂到有题目的 PART 上 → 那个分支只渲染「属于该题的图」，全部静默丢掉
    #     （`figure.dv 0 个`）；
    #   · 挂到「没有题目的 PART」里 → 本讲 9 个图**全塞进了「学习目标」**，
    #     因为纪要的 figure 标题是「食材选择枚举演示」这种，与 PART 名
    #     「知识纲要」的中文二元组一个都不重合，`best` 永远是 None，
    #     于是全落到 `free_parts[0]`。
    #
    # 这类讲次的纪要**按概念组织、不按题目组织**（本讲就是一例），
    # 任何基于名字的猜测都不可靠。老实标「待归位」，让人一眼看见并搬走，
    # 比塞错地方好——塞错了页面上看着正常，只是图讲的是另一回事。
    fig_by_part = {}

    chunks = []
    orphan_figs = []
    for i, pname in enumerate(parts):
        qs = [(q, nm) for q, nm, sec in questions if sec == pname]
        if qs:
            body = []
            for q, nm in qs:
                qfigs = [f for f in figs if f['q'] == q]
                body.append(question_card(q, nm, qfigs,
                                          code_keys.get(q, []),
                                          img_keys_by_q.get(q, []),
                                          q in spec_ids,
                                          pre.get(q),
                                          tags.get(q),
                                          warn_draft.get(q),
                                          spec_tasks.get(q),
                                          ov.get('fig_note')))
            # 这个 PART 还分到了 PART 级的图？那说明它既有题又有理论段，
            # 把理论图单独起一段放，别丢。
            extra = fig_by_part.get(pname, [])
            if extra:
                body.append(generic_section(pname + ' · 图解', extra,
                                            img_keys_by_sec.get(pname, []),
                                            fig_notes=ov.get('fig_note')))
                fig_by_part.pop(pname, None)
            # 「节级」板书图（如 知识纲要.png）在这个 PART 里也必须渲染。
            # 以前只有 generic_section 才会画它，而这一支是「有题目」的分支——
            # 于是那张图被静默丢掉：build 不报错（键还在 build.json 里），
            # verify 报「板书图 5（typ 启用 6）」，人得回头找是哪一张（v14 修）。
            if not extra and img_keys_by_sec.get(pname):
                body.append(img_details(img_keys_by_sec[pname], None))
            # 副标题能从题名推就推（v15.3）：`= 课堂练习` 这类 PART 在 typ 里
            # 没有正文，以前留「TODO 一句话概括这一段讲什么」——把三道题的题名
            # 排一行，比 TODO 有用，也不会说错（不是概括，是目录）。
            sub = ''
            if pre_secs.get(pname):
                sub = _first_sentence(pre_secs.get(pname))
            if not sub and qs:
                sub = _clip('本节 %d 题：%s' % (len(qs), '、'.join(nm for _q, nm in qs)), 44)
            sub = (ov.get('part_sub') or {}).get(pname, sub)
            chunks.append(part_section(i + 1, pname, '\n'.join(body), sub))
        else:
            body = generic_section(pname,
                                   fig_by_part.get(pname, []),
                                   img_keys_by_sec.get(pname, []),
                                   pre_secs.get(pname, ''),
                                   fig_notes=ov.get('fig_note'))
            # 副标题能推就推：generic 小节有 typ 正文时取它的第一句
            sub = (ov.get('part_sub') or {}).get(
                pname, _first_sentence(pre_secs.get(pname, '')))
            chunks.append(part_section(i + 1, pname, body, sub))
            # 取走就删：残留项会让 figure 渲染第二遍（见下面的兜底注释）
            fig_by_part.pop(pname, None)

    # 未匹配到题的 figure：单独一个 PART，带明显的 TODO。
    # 别静默丢（build.py 会报漏图，但报错点在建的时候、不是写的时候），
    # 也别塞进任意 PART（见上面的取舍说明）。
    orphan_figs = [f for f in figs if not f['q']]
    if orphan_figs:
        chunks.append(part_section(len(parts) + 1, '图解（待归位）',
                                   generic_section('图解', orphan_figs, [],
                                                   fig_notes=ov.get('fig_note'))))

    # 没落到任何 PART 的 section 图，别静默丢——build.py 会报漏图。
    # 注意键空间不同：info['images'] 的键是 'section:知识纲要'，
    # 而 img_keys_by_sec 的键剥掉了 'section:' 前缀。直接拿后者去比前者，
    # 每张 section 图都会被误判成孤儿（本讲实测：知识纲要的 4 张全报）。
    #
    # **判据改成「页面里到底有没有这个占位符」**，而不是「配置里有没有这个键」。
    # 旧写法把 `section:*` 一律算作「已用」，于是「PART 有题目 → 节级图没渲染」
    # 这种情况永远不报，图就静默丢了（v14 实测：知识纲要.png）。
    all_img_keys = [k for keys in img_keys_by_q.values() for k in keys] + \
                   [k for keys in img_keys_by_sec.values() for k in keys]
    emitted = set(re.findall(r'<!--__(IMG_\d+)__-->', '\n'.join(chunks)))
    orphan_imgs = [k for k in all_img_keys if k not in emitted]
    if orphan_imgs:
        # 有图没落到任何分段 → 显式放进「待归位」PART，别静默丢。
        # build.py 会把它内联（所以漏图检查不会报），页面上的 TODO 提醒人搬走。
        print('! %d 张板书图没落到任何 PART，已放进「图解（待归位）」：%s'
              % (len(orphan_imgs), orphan_imgs))
        chunks.append(part_section(len(parts) + 1, '图解（待归位）',
                                   generic_section('图解', [], orphan_imgs,
                                                   fig_notes=ov.get('fig_note'))))

    head = '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="content-status" content="substantive">
<meta name="artifact-kind" content="doc">
<title><!--__TITLE__--></title>
<meta name="description" content="<!--__DESC__-->">
<style>
/*__CSS__*/
</style>
</head>
<body>
<div id="progress"></div>
<div class="page">

<!--__SHELL__-->
'''
    # 页脚的教师 / 日期直接取 typ 的 `author:` / `date:`（v14：能推的不留 TODO）
    def _typ_field(name):
        # 取**第一个非空**的值（v15.4）：typ 里常有 `#let conf(author: "", …)`
        # 这种空默认值写在前面，`re.search` 会先命中它，页脚于是变成
        # 「TODO 教师 · TODO 年月」，而 verify 的字面 TODO 判据会红在交付前一步。
        vals = re.findall(r'%s:\s*"([^"]*)"' % name, read(typ_path))
        for v in vals:
            if v.strip():
                return v.strip()
        return ''
    _who = ' · '.join(x for x in (_typ_field('author'), _typ_field('date')) if x) \
        or 'TODO 教师 · TODO 年月'

    tail = '''
<div class="foot">
  <span>%s · %s · 课堂笔记</span>
  <span>%s</span>
</div>

</div>

<script>
/*__JS__*/
</script>
</body>
</html>
''' % (info.get('course') or 'TODO 课程', info.get('title') or 'TODO 讲次', _who)

    # 第一个 PART 与 head 合并成 template.html，其余各自成文件
    files = {'template.html': head + chunks[0]}
    for i, c in enumerate(chunks[1:], start=2):
        files['part%d.html' % i] = c
    files['part%d.html' % (len(chunks) + 1)] = tail
    files['app.js'] = app_js or '/* 纪要里没有脚本：本讲无交互 Demo */\n'
    # `lesson.css` 是**人写的「本讲专有修正」**，`--force` 重建分段时不能覆盖它。
    # v15.1 实测：给本讲的二进制拆解图补了 4 条样式，`bootstrap --force` 一跑就
    # 被模板冲掉，页面上当场回到旧样子，而 build/verify 全绿、什么提示都没有。
    # 规则：已存在就保留；只在它缺 `.todo` 基础块时把基础块补在前面。
    _lp = os.path.join(bdir, 'lesson.css')
    if os.path.exists(_lp):
        _cur = read(_lp)
        if '.todo{' in _cur:
            files.pop('lesson.css', None)
        else:
            files['lesson.css'] = lesson_css().rstrip() + '\n\n' + _cur
    else:
        files['lesson.css'] = lesson_css()
    sh_sub, sh_desc = (lesson_short_texts(pre_secs, info['questions'],
                                          info.get('title', ''))
                       if a.prefill else ('', ''))
    sh_sub = ov.get('sub') or sh_sub
    sh_desc = ov.get('description') or sh_desc
    # 旧配置要读：`glyph_svg`（本讲自己的首屏图）没有推导来源，
    # 重建时得沿用，否则每跑一次 `bootstrap --force` 就被 `glyph: false` 抹掉。
    old_cfg = {}
    _bcfg = os.path.join(bdir, 'build.json')
    if os.path.exists(_bcfg):
        try:
            old_cfg = json.loads(read(_bcfg))
        except ValueError:
            old_cfg = {}
    cfg = build_json(info, figs, questions, spec_ids, cfg_path, read(typ_path),
                     sh_sub, sh_desc, old=old_cfg,
                     typ_name=os.path.basename(typ_path))
    cfg['parts'] = ['template.html'] + ['part%d.html' % (i + 2)
                                        for i in range(len(chunks))]

    # ---- 落盘 ----
    existing = [f for f in files if os.path.exists(os.path.join(bdir, f))]
    if existing and not a.force:
        sys.exit('这些文件已存在，不覆盖（确实要重建请加 --force）：\n  %s\n'
                 '→ 想只补配置可以手工改 build.json。' % '\n  '.join(existing))
    # 手写正文保护（v15.40）。算法五第 13 讲实测：正文直接写进了 part3/part4，
    # 一次 `finish.py`（内部 `bootstrap --force`）就把 6.8 KB 冲回 627 字节——
    # 备份是有的，但人是**事后**才发现，白丢半小时。
    # 判据取「可见字数明显比这次生成的更多」：正常的预填重建两边几乎相等，
    # `set_warns` 写进去的 2~4 条易错点只多几十字，不会误触（阈值留了 600 字）。
    # 命中了就**整批不写**，不留半新半旧的目录，并给出三条出路。
    hand = []
    for f in existing:
        old_s = read(os.path.join(bdir, f))
        old_t = len(re.sub(r'\s+', '', re.sub(r'<[^>]+>', '', old_s)))
        new_t = len(re.sub(r'\s+', '', re.sub(r'<[^>]+>', '', files[f])))
        if old_t > new_t + 600 and old_t > new_t * 1.25:
            hand.append((f, old_t, new_t))
    skip = set()
    if hand:
        if a.force_hand:
            print('! --force-hand：手写分段会被按 typ 重建（已备份）：%s'
                  % '、'.join(h[0] for h in hand))
        else:
            # 不整批中止（那会让 finish 在这类讲次上永远跑不通），而是**保留**
            # 这几个文件、其余照常重建。页面不会丢内容；代价是 typ 的改动进不了
            # 这几个文件——所以提示里必须说清，别让人以为「重建过了」。
            skip = {h[0] for h in hand}
            detail = chr(10).join('  %-14s %5d 字（按 typ 重建只有 %d 字）'
                                  % (h[0], h[1], h[2]) for h in hand)
            print('! 保留手写分段（按 typ 重建会把它们冲掉）：')
            print(detail)
            print('  → 这些文件里是**页面独有的正文**：typ 的改动不会反映到它们；')
            print('    想把它们收回 typ：gen_typ_body.py --root . --apply（题卡）')
            print('    确实要丢弃：bootstrap --force --force-hand')

    # `--force` 会把分段整份重建。分段里可能有**只存在于 HTML 的内容**
    # （手改的图注、题意语气、还没回写 typ 的易错点）——直接覆盖就是静默丢失。
    # 重建前先把将被覆盖的文件拷到 `.build/backup/<时间戳>/`，至少能找回。
    # 与 D22（lesson.css 不覆盖）配套：那个是「人写的文件」，这些是「人改过的生成物」。
    backup_dir = None
    if existing and a.force and not a.dry_run:
        backup_dir = os.path.join(bdir, 'backup',
                                  __import__('time').strftime('%Y%m%d-%H%M%S'))
        os.makedirs(backup_dir, exist_ok=True)
        for f in existing:
            shutil.copy2(os.path.join(bdir, f), os.path.join(backup_dir, f))
    if a.dry_run:
        print('会写：')
        for f in sorted(files):
            print('  %-20s %6d 字节' % (f, len(files[f])))
        print('  %-20s %6d 字节' % ('build.json', len(json.dumps(cfg, ensure_ascii=False))))
        print('  %-20s （从 assets 复制）' % '/'.join(COPY_CSS))
        return 0

    for f, seg in files.items():
        if f in skip:
            continue
        write(os.path.join(bdir, f), seg)
    write(os.path.join(bdir, 'build.json'),
          json.dumps(cfg, ensure_ascii=False, indent=2) + '\n')
    for c in COPY_CSS:
        shutil.copy(os.path.join(ASSETS, c), os.path.join(bdir, c))

    # ---- 报告 ----
    n_todo = sum(len(re.findall(r'class="todo"', s)) for s in files.values())
    # 字面 TODO（v15.3）：`qtag` / `part-sub` / 易错点 callout 里的 TODO 没有
    # `.todo` 类，只数类名会少报——于是「TODO 0 处」而页面上明明还有三处，
    # 与 pitfalls C17 同一类错。verify 的字面判据会红，但脚手架这一行先要对得上。
    n_lit = sum(len(re.findall(r'>TODO', s)) for s in files.values())
    # `>TODO` 也会命中被 `.todo` 包住的那一类，别把同一处数两遍
    n_both = sum(len(re.findall(r'class="todo">TODO', s)) for s in files.values())
    print('生成 %d 个文件 → %s' % (len(files) + 1 + len(COPY_CSS), bdir))
    print('  PART %d 个 ｜ 题卡 %d 张 ｜ 图件 %d 个 ｜ 板书图 %d 张 ｜ 代码 %d 段'
          % (len(chunks), len(questions), len(figs),
             sum(len(v) for v in img_keys_by_q.values()) +
             sum(len(v) for v in img_keys_by_sec.values()),
             sum(len(v) for v in code_keys.values())))
    print('  TODO 共 %d 处（黄底 %d ｜ 字面 %d；verify 会逐条数）'
          % (n_todo + n_lit - n_both, n_todo, n_lit))
    if ov:
        print('  短文本覆盖：%s'
              % '、'.join('%s %d 条' % (k, len(v) if isinstance(v, dict) else 1)
                         for k, v in ov.items()))
    if backup_dir:
        print('  覆盖前的分段已备份 → %s（%d 个文件；手改过的图注/语气/易错点可从这里找回）'
              % (os.path.relpath(backup_dir, bdir), len(existing)))
    if a.prefill:
        short = []
        if tags:
            short.append('qtag %d 处' % len(tags))
        if sh_sub:
            short.append('首屏 sub')
        if sh_desc:
            short.append('摘要')
        print('  预填短文本：%s'
              % ('、'.join(short) if short else '无（typ / 纪要里没有对应小节）'))
        got = [q for q in pre if pre[q].get('body') or pre[q].get('purpose')]
        chars = sum(len(re.sub(r'<[^>]+>', '', pre[q].get('purpose', '') +
                               pre[q].get('body', ''))) for q in pre)
        n_draft = sum(1 for q in warn_draft
                      if not pre.get(q, {}).get('warns') and warn_draft.get(q))
        if n_draft:
            print('  易错点草稿：%d 张卡（摘自纪要，改写成 ①②③ 后删掉「草稿」；'
                  'verify 会拦）' % n_draft)
        n_merged = sum(1 for q, _, _ in questions
                       if pre.get(q, {}).get('purpose') and spec_tasks.get(q)
                       and _same_meaning(pre[q]['purpose'], spec_tasks[q]))
        if n_merged:
            print('  题意与题面卡「任务」重复：%d 处只保留题面卡那一行（页面上同一句不再写两遍）'
                  % n_merged)
        print('  预填 %d 张卡（题干/思路/易错摘自 typ，共约 %d 字，待核对）%s'
              % (len(got), chars,
                 '' if got else '—— typ 里没解析出「思路分析」，检查小节名'))
    if app_note:
        print('  ! %s' % app_note)
    unmatched = [f['id'] for f in figs if not f['q']]
    if unmatched:
        print('  ! %d 个图没匹配到题目，已放进「图解（待归位）」PART：%s\n'
              '    → 这本讲纪要按概念组织（不按题目），脚本猜不出来。'
              '按内容把它们搬进对应题卡或「知识纲要」。' % (len(unmatched), unmatched))
    print('\n下一步：')
    print('  1. 跑 iterate.py --fast 确认骨架能构建（约 3 s）')
    print('  2. 打开产物，按黄底 TODO 逐条写讲解')
    print('  3. 每改一轮跑 iterate.py --fast；收尾跑 iterate.py 看联系图')
    return 0


if __name__ == '__main__':
    sys.exit(main())
