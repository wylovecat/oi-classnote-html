#!/usr/bin/env python3
"""开讲前 30 秒：这一讲是「10 分钟能交」，还是「40 分钟起」？（v15.31）

## 为什么需要它

v15 之后机器侧已经压到 **0.5~4 s**（`bootstrap` / `iterate` / `finish`），
10 分钟预算的风险**全部移到了开跑之前**——而且每一个都不报错：

| 开跑之前的坑 | 后果 | 出处 |
| --- | --- | --- |
| 缺 playwright / chromium | 第一次跑现场造 venv、试版本，约 10 分钟 | v14.1 |
| `课堂笔记.typ` 是 1.8 KB 空壳，真内容在同班 `算法X_NN笔记.typ` | 整讲预填 0 字，正文全要现写 | D17 |
| typ 的小节名不在别名表（写成 `=== 关键思路`） | 预填静默变 0 字 | C28 / v15.3 |
| 纪要还在生成（`ok=false`）或链接已过期 | 图解 / Demo / 易错候选全没有 | v15.15 |
| 目录里的 `录音转写.txt` 是别的讲次 | 照着写会把整份笔记变成另一讲 | D18 |
| 班测 `*.md` 还没放进来 | 题面卡要手写四行 | `gen_spec` |

这些**都能在开跑前的半分钟里看出来**，而处置完全不同：有的是换一份 typ，
有的是等两分钟再抓，有的是先出骨架版。所以 preflight 只做一件事：
**在花掉那 10 分钟之前，先说清这一讲属于哪一档、卡在哪一条。**

## 它不做的事

- **只读**：不写盘、不建 `.build/`、不落纪要（可以反复跑）；
- **不切换解释器**：`_deps.ensure()` 会 `execv`，预检只报告「该用哪个、缺什么」，
  缺依赖就打印一条 `doctor.py --fix`；
- **不替代 `bootstrap`**：预检绿 ≠ 成品好，它只判「材料与环境的档位」。

## 退出码

| 码 | 含义 |
| --- | --- |
| 0 | 没有阻塞项：按 `bootstrap → set_warns → finish` 走 |
| 1 | 有 `✗` 阻塞项（缺 typ / 0 题 / 图文件缺失 / 缺核心依赖 / 纪要取不到） |
| 2 | 参数或路径错误 |

`--strict` 让 `!` 风险项也返回 1（CI 里用）。

## 用法

```bash
python3 scripts/preflight.py --root <课次目录>
python3 scripts/preflight.py --root . --recap "https://r.qq.com/wetype/voicerecorder?share_token=XXXX"
python3 scripts/preflight.py --root . --offline     # 不联网（纪要只看 .recap/ 里已抓的）
python3 scripts/preflight.py --root . --fast        # 跳过依赖体检（只查材料）
```
"""
import argparse
import datetime
import glob
import os
import re
import shutil
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import typ_skeleton                                        # noqa: E402
import typst_html                                          # noqa: E402
import _typfile                                            # noqa: E402 —— typ 文件名（v15.49）

try:                                                       # Windows 控制台是 GBK
    import _console; _console.utf8()                       # noqa: E402
except ImportError:
    pass

# 一题「有正文」的门槛：一两句话（30~50 字）× 2 段。低于这个数基本还是骨架。
PREFILL_MIN = 120
# 标签列宽（按显示宽度算：CJK 占两列，`%s` 的对齐按字符数算会歪）。
LABEL_W = 13

OK, RISK, BAD, INFO = '✓', '!', '✗', '·'


def _w(s):
    return sum(2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in s)


def _pad(s):
    return s + ' ' * max(0, LABEL_W - _w(s))


