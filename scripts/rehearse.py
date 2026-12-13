#!/usr/bin/env python3
"""复演：把一讲的「完善笔记」在**合成夹具**上从头跑到全绿，给一份能逐轮对比的账。

## 为什么需要它

v15.3 之前，「提速」是拿历史讲次事后算的：改完脚本，过几天真跑一讲，
再回头猜哪一步变快了。中间没有一条**可重复**的路径——而迭代慢，慢在轮数。

`bench/lecture/` 是一份从零写的合成讲次（2 题 / 2 图件 / 1 个交互 Demo /
2 张板书图 / 2 份题面卡），写法和真实 typ 一致：`=== 关键思路` + `#tip[…]`
+ `#warn[…]` + `oiAssist` 代码标记。本脚本把它复制到临时目录，跑：

    preflight（开讲前预检）→ bootstrap（铺场）→ 代填「易错点」（模拟人写 3~5 句）
    → iterate --fast（构建+校验）→ finish（回写→重建→校验→编译）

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
    # 故意带 `H_(n-1)` / `3^(n-1)`：回写时 `_` `^` 不转义，`typst compile` 会报
    # unclosed delimiter（真实讲次踩过）。复演的 typst 编译会验证这条。
    'A0001': ('① 二分方向写反：要找「最后一个满足」却写成第一个不满足，答案偏小；'
              '② 递推写成 H_(n-1)·2(2n-1) 却漏了 3^(n-1) 的边界，答案为 0 时错。'),
    'A0002': ('① `k` 用 `r - l` 求，区间长度为 1 时下标越界；'
              '② 数组只开到 `n`，`st[i][j]` 的 `j` 一维没留够，本地小数据看不出来。'),
}


def run(cmd, cwd, timeout=300, stdin_text=None):
    t0 = time.time()
    p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=timeout,
                       input=(stdin_text.encode('utf-8') if stdin_text else None))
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


def fill_warns(lesson, py):
    """模拟人改写易错点：一次把几题的最终文案交给 `set_warns.py`（v15.8）。

    以前这里是在测试脚本里做正则手术——那等于绕开了真正的入口。
    现在走工具本身：`--stdin` 收一份 `## A1234` 的 Markdown，批量写进题卡。
    """
    md = '\n\n'.join('## %s\n%s' % (q, t) for q, t in FILL_WARNS.items())
    rc, out, dt = run([py, os.path.join(HERE, 'set_warns.py'),
                       '--root', '.', '--stdin'], lesson, stdin_text=md)
    return field(r'写入 (\d+) 题', out, 0, int), out, dt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--full', action='store_true',
                    help='加上浏览器层与联系图（iterate 默认一轮）')
    ap.add_argument('--pdf', action='store_true',
                    help='额外验一次打印路径（to_pdf + pdf_audit，约 +3 s）')
    ap.add_argument('--variants', action='store_true',
                    help='额外跑「无图纪要」变体（纯文字纪要也能铺场、校验，约 +2 s）')
    ap.add_argument('--keep', action='store_true', help='保留临时目录')
    a = ap.parse_args()

    if not os.path.isdir(FIXTURE):
        sys.exit('找不到复演夹具 %s' % FIXTURE)

    root = tempfile.mkdtemp(prefix='rehearse_')
    lesson = prepare(root)
    print('=== 复演：完善笔记（合成讲次 %s）===' % os.path.basename(lesson))

    py = sys.executable
    t_all = time.time()

    # ---- 开讲前预检（v15.31）：它说的「10 分钟 / 40 分钟」也要在夹具上有数 ----
    # 预检是唯一「跑在花时间之前」的一步：它要是自己错了，后面全部白跑。
    rc_pf, out_pf, dt_pf = run([py, os.path.join(HERE, 'preflight.py'),
                                '--root', '.', '--fast'], lesson)
    pf_ok = rc_pf == 0 and '预计' in out_pf and '阻塞项' not in out_pf
    print('  开讲前预检  %5.2f s   预计 %s   %s' % (
        dt_pf, field(r'预计\s+(\S+)', out_pf, '?'), '✓' if pf_ok else '✗ 见下'))
    if not pf_ok:
        print('\n'.join(out_pf.splitlines()[-12:]))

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
    # 反向测试：草稿没改写时，`finish` 必须**停下**而不是把草稿写进 typ。
    # （工具越顺手，越要确认它的门还在——见 C2「校验器没红过」。）
    rc_gate, out_gate, _dt_gate = run([py, os.path.join(HERE, 'finish.py'),
                                       '--root', '.', '--build-dir', '.build'],
                                      lesson)
    gate_ok = rc_gate != 0 and '还有易错点是草稿' in out_gate

    n_fill, _fill_out, dt_fill = fill_warns(lesson, py)
    print('  写易错点    %5.2f s   草稿 %d 张卡 → set_warns 写入 %d 题'
          % (dt_fill, n_draft, n_fill))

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

    # ---- 收尾：一条 finish.py 做四件事（回写 → 重建 → 校验 → 编译）----
    # 它以前是三步、三次工具调用；现在一次调用，顺序固定：
    # 先回写再重建，才能证明「页面能从 typ 重建出来」。
    rc3, out3, dt3 = run([py, os.path.join(HERE, 'finish.py'),
                          '--root', '.', '--build-dir', '.build'], lesson)
    n_back = field(r'回写 (\d+) 题', out3, 0, int)
    typ_after = open(os.path.join(lesson, '课堂笔记.typ'), encoding='utf-8').read()
    wrote = rc3 == 0 and n_back > 0 and '#warn[' in typ_after
    ok2 = rc3 == 0 and '收尾完成' in out3
    if not ok2:
        print('\n'.join(out3.splitlines()[-16:]))
    print('  收尾 finish %5.2f s   回写 %d 题   校验 %s'
          % (dt3, n_back, '✓' if ok2 else '✗'))
    typst_ok = None
    if shutil.which('typst'):
        typst_ok = 'typst ✓' in out3

    # 打印路径是**可选**的（v8 定调：交付物是 HTML），但「可选」不等于「可以坏」。
    # 有人要打印时会跑 `iterate --pdf`——这里验一次 to_pdf + pdf_audit 真的能出。
    pdf_ok = None
    if a.pdf:
        rc_pdf, out_pdf, dt_pdf = run([py, os.path.join(HERE, 'iterate.py'),
                                       '--root', '.', '--build-dir', '.build',
                                       '--pdf'], lesson)
        pdfs = glob.glob(os.path.join(lesson, '*.pdf'))
        pdf_ok = rc_pdf == 0 and 'pdf_audit' in out_pdf and bool(pdfs)
        print('  打印路径   %5.2f s   %s' % (dt_pdf, '✓ PDF + 体检' if pdf_ok else '✗ 见下'))
        if not pdf_ok:
            print('\n'.join(out_pdf.splitlines()[-10:]))

    # 浏览器层的两条几何判据（窄屏塌陷 / 字叠字）要证明自己**真的会红**：
    # 它们算的是浏览器里的矩形，静态用例覆盖不了，只能拿 `bench/geom/` 的
    # 两份夹具跑 `browser_check --selfcheck`（好页面判绿、坏页面必须红）。
    # 顺带也覆盖 `_pagewait` 的超时：good.html 里有一张首屏之外的懒加载图，
    # 没有超时上限时那一步会**永不返回**（v15.33 实测卡 25 分钟）。
    bc_self = None
    if a.full:
        rc_bs, out_bs, dt_bs = run([py, os.path.join(HERE, 'browser_check.py'),
                                    '--selfcheck'], SKILL, timeout=300)
        bc_self = rc_bs == 0 and '反向测试按预期' in out_bs
        print('  浏览器判据  %5.2f s   %s' % (dt_bs, '✓ 坏页面变红 / 好页面判绿'
                                          if bc_self else '✗ 见下'))
        if not bc_self:
            print('\n'.join(out_bs.splitlines()[-12:]))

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

    htmls = glob.glob(os.path.join(lesson, '*课堂笔记*.html'))
    size = os.path.getsize(htmls[0]) / 1024.0 if htmls else 0
    # 「作业布置」里的 `== A0003 …（作业提示）` 是提示、不是题卡：
    # 页面上要看到这段文字，且**不能**出现 id="a0003" 的空卡（v15.5）。
    page = open(htmls[0], encoding='utf-8').read() if htmls else ''
    # 微信分发版（v15.37）：产物只能有一份 <style>，且不能留 HTML 注释。
    # 微信的「文件预览」遇到多份样式、或注释里的标签字样，会把整段样式丢掉，
    # 页面上只剩纯文字——Chrome 完全正常，所以只能对产物结构做断言。
    wx_ok = bool(page) and page.count('<style') == 1 and '<!--' not in page
    wx_info = ('1 份样式 · %.1f KB CSS' % (
        len(re.search(r'<style>(.*?)</style>', page, re.S).group(1).encode('utf-8')) / 1024)
        if page.count('<style') == 1 else '%d 份样式' % page.count('<style'))
    hint_ok = ('作业提示（选做）' in page and 'id="a0003"' not in page)
    # 题面卡的「任务」与 typ 的「题意」几乎同句时，页面上只留一行（v15.14）。
    # 夹具 A0001 的 purpose 写「非负序列」，班测任务是「非负整数序列」——
    # 判成同一句后，前者不该出现在页面上。
    merged_ok = ('非负整数序列' in page and '非负序列和目标' not in page)

    # 「无图纪要」变体：真实课堂里会有纯文字的一讲（没有图解 / Demo）。
    # 它以前会让 bootstrap 直接死在 extract_figures 的「没有 figure」上。
    figless_ok = None
    if a.variants:
        vroot = tempfile.mkdtemp(prefix='rehearse_nofig_')
        vlesson = os.path.join(vroot, '01')
        shutil.copytree(FIXTURE, vlesson)
        recap = open(os.path.join(FIXTURE, '复演纪要.html'), encoding='utf-8').read()
        recap = re.sub(r'<figure.*?</figure>', '', recap, flags=re.S)
        recap = re.sub(r'<script>.*?</script>', '', recap, flags=re.S)
        os.makedirs(os.path.join(vlesson, '.recap'), exist_ok=True)
        open(os.path.join(vlesson, '.recap', 'recap.html'), 'w',
             encoding='utf-8').write(recap)
        rc_v1, out_v1, _ = run([py, os.path.join(HERE, 'bootstrap.py'),
                                '--root', '.'], vlesson)
        md_v = '\n'.join('## %s\n%s' % (q, t) for q, t in FILL_WARNS.items())
        rc_v2, _o, _ = run([py, os.path.join(HERE, 'set_warns.py'),
                            '--root', '.', '--stdin'], vlesson, stdin_text=md_v)
        rc_v3, out_v3, dt_v = run([py, os.path.join(HERE, 'iterate.py'),
                                   '--root', '.', '--fast'], vlesson)
        figless_ok = (rc_v1 == 0 and rc_v2 == 0 and rc_v3 == 0
                      and '未通过' not in out_v3)
        print('  无图纪要    %5.2f s   %s' % (dt_v, '✓ 铺场+校验通过' if figless_ok else '✗ 见下'))
        if not figless_ok:
            print('\n'.join((out_v1 + out_v3).splitlines()[-12:]))
        if not a.keep:
            shutil.rmtree(vroot, ignore_errors=True)

    # 变体二：老师只导出了题目与代码（没有「思路」小节）——走 typ 草稿路径：
    # gen_typ_draft --apply 插进 typ → 从 typ 重建 → 题卡有正文。这是 v15.2 的核心场景。
    draft_ok = None
    if a.variants:
        droot = tempfile.mkdtemp(prefix='rehearse_draft_')
        dlesson = os.path.join(droot, '01')
        shutil.copytree(FIXTURE, dlesson)
        typ_p = os.path.join(dlesson, '课堂笔记.typ')
        typ_txt = open(typ_p, encoding='utf-8').read()
        i = typ_txt.index('=== 关键思路', typ_txt.index('== A0002'))
        j = typ_txt.index('=== ', i + 3)
        typ_txt = typ_txt[:i] + typ_txt[j:]
        open(typ_p, 'w', encoding='utf-8').write(typ_txt)
        os.makedirs(os.path.join(dlesson, '.recap'), exist_ok=True)
        shutil.copy(os.path.join(FIXTURE, '复演纪要.html'),
                    os.path.join(dlesson, '.recap', 'recap.html'))
        rc_d1, out_d1, _ = run([py, os.path.join(HERE, 'bootstrap.py'),
                                '--root', '.'], dlesson)
        rc_d2, out_d2, _ = run([py, os.path.join(HERE, 'gen_typ_draft.py'),
                                '--root', '.', '--apply'], dlesson)
        rc_d3, out_d3, _ = run([py, os.path.join(HERE, 'bootstrap.py'),
                                '--root', '.', '--force'], dlesson)
        md_d = '\n'.join('## %s\n%s' % (q, t) for q, t in FILL_WARNS.items())
        rc_d4, _o, _ = run([py, os.path.join(HERE, 'set_warns.py'),
                            '--root', '.', '--stdin'], dlesson, stdin_text=md_d)
        rc_d5, out_d5, dt_d = run([py, os.path.join(HERE, 'iterate.py'),
                                   '--root', '.', '--fast'], dlesson)
        draft_ok = (rc_d1 == 0 and rc_d2 == 0 and '已插进 typ 1 题' in out_d2
                    and rc_d3 == 0 and rc_d4 == 0 and rc_d5 == 0
                    and '未通过' not in out_d5)
        print('  空骨架题    %5.2f s   %s' % (dt_d, '✓ 草稿插进 typ 后全绿'
                                              if draft_ok else '✗ 见下'))
        if not draft_ok:
            print('\n'.join((out_d1 + out_d2 + out_d5).splitlines()[-12:]))
        if not a.keep:
            shutil.rmtree(droot, ignore_errors=True)

    # 变体三：教师的 typ 是 Windows 写的（CRLF）。回写不能把整份文件改成 LF——
    # 内容没错，但 `git diff` 会把每一行都标成改动（v15.13）。
    crlf_ok = None
    if a.variants:
        croot = tempfile.mkdtemp(prefix='rehearse_crlf_')
        clesson = os.path.join(croot, '01')
        shutil.copytree(FIXTURE, clesson)
        typ_p = os.path.join(clesson, '课堂笔记.typ')
        txt = open(typ_p, encoding='utf-8').read()
        open(typ_p, 'wb').write(txt.replace('\n', '\r\n').encode('utf-8'))
        os.makedirs(os.path.join(clesson, '.recap'), exist_ok=True)
        shutil.copy(os.path.join(FIXTURE, '复演纪要.html'),
                    os.path.join(clesson, '.recap', 'recap.html'))
        rc_c1, _o1, _ = run([py, os.path.join(HERE, 'bootstrap.py'),
                             '--root', '.'], clesson)
        md_c = '\n'.join('## %s\n%s' % (q, t) for q, t in FILL_WARNS.items())
        rc_c2, _o2, _ = run([py, os.path.join(HERE, 'set_warns.py'),
                             '--root', '.', '--stdin'], clesson, stdin_text=md_c)
        rc_c3, _o3, _ = run([py, os.path.join(HERE, 'build.py'),
                             '--root', '.', '--build-dir', '.build'], clesson)
        rc_c4, out_c4, _ = run([py, os.path.join(HERE, 'gen_typ_back.py'),
                                '--root', '.', '--apply'], clesson)
        raw = open(typ_p, 'rb').read()
        crlf_ok = (rc_c1 == 0 and rc_c2 == 0 and rc_c3 == 0 and rc_c4 == 0
                   and '已回写' in out_c4
                   and raw.count(b'\r\n') > 10
                   and raw.count(b'\n') == raw.count(b'\r\n'))
        print('  CRLF typ    %s   %s' % ('  —  ', '✓ 回写后仍是 CRLF' if crlf_ok else '✗ 换行被改掉了'))
        if not a.keep:
            shutil.rmtree(croot, ignore_errors=True)

    # 变体四：预检自己的反向测试。一个不会红、也不会点名 D17 的预检，
    # 只是一份好看的报告（C2「校验器没红过，就不算验过」）。
    pf_miss = pf_shell = pf_fp = None
    if a.variants:
        nd = tempfile.mkdtemp(prefix='rehearse_pf_none_')
        rc_n, out_n, _ = run([py, os.path.join(HERE, 'preflight.py'),
                              '--root', nd, '--fast'], SKILL)
        pf_miss = rc_n == 1 and '没有 `课堂笔记.typ`' in out_n
        if not a.keep:
            shutil.rmtree(nd, ignore_errors=True)

        sd = tempfile.mkdtemp(prefix='rehearse_pf_shell_')
        shutil.copytree(FIXTURE, sd, dirs_exist_ok=True)
        shutil.move(os.path.join(sd, '课堂笔记.typ'),
                    os.path.join(sd, '算法_01笔记.typ'))
        open(os.path.join(sd, '课堂笔记.typ'), 'w', encoding='utf-8').write(
            '#let conf(course: "算法", title: "第01讲 复演", author: "吴老师",'
            ' date: "2026年12月6日") = []\n= 知识纲要\n== A0001 前缀和\n')
        rc_s, out_s, _ = run([py, os.path.join(HERE, 'preflight.py'),
                              '--root', sd, '--fast'], SKILL)
        pf_shell = 'D17' in out_s and '算法_01笔记.typ' in out_s
        if not a.keep:
            shutil.rmtree(sd, ignore_errors=True)

        # 假阳性两条（在真实讲次上各误报过一次，都是「判据比被测对象更宽」）：
        #   ① 老师模板头部的 `//` 注释里也有 `**`，那不是正文，不该报「双星」；
        #   ② 题面卡还会从 `作业/` 里取（「作业讲解」那一题不在班测里），
        #      只扫班测会稳定地说「缺 1 张」。
        fd = tempfile.mkdtemp(prefix='rehearse_pf_fp_')
        shutil.copytree(FIXTURE, fd, dirs_exist_ok=True)
        with open(os.path.join(fd, '课堂笔记.typ'), 'a', encoding='utf-8') as f:
            f.write('\n//   标记**之间**会被覆盖，标记**之外**随便写。\n')
        hw = os.path.join(fd, '作业', '10_作业')
        os.makedirs(hw, exist_ok=True)
        shutil.move(os.path.join(fd, '班测', '复演卷', 'A0002.md'),
                    os.path.join(hw, 'A0002.md'))
        rc_f, out_f, _ = run([py, os.path.join(HERE, 'preflight.py'),
                              '--root', fd, '--fast'], SKILL)
        pf_fp = '双星' not in out_f and '缺 1 张' not in out_f
        if not a.keep:
            shutil.rmtree(fd, ignore_errors=True)

        print('  预检反向    %s   %s' % ('  —  ', '✓ 缺 typ 会红 / 空壳点名 D17 / 两条假阳性不报'
                                       if (pf_miss and pf_shell and pf_fp)
                                       else '✗ 预检没红、没点名，或报了假阳性'))

    checks = [
        ('开讲前预检', pf_ok, '预计 %s' % field(r'预计\s+(\S+)', out_pf, '?')),
        ('预检拦缺 typ', pf_miss if pf_miss is not None else True,
         '' if pf_miss is not None else '（未要求，跳过）'),
        ('预检认出空壳 typ（D17）', pf_shell if pf_shell is not None else True,
         '' if pf_shell is not None else '（未要求，跳过）'),
        ('预检不误报：注释里 `**` / 作业题面卡', pf_fp if pf_fp is not None else True,
         '' if pf_fp is not None else '（未要求，跳过）'),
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
        ('草稿未改写时 finish 会停', gate_ok, '反向测试'),
        ('set_warns 批量写入', n_fill >= 1, '%d 题' % n_fill),
        ('作业提示按小节渲染', hint_ok, '不算题卡'),
        ('题意与题面卡不重复', merged_ok, '同一句只留一行'),
        ('易错点写回 typ', wrote, '%d 题' % n_back),
        ('回写内容出现在重建后的页面', round_trip, ''),
        ('回写后从 typ 重建仍全绿', ok2, ''),
        ('覆盖前已备份分段', backup_ok, '%d 个文件' % len(backups)),
        ('回写后的 typ 能 typst compile',
         typst_ok if typst_ok is not None else True,
         '' if typst_ok is not None else '（未装 typst，跳过）'),
        ('构建与校验全绿', ok, ''),
        ('浏览器判据反向测试', bc_self if bc_self is not None else True,
         '' if bc_self is not None else '（未要求，跳过）'),
        ('打印路径可导出（--pdf）', pdf_ok if pdf_ok is not None else True,
         '' if pdf_ok is not None else '（未要求，跳过）'),
        ('无图纪要也能跑通', figless_ok if figless_ok is not None else True,
         '' if figless_ok is not None else '（未要求，跳过）'),
        ('空骨架题走草稿路径', draft_ok if draft_ok is not None else True,
         '' if draft_ok is not None else '（未要求，跳过）'),
        ('CRLF typ 回写后换行不变', crlf_ok if crlf_ok is not None else True,
         '' if crlf_ok is not None else '（未要求，跳过）'),
        ('有产物 HTML', bool(htmls), '%.0f KB' % size),
        ('微信分发版（样式一份、无注释）', wx_ok, wx_info),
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
