#!/usr/bin/env python3
"""一条命令把「完善笔记」的**机器侧**全跑完（v14）。

## 为什么

以前开一讲要按顺序敲六条命令（抓纪要 → 抽图 → 题面卡 → 图件样式 → 骨架 → brief），
顺序错了就报错、忘了 `--append` 就静默出一份没底色的页面。**这六步全都是机械的**，
不该占人的时间，更不该占人的注意力。

```
python scripts/bootstrap.py --root .                      # 纪要已抓过
python scripts/bootstrap.py --root . --recap <分享链接>    # 顺带抓纪要
```

跑完给一张「现在还差什么」的清单：TODO 几处、几个图没归属、哪张题面卡缺。

## 它不是「一键交付」

产物仍是**骨架 + 预填**：图要人搬、课堂原话要人写、副标题要人定。
`bootstrap.py` 只做掉「谁都能照着做、但每次都要重做一遍」的那部分。

## 失败即停

每一步都检查退出码：`gen_figure_css.py` 的「成环 / `@media all`」、
`gen_spec.py` 的「残留物」都是硬错，遇到就停——不停的话后面全是白跑。
"""
import argparse
import glob
import io
import json
import os
import re
import subprocess
import sys
import time

def _qids(text):
    """文本里出现的洛谷题号（A1234 / B2001 这种）。"""
    return {m.upper() for m in re.findall(r'\b([AB]\d{4})\b', text or '')}


def recap_mismatch(typ_text, recap_text):
    """这份纪要讲的**不是**这一讲吗？→ (判断为错配, 说明)。

    为什么要判（v15.46 实测）：算法七第 10 讲 `纪要链接.txt` 里那条分享链接
    指向的是**另一次录音**（「从双指针到状态压缩」），而这一讲的 typ 是
    「第10讲 组合数学」。照它 `--recap <链接>` 跑完，产物标题仍是组合数学、
    正文里却混进 `状态压缩` ×5 / `双指针` ×7，而 verify **全部通过**——
    它只校验结构（题卡数、图件数、id 唯一），管不到「图讲的是不是这门课」。
    这正是 pitfalls 里最贵的一类：页面看起来完美，讲的是别的内容。

    判据用**题号交集**而不是标题关键词：一讲的纪要标题常常是主题短语
    （「树形 DP：在树上做动态规划」），与 typ 标题（「第12讲 树形DP」）字面并不相同，
    按关键词判会把好纪要判红。题号是硬编号：纪要提到哪几道题，typ 里就该有哪几道。
    任一侧没有题号时**不下判断**（一次不能判的检查，比一次误报便宜）。
    """
    t, r = _qids(typ_text), _qids(recap_text)
    if not t or not r:
        return False, '（任一侧没有题号，跳过主题核对）'
    common = t & r
    if common:
        return False, '（纪要题号 %d 个，与 typ 重合：%s）' % (len(r), '、'.join(sorted(common)[:4]))
    return True, ('纪要里的题号 %s 与 typ 的 %s **一个都不重合**'
                  % ('、'.join(sorted(r)[:5]), '、'.join(sorted(t)[:5])))


HERE = os.path.dirname(os.path.abspath(__file__))


def _typ_of(root):
    """这一讲的 typ 路径：优先 `课堂笔记.typ`，否则同目录的 `*笔记*.typ`。

    v15.45 实测：算法七第 10 讲的 typ 叫 `算法七_10笔记.typ`（当年手写页面
    就是这么命名的），写死 `课堂笔记.typ` 会让「接手已有成品」在第 0 步就失败。
    """
    p = os.path.join(root, '课堂笔记.typ')
    if os.path.exists(p):
        return p
    c = sorted(glob.glob(os.path.join(root, '*笔记*.typ')))
    return c[0] if c else p
PY = sys.executable

try:
    import _console; _console.utf8()      # noqa: E402
except ImportError:
    pass

# v15：依赖自检与解释器透明升级。缺 playwright/pillow 时不再抛裸 traceback，
# 而是切到 doctor 记录过的解释器（见 _deps.py），切不过去就打印一条能粘的修法。
try:
    import _deps; _deps.ensure()
except SystemExit:
    raise
except Exception as _e:      # _deps 自己出问题时别把脚本一起带崩
    print('! _deps 自检异常：%s' % _e)


