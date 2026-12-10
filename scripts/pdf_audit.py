#!/usr/bin/env python3
"""导出后的 PDF 体检：尺寸、越界、图片数、每页填充率。

`to_pdf.py` 只保证「文件生成了」，不保证「版面是对的」。这个脚本补上机器判据，
免得靠肉眼翻 17 页去找那一页只有一行字的废页。

用法：
    python pdf_audit.py "算法七_12课堂笔记.pdf"
    python pdf_audit.py x.pdf --expect-images 5 --min-fill 20
    python pdf_audit.py x.pdf --quiet      # 只报异常

四条判据：
  1. 页面尺寸 = A4（210 × 297 mm，容差 2 mm）
  2. 没有任何文字越出 8 mm 安全边（页眉页脚也算）
  3. 图片对象总数 = typ 启用的板书图数（--expect-images，可选）
  4. 没有「无法解释的稀疏页」：填充率 < min-fill、且既无图片、正文又 < 200 字

第 4 条为什么要排除有图页：一张 160 mm 高的板书图本身就会占满一页，
填充率算出来可能不高（图是位图对象，不算文字），但它不是废页。

另有一条软判据（v5 新增）：单张板书图占页高 > --max-img-frac（默认 45%）。
它和「稀疏页」是互补的——图太大时每页填充率都很高（本讲 78%～94%），
稀疏页一条也抓不到，但字被图挤到下一页，页数会虚高。
本讲实测：8 张竖版板书每张占 37.6% 是健康值；同样的内容若列宽定错，
页数会从 14 涨到 20，而填充率指标全程正常。
"""
import argparse
import sys

import pymupdf

try:                                   # Windows 控制台默认 GBK：print("✓") 会把整条判据带崩
    import _console; _console.utf8()    # noqa: E402 —— 见 _console.py 的说明
except ImportError:                    # 单独拷走某个脚本时退化为无操作
    pass

# v15：依赖自检与解释器透明升级。缺 playwright/pillow 时不再抛裸 traceback，
# 而是切到 doctor 记录过的解释器（见 _deps.py），切不过去就打印一条能粘的修法。
try:
    import _deps; _deps.ensure(need=('pymupdf',))
except SystemExit:
    raise
except Exception as _e:      # _deps 自己出问题时别把脚本一起带崩
    print('! _deps 自检异常：%s' % _e)

MM = 25.4 / 72          # pt → mm
A4 = (210.0, 297.0)


def _page_stats(pg):
    """一页的（字数, 图数, 内容下沿, 最高图占比, 是否越界）。

    为什么不用 pdfplumber（v5 换引擎，实测）：
    pdfplumber 光是打开这份 1.9MB / 14 页的 PDF 就要 3.3s，占整个体检的七成；
    pymupdf 全量解析 0.17s，快 20 倍。判据逐页等价性已验证（9 份历史产物，
    页数 / 图数 / 填充率 / 越界 / 稀疏页判定全部一致）。

    **一个必须注意的坑**：图数要用 `get_images(full=True)` 而不是
    `get_image_info()`。后者会把**内联图**（Chrome 把某些规则线/渐变栅格成
    505x84 的小位图）也算进去，末页会凭空多出 2 张，
    `--expect-images` 直接判红；前者的口径与 pdfplumber 的 `.images` 一致。
    """
    chars = 0
    bottom = 0.0
    raw = pg.get_text('rawdict')
    for blk in raw.get('blocks', []):
        if blk.get('type') != 0:      # 0 = 文本块；1 是图片块，下面单独算
            continue
        for line in blk.get('lines', []):
            for span in line.get('spans', []):
                chars += len(span.get('chars', []))
                bottom = max(bottom, span['bbox'][3])

    imgs = len(pg.get_images(full=True))
    img_frac = 0.0
    for info in pg.get_image_info():
        y0, y1 = info['bbox'][1], info['bbox'][3]
        bottom = max(bottom, y1)
        if y1 > y0:
            img_frac = max(img_frac, (y1 - y0) / pg.rect.height * 100)

    over = False
    for wd in pg.get_text('words'):
        if wd[0] < 8 / MM or wd[2] > pg.rect.width - 8 / MM:
            over = True
            break
    return chars, imgs, bottom, img_frac, over


