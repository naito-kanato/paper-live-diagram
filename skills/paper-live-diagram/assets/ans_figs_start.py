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
SKILL_FILE = "skill_path.txt"                           # 作業フォルダの、スキルの場所を書いたファイル（next_step.py が書く）


def _skill_scripts():
    """スキルの scripts（figstyle.py のある所）を探す。見つからなければ None。

    1. 環境変数 PAPER_LIVE_DIAGRAM_HOME（書いてあれば、それを使う）
    2. このファイルと同じフォルダ（作業フォルダ）の skill_path.txt（next_step.py が、走るたびに今のスキルの場所を書く。
       作業フォルダがスキルの外・一時フォルダにあっても見つかる）
    3. このファイルから上へたどって、<フォルダ>/.claude/skills/<名前>/scripts（.agents・.codex・.github・.gemini・.copilot も）。
       たどる途中にスキルのフォルダそのもの（SKILL.md と scripts/figstyle.py）か、リポジトリの skills/<名前>/ があれば、それ（リポジトリの見本 examples/ など）
    4. ホームの ~/.claude/skills/<名前>/scripts（~/.agents・~/.codex・~/.github・~/.gemini・~/.copilot も）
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
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), SKILL_FILE), encoding="utf-8") as f:
            noted = f.read().strip()
    except OSError:
        noted = ""
    if noted:
        hit = ok(os.path.join(noted, "scripts"))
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
    sys.exit("スキル（%s）の scripts が見つかりません。このフォルダの %s（python <スキル>/scripts/next_step.py <作業フォルダ> が書く）・"
             "上のフォルダとホームの .claude・.agents・.codex・.github・.gemini・.copilot の skills を探しました。"
             "next_step.py を走らせてから、もう一度（それでも見つからなければ、環境変数 %s にスキルのフォルダを入れる）。"
             % (SKILL_NAME, SKILL_FILE, SKILL_ENV))
sys.path.insert(0, _S)
from figstyle import COL, LW, anim, arrow, blank, label, run, save  # noqa: E402,F401   anim は動く図（GIF）
from figstyle import fig as gfig  # noqa: E402,F401   グラフ用（軸あり）。模式図は blank
from matplotlib.patches import Circle, Polygon, Rectangle  # noqa: E402,F401

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "ans")
os.makedirs(OUT, exist_ok=True)
# 色の意味は論文の図に合わせて、ここで決めておく（例：SUBSTRATE, INHIBITOR = COL.blue, COL.red）


def example():
    """#1 何を言う図かを1行で（この行は、あとで図を使い回すときの手がかりになる）"""
    f, ax = blank(6.6, 3.6)          # 座標はインチ。文字の大きさ・ラベルの数は references/figures.md「見た目の決まり」
    ax.add_patch(Rectangle((0.6, 1.2), 2.2, 1.2, fc=COL.light, ec=COL.gray, lw=LW.thin))
    arrow(ax, (3.1, 1.8), (4.4, 1.8), color=COL.blue)
    label(ax, 5.3, 1.8, "ラベルは名詞で", color=COL.blue, fs=15)
    save(f, os.path.join(OUT, "example.png"))


if __name__ == "__main__":
    run(globals(), OUT)
