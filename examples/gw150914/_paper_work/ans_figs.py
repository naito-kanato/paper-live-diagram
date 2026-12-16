#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""コメントへの答えに付ける模式図。どれも説明のための略図で、論文の図の写しではない。

このファイルを作業フォルダに ans_figs.py の名前で写して、図を足していく（関数1つ＝図1枚。関数の名前＝PNG の名前）。
    python ans_figs.py 名前 名前 …   その図だけを描き、確認用の一覧 ans/_sheet.jpg を作る
    python ans_figs.py              全部を描き直す
図を足すときは、このファイルを、ファイルを直す道具で直接書きかえる（シェルの中に Python を書いて流しこまない。引用符で壊れる）。
"""
import os
import sys

import numpy as np  # noqa: F401

SKILL_NAME = "paper-live-diagram"
SKILL_BASES = (".claude", ".agents", ".codex", ".github", ".gemini", ".copilot")   # <フォルダ>/<これ>/skills/<名前>/scripts を探す
SKILL_ENV = "PAPER_LIVE_DIAGRAM_HOME"                   # スキルのフォルダ（SKILL.md のある所。scripts でもよい）


def _skill_scripts():
    """スキルの scripts（figstyle.py のある所）を探す。見つからなければ None。

    1. 環境変数 PAPER_LIVE_DIAGRAM_HOME
    2. このファイルから上へたどって、<フォルダ>/.claude/skills/<名前>/scripts（.agents・.codex・.github・.gemini・.copilot も）。
       たどる途中にスキルのフォルダそのもの（SKILL.md と scripts/figstyle.py）か、リポジトリの skills/<名前>/ があれば、それ（リポジトリの見本 examples/ など）
    3. ホームの ~/.claude/skills/<名前>/scripts（~/.agents・~/.codex・~/.github・~/.gemini・~/.copilot も）
    """
    def ok(d):
        return d if d and os.path.isfile(os.path.join(d, "figstyle.py")) else None

    def is_skill(d):
        try:
            with open(os.path.join(d, "SKILL.md"), encoding="utf-8") as f:
                head = f.read(400)
        except OSError:
            return None
        return ok(os.path.join(d, "scripts")) if "name: %s" % SKILL_NAME in head else None

    env = os.environ.get(SKILL_ENV, "").strip()
    if env:
        env = os.path.abspath(os.path.expanduser(env))
        hit = ok(os.path.join(env, "scripts")) or ok(env)
        if hit:
            return hit
    tails = [os.path.join(b, "skills", SKILL_NAME, "scripts") for b in SKILL_BASES]
    d = os.path.dirname(os.path.abspath(__file__))
    while True:
        for t in tails:
            hit = ok(os.path.join(d, t))
            if hit:
                return hit
        hit = is_skill(d) or is_skill(os.path.join(d, "skills", SKILL_NAME))
        if hit:
            return hit
        up = os.path.dirname(d)
        if up == d:
            break
        d = up
    home = os.path.expanduser("~")
    for t in tails:
        hit = ok(os.path.join(home, t))
        if hit:
            return hit
    return None


_S = _skill_scripts()
if not _S:
    sys.exit("スキル（%s）の scripts が見つかりません。上のフォルダとホームの .claude・.agents・.codex・.github・.gemini・.copilot の skills を探しました。"
             "ほかの場所に置いたときは、環境変数 %s にスキルのフォルダを入れる。" % (SKILL_NAME, SKILL_ENV))
sys.path.insert(0, _S)
from figstyle import COL, LW, anim, arrow, blank, label, run, save  # noqa: E402,F401   anim は動く図（GIF）
from figstyle import fig as gfig  # noqa: E402,F401   グラフ用（軸あり）。模式図は blank
from matplotlib.patches import Circle, Ellipse, Polygon, Rectangle  # noqa: E402,F401

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "ans")
os.makedirs(OUT, exist_ok=True)
# 色の意味は論文の図に合わせて、ここで決めておく


H1C, L1C = COL.red, COL.blue      # 論文の図1・図3と同じ：H1＝赤、L1＝青


def bg_two():
    """#16 図4左の読み方：形の条件で絞った背景（C3、黒）は GW150914 に届かず、絞らない背景（C2+C3、緑）は届いて裾に4個"""
    f, ax = blank(6.6, 3.8)
    ox, oy, w, h = 0.9, 0.55, 5.3, 2.9
    arrow(ax, (ox, oy), (ox + w, oy), color=COL.ink, lw=LW.thin, ms=12)
    arrow(ax, (ox, oy), (ox, oy + h), color=COL.ink, lw=LW.thin, ms=12)
    label(ax, ox + w - 0.6, oy - 0.3, "検出統計量", color=COL.text, fs=14)
    ax.text(ox - 0.3, oy + h / 2, "事象の数（対数）", rotation=90, ha="center", va="center", fontsize=14, color=COL.text)

    def stairs(xmax, scale, col):
        xs = np.linspace(0, xmax, int(xmax / 0.2) + 1)
        ys = 2.6 * np.exp(-xs / scale)
        sx, sy = [], []
        for i in range(len(xs) - 1):
            sx += [xs[i], xs[i + 1]]
            sy += [ys[i], ys[i]]
        ax.plot(ox + 0.1 + np.array(sx), oy + 0.08 + np.array(sy), color=col, lw=LW.shape)
    stairs(2.6, 0.75, COL.ink)
    stairs(5.0, 1.35, COL.green)
    gx, gy = ox + 4.7, oy + 1.25
    ax.plot([gx, gx], [oy, gy - 0.12], color=COL.orange, lw=LW.thin, ls="--")
    ax.add_patch(Rectangle((gx - 0.08, gy - 0.08), 0.16, 0.16, fc=COL.orange, ec="none", zorder=5))
    label(ax, gx - 0.1, gy + 0.45, "GW150914", color=COL.orange, fs=15, bold=True)
    label(ax, ox + 0.3, oy + 0.22, "C3 の背景", color=COL.ink, fs=14, ha="left")
    label(ax, ox + 1.9, oy + 1.65, "C2+C3 の背景", color=COL.green, fs=14, ha="left")
    label(ax, gx + 0.05, oy + 0.45, "裾に4個", color=COL.green, fs=14, ha="left")
    save(f, os.path.join(OUT, "bg_two.png"))


