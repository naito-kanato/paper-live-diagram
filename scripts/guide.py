#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""手順書（SKILL.md・references/*.md・assets/briefs/*.md）の、今要る節だけを出す。ファイルを丸ごと読まずに済ませる。

使い方:
    python guide.py                       手順書の一覧（名前・字数・何の手順書か）
    python guide.py steps                 references/steps.md の見出しの一覧（節の名前と字数）
    python guide.py steps 2 3             「2.」「3.」で始まる節（その下の小見出しも含む）
    python guide.py live 始める           見出しにその語を含む節
    python guide.py figures 1 2           番号の見出しの無い手順書では、上から1番目・2番目の ## の節（一覧の [1] [2]）
    python guide.py 訳の担当              assets/briefs/訳の担当.md（依頼文の雛形）の見出しの一覧

名前：skill（SKILL.md）か、references の名前（steps・answers・figures・live・page・japanese・scan・edits・
answer-forms・jsfig・agents・tools。.md は省ける）か、assets/briefs の雛形の名前。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SKILL = Path(__file__).resolve().parents[1]
HEAD = re.compile(r"^(#{2,4})\s+(.+?)\s*$")


def docs():
    """手順書の名前 → パス（SKILL.md・references・briefs）"""
    out = {"skill": SKILL / "SKILL.md"}
    for p in sorted((SKILL / "references").glob("*.md")):
        out[p.stem] = p
    for p in sorted((SKILL / "assets" / "briefs").glob("*.md")):
        out[p.stem] = p
    return out


def path_of(name: str) -> Path:
    key = name[:-3] if name.lower().endswith(".md") else name
    key = "skill" if key.lower() == "skill" else key
    d = docs()
    if key in d:
        return d[key]
    raise SystemExit("%s が無い。使える名前：%s" % (name, ", ".join(d)))


def sections(text: str):
    """[(深さ, 見出し, 開始行, 終了行)]。終了は、同じか浅い次の見出しの手前。コードの囲みの中の # は見出しにしない。"""
    lines = text.splitlines()
    heads, fence = [], False
    for i, line in enumerate(lines):
        if line.startswith("```"):
            fence = not fence
            continue
        m = None if fence else HEAD.match(line)
        if m:
            heads.append((i, len(m.group(1)), m.group(2)))
    out = []
    for k, (i, d, h) in enumerate(heads):
        end = next((j for j, dd, _ in heads[k + 1:] if dd <= d), len(lines))
        out.append((d, h, i, end))
    return lines, out


def match(head: str, key: str) -> bool:
    if re.fullmatch(r"\d+[a-z]?", key):   # 番号：「4.」「4 」で始まる見出し
        return bool(re.match(r"^%s[.．\s]" % re.escape(key), head))
    return key in head


def numbered(secs) -> bool:
    """見出しが「1.」「2b.」のように番号で始まる手順書か（steps・answers）"""
    return any(re.match(r"^\d+[a-z]?[.．\s]", h) for _, h, _, _ in secs)


def find(secs, key: str):
    """key に当たる節。番号の見出しの無い手順書（figures・live など）では、番号は、上から何番目の ## の節か（一覧の [1] [2] …）"""
    hit = [s for s in secs if match(s[1], key)]
    if not hit and re.fullmatch(r"\d+", key) and not numbered(secs):
        top = [s for s in secs if s[0] == 2]
        k = int(key)
        hit = [top[k - 1]] if 1 <= k <= len(top) else []
    return hit


def section(name: str, key: str):
    """name の手順書の、key に当たる最初の節の本文（見出しから次の同じ深さの見出しの手前まで）。無ければ None。"""
    lines, secs = sections(path_of(name).read_text(encoding="utf-8"))
    hit = find(secs, key)
    return "\n".join(lines[hit[0][2]:hit[0][3]]).rstrip() if hit else None


def title_of(p: Path) -> str:
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return ""


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print("手順書（python guide.py <名前> で見出しの一覧、python guide.py <名前> <節> で節だけ）：")
        for name, p in docs().items():
            text = p.read_text(encoding="utf-8")
            print("- %s（%d字）%s" % (name, len(text), title_of(p) if name != "skill" else "SKILL.md"))
        return 0
    p = path_of(argv[0])
    lines, secs = sections(p.read_text(encoding="utf-8"))
    if len(argv) == 1:
        print("%s の節（%d字）：" % (p.name, len("".join(lines))))
        k, num = 0, not numbered(secs)       # 番号の見出しの無い手順書は、## の節に [1] [2] … を付ける（番号でも引ける）
        for d, h, a, b in secs:
            k += d == 2
            print("%s- %s%s（%d字）" % ("  " * (d - 2), "[%d] " % k if num and d == 2 else "", h, len("".join(lines[a:b]))))
        return 0
    shown = 0
    for key in argv[1:]:
        hit = find(secs, key)
        if not hit:
            print("（%s に「%s」の節が無い。python guide.py %s で一覧を見る）" % (p.name, key, argv[0]))
            continue
        d, h, a, b = hit[0]
        print("\n".join(lines[a:b]).rstrip() + "\n")
        shown += 1
    return 0 if shown else 1


if __name__ == "__main__":
    sys.exit(main())
