"""本讲 Demo 行为断言模板（供 gen_demos.py 拼装，不要直接跑）。

`gen_demos.py` 会读这个文件，把 CHECKS 列表拼在末尾。

为什么拆出来而不是写在生成器里：生成器要往产物里写三引号 docstring 与
三引号 JS 模板串，如果生成器自己再用三引号包这段代码，就会出现
「同类引号套同类引号」——Python 在开头就把字符串截断了，报出来的
却是后面几十行的 `unmatched ']'`（本轮实测踩到）。模板文件没有这个问题。

同理，**本文件自己的 docstring 里也不能出现连续三个双引号**，
否则它又会截断自己。上一版就是这么坏的。

生成的四类判据都是**机械**的（控件在不在、点了有没有反应）；
题目语义（公式算得对不对、答案是不是 16）必须人补。
"""


def _fig(vid):
    return 'figure[data-visual-id="%s"]' % vid


def _controls(page, vid):
    """figure 里的 button / input 概况。"""
    return page.evaluate("""(sel) => {
      const f = document.querySelector(sel);
      if (!f) return null;
      const cs = [...f.querySelectorAll('button, input')];
      return {
        n: cs.length,
        disabled: cs.filter(c => c.disabled)
                     .map(c => c.textContent.trim() || c.id || c.type),
        text: f.innerText.trim(),
      };
    }""", _fig(vid))


def make_present(vid, title):
    """判据 1：控件存在，且不是全部 disabled。"""
    def check(page):
        info = _controls(page, vid)
        if info is None:
            return False, 'figure 不存在（data-visual-id 拼错？）'
        if info['n'] == 0:
            return False, '没有 button/input'
        if len(info['disabled']) == info['n']:
            return False, '所有控件初始都被 disabled'
        return True, '控件 %d 个' % info['n']
    return ('%s：控件存在且可用' % title, check)


def make_readout(vid, title):
    """判据 2：初始读数非空——空的说明初始化没跑。"""
    def check(page):
        info = _controls(page, vid)
        if info is None:
            return False, 'figure 不存在'
        return bool(info['text']), '初始文本 %d 字' % len(info['text'])
    return ('%s：初始读数非空' % title, check)


def make_reactive(vid, title):
    """判据 3：按顺序触发每个控件，figure 文本必须变化。

    只点**当前可用**的控件；input 改值后派发 input 事件（模拟用户拖动）。
    这一条抓的是「事件没绑上」——页面看着正常、点了没反应，
    静态校验永远发现不了。

    比的是**每次点击前后**，不是「点完一圈之后再比」。后者会被
    「末尾那个重置按钮」骗过去：点完一圈正好回到初始状态，前后文本一模一样，
    于是明明有反应也被判成「点了没反应」。算法六第 11 讲实测：滚动数组
    演示（末位是「重置」）与多米诺骨牌演示（末位是「重置样例」）双双假红。
    """
    def check(page):
        changed = page.evaluate("""(sel) => {
          const f = document.querySelector(sel);
          if (!f) return null;
          let changedAt = -1, i = 0;
          for (const c of [...f.querySelectorAll('button, input')]) {
            if (c.disabled) { i++; continue; }
            const before = f.innerText;
            if (c.tagName === 'INPUT') {
              // 改值方向要「先试 +1，到顶了就试别处」：
              // 有些演示的初值**就在 max 上**（快速幂那张图的滑块默认 10^9 档），
              // `n+1` 会被浏览器 clamp 回原值 → 事件触发了但值没变 → 假红
              // 「每个控件点了都没反应」（v15.1 本讲实测）。
              const n = Number(c.value);
              const cand = [n + 1, Number(c.min), n - 1, Number(c.max)];
              for (const v of cand) {
                if (!Number.isFinite(v)) continue;
                c.value = String(v);
                if (String(c.value) !== String(n)) break;
              }
              c.dispatchEvent(new Event('input', {bubbles: true}));
              c.dispatchEvent(new Event('change', {bubbles: true}));
            } else {
              c.click();
            }
            if (f.innerText !== before) changedAt = i;
            i++;
          }
          return changedAt;
        }""", _fig(vid))
        if changed is None:
            return False, 'figure 不存在'
        if changed < 0:
            return False, '每个控件点了都没反应（事件未绑定？）'
        return True, '第 %d 个控件触发后文本有变化' % (changed + 1)
    return ('%s：控件触发后有反应' % title, check)


def make_disabled_report(vid, title):
    """判据 4：只报告初始禁用的按钮，返回 None（不算通过、也不算红）。

    为什么要单独报：本讲栈 Demo 把空栈时的 POP 设成 disabled，
    于是「空栈不能 POP」这条教学约束**再也演示不出来**——而页面
    看起来完全正常。机器判断不了「该不该禁用」，所以用 `!` 提示，
    让人看一眼确认。返回 None 而不是 True，是为了别让它显示成 `✓`
    被一句「通过」盖过去。
    """
    def check(page):
        info = _controls(page, vid)
        if info is None or not info['disabled']:
            return True, '无初始禁用控件'
        return None, '初始禁用：%s（确认是否藏起了教学点）' % info['disabled']
    return ('%s：初始禁用控件清单' % title, check)


def _TODO():
    """手补断言未实现时的桩：必须显式失败，别静默通过。"""
    return False, '未补充本题语义断言（见文件末尾 TODO）'
