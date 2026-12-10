#!/usr/bin/env python3
"""读写 `课堂笔记.typ` 时**保留原来的换行风格**（v15.13）。

教师的 typ 大多是 Windows 写的（CRLF）。Python 用默认方式读会把它统一成 `\\n`，
再用 `newline='\\n'` 或默认参数写回去，文件就被悄悄改成了 LF——
内容没错，但 `git diff` 会把每一行都标成改动，老师一看以为整份笔记被动了。

两个回写工具（`gen_typ_draft --apply`、`gen_typ_back --apply`）都走这里：
- 读：原始字节里有没有 `\\r\\n`，决定写回时的风格；
- 写：`newline=''` + 手动拼回原风格，避免平台差异（Linux 上默认写 LF，Windows 上默认写 CRLF）。
"""
import io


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
