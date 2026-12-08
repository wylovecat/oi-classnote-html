#!/usr/bin/env python3
"""C++ 语法着色 —— 复刻 typst 版（tealdeer / 类 GitHub 配色）的实际取色。

取色来源：算法四_12课堂笔记.pdf 的字符级 non_stroking_color
  关键字   #D73948   字符串 #198810   标识符 #4B69C6
  数字     #B60157   注释   #74747C   转义   #1D6C76
  底色     #F5F5F5   行号   #AAAAAA
"""
import re

# --- typst 版配色 ---
C_KEYWORD = '#D73948'
C_STRING = '#198810'
C_IDENT = '#4B69C6'
C_NUMBER = '#B60157'
C_COMMENT = '#74747C'
C_ESCAPE = '#1D6C76'
C_BG = '#F5F5F5'

# C++ 关键字（对应 typst 里被判为 keyword 的那些）
KEYWORDS = set("""
auto break case char const continue default do double else enum extern
float for goto if inline int long register return short signed sizeof static
struct switch typedef union unsigned void volatile while
class namespace using template typename public private protected virtual
new delete this operator friend explicit mutable
bool true false nullptr
#include #define
""".split())

# 常见标准库标识符（typst 里染成蓝紫的 lowbit/dfs/log2/main 等是用户标识符，
# 这里仅对标准库做区分，其余普通标识符保持默认色以免过花）
STD_IDENT = set("""
std cout cin endl string vector map set pair queue stack deque
max min swap sort log2 pow sqrt abs
ios sync_with_stdio tie
long_long
""".split())

TOKEN = re.compile(r'''
    (?P<comment>//[^\n]*)
  | (?P<string>"(?:\\.|[^"\\])*")
  | (?P<char>'(?:\\.|[^'\\])*')
  | (?P<preprocess>^\s*\#[a-zA-Z]+)
  | (?P<number>\b(?:0[xX][0-9a-fA-F]+|\d+(?:\.\d+)?)\b)
  | (?P<ident>[A-Za-z_]\w*)
  | (?P<op><<?=?|>>=?|==|!=|&&|\|\||\|\||\+\+|--|[-+*/%&|^~!<>=?:])
''', re.X)


def highlight(line: str) -> str:
    """给一行 C++ 代码上色，返回 HTML（已转义）。"""
    out = []
    pos = 0
    for m in TOKEN.finditer(line):
        # 未匹配部分原样转义
        if m.start() > pos:
            out.append(_esc(line[pos:m.start()]))
        kind = m.lastgroup
        tok = m.group()
        if kind == 'comment':
            out.append('<span style="color:%s;font-style:italic">%s</span>'
                       % (C_COMMENT, _esc(tok)))
        elif kind == 'string':
            out.append(_str_tokens(tok))
        elif kind == 'char':
            out.append('<span style="color:%s">%s</span>' % (C_STRING, _esc(tok)))
        elif kind == 'preprocess':
            # #include 整体按关键字色
            out.append('<span style="color:%s">%s</span>' % (C_KEYWORD, _esc(tok)))
        elif kind == 'number':
            out.append('<span style="color:%s">%s</span>' % (C_NUMBER, _esc(tok)))
        elif kind == 'ident':
            if tok in KEYWORDS:
                out.append('<span style="color:%s">%s</span>' % (C_KEYWORD, _esc(tok)))
            elif tok in STD_IDENT:
                out.append('<span style="color:%s">%s</span>' % (C_IDENT, _esc(tok)))
            else:
                out.append(_esc(tok))
        else:
            out.append(_esc(tok))
        pos = m.end()
    if pos < len(line):
        out.append(_esc(line[pos:]))
    return ''.join(out)


def _str_tokens(tok: str) -> str:
    """字符串：主体绿，转义序列青。"""
    parts = []
    i = 0
    while i < len(tok):
        if tok[i] == '\\' and i + 1 < len(tok):
            parts.append('<span style="color:%s">%s</span>'
                         % (C_ESCAPE, _esc(tok[i:i + 2])))
            i += 2
        else:
            j = i
            while j < len(tok) and tok[j] != '\\':
                j += 1
            parts.append('<span style="color:%s">%s</span>'
                         % (C_STRING, _esc(tok[i:j])))
            i = j
    return ''.join(parts)


def _esc(s: str) -> str:
    return (s.replace('&', '&amp;').replace('<', '&lt;')
             .replace('>', '&gt;').replace('"', '&quot;'))