def time_shift():
    """#3 時間をずらして偶然の一致を数える（背景の作り方）"""
    f, ax = blank(6.6, 3.6)
    rng = np.random.default_rng(3)
    x0, x1 = 0.9, 6.3
    yH, yL = 2.65, 1.25
    for y, c, name in [(yH, H1C, "H1"), (yL, L1C, "L1")]:
        ax.plot([x0, x1], [y, y], color=COL.light, lw=7, solid_capstyle="butt", zorder=1)
        label(ax, x0 - 0.4, y, name, color=c, fs=15, bold=True)
    hb = [1.4, 2.3, 3.55, 4.6, 5.7]
    lb = [1.85, 2.95, 4.15, 5.25]
    for xb in hb:
        ax.plot([xb, xb], [yH - 0.3, yH + 0.3], color=H1C, lw=LW.shape)
    shift = 0.45
    for xb in lb:
        ax.plot([xb, xb], [yL - 0.3, yL + 0.3], color=COL.gray, lw=LW.thin, ls="--")
        ax.plot([xb + shift, xb + shift], [yL - 0.3, yL + 0.3], color=L1C, lw=LW.shape)
    arrow(ax, (lb[0], yL - 0.48), (lb[0] + shift, yL - 0.48), color=COL.ink, lw=LW.thin, ms=10)
    label(ax, lb[0] + 0.23, yL - 0.8, "ずらす", color=COL.ink, fs=14)
    for xb in hb:
        for xl in lb:
            if abs(xl + shift - xb) < 0.08:
                ax.add_patch(Rectangle((xb - 0.14, yL - 0.4), 0.28, yH - yL + 0.8, fc="none", ec=COL.orange, lw=LW.shape, zorder=4))
                if xb == 2.3:
                    label(ax, xb, yH + 0.6, "偶然の一致", color=COL.orange, fs=14)
                break
    save(f, os.path.join(OUT, "time_shift.png"))