def read(p):
    """读文本：先 utf-8，失败再试 GB18030（与 `gen_brief.read` 同一口径）。

    老师的 `课堂笔记.typ` 是 UTF-8；但同目录的 `录音转写.txt` 常常是
    Windows/微信输入法导出的 GBK——预检要是被一个编码打崩，
    它就没机会说出「这份转写是别的讲次」这句最该说的话。
    """
    raw = open(p, 'rb').read()
    for enc in ('utf-8-sig', 'gb18030'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', errors='replace')


def plain(s):
    """去标签 + 去空白，用来数字数（`parse_lesson` 的正文是 HTML 片段）。"""
    return re.sub(r'\s+', '', re.sub(r'<[^>]+>', '', s or ''))


def ago(t):
    d = max(0.0, datetime.datetime.now().timestamp() - t)
    for n, unit in ((60, '秒'), (60, '分钟'), (24, '小时')):
        if d < n:
            return '%d %s前' % (int(d), unit)
        d /= n
    return '%d 天前' % int(d)


def typ_stat(p):
    """读一份 typ 的骨架统计 + 预填覆盖。`--typ` 与同班导出件都走这里。"""
    txt = read(p)
    info = typ_skeleton.parse(txt)
    pre = typst_html.parse_lesson(txt)
    qids = [q for q, _n, _s in info['questions']]
    chars = {}
    for q in qids:
        v = pre.get(q) or {}
        chars[q] = len(plain(v.get('purpose')) + plain(v.get('body')))
    codes = {q: c for q, c in info['codes'].items() if q in qids and c}
    images = typ_skeleton.all_images(info)
    return {
        'path': os.path.abspath(p),
        'info': info,
        'pre': pre,
        'qids': qids,
        'chars': chars,
        'total': sum(chars.values()),
        'covered': sum(1 for q in qids if chars[q] >= PREFILL_MIN),
        'codes': codes,
        'images': images,
        'missing_images': [x for x in images
                           if not os.path.exists(os.path.join(
                               os.path.dirname(os.path.abspath(p)), x))],
        'dup_qids': sorted({q for q in qids if qids.count(q) > 1}),
        'no_main': [q for q, c in codes.items() if 'main' not in c],
    }


def double_stars(txt):
    """typ 里的 `**粗体**`：Typst 只认单星，双星**编译只报警、加粗静默丢失**（A8）。

    两处要跳过：

    - **代码围栏**里的 `**` 是乘方，是合法的；
    - **`//` 注释行**里的 `**` 根本不排版。老师的模板头部就有 3 行这样的说明
      （「标记**之间**会被覆盖…」），15 份真讲实测**每份都被误报 6 处**——
      判据假阳性比漏报更费时间，因为它指向了错误的方向（C13 的同族）。
    """
    n, in_code = 0, False
    for ln in txt.split('\n'):
        if ln.lstrip().startswith('```'):
            in_code = not in_code
            continue
        if in_code or ln.lstrip().startswith('//'):
            continue
        n += ln.count('**')
    return n


def siblings(st):
    """同目录的另一份导出（`算法六_11笔记.typ`）——D17 的救命件。

    老师的 `课堂笔记.typ` 有时只是一个 1.8 KB 模板，真内容在他导出的
    `算法X_NN笔记.typ` 里；此时**整条链照旧以 `课堂笔记.typ` 为真源**，
    只是先把那份复制过来（`cp` 一行，比重新问老师快）。
    """
    out = []
    for p in sorted(glob.glob(os.path.join(os.path.dirname(st['path']), '*笔记*.typ'))):
        if os.path.abspath(p) == st['path']:
            continue
        try:
            s = typ_stat(p)
        except Exception:                    # noqa: BLE001 —— 别人留下的坏文件不该带崩预检
            continue
        s['rel'] = os.path.basename(p)
        out.append(s)
    return out


def spec_index(root):
    """班测 + 作业的 `*.md` → 题号。**只读文件名与首行**，不解析整张题面。

    两个来源缺一不可（与 `bootstrap.py` 的两处 glob 同一口径）：

    - `班测/**` —— 当堂测的题；
    - `作业/**` —— 「作业讲解」那一节讲的题（如算法七第 9 讲的 A1663 在
      `作业/08_作业/A1663.md`）。只扫班测会稳定地误报「缺 1 张题面卡」。
    """
    import gen_spec                          # 复用 TITLE 正则，别再写一份
    out = {}
    paths = (glob.glob(os.path.join(root, '班测', '**', '*.md'), recursive=True)
             + glob.glob(os.path.join(root, '作业', '**', '*.md'), recursive=True))
    for p in paths:
        m = re.search(r'[A-Za-z]+\d{3,4}[A-Za-z0-9]*', os.path.basename(p))
        if not m:
            mt = gen_spec.TITLE.search(read(p)[:2000])
            m = re.match(r'[A-Za-z]+\d{3,4}[A-Za-z0-9]*', mt.group(1)) if mt else None
        if m:
            out.setdefault(m.group(0), p)
    return out


def _month_day(s):
    m = re.search(r'(\d{1,2})\s*月\s*(\d{1,2})\s*日', s or '')
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r'\d{4}-(\d{1,2})-(\d{1,2})', s or '')
    if m:
        return int(m.group(1)), int(m.group(2))
    return None


