# -*- coding: utf-8 -*-
"""手順書の組み立て：SKILL.md は要点だけ・細部は references・`guide.py <名前> <節>` の指し先が本当にある。"""
import re
import sys

from conftest import ROOT, SCRIPTS, SKILL, run

sys.path.insert(0, str(SCRIPTS))
import guide  # noqa: E402

# `guide.py <名前> <節> …`（節は空白で区切った語。括弧・句読点・コードの終わりで止まる）
REF = re.compile(r"guide\.py\s+([A-Za-z][\w.-]*)((?:[ \t]+(?![<`'\"（(|→、。])[^\s`'\"（）()|、。・:]+)*)")


def texts():
    files = [SKILL / "SKILL.md", *sorted((SKILL / "references").glob("*.md")),
             *sorted((SKILL / "assets" / "briefs").glob("*.md")),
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
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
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
            if not (SKILL / rel).exists():
                bad.append("%s: %s" % (f.name, rel))
    assert not bad, bad


def test_skill_md_is_the_short_entry():
    """SKILL.md は、何を作るか・大事な考え方・流れの骨・どの節をいつ読むかだけ（細部は references へ）"""
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert len(text) < 12000 and len(text.splitlines()) < 110, (len(text), len(text.splitlines()))
    for name in sorted(p.stem for p in (SKILL / "references").glob("*.md")):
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
    # 番号の見出しの無い手順書は、一覧に [1] [2] … と出し、その番号で引ける（前は番号では何も出なかった）
    r = run("guide.py", "figures")
    assert "[1] どんな図を付けるか" in r.out and "[2] 作り方" in r.out
    r = run("guide.py", "figures", "2")
    assert r.out.startswith("## 作り方") and "## どんな図を付けるか" not in r.out
    r = run("guide.py", "figures", "1", "2")
    assert r.out.startswith("## どんな図を付けるか") and "## 作り方" in r.out
    assert run("guide.py", "figures", "99", check=False).returncode == 1


def test_code_fence_is_not_a_heading(tmp_path):
    lines, secs = guide.sections("## a\n```\n## not\n```\n## b\n")
    assert [h for _, h, _, _ in secs] == ["a", "b"]


def test_odd_source_marks_and_readthrough_are_written_down():
    """訳の担当は原文のおかしな所に印を付けて返す（原文は直さない）。頼んだ側の直し方と通し読み（2b）は steps にあり、
    画像で確かめた所だけ直す・直さなかった疑いは doubts・件数の目安は無い。通し読みの担当は edits.json を書かない"""
    briefs = SKILL / "assets" / "briefs"
    tr = (briefs / "訳の担当.md").read_text(encoding="utf-8")
    assert "原文のおかしな所の印" in tr and "原文（paper.json・edits.json）は直さない" in tr and "steps 3" in tr
    s3 = guide.section("steps", "3")
    assert "原文のおかしな所の印" in s3 and "2b" in s3 and "doubts" in s3
    s2b = guide.section("steps", "2b")
    assert s2b and "画像で確かめた所だけ" in s2b and "doubts" in s2b and "件数の目安は無い" in s2b
    assert "show.py" in s2b and "通し読みの担当" in s2b
    rd = (briefs / "通し読みの担当.md").read_text(encoding="utf-8")
    assert "edits.json も直さない" in rd and "件数の目安は無い" in rd and "pages_hi" in rd
    assert "直さなかった疑い" in guide.section("steps", "6")


def test_answers_are_written_by_the_answerer():
    """渡したあとのコメントに答えるのは回答の担当（答えの文と図をメインの会話に入れない）。依頼文は答え方の正本を指し、
    写さない。メインは担当が動いているあいだ待ち受けを走らせない。手順書・SKILL.md・次の1手が同じことを言う"""
    brief = (SKILL / "assets" / "briefs" / "回答の担当.md").read_text(encoding="utf-8")
    for ref in ("guide.py answers", "guide.py answer-forms", "guide.py live コメントが来るたび", "answers_add.py",
                "live_wait.py", "comments_read.py", "PYTHONUTF8=1"):
        assert ref in brief, ref
    assert "## 型" not in brief and "[式]" not in brief          # 答えの形は answer-forms.md が正本（写さない）
    s6 = guide.section("steps", "6")
    assert "回答の担当" in s6 and "live_wait.py` を走らせない" in s6
    assert "回答の担当" in guide.section("live", "始める") and "回答の担当" in guide.section("answers", "流れ")
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert "**答えを書くのは回答の担当**" in skill and "`回答の担当`" in skill
    src = (SCRIPTS / "next_step.py").read_text(encoding="utf-8")
    assert src.count("回答の担当") >= 3


def test_briefs_for_holes_roots_and_translation():
    """穴探し：上限は穴と根の問いの合計で、根の数は読めないので目安を言う・同じブロックに重なる問いは判断でまとめる・
    PYTHONUTF8=1。根：1つの穴を2つの根に入れてよい場合と理由・芯の言い切りは ⚠。訳：⚠式 の意味と、説明文の頭の線引き"""
    briefs = SKILL / "assets" / "briefs"
    holes = (briefs / "穴探しの担当.md").read_text(encoding="utf-8")
    assert "**合計**" in holes and "上限から3を引いた数" in holes and "上限より1つ以上少なく" not in holes
    assert "同じブロックに問いが重なったら" in holes and "件数の線は無い" in holes
    assert holes.count("PYTHONUTF8=1 python") >= 3
    roots = (briefs / "根の担当.md").read_text(encoding="utf-8")
    assert "1つの穴を2つの根に入れてよいのは" in roots and "理由：" in roots
    assert "範囲を限る言い切りに気をつける" in roots and "⚠ で知らせる" in roots
    tr = (briefs / "訳の担当.md").read_text(encoding="utf-8")
    assert "`⚠式` は" in tr and "図の説明文の頭の形" in tr
    rule = guide.section("steps", "訳し方")
    assert "「図1｜題。」" in rule and "`FIG. 1.`" in rule and "「図1．」" in rule