def direct_indirect():
    """#5 間接（パルサー：公転の縮みを電波の時刻で見る）と直接（LIGO：届いた波で腕が伸び縮み）"""
    f, ax = blank(6.6, 3.4)
    # 左：連星パルサー。らせんで縮む公転
    cx, cy = 1.45, 1.75
    th = np.linspace(0, 6 * np.pi, 400)
    r = 0.95 - 0.032 * th
    ax.plot(cx + r * np.cos(th), cy + r * np.sin(th), color=COL.gray, lw=LW.thin, ls="--")
    ax.add_patch(Circle((cx + r[-1], cy), 0.09, fc=COL.ink, ec="none", zorder=5))
    ax.add_patch(Circle((cx - r[-1], cy), 0.09, fc=COL.ink, ec="none", zorder=5))
    arrow(ax, (cx + 1.0, cy + 0.75), (cx + 1.65, cy + 1.15), color=COL.blue, lw=LW.shape, ms=10)
    label(ax, cx + 1.45, cy + 1.4, "電波", color=COL.blue, fs=14)
    label(ax, cx, 0.35, "公転の縮み（間接）", color=COL.ink, fs=15, bold=True)
    ax.plot([3.3, 3.3], [0.3, 3.1], color=COL.light, lw=LW.shape)
    # 右：届く波と L 字の腕
    wx = np.linspace(3.6, 4.8, 200)
    ax.plot(wx, 1.9 + 0.22 * np.sin(2 * np.pi * (wx - 3.6) / 0.4), color=COL.purple, lw=LW.shape)
    label(ax, 4.2, 2.45, "重力波", color=COL.purple, fs=14)
    ox, oy = 5.05, 1.0
    ax.plot([ox, ox + 1.1], [oy, oy], color=COL.ink, lw=LW.shape)
    ax.plot([ox, ox], [oy, oy + 1.65], color=COL.ink, lw=LW.shape)
    arrow(ax, (ox + 0.85, oy + 0.22), (ox + 1.35, oy + 0.22), color=COL.orange, lw=LW.shape, ms=10, style="<|-|>")
    label(ax, ox + 0.8, oy + 0.55, "伸び縮み", color=COL.orange, fs=14)
    label(ax, 4.95, 0.35, "波そのもの（直接）", color=COL.ink, fs=15, bold=True)
    save(f, os.path.join(OUT, "direct_indirect.png"))