def _bigrams(s):
    s = re.sub(r'[\s\W_]+', '', s or '')
    return {s[i:i + 2] for i in range(len(s) - 1)}


def recap_state(root, link, offline):
    """纪要的现状：链接能不能取到 / `.recap/` 里有没有已抓的那份。

    **链接取不到不等于没材料**：`.recap/` 里常常已经躺着上一轮抓的那份
    （同一套流程重跑时就是这样）。所以链接失败只记成 `warn`，
    有本地副本就继续用；两边都没有才是 `err`（阻塞）。
    """
    out = {'html': None, 'ts': None, 'err': '', 'warn': '', 'note': '',
           'src': '', 'mtime': None}
    link_err = ''
    if link and offline:
        out['note'] = '--offline：跳过分享链接检查'
    elif link:
        import qq_recap
        try:
            # 预检只要「现在能不能取到」：1 次、8 s 超时。
            # 失败不重试——重试是 `bootstrap` 该干的事（v15.15）。
            res = qq_recap.fetch(qq_recap.token_of(link), tries=1, timeout=8)
        except SystemExit as e:            # fetch 用 SystemExit 报「链接失效」
            link_err = re.sub(r'（重试 \d+ 次）', '',
                              str(e).strip().split('\n')[0])
        except Exception as e:             # noqa: BLE001 —— 网络异常一律转成一句话
            link_err = '取纪要时出错：%s' % e
        else:
            if not res.get('ok') or not res.get('html'):
                link_err = '接口 ok=false / html 为空——纪要还在生成，或已被删除'
            else:
                out['html'] = res['html']
                out['ts'] = res.get('createTimeMs')
                out['src'] = '分享链接'

    if out['html'] is None:
        local = sorted(glob.glob(os.path.join(root, '.recap', '*.html')),
                       key=os.path.getmtime)
        if local:
            p = local[-1]
            out['html'] = read(p)
            out['src'] = os.path.relpath(p, root).replace('\\', '/')
            out['mtime'] = os.path.getmtime(p)
            out['warn'] = link_err
        elif link_err:
            out['err'] = link_err
        else:
            out['note'] = ('`.recap/` 是空的，也没给 `--recap`：能铺场，'
                           '但**没有图解 / 交互 Demo / 课堂原话**')
    return out


def recap_title(html):
    m = re.search(r'<title[^>]*>(.*?)</title>', html or '', re.S)
    if not m:
        m = re.search(r'<h[12][^>]*>(.*?)</h[12]>', html or '', re.S)
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', m.group(1))).strip() if m else ''


