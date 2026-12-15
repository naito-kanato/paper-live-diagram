#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""答えに付ける模式図の、色・線・文字の決まり。

質感：平塗り・細い線・ラベルは名詞で図の中に直接。陰影・光沢・グラデーション・太い飾りの線は使わない。
使い方（作業フォルダに図を描くスクリプトを書いて、そこから読みこむ）:

    import sys; sys.path.insert(0, r"<スキルのフォルダ>/scripts")   （assets/ans_figs_start.py を写すと、探し方ごと入る）
    from figstyle import COL, LW, blank, fig, arrow, label, save
    f, ax = blank(5.0, 3.2)          # 模式図：軸なし。座標はインチ（0〜5.0, 0〜3.2）
    ...
    save(f, "ans/example.png")

見た目の決まり（一覧で縮んで出る大きさ・ラベルの数）は references/figures.md「見た目の決まり」。文字の下限は MIN_FONT（save が知らせる）。
"""
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager, rcParams  # noqa: E402
from matplotlib.patches import FancyArrowPatch  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


class COL:
    text = "#545455"
    ink = "#222222"     # 軸・線画
    blue = "#215F99"    # 主役の線
    lblue = "#4E95D9"   # 流れ・補助
    red = "#C0504D"     # 赤の塗り・線（原色の赤は面に使わない）
    hot = "#FF0000"     # 強調の小さな印・文字だけ
    green = "#4EA72E"
    orange = "#E97132"
    purple = "#7A5CA8"
    gray = "#9A9A9A"    # 比較・参考（破線で）
    pale = "#DCE9F7"    # 薄い青の塗り
    warm = "#FBE1E1"    # 薄い赤の塗り
    lilac = "#E9E1F3"   # 薄い紫の塗り
    sand = "#E8C07D"
    light = "#F2F2F2"


class LW:
    curve = 2.5
    shape = 1.5
    thin = 1.0
    arrow = 2.0


MIN_FONT = 14       # 文字の下限（pt）。模式図（save・anim）と動かせる図（jsfig_check.py）の両方が、これで知らせる
_JA = ["Meiryo", "Yu Gothic", "Hiragino Sans", "Hiragino Kaku Gothic ProN", "Noto Sans CJK JP", "IPAexGothic"]
_have = {f.name for f in font_manager.fontManager.ttflist}
rcParams.update({
    "font.family": [n for n in _JA if n in _have] or ["sans-serif"],
    "mathtext.fontset": "cm",
    "font.size": 15,
    "axes.labelsize": 16,
    "xtick.labelsize": 14,
    "ytick.labelsize": 14,
    "axes.edgecolor": COL.ink,
    "axes.labelcolor": COL.ink,
    "axes.linewidth": 1.4,
    "lines.linewidth": LW.curve,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "legend.frameon": False,
    "savefig.dpi": 200,
    "savefig.facecolor": "white",
})


def blank(w_in=5.0, h_in=3.2):
    """模式図用：軸なし。座標は 0〜w_in, 0〜h_in（インチ）"""
    f = plt.figure(figsize=(w_in, h_in))
    ax = f.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w_in)
    ax.set_ylim(0, h_in)
    ax.set_aspect("equal")
    ax.axis("off")
    return f, ax


def fig(w_in=5.0, h_in=3.2, **kw):
    """グラフ用：上と右の枠なし"""
    return plt.subplots(figsize=(w_in, h_in), **kw)


def arrow(ax, p0, p1, color=COL.ink, lw=LW.arrow, ms=16, style="-|>", ls="-"):
    a = FancyArrowPatch(p0, p1, arrowstyle=style, mutation_scale=ms, color=color, lw=lw, ls=ls,
                        shrinkA=0, shrinkB=0, zorder=5)
    ax.add_patch(a)
    return a


def label(ax, x, y, text, color=COL.ink, fs=15, ha="center", va="center", bold=False, bg=None):
    """図の中のラベル。bg を渡すと、線の上でも読めるように白い地を敷く"""
    kw = {}
    if bg:
        kw["bbox"] = dict(boxstyle="round,pad=0.15", fc=bg, ec="none")
    return ax.text(x, y, text, color=color, fontsize=fs, ha=ha, va=va, fontweight="bold" if bold else "normal",
                   zorder=6, **kw)


def run(ns, out_dir, argv=None):
    """図を描くスクリプトの最後で `run(globals(), OUT)` と呼ぶ。

    python ans_figs.py 名前 名前 …   名前を渡した図だけを描き、確認用の一覧 <out_dir>/_sheet.jpg を作る
    python ans_figs.py              全部の図を描き直す（一覧は作らない）
    図は「関数1つ＝図1枚」で、関数の名前と PNG の名前を同じにしておく（def edge() → ans/edge.png）。
    名前が _ で始まる関数は、部品として飛ばす。一覧は必ず画像を開いて見て、文字や線の重なりを直す。
    """
    import os
    want = list(sys.argv[1:] if argv is None else argv)
    fns = {n: g for n, g in ns.items()
           if callable(g) and getattr(g, "__module__", None) == ns.get("__name__") and not n.startswith("_")}
    unknown = [n for n in want if n not in fns]
    if unknown:
        sys.exit("そんな名前の図はありません: %s" % "・".join(unknown))
    for n in (want or list(fns)):
        fns[n]()
    if want:
        p = sheet([os.path.join(out_dir, n + ".png") for n in want], os.path.join(out_dir, "_sheet.jpg"))
        print("一覧: %s（画像を開いて、重なりを確かめる）" % p)


def sheet(paths, out, cols=3, tw=620, gap=12):
    """図を1枚に並べる（確認用）。ない図は飛ばす"""
    import os
    from PIL import Image
    ims = [Image.open(p).convert("RGB") for p in paths if os.path.exists(p)]
    if not ims:
        return None
    ims = [im.resize((tw, int(im.height * tw / im.width))) for im in ims]
    rows = [ims[i:i + cols] for i in range(0, len(ims), cols)]
    H = sum(max(im.height for im in r) + gap for r in rows) + gap
    s = Image.new("RGB", (cols * (tw + gap) + gap, H), (120, 120, 120))
    y = gap
    for r in rows:
        for j, im in enumerate(r):
            s.paste(im, (gap + j * (tw + gap), y))
        y += max(im.height for im in r) + gap
    s.save(out, quality=88)
    return out


def anim(draw, path, n=40, ms=110, colors=64):
    """動く図（GIF）を作る。draw(t) は、t = 0〜1（1 は含まない）のコマを描いて figure を返す関数。

    path は .gif。くり返し再生されるので、最後のコマの次に最初のコマが来ても変でないように作る
    （行って戻る動きは 0.5*(1-cos(2πt))、描き足していく線は t までを濃く・全体を薄く）。
    同じ名前の .png（途中の1コマ。一覧 _sheet.jpg 用）と、確認用の4コマ _anim_<名前>.jpg も書く。
    コマは 100dpi（幅 7.6in で 760px）。40コマ・64色で 0.2〜0.4 MB ほど。
    """
    import io
    import os
    from PIL import Image
    frames, keep = [], []
    for k in range(n):
        f = draw(k / n)
        if k == n // 3:
            small = [t for t in f.findobj(matplotlib.text.Text) if t.get_text().strip() and t.get_fontsize() < MIN_FONT]
            if small:
                print("  ⚠ %s：%gpt 未満の文字 %d 個（%s …）" % (path, MIN_FONT, len(small), small[0].get_text().strip()[:10]))
            f.savefig(path[:-4] + ".png", facecolor="white")
        buf = io.BytesIO()
        f.savefig(buf, dpi=100, facecolor="white", format="png")
        plt.close(f)
        im = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
        if k % max(1, n // 4) == 0 and len(keep) < 4:
            keep.append(im.copy())
        frames.append(im.quantize(colors, method=Image.MEDIANCUT))
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=ms, loop=0, optimize=True)
    w, h, g = keep[0].width, keep[0].height, 10
    s = Image.new("RGB", (2 * w + 3 * g, 2 * h + 3 * g), (120, 120, 120))
    for i, im in enumerate(keep):
        s.paste(im, (g + (i % 2) * (w + g), g + (i // 2) * (h + g)))
    chk = os.path.join(os.path.dirname(path), "_anim_%s.jpg" % os.path.basename(path)[:-4])
    s.save(chk, quality=88)
    print("図: %s（%d コマ・%.0f kB）　確認用の4コマ: %s" % (path, n, os.path.getsize(path) / 1e3, chk))
    return path


def save(f, path, tight=False):
    """保存する。MIN_FONT 未満の文字があれば知らせる"""
    small = [t for t in f.findobj(matplotlib.text.Text) if t.get_text().strip() and t.get_fontsize() < MIN_FONT]
    if small:
        print("  ⚠ %s：%gpt 未満の文字 %d 個（%s …）" % (path, MIN_FONT, len(small), small[0].get_text().strip()[:10]))
    f.savefig(path, bbox_inches="tight" if tight else None, pad_inches=0.08)
    plt.close(f)
    print("図: %s" % path)