def run(step, args, cwd, allow_fail=False):
    """跑一个子脚本：**默认在本进程里 `runpy`**（v15），省掉每次的解释器启动。

    六个步骤各起一次 `python`，Windows 上每次约 0.7 s（杀毒 + 解释器 + 导入
    site-packages），六步就 4 s——比这六步真正的计算还多。本进程跑完一轮
    实测从 **4.2 s** 掉到 **1.0 s**（v12 在 iterate 上做的同一件事）。
    `CNOTE_NO_INPROC=1` 退回子进程，出怪问题时用。
    """
    t = time.time()
    script, argv = args[0], args[1:]
    out, rc = '', 0
    inproc = (not os.environ.get('CNOTE_NO_INPROC') or
              os.environ.get('CNOTE_NO_INPROC') in ('0', 'false'))
    if inproc:
        import contextlib
        import io as _io
        import runpy
        import traceback
        buf = _io.StringIO()
        old_argv, old_cwd = sys.argv[:], os.getcwd()
        try:
            os.chdir(cwd)
            sys.argv = [script] + argv
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                runpy.run_path(script, run_name='__main__')
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
            if not isinstance(e.code, (int, type(None))):
                buf.write(str(e.code))
        except Exception:                            # 进程内炸了就退子进程重跑
            sys.argv, _ = old_argv, os.chdir(old_cwd)
            out = buf.getvalue() + traceback.format_exc()
            r = subprocess.run([PY] + args, cwd=cwd, capture_output=True,
                               text=True, encoding='utf-8', errors='replace')
            out += (r.stdout or '') + (r.stderr or '')
            rc = r.returncode
        finally:
            sys.argv[:] = old_argv
            try:
                os.chdir(old_cwd)
            except OSError:
                pass
        out = out or buf.getvalue()
    else:
        r = subprocess.run([PY] + args, cwd=cwd, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        out = (r.stdout or '') + (r.stderr or '')
        rc = r.returncode
    dt = time.time() - t
    ok = rc == 0
    print('%s %-10s %5.1fs  %s' % ('✓' if ok else '✗', step, dt,
                                   out.strip().split(chr(10))[-1][:72] if out.strip()
                                   else ''))
    # 成功时只打最后一行，会把子脚本的 `!` 提醒吞掉——而「保留手写分段」这类
    # 提示恰恰是**必须看见**的（看不见就会以为重建过了）。只回显 `!` 开头的行。
    if ok:
        for ln in out.split(chr(10)):
            if ln.startswith('!'):
                print('  ' + ln)
    if not ok and not allow_fail:
        print(out[-1200:])
        sys.exit('%s 失败（退出码 %d）—— 修完再跑 bootstrap' % (step, rc))
    return ok, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--build-dir', default='.build')
    ap.add_argument('--recap', default=None, help='r.qq.com 分享链接（可选）')
    ap.add_argument('--allow-mismatch', action='store_true',
                    help='纪要题号与 typ 零重合时仍然继续（默认拒绝：可能抓的是别一讲的录音）')
    ap.add_argument('--force', action='store_true', help='覆盖已存在的分段文件')
    ap.add_argument('--force-hand', action='store_true',
                    help='连手写正文也覆盖（默认拒绝：先看 scaffold 的提示）')
    ap.add_argument('--accept-legacy', action='store_true',
                    help='这讲的 .build 是 v14 之前的布局（无 build.json）：'
                         '整目录改名为 .build.legacy-<时间戳> 保留后重建')
    ap.add_argument('--no-place', action='store_true',
                    help='不自动搬图（默认按「纪要小节 → 题号」自动归位）')
    ap.add_argument('--no-prefill', action='store_true',
                    help='不把 typ 的正文预填进题卡（typ 里没有讲解时用）')
    ap.add_argument('--no-brief', action='store_true',
                    help='不把 .build/brief.md 打到输出里（finish/重建时用）')
    a = ap.parse_args()

    root = os.path.abspath(a.root)
    bdir = os.path.join(root, a.build_dir)
    t0 = time.time()
    print('=== bootstrap：%s ===' % root)

    # 0) 旧布局护栏（v15.42 / 判据 v15.44）。放到第一步之前：scaffold 在最后一步才拒，
    #    那时图件/题面卡/figure.css 已经白跑一遍，目录里多出一堆用不上的产物。
    #
    #    判据 = 「build.json 里没有 typ」，不是「没有 build.json」。
    #    v15.43 实测：算法六第 12 讲的 .build 里 build.json 在，但只有
    #    css/js/out/parts/zoom 五个键（当年那份配置只描述怎么拼装，不记 typ 源）。
    #    按旧判据它不算旧布局 → 这里不改名 → 图件抽进当前 .build → 最后 scaffold
    #    才认出旧 schema 并把整个目录改名 → 刚抽的 .build/svg 一起被搬走 →
    #    scaffold 报「.build/svg/ 空」。**两处判据必须同一个口径。**
    legacy_why, legacy = None, []
    cfg_path = os.path.join(bdir, 'build.json')
    if os.path.isdir(bdir):
        if not os.path.exists(cfg_path):
            legacy_why = '没有 build.json'
        else:
            try:
                with io.open(cfg_path, encoding='utf-8') as f:
                    _cfg = json.load(f)
            except (OSError, ValueError):
                _cfg = None
            if not (isinstance(_cfg, dict) and _cfg.get('typ')):
                legacy_why = 'build.json 里没有 typ（旧 schema）'
        legacy = [f for f in os.listdir(bdir)
                  if f.endswith('.html') or f in ('build.py', 'part1_head.py')]

    if legacy_why and (legacy or legacy_why != '没有 build.json'):
        if a.accept_legacy:
            # 改名必须发生在**任何一步之前**：图件（.build/svg）、题面卡（.build/spec）
            # 都是第 1~4 步抽进当前 .build 的；改晚了一步就会把它们一起搬走，
            # 紧接着 scaffold 报「.build/svg/ 空」——实测踩过。
            kept = os.path.join(root, a.build_dir + '.legacy-' + time.strftime('%Y%m%d-%H%M%S'))
            os.rename(bdir, kept)
            os.makedirs(bdir, exist_ok=True)
            print('! 旧布局 .build 已整目录改名保留：%s（没有删除）'
                  % os.path.basename(kept))
        else:
            sys.exit('这讲的 .build 是 v14 之前的布局（%s）：%s\n'
                     '当前工具链无法原地重建它（分段里的键名 IMG_A1487 / SVG_BOARD 与新配置对不上）。\n'
                     '  ① 不重建：成品 HTML 已经是好的；改正文用 gen_typ_body.py 或直接改页面\n'
                     '  ② 真要重建：bootstrap --force --accept-legacy'
                     '（旧 .build 整目录改名为 .build.legacy-<时间戳> 保留，不删）'
                     % (legacy_why, '、'.join(sorted(legacy)[:8]) or '(无旧分段文件名)'))

    # 1) 纪要
    recaps = sorted(glob.glob(os.path.join(root, '.recap', '*.html')))
    if a.recap:
        run('recap', [os.path.join(HERE, 'qq_recap.py'), a.recap,
                      '-o', os.path.join(root, '.recap')], root)
        recaps = sorted(glob.glob(os.path.join(root, '.recap', '*.html')))
    if not recaps:
        sys.exit('没有 .recap/*.html —— 先跑 qq_recap.py，或用 --recap <链接>')
    recap = recaps[-1]
    print('  纪要：%s' % os.path.basename(recap))
    if len(recaps) > 1:
        # 选法是「按文件名排序的最后一份」。多份纪要多半是上一讲没清理，
        # 选错会安静地产出「别的讲次」的内容——这里必须让人看见。
        print('  ! .recap/ 里有 %d 份纪要，用的是按文件名排序的最后一份：%s'
              % (len(recaps), os.path.basename(recap)))
        print('    其余：%s —— 不是这一讲的请删掉或移走'
              % '、'.join(os.path.basename(p) for p in recaps[:-1]))

    # 1b) 主题核对：这份纪要是不是这一讲的（v15.46）
    bad, why = recap_mismatch(
        io.open(_typ_of(root), encoding='utf-8', errors='replace').read(),
        io.open(recap, encoding='utf-8', errors='replace').read())
    print('  主题核对：%s' % why)
    if bad and not a.allow_mismatch:
        sys.exit(
            '这份纪要讲的**不是这一讲**：%s\n'
            '  链接/文件很可能还停在另一次录音上（`纪要链接.txt` 是手抄的，容易串）。\n'
            '  ① 换成这一讲的链接重抓：qq_recap.py <正确链接> -o .recap/\n'
            '  ② 确认就是这一讲（只是题号出题方式不同）：加 --allow-mismatch'
            % why)

    # 2) 图件
    run('figures', [os.path.join(HERE, 'extract_figures.py'), recap,
                    '-o', os.path.join(bdir, 'svg')], root)

    # 3) 题面卡：自动找 班测/*/ 里带 .md 的那一份
    banks = []
    for d in glob.glob(os.path.join(root, '班测', '*')):
        if os.path.isdir(d) and glob.glob(os.path.join(d, '*.md')):
            banks.append(d)
    if banks:
        bank = max(banks, key=lambda d: len(glob.glob(os.path.join(d, '*.md'))))
        run('specs', [os.path.join(HERE, 'gen_spec.py'), bank, '--all',
                      '--out', os.path.join(bdir, 'spec'), '--force'], root)
    else:
        print('! specs     跳过：班测/ 下没有 .md（题面卡得手写或从作业/ 里取）')

    # 3b) 作业题（不在班测里，如「作业讲解」那一题）也补题面卡：
    #     按 typ 的题号去 作业/**/<题号>*.md 找，找到就单独生成。
    have = {os.path.basename(p).split('.')[0]
            for p in glob.glob(os.path.join(bdir, 'spec', '*.spec.html'))}
    missing_spec = []
    try:
        sys.path.insert(0, HERE)
        import typ_skeleton as _ts
        qids = [q for q, _, _ in _ts.parse(
            open(_typ_of(root), encoding='utf-8').read())
            ['questions']]
    except Exception:                          # noqa: BLE001
        qids = []
    miss = [q for q in qids if q not in have]
    for q in miss:
        cand = glob.glob(os.path.join(root, '作业', '**', q + '*.md'),
                         recursive=True)
        if cand:
            ok = run('specs:' + q, [os.path.join(HERE, 'gen_spec.py'), cand[0],
                                    '--out', os.path.join(bdir, 'spec'), '--force'],
                     root, allow_fail=True)[0]
            if not ok:
                # 生成器因为「残留物」（LaTeX / Markdown 图片）拒绝写盘是**预期**的：
                # 宁可没有卡，也不要一张公式已经错了的卡（pitfalls C5）。
                print('  ! %s 的题面卡没生成（生成器判了残留物）—— 照 .spec 的四个'
                      ' spec-row 手写四行，别去改班测的 .md（改了下次拉题又回来）' % q)
                missing_spec.append(q)

    # 3c) 题面卡的「任务」一行：`gen_spec.py` 只会拿描述的末句兜底，常常是
    #     「（这里写一句话的任务概括）」或「特别地，如果不能满足…」。
    #     教师的 typ 里 `*目的*：…` 那句话本来就是最好的任务概括 —— 直接搬（v14）。
    try:
        sys.path.insert(0, HERE)
        import typst_html as _th
        pre = _th.parse_lesson(open(_typ_of(root),
                                    encoding='utf-8').read())
        fixed = []
        for q, v in pre.items():
            fp = os.path.join(bdir, 'spec', q + '.spec.html')
            if not (os.path.exists(fp) and v.get('purpose')):
                continue
            s = open(fp, encoding='utf-8').read()
            m = re.search(r'(<span class="spec-k">任务</span><span class="spec-v">)'
                          r'(.*?)(</span>)', s, re.S)
            if not m:
                continue
            cur = m.group(2)
            if not ('这里写一句话' in cur or len(cur) > 90 or '特别地' in cur):
                continue
            new = re.sub(r'<[^>]+>', '', v['purpose']).strip()
            s = s[:m.start(2)] + new + s[m.end(2):]
            open(fp, 'w', encoding='utf-8').write(s)
            fixed.append(q)
        if fixed:
            print('  题面卡「任务」行按 typ 的目的改写：%s' % ' '.join(fixed))
    except Exception as ex:                      # noqa: BLE001 —— 只是锦上添花
        print('  ! 任务行自动改写跳过：%s' % ex)

    # 4) 图件样式（--append 绝不能省）
    run('figure.css', [os.path.join(HERE, 'gen_figure_css.py'), recap,
                       '-o', os.path.join(bdir, 'figure.css'),
                       '--append', os.path.join(HERE, '..', 'assets', 'figure.css')],
        root)

    # 5) 骨架（默认预填 typ 的正文）
    args = [os.path.join(HERE, 'scaffold.py'), '--root', root,
            '--build-dir', a.build_dir]
    if a.force:
        args.append('--force')
    if a.force_hand:
        args.append('--force-hand')
    if a.accept_legacy:
        args.append('--accept-legacy')
    if not a.no_prefill:
        args.append('--prefill')
    run('scaffold', args, root)

    # 6) 图件归位（v15：按「纪要小节 → 题号」自动，不再让人写映射表）
    #    必须在 brief 之前：brief 的「图件」表要把**归位后**的状态报出来。
    placed = None
    if not a.no_place:
        ok, out = run('place', [os.path.join(HERE, 'place_figures.py'),
                                '--root', root, '--build-dir', a.build_dir,
                                '--auto'], root, allow_fail=True)
        placed = out
        for ln in out.strip().split('\n'):
            if ln.startswith('  ') and '→' in ln:
                print('    %s' % ln.strip())

    # 7) brief
    run('brief', [os.path.join(HERE, 'gen_brief.py'), '--root', root,
                  '--build-dir', a.build_dir], root)
    # 7b) typ 正文草稿（v15.2）：纪要原文按题转成 typ 段落，人只改语气
    run('typ-draft', [os.path.join(HERE, 'gen_typ_draft.py'), '--root', root,
                      '--build-dir', a.build_dir], root, allow_fail=True)

    # ---- 现在还剩什么 ----
    todos = parts_flags = sub_todo = 0
    for p in glob.glob(os.path.join(bdir, '[pt]*.html')):
        s = open(p, encoding='utf-8').read()
        sub_todo += s.count('class="part-sub">TODO')
        # 黄底（`.todo`）与字面 `TODO`（qtag / part-sub / 易错点 callout）都要数：
        # 只数类名会打印「0 处」而页面上还剩 6 处（v15.3，与 pitfalls C29 同一类错）。
        todos += (len(re.findall(r'class="todo"', s))
                  + len(re.findall(r'>TODO', s))
                  - len(re.findall(r'class="todo">TODO', s)))
        if '图解（待归位）' in s:
            parts_flags = 1
    print('')
    # 预填了多少字：这是「人还要写多少」的最直接指标（v15 加）
    try:
        sys.path.insert(0, HERE)
        import typst_html as _th
        pre = _th.parse_lesson(open(_typ_of(root),
                                    encoding='utf-8').read())
        chars = sum(len(re.sub(r'<[^>]+>', '', v['purpose'] + v['body']))
                    for v in pre.values())
        if chars:
            print('预填：%d 张卡 / 约 %d 字（摘自 typ 的讲解；核对语气即可）'
                  % (sum(1 for v in pre.values() if v['body']), chars))
        elif pre:
            # 有题、却一个字都没预填：多半是小节名没被认出来（v15.3 实测
            # 19 份真实 typ 里 18 份踩这一条）。给一行能直接跑的判据，
            # 别让人以为「这讲确实没写」而照旧手打 2000 字。
            print('! 预填 0 字：typ 里解析到了 %d 题，但正文没取到——'
                  '先跑 selftest.py --prefill 确认解析器没退化，再看小节名'
                  '（`关键思路` / `思路` 都认）' % len(pre))
    except Exception:
        pass
    print('机器侧完成，用时 %.1fs' % (time.time() - t0))
    print('还剩：')
    print('  · TODO %d 处（黄底与字面都算，`verify.py` 会逐条数）' % todos)
    if parts_flags:
        print('  · 一个「图解（待归位）」PART —— 图搬进题卡后要连 build.json 一起删')
    print('  · 题面卡的「任务」行若还是「（这里写一句话的任务概括）」→ 自己改成一句话')
    if sub_todo:
        print('  · %d 个 PART 副标题还是 TODO（typ 里那一节没有正文可摘）' % sub_todo)
    if missing_spec:
        print('  · 手写题面卡：%s（.build/spec/<题号>.spec.html，四行）'
              % ' '.join(missing_spec))
    rep = os.path.join(bdir, 'figure-css-report.json')
    if os.path.exists(rep):
        # 这里**不要**再写 `import json`：函数里只要出现一次局部 import，
        # `json` 在整个 main() 里就变成局部名，第 0 步读 build.json 会
        # `UnboundLocalError`（v15.44 实测踩过）。模块顶部已经导入了。
        r = json.load(open(rep, encoding='utf-8'))
        if r.get('unstyled'):
            print('  · 图件里有 %d 个 class 连纪要自己都没样式：%s'
                  '（看一眼是不是「换了名字的同一件东西」，见 A16）'
                  % (len(r['unstyled']), ' '.join(r['unstyled'])))
    print('')
    # 把 brief 直接打出来：它本来就要读，放在工具输出里能省掉一次「读文件」往返。
    # 重建（finish）时用 --no-brief 关掉，免得刷屏。
    brief_p = os.path.join(bdir, 'brief.md')
    if not a.no_brief and os.path.exists(brief_p):
        print('\n===== .build/brief.md =====')
        print(open(brief_p, encoding='utf-8').read().rstrip())
        print('===== brief 结束 =====')

    print('下一步：')
    print('  1. 上面的 brief 就是全部材料（每题：纪要原文 + 易错候选 + 图在哪个小节）')
    print('     正文草稿（typ 里没写思路的题）：%s'
          % os.path.join(bdir, 'typ-draft.typ'))
    print('  2. 一次写完整讲的易错点：set_warns.py --check → --stdin；'
          '改一轮：iterate.py --fast')
    print('  3. 收尾一条命令：finish.py（回写 typ → 重建 → 校验 → typst 编译）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
