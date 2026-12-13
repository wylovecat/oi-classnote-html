#!/usr/bin/env python3
"""等「图片解码 + 字体就位」——**带超时，且先把懒加载叫醒**（v15.33）。

## 为什么单独一个模块

这段 JS 以前抄在五个地方（`browser_check` / `iterate` / `screen_preview` /
`fig_preview` / `to_pdf`），五份长得几乎一样，于是同一个坑在五处**同时存在**：

```js
await Promise.all([...document.images].map(i => i.decode().catch(() => {})));
```

## 那个坑是什么

`loading="lazy"` 的图**只要没进过视口就永远不会解码**，而 `img.decode()`
对一张没开始加载的图返回的 Promise **永不 settle**（不 resolve、也不 reject，
所以 `.catch()` 也救不回来）。整段 `page.evaluate` 于是**挂死**——不是报错，
不是超时，是什么都不发生。

实测（v15.33）：`周日/0830算法四/12/第12讲 倍增_课堂笔记.html`
（历史产物，8 张 `loading="lazy"` 的板书图）让 `browser_check.py` 卡了
**25 分钟没输出**，直到手工 `pkill`。而同一份产物在 `verify.py` 里只是
一条「有 lazy 板书图」的错——**静态判据报了，浏览器层直接不动了**。

## 它做什么

1. 先把 `loading="lazy"` 就地改成 `eager`（改属性 → 浏览器开始解码）；
2. 再 `Promise.all(decode)`，外面套 `Promise.race(超时)`；
3. 返回 `{ok, timeout, lazy, undecoded}`，让调用方**自己决定**这是不是缺陷
   （browser_check 判红，截图脚本只提示）。

超时不是「等久一点」的旋钮，是**防止整轮卡死**的保险：真实产物 1~2 MB
内联 base64，正常解码 100~300 ms，4 s 还没完就说明有图坏了。

## 用法

```python
import _pagewait
r = _pagewait.wait_ready(page)                 # 默认 4 s 上限
r = _pagewait.wait_ready(page, timeout_ms=8000)
if r['timeout']:
    print('! 有 %d 张图卡在解码' % r['undecoded'])
```
"""
import json

JS = r"""async (cap) => {
  const lazy = [...document.images].filter(i => i.loading === 'lazy');
  // ① 懒加载先叫醒：进不了视口就永远不解码，decode() 于是永不 settle。
  lazy.forEach(i => { i.loading = 'eager'; });
  const dec = Promise.all([...document.images].map(i => {
    if (!i.decode) return Promise.resolve();
    // 已经失败（naturalWidth 为 0 且 complete）的直接放过，别等一个永不来的 promise
    if (i.complete && i.naturalWidth === 0) return Promise.resolve();
    return i.decode().catch(() => {});
  })).then(() => 'decoded')
     .catch(() => 'decoded');
  const fonts = (document.fonts && document.fonts.ready)
      ? document.fonts.ready.catch(() => {}) : Promise.resolve();
  const timeout = new Promise(r => setTimeout(() => r('timeout'), cap));
  const raced = await Promise.race([dec, timeout]);
  await Promise.race([fonts, timeout]);
  return {
    result: raced,
    timeout: raced === 'timeout',
    lazy: lazy.length,
    total: document.images.length,
    undecoded: [...document.images].filter(i => !i.naturalWidth).length,
  };
}"""


def wait_ready(page, timeout_ms=4000):
    """等图片解码 + 字体就位，最多 `timeout_ms`。返回统计 dict（不会抛）。

    `page` 是 playwright 的 Page。异常一律吞掉并返回 `error` 字段——
    这一步只是「等」，不该把整条流水线带崩（真正该红的是调用方自己的判据）。
    """
    try:
        r = page.evaluate(JS, timeout_ms)
    except Exception as ex:                       # noqa: BLE001
        return {'result': 'error', 'timeout': False, 'lazy': 0, 'total': 0,
                'undecoded': 0, 'error': '%s: %s' % (type(ex).__name__, ex)}
    if not isinstance(r, dict):                   # 老 playwright / 异常返回
        r = {'result': str(r), 'timeout': False, 'lazy': 0, 'total': 0,
             'undecoded': 0}
    return r


def describe(r):
    """一行说明，给 `check` / `print` 用。"""
    if r.get('error'):
        return '等待失败：%s' % r['error']
    bits = []
    if r['timeout']:
        bits.append('超时（%d 张图未解码）' % r['undecoded'])
    if r['lazy']:
        bits.append('%d 张懒加载已被叫醒' % r['lazy'])
    return '；'.join(bits) if bits else 'ok'


if __name__ == '__main__':
    import sys
    sys.exit('这是库：等图片解码 + 字体就位，带超时。用法见文件头。')
