#!/usr/bin/env python3
"""解析 课堂笔记.typ 骨架：章节层级、题号、板书图、AC 代码。

这个模块是 build.py 与 verify.py 的共用事实源，保证「页面结构」与
「校验期望值」来自同一份 typ，而不是两份手写清单。

三个关键规则（都踩过）：

1. **层级解析必须重置上下文**
   `= 知识纲要` 之后仍在 `== A0621` 的作用域里，会把知识纲要的图算到上一题。
   遇到一级标题必须把 cur_q 置空。

2. **图片只认「启用」的行**
   typ 里常见 `// #image(...)` 注释掉的备用图；正则必须排除行首注释。

3. **图片归属按最近的一级/二级标题**
   题目内的图归题目，`= 知识纲要` 这类小节图归 section-image。

4. **被注释掉的图要单独记下来**
   `// #image("img/X-p2.png")` 按规则 2 不进板书清单，但它往往是老师
   「暂时不贴」的数据范围补充（本例是 `N ≤ 500, L ≤ 2000`，正是封顶
   `dp[L]` 的前提）。只报告不消费：`info['disabled_images']` 让 build/verify
   能提示「有一张图被注释掉了，确认是有意为之」。
"""
import re

H1 = re.compile(r'^=\s+(.+?)\s*$')
H2 = re.compile(r'^==\s+(\S+)\s*(.*)$')
IMAGE = re.compile(r'^\s*#image\("([^"]+)"')
IMAGE_ANY = re.compile(r'#image\("([^"]+)"')   # 含注释行，只用于报告
CODE_OPEN = re.compile(r'^```cpp\s*$')
# 标记行不一定以 `oiAssist` 开头：老师（或助手）常在前面加一个中文标签，
# `// >>> 搜索写法 oiAssist:note:code:A0612`，甚至标签和标记之间没有空格，
# `// >>> 回溯写法oiAssist:note:code:A0618`。只认「行首就是 oiAssist」时
# 这类块会被当成**无标记**代码，于是后面那块同名代码把它覆盖掉——
# 算法四第 11 讲实测：A0914 的完整 AC 代码被正文里 5 行的讲解片段盖掉，
# 页面看起来一切正常，`verify.py` 却拿「5 行片段」当期望值去比。
CODE_MARK = re.compile(r'^// >>>\s*.*?oiAssist:note:code:(\S+)\s*$')

# 题号长什么样：`A0610`、`T0398`、`CF1000A` 都算。反过来，
# `内容提要`、`图解`、`知识点1` 这类二级标题**不是题**——早期实现把所有
# `== xxx` 都当题目，于是 verify 要求页面出现 `.qid` 为「内容提要」的题卡、
# gen_plan 报告「内容提要 缺题面卡」，两条都是凭空制造的缺口。
QID = re.compile(r'[A-Za-z]+\d{3,4}[A-Za-z0-9]*')

# `= 作业布置` 里的 `== A0912 跳高比赛2（作业提示）` 是**布置清单里的提示**，
# 不是课堂讲评的题卡：它没有板书图、没有 AC 代码、也不该有题面卡。
# 早期实现一律当题目，于是成品里多出两张「缺题面卡 + 全 TODO」的空卡，
# 而 verify 还会要求它们存在（期望值也来自这里，所以「一致地错」）。
# 现在：这些二级标题降级为小节，正文照原样排进 PART（见 typst_html.parse_sections）。
HINT_PARTS = ('作业布置', '作业安排')


def _is_hint_part(part):
    return any(h in (part or '') for h in HINT_PARTS)


def _is_comment(line: str) -> bool:
    return line.lstrip().startswith('//')


