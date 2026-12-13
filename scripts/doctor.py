#!/usr/bin/env python3
"""体检 + 一键装齐依赖（v15）。

    python3 scripts/doctor.py                  # 只看现状
    python3 scripts/doctor.py --fix            # 建 ~/.cache/oi-classnote-html/venv 并装齐
    python3 scripts/doctor.py --use ~/.venvs/dsh-browser/bin/python   # 指定现成的解释器

体检项：

| 项 | 用途 | 缺了会怎样 |
| --- | --- | --- |
| `pillow` | `build.py` 压缩内联板书图（先垫白底再 RGB） | 构建直接失败 |
| `beautifulsoup4` / `lxml` | `verify.py` 解析产物 | 校验跑不起来 |
| `playwright` | 浏览器层、联系图、`--pdf` | 交互/版面/对比度全查不了 |
| chromium（playwright 自带） | 同上 | `playwright.launch()` 抛错 |
| `pymupdf` | 只有 `--pdf` 的 `pdf_audit.py` 要 | 打印体检跑不起来 |
| typst | 回写 typ 后编译验证 | 只能靠人眼看 |

**为什么要单独一个脚本**：v14.1 实测，换台机器第一次跑时会卡在
`ModuleNotFoundError: playwright`，然后人现场试版本、发现浏览器版本不匹配，
前后约 10 分钟。这段成本与内容无关，属于「一次装好、以后无感」的部分——
那就该有一条命令把它做完，并且把「用哪个解释器」记下来（`~/.cache/oi-classnote-html/py.txt`），
让 `iterate.py` / `bootstrap.py` 直接 `execv` 过去（见 `_deps.py`）。
"""
import argparse
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _deps                                              # noqa: E402

try:
    import _console; _console.utf8()                      # noqa: E402
except ImportError:
    pass


def probe(py=None):
    """子进程里体检（不污染当前解释器的 import 缓存）。"""
    code = r'''
import json, sys
out = {}
for mod in ("PIL", "bs4", "lxml", "playwright", "pymupdf"):
    try:
        __import__(mod); out[mod] = "ok"
    except Exception as e:
        out[mod] = "缺（%s）" % type(e).__name__
try:
    import glob
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        path = p.chromium.executable_path
    if not __import__("os").path.exists(path):
        # playwright 自己的路径按**它的版本号**拼，宿主装的 rev 常常不同
        # （实测 1223 vs 1226）。按磁盘上真实存在的找一遍。
        import os
        for b in (os.environ.get("PLAYWRIGHT_BROWSERS_PATH"),
                  os.path.expanduser("~/.office-raccoon/agent/browsers"),
                  os.path.expanduser("~/AppData/Local/ms-playwright")):
            for pat in ("chromium-*/chrome-win64/chrome.exe",
                        "chromium-*/chrome-linux64/chrome",
                        "chromium_headless_shell-*/chrome-headless-shell-win64/chrome-headless-shell.exe"):
                hits = sorted(glob.glob(os.path.join(b, pat)), reverse=True) if b else []
                if hits:
                    path = hits[0]
                    break
            if os.path.exists(path):
                break
    out["chromium"] = path if __import__("os").path.exists(path) else "缺（%s 不存在）" % path
except Exception as e:
    out["chromium"] = "缺（%s）" % type(e).__name__
print(json.dumps(out, ensure_ascii=False))
'''
    py = py or sys.executable
    r = subprocess.run([py, '-c', code], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if r.returncode != 0:
        return None
    import json
    return json.loads(r.stdout)


def show(title, py):
    info = probe(py)
    print('%s  %s' % (title, py))
    if info is None:
        print('  ! 这个解释器跑不起来（连 import 都失败）')
        return False
    ok = True
    for k, v in info.items():
        good = v == 'ok' or (k == 'chromium' and not v.startswith('缺'))
        ok = ok and good
        print('  %-9s %s' % (k, ('✓ %s' % v) if good else ('✗ %s' % v)))
    return ok


def fix():
    py = _deps.venv_python()
    home = os.path.dirname(os.path.dirname(py))
    print('建 venv：%s' % home)
    subprocess.run([sys.executable, '-m', 'venv', home], check=True)
    pips = ['pillow', 'beautifulsoup4', 'lxml', 'playwright', 'pymupdf']
    print('装包：%s' % ' '.join(pips))
    subprocess.run([py, '-m', 'pip', 'install', '-q', '--upgrade', 'pip'],
                   check=False)
    subprocess.run([py, '-m', 'pip', 'install', '-q'] + pips, check=True)
    print('装 playwright 自带的 chromium（约 130 MB，只下一次）')
    r = subprocess.run([py, '-m', 'playwright', 'install', 'chromium'])
    if r.returncode != 0:
        print('  ! chromium 没装上；`doctor.py` 体检会指出，'
              '手艺活：换网络/代理后重跑 `%s -m playwright install chromium`' % py)
    record(py)
    return py


def record(py):
    os.makedirs(_deps.BASE, exist_ok=True)
    p = os.path.join(_deps.BASE, 'py.txt')
    with open(p, 'w', encoding='utf-8') as f:
        f.write(py + '\n')
    print('已记录解释器（%s）：%s' % (p, py))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fix', action='store_true',
                    help='建专用 venv 并装齐依赖（含 chromium）')
    ap.add_argument('--use', default=None,
                    help='指定一个已经装齐的解释器（写进 ~/.cache/oi-classnote-html/py.txt）')
    a = ap.parse_args()

    print('=== oi-classnote-html 依赖体检 ===')
    ok_cur = show('[当前解释器]', sys.executable)
    target = _deps.interp()
    # 比 abspath，不比 realpath：venv 的 bin/python 是符号链接，realpath 会解析回
    # 系统解释器，于是「会用的解释器」那一栏被整段跳过（_deps.py 里同一个坑）。
    if os.path.abspath(target) != os.path.abspath(sys.executable):
        print('（脚本会自动切到下面这个解释器，所以当前这个缺什么不影响使用）')
        ok_use = show('[会用的解释器]', target)
    else:
        ok_use = ok_cur

    # 回写 typ 要 typst，不在 python 依赖里，但一样会「用到才发现」
    typst = shutil.which('typst')
    print('typst     %s' % (('✓ %s' % typst) if typst
                            else '✗ 没装（回写 typ 后无法编译验证；cargo install typst-cli）'))

    if a.use:
        record(os.path.abspath(os.path.expanduser(a.use)))
        return 0 if show('[指定解释器]', a.use) else 1
    if a.fix:
        py = fix()
        return 0 if show('[新建 venv]', py) else 1
    if ok_use:
        print('\n✓ 会用到的解释器依赖齐了，直接跑：python3 scripts/iterate.py')
        return 0
    miss = _deps.missing()
    print('\n' + _deps.hint(miss))
    return 1


if __name__ == '__main__':
    sys.exit(main())