def audit(path, min_fill=20.0, expect_images=None, quiet=False, max_img_frac=45.0):
    hard, soft = [], []
    doc = pymupdf.open(path)
    try:
        n = len(doc)
        w, h = doc[0].rect.width * MM, doc[0].rect.height * MM
        print('%s' % path)
        print('页数 %d ｜ 版面 %.1f × %.1f mm' % (n, w, h))
        if abs(w - A4[0]) > 2 or abs(h - A4[1]) > 2:
            hard.append('版面不是 A4：%.1f × %.1f mm' % (w, h))

        rows, out_of_margin, sparse = [], 0, []
        # 逐页的「图占比」：一张板书图如果自己就吃掉整页，字就会被挤到下一页，
        # 页数凭空多出来。这条是算法六第12讲实测出来的——8 张竖版板书把 16 页
        # 铺成 20 页，填充率却每页都在 78% 以上，稀疏页判据完全看不出来。
        fat_img = []
        # 半空页：填充率不到一半、又不是「大图整页」。
        # 为什么单列一条：稀疏判据是 `fill<20% and 无图 and chars<200`，三条件
        # 同时成立才算。算法七第 10 讲第 13 页 fill 34%、chars 257——一条都不
        # 满足，实际却是「一段 15 行代码 + 60% 空白」，因为单图板书整块被
        # break-inside:avoid 推到了下一页。这条不设 chars 下限，正是 chars
        # 下限放过了那一页。
        half_empty = []
        for i in range(n):
            pg = doc[i]
            chars, imgs, bottom, img_frac, over = _page_stats(pg)
            # 只认「文字 + 位图」的下沿：表格线、背景框会让每页都显示 95%，等于没测。
            fill = bottom / pg.rect.height * 100 if pg.rect.height else 0.0
            if img_frac > max_img_frac:
                fat_img.append((i + 1, img_frac))
            if over:
                out_of_margin += 1
            rows.append((i + 1, chars, imgs, fill))
            if fill < min_fill and imgs == 0 and chars < 200:
                sparse.append((i + 1, chars, fill))
            # 末页只放「下节预告 + 页脚」时天然偏低，是排版收尾，不是缺陷
            if fill < max_img_frac and img_frac < max_img_frac and i != n - 1:
                half_empty.append((i + 1, fill))

        if not quiet:
            print('\n 页  字数  图  填充率')
            for i, chars, imgs, fill in rows:
                if (i, chars, fill) in sparse:
                    flag = '  ← 稀疏'
                elif any(h[0] == i for h in half_empty):
                    flag = '  ← 半空'
                else:
                    flag = ''
                print('%3d %5d %3d  %5.0f%%%s' % (i, chars, imgs, fill, flag))

        total_imgs = sum(r[2] for r in rows)
        print('\n图片对象 %d ｜ 越界文字页 %d ｜ 稀疏页 %d ｜ 半空页 %d'
              % (total_imgs, out_of_margin, len(sparse), len(half_empty)))

        if out_of_margin:
            hard.append('%d 页有文字越出 8 mm 安全边' % out_of_margin)
        if expect_images is not None and total_imgs != expect_images:
            hard.append('图片对象 %d ≠ 期望 %d（板书图丢了或重复了）'
                        % (total_imgs, expect_images))
        if sparse:
            soft.append('稀疏页 %s —— 若确实是「大图整页」可忽略，否则查 break-inside'
                        % [s[0] for s in sparse])
        if half_empty:
            soft.append('半空页 %s（填充率 %s）—— 多半是某个 avoid 块被整体推到'
                        '下一页；先查 details.board / .code-wrap 的 break-inside，'
                        '再考虑缩图'
                        % ([h[0] for h in half_empty],
                           ['%.0f%%' % h[1] for h in half_empty]))
        if fat_img:
            soft.append('第 %s 页有板书图独占 >%.0f%% 页高（字被挤到下一页，'
                        '页数会虚高）—— 调 /.board-img/ 的 max-height'
                        % ([f[0] for f in fat_img], max_img_frac))
    finally:
        doc.close()

    for m in hard:
        print('  [FAIL] %s' % m)
    for m in soft:
        print('  [WARN] %s' % m)
    if not hard:
        print('结果：通过 ✓' + ('（%d 项提醒）' % len(soft) if soft else ''))
    return 1 if hard else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('pdf')
    ap.add_argument('--min-fill', type=float, default=20.0,
                    help='低于该填充率且无图的页会被点名（默认 20%%）')
    ap.add_argument('--expect-images', type=int, default=None,
                    help='期望的位图对象数，一般等于 typ 启用的板书图数')
    ap.add_argument('--quiet', action='store_true', help='只报异常，不打印每页表')
    ap.add_argument('--max-img-frac', type=float, default=45.0,
                    help='单张板书图占页高超过该百分比就点名（默认 45%%）')
    a = ap.parse_args()
    sys.exit(audit(a.pdf, a.min_fill, a.expect_images, a.quiet, a.max_img_frac))


if __name__ == '__main__':
    main()
