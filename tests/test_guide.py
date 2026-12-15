# -*- coding: utf-8 -*-
"""手順書の組み立て：SKILL.md は要点だけ・細部は references・`guide.py <名前> <節>` の指し先が本当にある。"""
import re
import sys

from conftest import ROOT, SCRIPTS, run

sys.path.insert(0, str(SCRIPTS))
import guide  # noqa: E402

# `guide.py <名前> <節> …`（節は空白で区切った語。括弧・句読点・コードの終わりで止まる）
REF = re.compile(r"guide\.py\s+([A-Za-z][\w.-]*)((?:[ \t]+(?![<`'\"（(|→、。])[^\s`'\"（）()|、。・:]+)*)")


def texts():
    files = [ROOT / "SKILL.md", *sorted((ROOT / "references").glob("*.md")),
             *sorted((ROOT / "assets" / "briefs").glob("*.md")),
             *sorted(f for f in SCRIPTS.glob("*.py") if f.name != "guide.py")]   # guide.py の説明文は例
    return [(f, f.read_text(encoding="utf-8")) for f in files]


def test_guide_references_exist():
    """手順書・依頼文・スクリプトの文が指す `guide.py <名前> <節>` が、本当にある節か（節の名前を変えたときに切れない）"""
    bad, n = [], 0
    for f, text in texts():
        for m in REF.finditer(text):
            name, keys = m.group(1), [k for k in m.group(2).split() if not k.startswith(("-", "<")) and k not in ("…", "...")]
            try:
                p = guide.path_of(name)
            except SystemExit:
                bad.append("%s: guide.py %s（手順書が無い）" % (f.name, name))
                continue
            _, secs = guide.sections(p.read_text(encoding="utf-8"))
            for k in keys:
                n += 1
                if not any(guide.match(h, k) for _, h, _, _ in secs):
                    bad.append("%s: guide.py %s %s（節が無い）" % (f.name, name, k))
    assert not bad, "\n".join(sorted(set(bad)))
    assert n >= 15        # 指し先を拾えているか（正規表現が何も拾わないと、上の確かめが空になる）


def test_backtick_names_in_skill_map_exist():
    """SKILL.md の「手順書の地図」と「作る流れ」の表の `名前 節` も、本当にある節か"""
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    bad = []
    for name, key in re.findall(r"`([a-z][\w-]*)(?: ([^`]+))?`", skill):
        if name not in guide.docs():
            continue
        if key:
            if guide.section(name, key.split()[0]) is None:
                bad.append("%s %s" % (name, key))
    assert not bad, bad


def test_paths_to_references_exist():
    """文の中の references/〇〇.md・assets/briefs/〇〇.md が、どれもある"""
    bad = []
    for f, text in texts() + [(ROOT / "README.ja.md", (ROOT / "README.ja.md").read_text(encoding="utf-8"))]:
        for rel in re.findall(r"(?:references|assets/briefs)/[^\s`'\"）)「」、。|]+\.md", text):
            if not (ROOT / rel).exists():
                bad.append("%s: %s" % (f.name, rel))
    assert not bad, bad


def test_skill_md_is_the_short_entry():
    """SKILL.md は、何を作るか・大事な考え方・流れの骨・どの節をいつ読むかだけ（細部は references へ）"""
    text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert len(text) < 12000 and len(text.splitlines()) < 110, (len(text), len(text.splitlines()))
    for name in sorted(p.stem for p in (ROOT / "references").glob("*.md")):
        assert "`%s`" % name in text, "SKILL.md の手順書の地図に %s が無い" % name
    for s in ("next_step.py", "guide.py", "check_done.py", "ライブ"):
        assert s in text, s


def test_guide_cli():
    r = run("guide.py")
    assert "steps" in r.out and "訳の担当" in r.out
    r = run("guide.py", "live", "始める")
    assert r.out.startswith("## 始める") and "--detach" in r.out and "## コメントが来るたび" not in r.out
    r = run("guide.py", "steps", "3")          # 番号の節は、その下の小見出しも含む
    assert "### 訳し方" in r.out and "## 4." not in r.out
    r = run("guide.py", "steps", "ない節", check=False)
    assert r.returncode == 1 and "一覧を見る" in r.out
    r = run("guide.py", "nothing", check=False)
    assert r.returncode != 0


def test_code_fence_is_not_a_heading(tmp_path):
    lines, secs = guide.sections("## a\n```\n## not\n```\n## b\n")
    assert [h for _, h, _, _ in secs] == ["a", "b"]