def transcript_row(root, info):
    """`录音转写.txt` 到底是不是这一讲的——**复用 `gen_brief` 的唯一实现**（D18）。"""
    if not os.path.exists(os.path.join(root, '录音转写.txt')):
        return None
    import gen_brief
    msg = gen_brief.transcript_note(root, info)
    if not msg:
        return None
    return (RISK if msg.startswith('!') else OK, '录音转写', msg.lstrip('!').strip())


def env_rows(fast):
    """环境体检：解释器 / 依赖 / chromium / typst。返回 rows。

    不 `execv`——预检跑完还要继续打印，切换解释器由真正干活的脚本做。
    依赖探针走 `doctor.probe()` 的子进程：它顺便把 chromium 的真实路径查出来，
    而 `import playwright` 本身查不到「浏览器没装」这件事。
    """
    rows = []
    try:
        import _deps
        target = _deps.interp()
    except Exception:                        # noqa: BLE001
        target = sys.executable
    switched = os.path.abspath(target) != os.path.abspath(sys.executable)
    rows.append((INFO, '解释器',
                 '%s%s' % (target, '（当前缺依赖时脚本会自动切过去）' if switched else '')))

    typst = shutil.which('typst')
    rows.append((OK if typst else RISK, 'typst',
                 typst or '没装：回写 typ 后不能 `typst compile` 验证（其余步骤不受影响）'))
    if fast:
        rows.append((INFO, '依赖', '--fast：跳过体检（假定 `doctor.py` 已经绿）'))
        return rows

    try:
        import doctor
        info = doctor.probe(target)
    except Exception as e:                   # noqa: BLE001
        rows.append((RISK, '依赖', '体检失败：%s' % e))
        return rows
    if info is None:
        rows.append((BAD, '依赖', '这个解释器连 import 都跑不起来：%s' % target))
        return rows

    core = [k for k in ('PIL', 'bs4', 'lxml') if info.get(k) != 'ok']
    if core:
        rows.append((BAD, '核心依赖', '缺 %s —— `python3 scripts/doctor.py --fix`'
                     % ' '.join(core)))
    else:
        rows.append((OK, '核心依赖', 'pillow / bs4 / lxml 都在'))

    brow = []
    if info.get('playwright') != 'ok':
        brow.append('playwright 缺')
    if str(info.get('chromium', '')).startswith('缺'):
        brow.append('chromium 缺')
    if brow:
        rows.append((RISK, '浏览器层',
                     '%s —— `python3 scripts/doctor.py --fix`；只是查不了交互/版面，'
                     '`build` + `verify` 仍可跑' % '，'.join(brow)))
    else:
        rows.append((OK, '浏览器层', info.get('chromium')))
    if info.get('pymupdf') != 'ok':
        rows.append((INFO, 'pymupdf', '没装：只有 `--pdf` 的打印体检需要它'))
    return rows