def h1l1_sign():
    """#6 腕の向きが約90度回っていると、同じ波（横に伸び・縦に縮む瞬間）で出力の符号が逆になる"""
    f, ax = blank(6.6, 3.6)
    L0, Ls, Lq = 1.3, 1.6, 1.0       # 静止・伸びた・縮んだ腕
    label(ax, 3.3, 3.3, "同じ瞬間：横に伸び、縦に縮む", color=COL.text, fs=14)
    # H1：x が右、y が上
    hx, hy = 0.9, 1.1
    ax.plot([hx, hx + Ls], [hy, hy], color=COL.orange, lw=LW.curve)
    ax.plot([hx, hx], [hy, hy + Lq], color=COL.blue, lw=LW.curve)
    ax.plot([hx + L0, hx + L0], [hy - 0.1, hy + 0.1], color=COL.gray, lw=LW.thin, ls="--")
    ax.plot([hx - 0.1, hx + 0.1], [hy + L0, hy + L0], color=COL.gray, lw=LW.thin, ls="--")
    label(ax, hx + 0.8, hy - 0.25, "x", color=COL.ink, fs=14)
    label(ax, hx - 0.22, hy + 0.5, "y", color=COL.ink, fs=14)
    label(ax, hx + 0.75, hy + 1.65, "H1", color=H1C, fs=15, bold=True)
    label(ax, hx + 0.75, 0.4, "出力 ＋", color=H1C, fs=15, bold=True)
    # L1：90度回して、x が上、y が左
    lx, ly = 5.4, 1.1
    ax.plot([lx, lx], [ly, ly + Lq], color=COL.blue, lw=LW.curve)
    ax.plot([lx, lx - Ls], [ly, ly], color=COL.orange, lw=LW.curve)
    ax.plot([lx - 0.1, lx + 0.1], [ly + L0, ly + L0], color=COL.gray, lw=LW.thin, ls="--")
    ax.plot([lx - L0, lx - L0], [ly - 0.1, ly + 0.1], color=COL.gray, lw=LW.thin, ls="--")
    label(ax, lx + 0.22, ly + 0.5, "x", color=COL.ink, fs=14)
    label(ax, lx - 0.8, ly - 0.25, "y", color=COL.ink, fs=14)
    label(ax, lx - 0.75, ly + 1.65, "L1", color=L1C, fs=15, bold=True)
    label(ax, lx - 0.75, 0.4, "出力 −", color=L1C, fs=15, bold=True)
    save(f, os.path.join(OUT, "h1l1_sign.png"))


def freq_amp():
    """#7 振幅の山（約150 Hz）のあとも周波数は上がり、リングダウンの約250 Hz で止まる（略図）"""
    f, ax = blank(6.6, 3.8)
    ox, w = 0.95, 5.2
    t = np.linspace(0, 1, 400)
    tp = 0.78                                    # 振幅の山
    fr = np.where(t < tp, 35 + 115 * (t / tp) ** 3, 150 + 100 * (1 - np.exp(-(t - tp) / 0.03)))
    amp = np.where(t < tp, 0.25 + 0.75 * (t / tp) ** 3, np.exp(-(t - tp) / 0.05))
    X = ox + t * w
    # 上：振幅
    ya, ha = 2.35, 0.95
    ax.plot([ox, ox + w], [ya, ya], color=COL.light, lw=LW.thin)
    ax.plot(X, ya + ha * amp, color=COL.blue, lw=LW.curve)
    label(ax, ox - 0.12, ya + 0.5, "振幅", color=COL.blue, fs=14, ha="right")
    # 下：周波数
    yf, hf = 0.55, 1.45
    ax.plot([ox, ox + w], [yf, yf], color=COL.light, lw=LW.thin)
    ax.plot(X, yf + hf * fr / 250, color=COL.orange, lw=LW.curve)
    label(ax, ox - 0.12, yf + 0.7, "周波数", color=COL.orange, fs=14, ha="right")
    xp = ox + tp * w
    ax.plot([xp, xp], [yf, ya + ha + 0.1], color=COL.gray, lw=LW.thin, ls="--")
    label(ax, xp - 0.1, yf + hf * 150 / 250 + 0.05, "150 Hz", color=COL.orange, fs=14, ha="right")
    label(ax, ox + w, yf + hf + 0.25, "約 250 Hz", color=COL.orange, fs=14, ha="right")
    label(ax, xp, ya + ha + 0.3, "振幅の山（合体）", color=COL.ink, fs=14)
    label(ax, ox + 0.15, yf + hf * 35 / 250 + 0.2, "35 Hz", color=COL.orange, fs=14, ha="left")
    save(f, os.path.join(OUT, "freq_amp.png"))