def parse(typ_text: str) -> dict:
    """返回 {parts, questions, images, codes, title}。"""
    # Windows 编辑器常给 UTF-8 加 BOM。`\ufeff` 贴在第一个 `=` 前面时，
    # 那一行的一级标题会被静默丢掉（它后面的正文就归到了上一节）。
    typ_text = typ_text.lstrip('\ufeff')
    lines = typ_text.split('\n')

    parts = []          # [(标题, 起始行)]
    questions = []      # [(题号, 题目名, 所属 PART)]
    sections = []       # [(标题, 所属 PART)] 非题目的二级标题
    images = {}         # 题号 或 'section:<标题>' -> [相对路径]
    disabled = []       # [(相对路径, 所在题号/章节)] 被 // 注释掉的图
    codes = {}          # 题号 -> 代码文本（按 oiAssist 标记或顺序兜底）
    order = []          # 代码出现顺序
    marked = set()      # 来自 oiAssist 标记的题号：无标记的块不许覆盖它们

    cur_part = None
    cur_q = None
    pending_code_name = None
    buf = None

    for raw in lines:
        line = raw.rstrip('\r')

        m1 = H1.match(line)
        if m1:
            cur_part = m1.group(1)
            cur_q = None                     # ← 规则 1：必须重置
            parts.append(cur_part)
            continue

        m2 = H2.match(line)
        if m2:
            qid, qname = m2.group(1), m2.group(2).strip()
            mq = QID.search(qid)
            if mq and not _is_hint_part(cur_part):
                # `== 【拓展】A1424 货车运输` 这种前缀里的题号才是真题号，
                # 用它做 id / 锚点，前缀只算标题的一部分。
                qid = mq.group(0)
                cur_q = qid
                questions.append((qid, qname, cur_part))
                images.setdefault(qid, [])
            else:
                # 不是题目：图归属到所属 PART 的 section 图，别算进上一题
                cur_q = None
                sections.append((qid, cur_part))
            continue

        mi = IMAGE.match(line)
        if mi and not _is_comment(line):     # ← 规则 2：只认启用行
            key = cur_q if cur_q else 'section:%s' % (cur_part or '')
            images.setdefault(key, []).append(mi.group(1))
            continue
        if _is_comment(line):                # ← 规则 4：注释掉的图只记录
            for md in IMAGE_ANY.findall(line):
                disabled.append((md, cur_q or 'section:%s' % (cur_part or '')))

        mm = CODE_MARK.match(line)
        if mm:
            pending_code_name = mm.group(1)
            continue

        if CODE_OPEN.match(line):
            buf = []
            continue
        if buf is not None and line.strip() == '```':
            text = '\n'.join(buf)
            name = pending_code_name or (cur_q if cur_q else 'code%d' % len(order))
            # 「标记块」优先：无标记的 ```cpp 常是正文里的讲解片段（三五行的
            # 转移式子），它不该顶掉同一题真正的 AC 代码。
            if pending_code_name:
                marked.add(name)
                codes[name] = text
            elif name not in marked:
                codes[name] = text
            order.append(name)
            pending_code_name = None
            buf = None
            continue
        if buf is not None:
            buf.append(line)

    title = ''
    mt = re.search(r'title:\s*"([^"]+)"', typ_text)
    if mt:
        title = mt.group(1)
    course = ''
    mc = re.search(r'course:\s*"([^"]+)"', typ_text)
    if mc:
        course = mc.group(1)

    return {
        'parts': parts,
        'questions': questions,
        'sections': sections,
        'images': {k: v for k, v in images.items() if v},
        'disabled_images': disabled,
        'codes': codes,
        'code_order': order,
        'title': title,
        'course': course,
    }


def all_images(info: dict) -> list:
    seen, out = set(), []
    for v in info['images'].values():
        for p in v:
            if p not in seen:
                seen.add(p)
                out.append(p)
    return out


if __name__ == '__main__':
    import sys
    info = parse(open(sys.argv[1], encoding='utf-8').read())
    print('course/title:', info['course'], '/', info['title'])
    print('parts:', info['parts'])
    for q, n, p in info['questions']:
        print('  %-8s %-22s [%s] imgs=%d code=%s'
              % (q, n, p, len(info['images'].get(q, [])), q in info['codes']))
    print('section images:', {k: v for k, v in info['images'].items() if k.startswith('section:')})
    print('total images:', len(all_images(info)))
    for path, where in info.get('disabled_images', []):
        print('  被注释掉的图: %s  [%s]' % (path, where))
