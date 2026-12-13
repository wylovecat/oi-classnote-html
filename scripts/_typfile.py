#!/usr/bin/env python3
"""这一讲的 typ 是哪个文件 + 读写时**保留原来的换行风格**（v15.13 / v15.49）。

## `typ_of(root)`：typ 的文件名

「typ 叫什么」本来有 8 份各自实现的答案，其中 4 份写死 `课堂笔记.typ`。
真实笔记里有的讲次叫 `算法X_NN笔记.typ`（当年手写页面时这样命名），
于是同一讲在不同脚本里结论不一致：`bootstrap` 找得到、`finish` 找不到。
这里收成一处，顺序是：

  1. `.build/build.json` 的 `typ` 键（权威——`scaffold` 建配置时就记在这里）；
  2. `<root>/课堂笔记.typ`（现行命名）；
  3. `<root>/*笔记*.typ`，排掉名字里带 `模板` 的（`课堂笔记模板.typ` 也匹配
     `*笔记*`，但它是空白模板，把它当讲次真源会让整讲预填 0 字）。

配置里点了名但文件不在时**继续往下找**：改名（`课堂笔记.typ` →
`算法七_10笔记.typ`）之后 `build.json` 还写着旧名，此时按名字找回来的就是
真源，比直接报「找不到」有用。实在什么都没有才返回 `<root>/课堂笔记.typ`，
让报错仍按原来的写法点名。

## 换行风格

教师的 typ 大多是 Windows 写的（CRLF）。Python 用默认方式读会把它统一成 `\\n`，
再用 `newline='\\n'` 或默认参数写回去，文件就被悄悄改成了 LF——
内容没错，但 `git diff` 会把每一行都标成改动，老师一看以为整份笔记被动了。

两个回写工具（`gen_typ_draft --apply`、`gen_typ_back --apply`）都走这里：
- 读：原始字节里有没有 `\\r\\n`，决定写回时的风格；
- 写：`newline=''` + 手动拼回原风格，避免平台差异（Linux 上默认写 LF，Windows 上默认写 CRLF）。
"""
import glob
import io
import json
import os

DEFAULT_TYP = '课堂笔记.typ'


def typ_of(root, build_dir='.build'):
    """→ 这一讲的 typ 绝对路径（可能不存在，调用方照旧检查）。

    `build_dir` 允许传绝对路径（`finish.py --build-dir` 就是这么用的）。
    """
    cfg_p = os.path.join(root, build_dir, 'build.json')
    if os.path.exists(cfg_p):
        name = None
        try:
            with io.open(cfg_p, encoding='utf-8') as f:
                name = (json.load(f) or {}).get('typ')
        except (ValueError, OSError):
            name = None
        if name:
            p = name if os.path.isabs(name) else os.path.join(root, name)
            if os.path.exists(p):
                return p
    p = os.path.join(root, DEFAULT_TYP)
    if os.path.exists(p):
        return p
    for c in sorted(glob.glob(os.path.join(root, '*笔记*.typ'))):
        if '模板' not in os.path.basename(c):
            return c
    return p


def read_typ(path):
    """→ (规范化成 LF 的文本, 是否 CRLF)。"""
    with open(path, 'rb') as f:
        raw = f.read()
    text = raw.decode('utf-8')
    crlf = '\r\n' in text
    return text.replace('\r\n', '\n'), crlf


def write_typ(path, text, crlf):
    """按原风格写回；`text` 里统一是 `\\n`。"""
    data = text.replace('\n', '\r\n') if crlf else text
    with io.open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(data)