def total_mass_min():
    """#9 チャープ質量 30 を出すのに要る全質量：質量が等しいとき最小の約 69、差があるほど重い"""
    f, ax = blank(6.6, 3.8)
    ox, oy, w, h = 1.25, 0.75, 4.9, 2.6
    q = np.linspace(0.15, 1.0, 200)
    eta = q / (1 + q) ** 2
    M = 30 / eta ** 0.6
    Y0, Y1 = 60, 120
    X = lambda v: ox + (v - 0.15) / 0.85 * w
    Y = lambda v: oy + (v - Y0) / (Y1 - Y0) * h
    arrow(ax, (ox, oy), (ox + w + 0.2, oy), color=COL.ink, lw=LW.thin, ms=10)
    arrow(ax, (ox, oy), (ox, oy + h + 0.2), color=COL.ink, lw=LW.thin, ms=10)
    for v in (70, 90, 110):
        ax.plot([ox - 0.06, ox], [Y(v), Y(v)], color=COL.ink, lw=LW.thin)
        label(ax, ox - 0.12, Y(v), "%d" % v, color=COL.text, fs=14, ha="right")
    for v, s in ((0.25, "1 : 4"), (0.5, "1 : 2"), (1.0, "1 : 1")):
        ax.plot([X(v), X(v)], [oy - 0.06, oy], color=COL.ink, lw=LW.thin)
        label(ax, X(v), oy - 0.3, s, color=COL.text, fs=14)
    ax.add_patch(Rectangle((ox, oy), w, Y(Y0 + 0) - oy + (Y(69) - oy), fc=COL.warm, ec="none", zorder=0))
    ax.plot(X(q), Y(M), color=COL.blue, lw=LW.curve)
    ax.add_patch(Circle((X(1.0), Y(M[-1])), 0.07, fc=COL.orange, ec="none", zorder=5))
    label(ax, X(1.0) - 0.1, Y(M[-1]) + 0.35, "最小：約 69", color=COL.orange, fs=15, ha="right", bold=True)
    label(ax, ox + 0.1, oy + h + 0.15, "要る全質量（太陽の何倍）", color=COL.text, fs=14, ha="left")
    label(ax, ox + w, oy - 0.62, "2つの質量の比", color=COL.text, fs=14, ha="right")
    label(ax, X(0.5), Y(64), "ありえない範囲", color=COL.red, fs=14)
    save(f, os.path.join(OUT, "total_mass_min.png"))


def twice_orbit():
    """#10 公転の半周で、2つの並びは同じ形に戻る：重力波は公転の2倍の周波数"""
    f, ax = blank(6.6, 3.2)
    names = ["はじめ", "1/4 周", "1/2 周", "3/4 周"]
    for i, nm in enumerate(names):
        cx, cy = 0.95 + i * 1.55, 1.75
        th = np.pi / 2 * i + 0.35
        ax.add_patch(Ellipse((cx, cy), 1.25, 0.55, angle=np.degrees(th), fc=COL.pale, ec="none", zorder=1))
        ax.add_patch(Circle((cx, cy), 0.45, fc="none", ec=COL.gray, lw=LW.thin, ls="--", zorder=2))
        ax.add_patch(Circle((cx + 0.45 * np.cos(th), cy + 0.45 * np.sin(th)), 0.11, fc=COL.ink, ec="none", zorder=5))
        ax.add_patch(Circle((cx - 0.45 * np.cos(th), cy - 0.45 * np.sin(th)), 0.09, fc=COL.gray, ec="none", zorder=5))
        label(ax, cx, 0.85, nm, color=COL.text, fs=14)
    ax.plot([0.95, 0.95, 4.05, 4.05], [0.55, 0.4, 0.4, 0.55], color=COL.orange, lw=LW.shape)
    label(ax, 2.5, 0.15, "並びの形が同じ", color=COL.orange, fs=14)
    save(f, os.path.join(OUT, "twice_orbit.png"))


