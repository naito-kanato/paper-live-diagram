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
       たどる途中にスキルのフォルダそのもの（SKILL.md と scripts/figstyle.py）があれば、それ（リポジトリの見本 examples/ など）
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
        hit = is_skill(d)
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
from matplotlib.patches import Circle, Polygon, Rectangle  # noqa: E402,F401

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "ans")
os.makedirs(OUT, exist_ok=True)
# 色の意味は論文の図に合わせて、ここで決めておく


H1C, L1C = COL.red, COL.blue      # 論文の図1・図3と同じ：H1＝赤、L1＝青


def delay_geometry():
    """#2 斜めに来た波面が、L1 に先に、H1 に遅れて届く（遅れ＝基線×cosθ）"""
    f, ax = blank(6.6, 3.9)
    hx, lx, y0 = 1.0, 5.4, 2.9
    ax.plot([hx, lx + 0.7], [y0, y0], color=COL.gray, lw=LW.thin, ls="--")
    label(ax, 3.1, y0 + 0.28, "基線：光で 10 ms", color=COL.text, fs=14)
    th = np.radians(46)                       # 6.9 ms / 10 ms ＝ cos 46°
    u = np.array([np.cos(th), np.sin(th)])    # 発生源の方向
    t = np.array([-u[1], u[0]])               # 波面の向き
    H, L = np.array([hx, y0]), np.array([lx, y0])
    for P, k0, k1, c, ls in [(L, 0.55, -1.05, COL.purple, "-"), (H, 0.3, -3.35, COL.purple, "--")]:
        p0, p1 = P + t * k0, P + t * k1
        ax.plot([p0[0], p1[0]], [p0[1], p1[1]], color=c, lw=LW.shape, ls=ls, zorder=2)
    label(ax, 6.05, 1.75, "波面", color=COL.purple, fs=15)
    arrow(ax, (6.45, 3.75), (5.95, 3.27), color=COL.purple, lw=LW.shape, ms=12)
    foot = L - u * 3.06
    arrow(ax, tuple(L - u * 0.12), tuple(foot), color=COL.orange, lw=LW.shape, ms=12)
    label(ax, 4.3, 0.75, "余分に進む距離\n＝ 基線 × cosθ", color=COL.orange, fs=14, ha="left")
    ang = np.linspace(0, th, 30)
    ax.plot(lx + 0.45 * np.cos(ang), y0 + 0.45 * np.sin(ang), color=COL.ink, lw=LW.thin)
    label(ax, lx + 0.68, y0 + 0.2, "θ", color=COL.ink, fs=15)
    for P, c, name in [(H, H1C, "H1"), (L, L1C, "L1")]:
        ax.add_patch(Circle(tuple(P), 0.12, fc=c, ec="none", zorder=5))
        label(ax, P[0] - 0.05, P[1] + 0.42, name, color=c, fs=15, bold=True)
    save(f, os.path.join(OUT, "delay_geometry.png"))


def bg_hist():
    """#5 図4右の読み方：雑音だけの背景（階段）と、そこから離れた GW150914"""
    f, ax = blank(6.6, 3.8)
    ox, oy, w, h = 0.9, 0.55, 5.3, 2.9
    arrow(ax, (ox, oy), (ox + w, oy), color=COL.ink, lw=LW.thin, ms=12)
    arrow(ax, (ox, oy), (ox, oy + h), color=COL.ink, lw=LW.thin, ms=12)
    label(ax, ox + w - 0.6, oy - 0.3, "検出統計量", color=COL.text, fs=14)
    ax.text(ox - 0.3, oy + h / 2, "事象の数（対数）", rotation=90, ha="center", va="center", fontsize=14, color=COL.text)
    xs = np.linspace(0, 2.6, 14)
    ys = 2.6 * np.exp(-xs / 0.75)
    sx, sy = [], []
    for i in range(len(xs) - 1):
        sx += [xs[i], xs[i + 1]]
        sy += [ys[i], ys[i]]
    ax.plot(ox + 0.1 + np.array(sx), oy + 0.08 + np.array(sy), color=COL.ink, lw=LW.shape)
    for xv, yv in [(0.15, 2.35), (0.35, 1.95), (0.55, 1.55), (0.75, 1.25)]:
        ax.add_patch(Rectangle((ox + xv - 0.06, oy + yv - 0.06), 0.12, 0.12, fc=COL.orange, ec="none", zorder=5))
    gx, gy = ox + 4.7, oy + 1.25
    ax.add_patch(Rectangle((gx - 0.08, gy - 0.08), 0.16, 0.16, fc=COL.orange, ec="none", zorder=5))
    label(ax, gx - 0.1, gy + 0.45, "GW150914", color=COL.orange, fs=15, bold=True)
    label(ax, ox + 2.05, oy + 1.55, "背景\n（雑音だけ）", color=COL.ink, fs=14, ha="left")
    label(ax, ox + 0.95, oy + 2.15, "候補", color=COL.orange, fs=14, ha="left")
    arrow(ax, (ox + 3.0, oy + 0.35), (gx - 0.25, oy + 0.35), color=COL.green, lw=LW.shape, ms=12, style="<|-|>")
    label(ax, ox + 3.65, oy + 0.62, "背景がない", color=COL.green, fs=14)
    save(f, os.path.join(OUT, "bg_hist.png"))


def time_shift():
    """#5-1 時間をずらして偶然の一致を数える（背景の作り方）"""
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


if __name__ == "__main__":
    run(globals(), OUT)
