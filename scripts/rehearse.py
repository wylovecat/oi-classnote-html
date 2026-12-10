#!/usr/bin/env python3
"""复演：把一讲的「完善笔记」在**合成夹具**上从头跑到全绿，给一份能逐轮对比的账。

## 为什么需要它

v15.3 之前，「提速」是拿历史讲次事后算的：改完脚本，过几天真跑一讲，
再回头猜哪一步变快了。中间没有一条**可重复**的路径——而迭代慢，慢在轮数。

`bench/lecture/` 是一份从零写的合成讲次（2 题 / 2 图件 / 1 个交互 Demo /
2 张板书图 / 2 份题面卡），写法和真实 typ 一致：`=== 关键思路` + `#tip[…]`
+ `#warn[…]` + `oiAssist` 代码标记。本脚本把它复制到临时目录，跑：

    bootstrap（铺场）→ 代填「易错点」（模拟人写 3~5 句）→ iterate --fast（构建+校验）

然后打印：预填了多少字、还剩几处 TODO、机器侧一共多少秒、产物多大。
**阈值写在本文件里**：预填字数掉下去、TODO 涨上去、verify 不绿，都判红——
这样「预填」这类静默失效（v15.3 的 C28）会在复演里立刻现形。

## 用法

    python scripts/rehearse.py            # 默认：build + verify，约 1 s
    python scripts/rehearse.py --full     # 加浏览器层 + 联系图，约 3 s
    python scripts/rehearse.py --keep     # 保留临时目录，方便看产物
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
FIXTURE = os.path.join(SKILL, 'bench', 'lecture')

# ---- 阈值：改了解析/预填规则，就按实测更新这里（改大改小都要有理由）----
PREFILL_MIN_CHARS = 400      # 夹具两题的题意 + #tip 讲解，实测约 480 字
PREFILL_MIN_CARDS = 2
TODO_AFTER_FILL = 0          # 代填易错点之后必须清零
WARN_CAND_MIN = 1            # brief 里至少要摘出一条「易错候选」（v15.5）
N_FIGURES = 2
N_BOARD_IMAGES = 3      # 2 张题卡板书 + 1 张知识纲要的节级图

# 代填的「易错点」：固定文案，模拟人按 brief 写 2~4 条（不参与质量评价，
# 只保证「最后一公里」之后 verify 能全绿）。
FILL_WARNS = {
    'A0001': ('① 二分方向写反：要找「最后一个满足」却写成第一个不满足，答案偏小；'
              '② 忘了 `pre[r] - pre[l-1]` 里的 `-1`，区间长度为 1 时答案错。'),
    'A0002': ('① `k` 用 `r - l` 求，区间长度为 1 时下标越界；'
              '② 数组只开到 `n`，`st[i][j]` 的 `j` 一维没留够，本地小数据看不出来。'),
}


def run(cmd, cwd, timeout=300):
    t0 = time.time()
    p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=timeout)
    out = p.stdout.decode('utf-8', 'replace')
    return p.returncode, out, time.time() - t0


def field(pattern, text, default=None, cast=str):
    m = re.search(pattern, text)
    if not m:
        return default
    return cast(m.group(1))


def prepare(root):
    """夹具 → 临时课次目录（目录名用讲次号，产物名才会按仓库惯例推导）。"""
    lesson = os.path.join(root, '01')
    shutil.copytree(FIXTURE, lesson)
    recap_dir = os.path.join(lesson, '.recap')
    os.makedirs(recap_dir, exist_ok=True)
    shutil.copy(os.path.join(FIXTURE, '复演纪要.html'),
                os.path.join(recap_dir, 'recap.html'))
    return lesson


def fill_warns(lesson):
    """把「待写 / 草稿」的易错点换成最终文案（模拟人改写那一步）。

    scaffold 现在会先用纪要里的候选句预填成 `<span class="ico">易错点 · 草稿</span>`，
    所以这里两种起点都要处理：TODO 占位、或草稿 callout。
    """
    filled = 0
    final = ('<div class="callout warn">\n'
             '      <span class="ico">易错点</span>\n'
             '      <span>%s</span>\n'
             '    </div>')
    for p in glob.glob(os.path.join(lesson, '.build', 'part*.html')):
        s = open(p, encoding='utf-8').read()
        orig = s
        for qid, text in FILL_WARNS.items():
            sec = re.search(r'<section class="mod" id="%s">.*?</section>'
                            % qid.lower(), s, re.S)
            if not sec:
                continue
            block = sec.group(0)
            new = block
            # 起点一：草稿 callout（连带那行 prefill 注释一起换掉）
            m = re.search(r'[ \t]*<div class="callout warn">\s*'
                          r'<span class="ico">易错点 · 草稿</span>.*?</div>\n?',
                          new, re.S)
            if m:
                new = new[:m.start()] + (final % text) + '\n' + new[m.end():]
            else:
                # 起点二：TODO 占位
                new = re.sub(r'<span>TODO 易错点[^<]*</span>',
                             '<span>%s</span>' % text, new, count=1)
            if new != block:
                filled += 1
                s = s[:sec.start()] + new + s[sec.end():]
        if s != orig:
            open(p, 'w', encoding='utf-8').write(s)
    return filled


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--full', action='store_true',
                    help='加上浏览器层与联系图（iterate 默认一轮）')
    ap.add_argument('--keep', action='store_true', help='保留临时目录')
    a = ap.parse_args()

    if not os.path.isdir(FIXTURE):
        sys.exit('找不到复演夹具 %s' % FIXTURE)

    root = tempfile.mkdtemp(prefix='rehearse_')
    lesson = prepare(root)
    print('=== 复演：完善笔记（合成讲次 %s）===' % os.path.basename(lesson))

    py = sys.executable
    t_all = time.time()

    rc, out, dt = run([py, os.path.join(HERE, 'bootstrap.py'), '--root', '.'], lesson)
    if rc != 0:
        print(out)
        sys.exit('bootstrap 失败（退出码 %d）' % rc)
    pre_cards = field(r'预填：(\d+) 张卡', out, 0, int)
    pre_chars = field(r'约 (\d+) 字', out, 0, int)
    todo0 = field(r'TODO (\d+) 处', out, -1, int)
    # 图件 / 板书图直接从 build.json 数：bootstrap 只回显 scaffold 的末尾几行，
    # 拿输出里的「图件 N 个」解析会得到 0（v15.4 复演第一版就这么错）。
    import json
    cfg = json.load(open(os.path.join(lesson, '.build', 'build.json'),
                         encoding='utf-8'))
    n_figs = len(cfg.get('svg') or {})
    n_board = len(cfg.get('images') or {})
    print('  铺场        %5.2f s   预填 %d 张卡 / %d 字   图件 %d   TODO %d'
          % (dt, pre_cards, pre_chars, n_figs, todo0))
    # brief 必须在**第一次**铺场后读：回写 #warn 之后，已有易错点的题不会再给候选
    brief_p = os.path.join(lesson, '.build', 'brief.md')
    brief = open(brief_p, encoding='utf-8').read() if os.path.exists(brief_p) else ''
    n_cand_q = brief.count('**易错候选**')

    # 数草稿要看分段文件：bootstrap 只回显 scaffold 输出的最后一行，
    # 「易错点草稿：N 张卡」那一行到不了这里（v15.7 实测）。
    n_draft = sum(open(p, encoding='utf-8').read().count('易错点 · 草稿')
                  for p in glob.glob(os.path.join(lesson, '.build', 'part*.html')))
    n_fill = fill_warns(lesson)
    print('  写易错点    %s   草稿 %d 张卡 → 改写/代填 %d 张（模拟人写 2~4 条）'
          % ('  —  ', n_draft, n_fill))

    args = [py, os.path.join(HERE, 'iterate.py')]
    if not a.full:
        args.append('--fast')
    rc, out2, dt2 = run(args, lesson)
    todo1 = field(r'TODO (\d+) 处', out2, -1, int)
    ok = rc == 0 and '未通过' not in out2
    print('  构建+校验  %5.2f s   %s   TODO %s'
          % (dt2, '✓ 全绿' if ok else '✗ 见下', todo1 if todo1 >= 0 else '?'))
    if not ok:
        print('\n'.join(out2.splitlines()[-14:]))

    # ---- 回写：页面上的易错点 → typ 的 #warn → 再从 typ 重建一遍 ----
    # 这一步以前是手工的（抄 HTML、补 typ 语法、`> # @` 转义），
    # 而且回写完必须能从 typ 重建出同样的页面，否则「回写」等于没写。
    rc3, out3, dt3 = run([py, os.path.join(HERE, 'gen_typ_back.py'),
                          '--root', '.', '--apply'], lesson)
    n_back = field(r'已回写 (\d+) 题', out3, 0, int)
    typ_after = open(os.path.join(lesson, '课堂笔记.typ'), encoding='utf-8').read()
    wrote = rc3 == 0 and n_back > 0 and '#warn[' in typ_after
    rc4, _out4, dt4 = run([py, os.path.join(HERE, 'bootstrap.py'),
                           '--root', '.', '--force'], lesson)
    rc5, out5, dt5 = run([py, os.path.join(HERE, 'iterate.py'), '--fast'], lesson)
    ok2 = rc4 == 0 and rc5 == 0 and '未通过' not in out5
    # 回写出来的 Typst 必须能编译（`<` `#` `@` 转义错了这里才会红）。
    # 没装 typst 的机器跳过，不算失败——但装了就必须过。
    typst = shutil.which('typst')
    typst_ok = None
    if typst:
        rc6, _out6, _dt6 = run([typst, 'compile', '课堂笔记.typ',
                                os.path.join(lesson, '.build', '_rehearse.pdf')], lesson)
        typst_ok = rc6 == 0
    # 回写的内容要真的出现在**从 typ 重建**的页面上：只写进 typ、页面没变，
    # 等于「回写了一半」（比如插到了别的小节、或转义把文字吃掉了）。
    page2 = ''
    htmls2 = glob.glob(os.path.join(lesson, '*课堂笔记*.html'))
    if htmls2:
        page2 = open(sorted(htmls2, key=os.path.getmtime)[-1], encoding='utf-8').read()
    round_trip = '二分方向写反' in page2
    # `bootstrap --force` 覆盖分段前必须留备份——里面应该有「已被 typ 接管的
    # 那版易错点」；没有备份的话，手改过的图注/语气就是静默丢失（v15.7）。
    backups = glob.glob(os.path.join(lesson, '.build', 'backup', '*', '*.html'))
    backup_ok = any('二分方向写反' in open(p, encoding='utf-8').read()
                    for p in backups)
    print('  回写 typ    %5.2f s   写入 %d 题；再铺场+校验 %5.2f s   %s'
          % (dt3, n_back, dt4 + dt5, '✓ 仍全绿' if ok2 else '✗ 回写后不一致'))
    if not ok2:
        print('\n'.join(out5.splitlines()[-12:]))

    htmls = glob.glob(os.path.join(lesson, '*课堂笔记*.html'))
    size = os.path.getsize(htmls[0]) / 1024.0 if htmls else 0
    # 「作业布置」里的 `== A0003 …（作业提示）` 是提示、不是题卡：
    # 页面上要看到这段文字，且**不能**出现 id="a0003" 的空卡（v15.5）。
    page = open(htmls[0], encoding='utf-8').read() if htmls else ''
    hint_ok = ('作业提示（选做）' in page and 'id="a0003"' not in page)

    checks = [
        ('预填字数 ≥ %d' % PREFILL_MIN_CHARS, pre_chars >= PREFILL_MIN_CHARS,
         '%d 字' % pre_chars),
        ('预填卡数 ≥ %d' % PREFILL_MIN_CARDS, pre_cards >= PREFILL_MIN_CARDS,
         '%d 张' % pre_cards),
        ('图件 = %d' % N_FIGURES, n_figs == N_FIGURES, '%d 个' % n_figs),
        ('板书图 = %d' % N_BOARD_IMAGES, n_board == N_BOARD_IMAGES,
         '%d 张' % n_board),
        ('代填后 TODO = %d' % TODO_AFTER_FILL, todo1 == TODO_AFTER_FILL, str(todo1)),
        ('易错候选 ≥ %d 题' % WARN_CAND_MIN, n_cand_q >= WARN_CAND_MIN,
         '%d 题' % n_cand_q),
        ('易错点草稿已预填', n_draft >= 1, '%d 张卡' % n_draft),
        ('作业提示按小节渲染', hint_ok, '不算题卡'),
        ('易错点写回 typ', wrote, '%d 题' % n_back),
        ('回写内容出现在重建后的页面', round_trip, ''),
        ('回写后从 typ 重建仍全绿', ok2, ''),
        ('覆盖前已备份分段', backup_ok, '%d 个文件' % len(backups)),
        ('回写后的 typ 能 typst compile',
         typst_ok if typst_ok is not None else True,
         '' if typst_ok is not None else '（未装 typst，跳过）'),
        ('构建与校验全绿', ok, ''),
        ('有产物 HTML', bool(htmls), '%.0f KB' % size),
    ]
    bad = [name for name, passed, _d in checks if not passed]
    print('')
    for name, passed, detail in checks:
        print('  %-22s %s  %s' % (name, '✓' if passed else '✗', detail))
    print('冷启动到全绿：%.2f s' % (time.time() - t_all))

    if a.keep:
        print('临时目录（保留）：%s' % lesson)
    else:
        shutil.rmtree(root, ignore_errors=True)

    if bad:
        print('\n✗ 复演不通过：%s' % '；'.join(bad))
        return 1
    print('\n✓ 复演通过（阈值见 scripts/rehearse.py 顶部）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