def merge_freq():
    """#11 合体の周波数は全質量に反比例（GW150914 の値で目盛りを合わせた略図）"""
    f, ax = blank(6.6, 3.9)
    ox, oy, w, h = 1.3, 0.8, 4.8, 2.6
    X = lambda m: ox + (np.log10(m) - 1) / 3 * w           # 10〜10000
    Y = lambda v: oy + np.log10(v) / 3 * h                  # 1〜1000 Hz
    ax.add_patch(Rectangle((ox, Y(35)), w, Y(350) - Y(35), fc=COL.pale, ec="none", zorder=0))
    label(ax, ox + w - 0.05, Y(350) - 0.2, "図1の帯域 35〜350 Hz", color=COL.blue, fs=14, ha="right")
    arrow(ax, (ox, oy), (ox + w + 0.15, oy), color=COL.ink, lw=LW.thin, ms=10)
    arrow(ax, (ox, oy), (ox, oy + h + 0.15), color=COL.ink, lw=LW.thin, ms=10)
    for v in (10, 100, 1000):
        ax.plot([X(v), X(v)], [oy - 0.06, oy], color=COL.ink, lw=LW.thin)
        label(ax, X(v), oy - 0.27, "%d" % v, color=COL.text, fs=14)
    for v in (1, 10, 100, 1000):
        ax.plot([ox - 0.06, ox], [Y(v), Y(v)], color=COL.ink, lw=LW.thin)
        label(ax, ox - 0.12, Y(v), "%d" % v, color=COL.text, fs=14, ha="right")
    m = np.logspace(1, 4, 50)
    ax.plot(X(m), Y(150 * 70 / m), color=COL.ink, lw=LW.shape, ls="--")
    ax.add_patch(Circle((X(70), Y(150)), 0.08, fc=COL.orange, ec="none", zorder=5))
    label(ax, X(70) - 0.12, Y(150) - 0.3, "GW150914", color=COL.orange, fs=15, ha="right", bold=True)
    ax.add_patch(Circle((X(2978), Y(3.5)), 0.08, fc=COL.red, ec="none", zorder=5))
    label(ax, X(2978) - 0.15, Y(3.5) - 0.28, "中性子星＋BH", color=COL.red, fs=14, ha="right")
    label(ax, ox + w, oy - 0.6, "全質量（太陽の何倍）", color=COL.text, fs=14, ha="right")
    label(ax, ox + 0.1, oy + h + 0.2, "合体の周波数（Hz）", color=COL.text, fs=14, ha="left")
    save(f, os.path.join(OUT, "merge_freq.png"))


def spin_scale():
    """#17 無次元スピンの物差し：0〜1、表Iの 0.67、探索の上限 0.99、1 を超えると地平線がない"""
    f, ax = blank(6.6, 2.6)
    x0, x1, y = 0.7, 5.4, 1.2
    X = lambda v: x0 + v * (x1 - x0)
    ax.add_patch(Rectangle((x0, y - 0.09), x1 - x0, 0.18, fc=COL.pale, ec="none"))
    ax.add_patch(Rectangle((x1, y - 0.09), 0.85, 0.18, fc=COL.warm, ec="none"))
    for v in (0, 0.5, 1):
        ax.plot([X(v), X(v)], [y - 0.16, y + 0.16], color=COL.ink, lw=LW.thin)
        label(ax, X(v), y - 0.42, "%g" % v, color=COL.text, fs=14)
    label(ax, X(0), y + 0.45, "回っていない", color=COL.text, fs=14)
    ax.add_patch(Circle((X(0.67), y), 0.08, fc=COL.orange, ec="none", zorder=5))
    label(ax, X(0.67), y + 0.45, "0.67 最後のBH", color=COL.orange, fs=14, bold=True)
    ax.plot([X(0.99), X(0.99)], [y - 0.16, y + 0.16], color=COL.blue, lw=LW.shape)
    label(ax, X(0.99) - 0.05, y + 0.85, "0.99 探索の上限", color=COL.blue, fs=14)
    label(ax, X(1) + 0.45, y - 0.8, "地平線なし", color=COL.red, fs=14)
    save(f, os.path.join(OUT, "spin_scale.png"))


if __name__ == "__main__":
    run(globals(), OUT)
