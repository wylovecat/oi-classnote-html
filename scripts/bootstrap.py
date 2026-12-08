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
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable

try:
    import _console; _console.utf8()      # noqa: E402
except ImportError:
    pass


def run(step, args, cwd, allow_fail=False):
    t = time.time()
    r = subprocess.run([PY] + args, cwd=cwd, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    out = (r.stdout or '') + (r.stderr or '')
    dt = time.time() - t
    ok = r.returncode == 0
    mark = '✓' if ok else '✗'
    print('%s %-10s %5.1fs  %s' % (mark, step, dt,
                                   out.strip().split('\n')[-1][:72] if out.strip()
                                   else ''))
    if not ok and not allow_fail:
        print(out[-1200:])
        sys.exit('%s 失败（退出码 %d）—— 修完再跑 bootstrap' % (step, r.returncode))
    return ok, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--build-dir', default='.build')
    ap.add_argument('--recap', default=None, help='r.qq.com 分享链接（可选）')
    ap.add_argument('--force', action='store_true', help='覆盖已存在的分段文件')
    ap.add_argument('--no-prefill', action='store_true',
                    help='不把 typ 的正文预填进题卡（typ 里没有讲解时用）')
    a = ap.parse_args()

    root = os.path.abspath(a.root)
    bdir = os.path.join(root, a.build_dir)
    t0 = time.time()
    print('=== bootstrap：%s ===' % root)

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
    try:
        sys.path.insert(0, HERE)
        import typ_skeleton as _ts
        qids = [q for q, _, _ in _ts.parse(
            open(os.path.join(root, '课堂笔记.typ'), encoding='utf-8').read())
            ['questions']]
    except Exception:                          # noqa: BLE001
        qids = []
    miss = [q for q in qids if q not in have]
    for q in miss:
        cand = glob.glob(os.path.join(root, '作业', '**', q + '*.md'),
                         recursive=True)
        if cand:
            run('specs:' + q, [os.path.join(HERE, 'gen_spec.py'), cand[0],
                               '--out', os.path.join(bdir, 'spec'), '--force'],
                root, allow_fail=True)

    # 3c) 题面卡的「任务」一行：`gen_spec.py` 只会拿描述的末句兜底，常常是
    #     「（这里写一句话的任务概括）」或「特别地，如果不能满足…」。
    #     教师的 typ 里 `*目的*：…` 那句话本来就是最好的任务概括 —— 直接搬（v14）。
    try:
        sys.path.insert(0, HERE)
        import typst_html as _th
        pre = _th.parse_lesson(open(os.path.join(root, '课堂笔记.typ'),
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
    if not a.no_prefill:
        args.append('--prefill')
    run('scaffold', args, root)

    # 6) brief
    run('brief', [os.path.join(HERE, 'gen_brief.py'), '--root', root,
                  '--build-dir', a.build_dir], root)

    # ---- 现在还剩什么 ----
    todos = parts_flags = 0
    for p in glob.glob(os.path.join(bdir, '[pt]*.html')):
        s = open(p, encoding='utf-8').read()
        todos += len(re.findall(r'class="todo"', s))
        if '图解（待归位）' in s:
            parts_flags = 1
    print('')
    print('机器侧完成，用时 %.1fs' % (time.time() - t0))
    print('还剩：')
    print('  · TODO %d 处（黄底，`verify.py` 会数）' % todos)
    if parts_flags:
        print('  · 一个「图解（待归位）」PART —— 图搬进题卡后要连 build.json 一起删')
    print('  · 题面卡的「任务」行若还是「（这里写一句话的任务概括）」→ 自己改成一句话')
    print('  · 首屏 sub / 各 PART 副标题（`scaffold` 生成的是 TODO）')
    print('')
    print('下一步：')
    print('  1. 读 %s（60 行，取代三份长材料）' % os.path.join(bdir, 'brief.md'))
    print('  2. 按 brief 的「动笔顺序」写，每改一轮：iterate.py --fast（约 1s）')
    print('  3. 收尾：iterate.py（含浏览器层 + 联系图）→ typst compile')
    return 0


if __name__ == '__main__':
    sys.exit(main())
