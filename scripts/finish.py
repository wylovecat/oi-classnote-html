#!/usr/bin/env python3
"""收尾一条命令：回写 typ → 从 typ 重建 → 校验 → 编译（v15.9）。

## 为什么

收尾原来是四步、四次工具调用（`gen_typ_back --apply`、`bootstrap --force`、
`iterate`、`typst compile`），每次一轮模型往返。四步的顺序固定、失败语义也固定，
适合做成一条命令；人只在它报红时介入。

## 它做什么

0. `build.py`：先把刚改过的分段落成页面（否则回写读到的是上一次的产物）；
1. `gen_typ_back.py --apply`：页面上的易错点 → typ 的 `#warn`（草稿会拒绝回写）；
2. `bootstrap.py --force`：从 typ 重建页面（覆盖前自动备份到 `.build/backup/`）；
3. `iterate.py`（默认 `--fast`，`--full` 时带浏览器层与联系图）：必须全绿；
4. `typst compile 课堂笔记.typ`（装了 typst 才跑）：验证回写出来的 Typst 合法。

任何一步红就停，并打印该步的关键输出——**顺序本身是判据**：先回写再重建，
才能证明「页面能从 typ 重建出来」。

## 用法

    python scripts/finish.py --root .          # 约 1~2 s
    python scripts/finish.py --root . --full   # 含浏览器层与联系图，约 4 s
    python scripts/finish.py --root . --dry-run  # 只打印会跑什么
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import time

try:                                   # Windows 控制台默认 GBK：print("✓/✗") 会抛 UnicodeEncodeError
    import _console; _console.utf8()    # noqa: E402 —— 见 _console.py 的说明
except ImportError:                     # 单独拷走某个脚本时退化为无操作
    pass

HERE = os.path.dirname(os.path.abspath(__file__))


def run(step, cmd, cwd, allow_fail=False):
    """`cmd` 是**完整**命令行：python 脚本自己带 `sys.executable`，
    外部二进制（typst）直接用——别把解释器套在 ELF 前面（v15.9 实测踩过）。"""
    t0 = time.time()
    p = subprocess.run(cmd, cwd=cwd, capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    out = (p.stdout or '') + (p.stderr or '')
    dt = time.time() - t0
    ok = p.returncode == 0
    tail = out.strip().split('\n')[-1][:80] if out.strip() else ''
    print('%s %-10s %5.2fs  %s' % ('✓' if ok else '✗', step, dt, tail))
    if not ok and not allow_fail:
        print(out[-1600:])
        sys.exit('%s 失败（退出码 %d）' % (step, p.returncode))
    return ok, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--build-dir', default='.build')
    ap.add_argument('--full', action='store_true', help='iterate 默认一轮（含浏览器层）')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()

    root = os.path.abspath(a.root)
    if not os.path.exists(os.path.join(root, '课堂笔记.typ')):
        sys.exit('找不到 %s/课堂笔记.typ' % root)
    if not os.path.exists(os.path.join(root, a.build_dir, 'build.json')):
        sys.exit('还没有 %s/build.json —— 先跑 bootstrap.py' % a.build_dir)

    py = sys.executable

    # 反解工作区（接手「已有成品 HTML、没有 .build」的讲次，见 SKILL.md v15.34）：
    # 这种 .build/build.json 里没有 `typ` 键——它不是 bootstrap 生成的那套 schema，
    # 而是从成品反解出来的（parts 已含渲染好的内容，自带 `<build>/build.py`）。
    # 此时 bootstrap --force 会用 TODO 骨架覆盖手写正文、iterate 也会因 build.json
    # 缺 typ 直接 KeyError（v15.34 实测）。故走一条只依赖 local build.py +
    # gen_typ_back + verify 的收尾链。
    try:
        import json as _json
        with open(os.path.join(root, a.build_dir, 'build.json'), encoding='utf-8') as _f:
            _cfg = _json.load(_f)
    except Exception:                  # noqa: BLE001
        _cfg = {}
    _local_build = os.path.join(root, a.build_dir, 'build.py')
    if 'typ' not in _cfg and os.path.exists(_local_build):
        if a.dry_run:
            print('会跑（反解工作区）：build.py → gen_typ_back --apply → verify → typst')
            return 0
        print('=== finish（反解工作区）：%s ===' % root)
        run('构建', [py, _local_build], root)
        ok, out = run('回写', [py, os.path.join(HERE, 'gen_typ_back.py'),
                               '--root', root, '--build-dir', a.build_dir,
                               '--apply'], root)
        if '还是草稿' in out:
            print(out.strip())
            sys.exit('还有易错点是草稿：先改写成 ①②③')
        cand = [p for p in glob.glob(os.path.join(root, '*课堂笔记*.html'))
                if not os.path.basename(p).startswith('.')]
        if not cand:
            sys.exit('构建后找不到 *课堂笔记*.html')
        product = sorted(cand, key=os.path.getmtime)[-1]
        run('校验', [py, os.path.join(HERE, 'verify.py'),
                     os.path.basename(product), '--typ', '课堂笔记.typ'], root)
        typst = shutil.which('typst')
        if typst:
            run('编译', [typst, 'compile', '课堂笔记.typ',
                        os.path.join(a.build_dir, '_finish.pdf')], root, allow_fail=True)
        print('收尾完成（反解工作区）')
        return 0

    steps = [
        # 先构建一次：把刚改过的分段**落成页面**，回写才有东西可读。
        # 不先构建的话，`gen_typ_back` 读到的是上一次的产物——要么是草稿、要么是旧文案。
        ('构建', [py, os.path.join(HERE, 'build.py'), '--root', root,
                '--build-dir', a.build_dir]),
        ('回写', [py, os.path.join(HERE, 'gen_typ_back.py'), '--root', root,
                '--build-dir', a.build_dir, '--apply']),
        ('重建', [py, os.path.join(HERE, 'bootstrap.py'), '--root', root,
                '--build-dir', a.build_dir, '--force', '--no-brief']),
        ('校验', [py, os.path.join(HERE, 'iterate.py'), '--root', root,
                '--build-dir', a.build_dir] + ([] if a.full else ['--fast'])),
    ]
    typst = shutil.which('typst')
    if typst:
        steps.append(('编译', [typst, 'compile', '课堂笔记.typ',
                             os.path.join(a.build_dir, '_finish.pdf')]))

    if a.dry_run:
        print('会跑：')
        for name, cmd in steps:
            print('  %-6s %s' % (name, ' '.join(os.path.basename(x) for x in cmd)))
        return 0

    t0 = time.time()
    print('=== finish：%s ===' % root)

    run('构建', steps[0][1], root)
    ok, out = run('回写', steps[1][1], root)
    m = re.search(r'已回写 (\d+) 题', out)
    n_back = int(m.group(1)) if m else 0
    if '还是草稿' in out:
        print(out.strip())
        sys.exit('还有易错点是草稿：先改写成 ①②③（set_warns.py --check 看是哪几题）')

    run('重建', steps[2][1], root)
    ok_iter, out_iter = run('校验', steps[3][1], root)
    if not ok_iter or '未通过' in out_iter:
        sys.exit('校验未通过——按上面的红项改完再跑一次 finish')

    typst_state = '跳过（未装）' if not typst else '✓'
    if typst:
        ok_c, out_c = run('编译', steps[4][1], root, allow_fail=True)
        if not ok_c:
            # 依赖包缺失/版本不存在，与「回写出来的 typ 语法对不对」无关：
            # 真实讲次里 `@preview/figment:0.14.0` 就不在 registry 里了（v15.21）。
            dep = ('package' in out_c and
                   ('does not exist' in out_c or 'failed to download' in out_c
                    or 'not found' in out_c))
            if dep:
                typst_state = '跳过（依赖包不可用）'
                print('  ! typst 编译被依赖包挡住（与本次回写无关）：')
                print('    ' + '\n    '.join(out_c.strip().splitlines()[:4]))
            else:
                print(out_c[-1200:])
                sys.exit('typst 编译失败——回写出来的 typ 语法有问题')

    product = ''
    cand = [p for p in glob.glob(os.path.join(root, '*课堂笔记*.html'))
            if not os.path.basename(p).startswith('.')]
    if cand:
        product = sorted(cand, key=os.path.getmtime)[-1]

    # 交付自检：把 iterate 报的进度抄进结算行——老师要问的就是「还剩几处没写」。
    prog = ''
    m = re.search(r'TODO (\d+) 处 ｜ 题卡 (\d+) 张 ｜ 草稿档 (\d+)/(\d+) ｜ '
                  r'讲透档 (\d+)/(\d+)', out_iter)
    if m:
        prog = ' ｜ TODO %s ｜ 草稿档 %s/%s ｜ 讲透档 %s/%s' % (
            m.group(1), m.group(3), m.group(4), m.group(5), m.group(6))
    print('')
    print('回写 %d 题 ｜ 重建 ✓ ｜ 校验 ✓ ｜ typst %s ｜ %s%s'
          % (n_back, typst_state,
             os.path.basename(product) if product else '?', prog))
    print('收尾完成：%.2f s' % (time.time() - t0))
    if not a.full:
        print('提示：发版或动过浏览器层时跑 `finish.py --full`（多 3 s）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
