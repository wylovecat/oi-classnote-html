#!/usr/bin/env python3
"""依赖自检 + 解释器透明升级（v15）。

## 为什么需要它

v14.1 实测：真正跑一讲时，**第一次**在机器上卡住的不是任何判据，而是
`ModuleNotFoundError: No module named 'playwright'`——然后人开始现场造 venv、
试版本、发现 playwright 自带的 chromium 版本与本机 `~/.cache/ms-playwright` 不匹配。
这段一次性成本实测约 **10 分钟**，而且每次换机器/换 Python 都会重来一遍。

它和 skill 的判据哲学是同一件事：**静默的失败要变成一句可执行的提示**。
所以这里只做两件事：

1. `missing()` —— 说清楚「缺哪个、装在哪个解释器里」，不再抛裸 traceback；
2. `ensure()` —— 如果这台机器上已经有一个装齐的解释器（doctor 记下来的、
   或者默认 venv），就**用 `os.execv` 把当前进程换成它**，让调用方完全无感。

## 解释器从哪来

优先级（见 `interp()`）：

1. 环境变量 `CNOTE_PY`（CI / 临时指定）
2. `~/.cache/oi-classnote-html/py.txt` —— `doctor.py --use <python>` 写下的指针
3. `~/.cache/oi-classnote-html/venv`（`doctor.py --fix` 建的）
4. 当前解释器（都没配时就用它，缺依赖就报错）

## 不做的事

- **不自动 `pip install`**：装包要联网、要建 venv、还可能下载 130 MB 浏览器，
  这种事必须由人显式触发一次（`doctor.py --fix`）。运行期只做「切换」和「报错」。
"""
import os
import sys

# 脚本名 → 需要的模块（缺了就是硬停，因为对应步骤压根跑不起来）
PIP = {
    'PIL': 'pillow',
    'bs4': 'beautifulsoup4',
    'lxml': 'lxml',
    'playwright': 'playwright',
}
PIP_PDF = {'pymupdf': 'pymupdf'}
BASE = os.path.expanduser('~/.cache/oi-classnote-html')


def _read_pointer():
    p = os.path.join(BASE, 'py.txt')
    try:
        with open(p, encoding='utf-8') as f:
            line = f.read().strip().split('\n')[0].strip()
        return line or None
    except OSError:
        return None


def venv_python(home=BASE):
    """默认 venv 里的解释器路径（Windows 在 Scripts/ 下）。"""
    if os.name == 'nt':
        return os.path.join(home, 'venv', 'Scripts', 'python.exe')
    return os.path.join(home, 'venv', 'bin', 'python')


def interp():
    """要用的解释器：CNOTE_PY → 指针 → 默认 venv → 当前。"""
    for cand in (os.environ.get('CNOTE_PY'), _read_pointer(), venv_python()):
        if cand and os.path.exists(cand):
            return cand
    return sys.executable


def missing(need=None, pdf=False):
    """返回缺失的模块名列表（不导入成功就当缺）。

    `need` 传具体模块名元组时只查那几个——`verify.py` 只需要 bs4/lxml，
    普查 playwright 会让它在没装浏览器的机器上白切一次解释器。
    """
    out = []
    names = dict(PIP)
    if pdf:
        names.update(PIP_PDF)
    mods = tuple(need) if need else tuple(names)
    for mod in mods:
        try:
            __import__(mod)
        except Exception:
            out.append(mod)
    return out


def hint(miss, script=None):
    """一句能直接粘的修法。"""
    pips = ' '.join(PIP.get(m, PIP_PDF.get(m, m)) for m in miss)
    py = venv_python()
    return (
        '缺少 Python 依赖：%s\n'
        '\n'
        '一次修好（会建一个专用 venv 并装齐，含浏览器）：\n'
        '    python3 "%s" --fix\n'
        '\n'
        '本机已经有装齐的解释器（例如另一个 venv）就给它指一下：\n'
        '    python3 "%s" --use /path/to/python\n'
        '\n'
        '只想手工装到当前解释器：pip install %s'
        % (miss, _script('doctor.py'), _script('doctor.py'), pips)
    )


def _script(name):
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), name)


def ensure(need=None, pdf=False, script=None, quiet=False):
    """缺依赖时：能换解释器就换，换不了就打印修法并退出（exit 2）。

    在脚本**入口处**调用一次即可。注意它可能 `os.execv` —— 调用之后的代码
    在旧进程里不会继续执行（这正是「透明升级」的实现方式）。
    """
    miss = missing(need=need, pdf=pdf)
    if not miss:
        return True
    target = interp()
    # **不能比 realpath**：venv 里的 `bin/python` 是符号链接，`realpath` 会解析回
    # 系统解释器 `/usr/bin/python3`，于是「已经装齐的 venv」被判成「和当前是同一个」
    # → 切换被静默跳过（v15 第一次实现就踩了这个，报出来的还是那条缺依赖提示）。
    # venv 的身份是**路径**（同级有 pyvenv.cfg），所以比 abspath；另加一个环境变量
    # 兜底，避免某些平台换算后 argv[0] 与 sys.executable 仍相等而无限 exec。
    same = os.path.abspath(target) == os.path.abspath(sys.executable)
    if not same and not os.environ.get('CNOTE_NO_REEXEC') \
            and not os.environ.get('CNOTE_REEXEC_DONE'):
        if not quiet:
            sys.stderr.write('· 当前解释器缺 %s，切换到 %s\n' % (miss, target))
            sys.stderr.flush()
        argv = [target, script or os.path.abspath(sys.argv[0])] + sys.argv[1:]
        os.environ['CNOTE_REEXEC_DONE'] = '1'
        try:
            os.execv(target, argv)
        except OSError as e:                       # 换不过去就老实报错
            sys.stderr.write('· 切换失败（%s），继续用当前解释器\n' % e)
    sys.stderr.write(hint(miss) + '\n')
    sys.exit(2)