def estimate(st, sibs, missing_specs, rec):
    """把「预填覆盖 + 同班导出 + 题面卡 + 纪要」折成一句预计耗时。

    阈值来自十讲真实数据（`references/real-runs.md`）：预填 1524~5357 字、
    5 题时人工约 10~25 分钟；预填 0 字（空壳）在有同班导出件的那一讲约 20~30 分钟，
    连导出件都没有就只能自己搭骨架（v15.1 实测 25 分钟起）。**这是估计，不是判据。**
    """
    n = len(st['qids'])
    if n == 0:
        return '—', 'typ 里没解析出题号（模板 / 空壳），先把这一讲的内容导出来'
    avg = st['total'] // n
    covered = st['covered']
    rich = max(sibs, key=lambda s: s['total'], default=None)
    if covered == n and avg >= 250:
        label = '10~15 分钟（草稿档）'
        why = '预填覆盖 %d/%d 题、共 %d 字：人工只剩易错点 + 改语气 + 核图' % (
            covered, n, st['total'])
    elif covered == n:
        label = '12~18 分钟'
        why = '每道题都有正文，但偏短（每题均 %d 字）：要补细节' % avg
    elif covered * 100 >= n * 60:
        label = '15~25 分钟'
        why = '预填覆盖 %d/%d 题：没覆盖的那几题要现写' % (covered, n)
    elif rich and rich['total'] > st['total']:
        label = '20~30 分钟'
        why = '本讲 typ 只有 %d 字（%d/%d 题），但同目录 `%s` 有 %d 字——先换它' % (
            st['total'], covered, n, rich['rel'], rich['total'])
    elif covered == 0:
        label = '35~45 分钟'
        why = '预填 0 字、也没有更富的同班导出件：正文要自己搭'
    else:
        label = '25~35 分钟'
        why = '预填只覆盖 %d/%d 题（共 %d 字）' % (covered, n, st['total'])
    notes = []
    if missing_specs:
        notes.append('+%d 张题面卡' % missing_specs)
    if not rec['html']:
        notes.append('无纪要，质量降一档')
    if notes:
        label += '（%s）' % '；'.join(notes)
    return label, why


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.', help='课次目录（含 课堂笔记.typ）')
    ap.add_argument('--typ', default=None, help='typ 路径（默认 <root>/课堂笔记.typ）')
    ap.add_argument('--recap', default=None, help='r.qq.com 分享链接或 token（只查，不落盘）')
    ap.add_argument('--offline', action='store_true', help='不联网（纪要只看 .recap/）')
    ap.add_argument('--fast', action='store_true', help='跳过依赖体检（只查材料）')
    ap.add_argument('--strict', action='store_true', help='`!` 风险项也返回 1')
    a = ap.parse_args()

    root = os.path.abspath(a.root)
    if not os.path.isdir(root):
        sys.exit('课次目录不存在：%s' % root)
    # 默认按 `build.json` 的 typ → `课堂笔记.typ` → `*笔记*.typ` 找（v15.49）。
    # 写死 `课堂笔记.typ` 时，叫 `算法X_NN笔记.typ` 的讲次会被预检报成「没有 typ」，
    # 而 bootstrap/scaffold/iterate 都认得出来——同一讲两套结论。
    typ_path = (os.path.abspath(a.typ) if a.typ
                else _typfile.typ_of(root))

    print('=== oi-classnote-html 开讲前预检 ===')
    print('课次  %s' % root)
    print('typ   %s' % (typ_path if os.path.exists(typ_path) else '（不存在）'))

    blockers, risks = [], []

    def row(status, label, msg):
        print('  %s %s %s' % (status, _pad(label), msg))
        if status == BAD:
            blockers.append(label)
        elif status == RISK:
            risks.append(label)

    # ---- 1 环境 -------------------------------------------------------------
    print('\n[1] 环境')
    for st_, label, msg in env_rows(a.fast):
        row(st_, label, msg)

    # ---- 2 typ --------------------------------------------------------------
    print('\n[2] typ 骨架')
    st = None
    if not os.path.exists(typ_path):
        row(BAD, 'typ', '没有 `课堂笔记.typ` —— 先把教师的 typ 放进来，或用 `--typ` 指定')
    else:
        st = typ_stat(typ_path)
        info = st['info']
        n = len(st['qids'])
        row(OK if n else BAD, '骨架', 'PART %d / 题 %d / AC 代码 %d / 板书图 %d' % (
            len(info['parts']), n, len(st['codes']), len(st['images'])))
        if not n:
            row(BAD, '题号', 'typ 里没有解析出题号（模板 / 只导出了空壳？）')
        if st['total']:
            row(OK if st['covered'] == n else RISK, '预填',
                '%d/%d 题有正文，共 %d 字（每题均 %d 字）' % (
                    st['covered'], n, st['total'], st['total'] // max(1, n)))
        else:
            row(RISK, '预填', '0 字：`bootstrap` 出来会是满页黄底 TODO')
        if st['missing_images']:
            row(BAD, '板书图', '引用了但文件不存在：%s' % ' '.join(st['missing_images']))
        elif st['images']:
            row(OK, '板书图', '%d 张文件都在' % len(st['images']))
        if st['dup_qids']:
            row(RISK, '题号', '重复：%s —— 后面那张会顶掉前面那张' % ' '.join(st['dup_qids']))
        if st['no_main']:
            row(RISK, 'AC 代码', '%s 的代码里没有 main —— 确认不是讲解片段顶替'
                % ' '.join(st['no_main']))
        disabled = info.get('disabled_images') or []
        if disabled:
            row(INFO, '注释掉的图', '%d 张：%s' % (
                len(disabled), ' '.join('img/' + os.path.basename(x[0]) for x in disabled)))
        stars = double_stars(read(typ_path))
        if stars:
            row(RISK, '双星', '%d 处 `**粗体**` —— Typst 只认单星，加粗会静默丢失（A8）'
                % stars)
        txt = read(typ_path)
        meta = [k for k, v in (('course', info.get('course')), ('title', info.get('title')))
                if not v]
        meta += [k for k in ('date', 'author') if not re.search(r'%s:\s*"[^"]+"' % k, txt)]
        if meta:
            row(RISK, 'front-matter', '缺 %s —— 产物文件名 / 首屏 meta / 页脚会留 TODO'
                % ' '.join(meta))
        else:
            row(OK, 'front-matter', 'course / title / date / author 都在')

    # ---- 3 同班导出件 / 题面卡 ---------------------------------------------
    print('\n[3] 同班导出件与题面卡')
    sibs = siblings(st) if st else []
    if sibs:
        for s in sibs:
            row(OK, '导出件', '%s：题 %d / 代码 %d / 图 %d / 预填 %d 字' % (
                s['rel'], len(s['qids']), len(s['codes']), len(s['images']), s['total']))
        rich = max(sibs, key=lambda s: s['total'])
        if st and not st['codes'] and rich['codes'] and not st['total']:
            row(RISK, '真源', '本讲 typ 是空壳，`%s` 里才有内容 —— 建议先 '
                '`cp "%s" 课堂笔记.typ`（D17）' % (rich['rel'], rich['rel']))
    else:
        row(INFO, '同班备份', '同目录没有其它 `*笔记*.typ`（没有可比对的备份）')

    specs = spec_index(root)
    missing_specs = []
    if st and st['qids']:
        missing_specs = [q for q in st['qids'] if q not in specs]
        if not missing_specs:
            row(OK, '题面卡', '%d/%d 题有班测 / 作业 `*.md`' % (len(st['qids']), len(st['qids'])))
        else:
            row(RISK, '题面卡', '缺 %d 张：%s —— `gen_spec.py` 生成（班测/ 与 作业/ 都找），或手写四行 `.spec`'
                % (len(missing_specs), ' '.join(missing_specs)))
    if os.path.isdir(os.path.join(root, '作业')):
        row(OK, '作业目录', '有 `作业/`（作业讲解那一节可以进 PART）')
    else:
        row(INFO, '作业目录', '没有 `作业/`（不影响，作业讲解是条件节）')

    # ---- 4 纪要 -------------------------------------------------------------
    print('\n[4] 纪要')
    rec = recap_state(root, a.recap, a.offline)
    if rec['err']:
        row(BAD, '纪要', rec['err'].replace('\n', ' '))
        row(INFO, '兜底', '打开分享页把 HTML 存进 `.recap/`，`bootstrap` 不需要网络（v15.15）')
    elif rec['html']:
        if rec['warn']:
            row(RISK, '分享链接', '%s —— 现在用的是 `.recap/` 里那份，核对是不是这一讲'
                % rec['warn'])
        figs = len(re.findall(r'data-visual-id="', rec['html']))
        extra = '（%s）' % ago(rec['mtime']) if rec.get('mtime') else ''
        row(OK, '纪要', '%s%s：%d 个图件%s' % (
            rec['src'] or '分享链接', extra, figs,
            '' if figs else ' —— 纯文字纪要，没有图解/Demo 可复用'))
        if rec.get('ts'):
            dt = datetime.datetime.fromtimestamp(rec['ts'] / 1000)
            row(INFO, '纪要时间', dt.strftime('%Y-%m-%d %H:%M') + '（用它比对班次，别猜）')
            if st:
                typm = re.search(r'date:\s*"([^"]+)"', read(typ_path))
                typ_md = _month_day(typm.group(1)) if typm else None
                if typ_md and (dt.month, dt.day) != typ_md:
                    row(RISK, '班次', '纪要 %d/%d 与 typ 的 %d/%d 不是同一天 —— 核对班次'
                        % (dt.month, dt.day, typ_md[0], typ_md[1]))
        title = recap_title(rec['html'])
        if title:
            row(INFO, '纪要标题', title)
        if st and st['qids']:
            # 判据用「纪要正文有没有出现本讲题名 / 题号」，不用标题二字词：
            # 真实讲次的 typ 标题常常是**学科级**的（「第9讲 数学」），
            # 与纪要标题「斐波那契公约数与容斥原理」永远不重合（15 份真讲实测）。
            import gen_brief
            body = re.sub(r'<[^>]+>', ' ', rec['html'])
            hits = [q for q, n, _p in st['info']['questions']
                    if gen_brief.strong_hit(body, q, n)]
            if hits:
                row(OK, '材料核对', '纪要正文命中本讲 %d/%d 题（%s）' % (
                    len(hits), len(st['qids']), ' '.join(hits)))
            elif title and st['info'].get('title') and (
                    _bigrams(title) & _bigrams(st['info']['title'])):
                row(RISK, '材料核对', '纪要标题对得上，但正文没出现本讲任何题名 —— '
                    '确认这份纪要是本讲的（D18）')
            else:
                row(RISK, '材料核对', '纪要正文没出现本讲任何题名 / 题号，标题也不重合 —— '
                    '可能放着别的讲次的纪要（D18）')
    else:
        row(RISK, '纪要', rec['note'])

    if st:
        tr = transcript_row(root, st['info'])
        if tr:
            row(tr[0], tr[1], tr[2])

    # ---- 5 结论 -------------------------------------------------------------
    print('\n[5] 结论')
    label, why = (estimate(st, sibs, len(missing_specs), rec) if st
                  else ('—', '没有 typ：先把教师的 `课堂笔记.typ` 放进来'))
    print('  预计  %s' % label)
    print('  依据  %s' % why)
    if not st:
        print('  下一步：先把教师的 `课堂笔记.typ` 放进课次目录（或用 `--typ` 指向它）')
    elif os.path.exists(os.path.join(root, '.build', 'brief.md')):
        print('  已铺场：直接读 `.build/brief.md`，改完跑 `finish.py`（不用再 bootstrap）')
    else:
        r = '.' if root == os.getcwd() else '"%s"' % root
        cmd = 'python scripts/bootstrap.py --root %s' % r
        if a.recap and not rec['warn']:
            cmd += ' --recap "%s"' % a.recap
        print('  下一步：%s' % cmd)
        if rec['warn']:
            print('          （链接现在取不到：先别带 `--recap`，`.recap/` 里那份够用）')
        print('          → 读 brief → `set_warns --stdin` 一次写完成讲易错点 → `finish.py`')

    if blockers:
        print('\n✗ 有 %d 个阻塞项：%s' % (len(blockers), ' '.join(blockers)))
        return 1
    if risks and a.strict:
        print('\n! %d 个风险项（`--strict` 下算失败）：%s' % (len(risks), ' '.join(risks)))
        return 1
    if risks:
        print('\n✓ 没有阻塞项；%d 个风险项已列出，按上面的建议处理即可' % len(risks))
    else:
        print('\n✓ 全部就绪')
    return 0


if __name__ == '__main__':
    sys.exit(main())
