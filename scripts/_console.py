#!/usr/bin/env python3
"""Windows 控制台的 GBK 保护：让脚本里的 `print('✓')` 不再把整条判据带崩。

## 为什么需要（v11，算法六第 10 讲实测）

脚本的最后一行几乎总是 `print('✓ 结果：全部通过')`。而 Windows 控制台 / 管道的
默认编码是 **cp936（GBK）**，`✓`、`✗`、`→`、中文都在它的可编码范围之外：

    UnicodeEncodeError: 'gbk' codec can't encode character '\u2713'

后果比「少打一行字」严重得多：

1. 判据**已经跑完并全部通过**，但 `print` 抛异常 → 进程退出码 **1**；
2. `iterate.py` 的 `ok = r.returncode == 0` 于是判这一步失败、**直接停住**；
3. 人看到的是「✗ verify」，第一反应是**去修产物**——而产物是对的。

一句话：**判据假红，比判据漏报更费时间**，因为它指向了错误的方向。
本讲实测踩了三次（`extract_figures` / `gen_spec` / `verify` 各一次），
每次都要重新读一遍堆栈才想起是编码。

## 三种修法，为什么选这一种

| 修法 | 问题 |
| --- | --- |
| 让用户先 `$env:PYTHONIOENCODING='utf-8'` | 忘了就复发；文档里写一句最不可靠 |
| 把输出里的 `✓`/`✗` 换成 ASCII 的 `OK`/`NG` | 要改几十处 print，且丢掉可读性 |
| **在脚本入口 reconfigure stdout** | 一处生效；不影响重定向到文件时的编码 |

所以每个可执行脚本 import 本模块后调一次 `utf8()` 即可（三个 fallback 依次尝试：
`reconfigure` → `PYTHONIOENCODING` 环境变量 → 放弃）。

注意 `errors='replace'` 是刻意的：宁可把极少数打不出的字符显示成 `?`，
也不要为了一个装饰字符让整条判据失败。
"""
import os
import sys


def utf8():
    """把 stdout / stderr 切到 UTF-8；失败也不抛（脚本要能继续跑）。"""
    # 子进程（to_pdf 里的 playwright、或再调本目录其它脚本）同样受益
    os.environ.setdefault('PYTHONIOENCODING', 'utf-8')
    os.environ.setdefault('PYTHONUTF8', '1')
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:                  # noqa: BLE001 —— 老 Python / 已包装的流
            pass


def is_gbk_console():
    """调试用：当前 stdout 是否仍然是 GBK（供 pitfall 复现确认）。"""
    return (getattr(sys.stdout, 'encoding', '') or '').lower().replace('-', '') in (
        'gbk', 'cp936', 'ms936', 'gb2312')
