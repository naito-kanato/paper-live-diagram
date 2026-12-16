# -*- coding: utf-8 -*-
"""どのエージェントでも使えるように：手順書に特定の道具の言葉が残っていないこと・Codex の決まり・配布の一式。"""
import re
import shutil
import subprocess
import sys
import zipfile

import pytest

from conftest import ASSETS, ROOT, SCRIPTS, SKILL

# 特定の道具の言葉（references/agents.md の対応表にだけ書く）
TOOL_WORDS = re.compile(r"\b(?:Read|Edit|Write|Bash|PowerShell)\s*(?:で|ツール|する)|サブエージェント|run_in_background"
                        r"|Agent ツール|Claude|終わりの知らせが来るまで|\bview_image\b|apply_patch|spawn_agent")


def docs():
    return [SKILL / "SKILL.md"] + sorted(p for p in (SKILL / "references").glob("*.md") if p.name != "agents.md")


@pytest.mark.parametrize("path", docs(), ids=lambda p: p.name)
def test_docs_use_neutral_words(path):
    hits = [(i + 1, line.strip()[:80]) for i, line in enumerate(path.read_text(encoding="utf-8").splitlines())
            if TOOL_WORDS.search(line)]
    assert not hits, "特定の道具の言葉は references/agents.md の対応表へ: %s" % hits


def test_scripts_print_neutral_words():
    for p in list(SCRIPTS.glob("*.py")) + [ASSETS / "ans_figs_start.py"]:
        text = p.read_text(encoding="utf-8")
        assert not re.search(r"\b(?:Read|Edit|Write)\s*で", text), p.name


def test_agents_table():
    text = (SKILL / "references" / "agents.md").read_text(encoding="utf-8")
    for w in ("【画像を見る】", "【ファイルを書く】", "【ファイルを直す】", "【並行して頼む】", "【ブラウザで見る】", "【知らせを待つ】"):
        assert w in text, w
        assert w in (SKILL / "SKILL.md").read_text(encoding="utf-8"), w
    for tool in ("Codex", "Claude Code", "Antigravity", "GitHub Copilot", "Gemini CLI"):
        assert tool in text, tool
    assert "guide.py live 始める" in text          # ライブの回し方の正本（live.md）を指す。写しは置かない


def test_codex_rules():
    p = ASSETS / "codex" / "paper-live-diagram.rules"
    text = p.read_text(encoding="utf-8")
    assert text.count("prefix_rule(") >= 3
    for s in ("live_server.py", "live_wait.py", "jsfig_check.py"):
        assert s in text, s
    # http.server は許さない（決まりは頭の一致なので、後ろに --directory を足すと、どのフォルダでも出せてしまう）
    assert not re.search(r"pattern\s*=\s*\[[^\]]*http\.server", text)
    assert text.count("(") == text.count(")") and text.count("[") == text.count("]")
    # 「python」だけを許す決まりは書かない
    assert not re.search(r"pattern\s*=\s*\[\s*PY\s*\]", text)


def test_readme_lists_agents():
    for name in ("README.md", "README.ja.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        for tool in ("Codex", "Claude Code", "Antigravity", "Copilot", "Gemini CLI", "paper-live-diagram.rules"):
            assert tool in text, (name, tool)


@pytest.mark.skipif(not shutil.which("git"), reason="git がない")
def test_make_starter(tmp_path):
    if subprocess.run(["git", "-C", str(ROOT), "rev-parse"], capture_output=True).returncode != 0:
        pytest.skip("git のリポジトリではない")
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "make_starter.py"), "--out", str(tmp_path)],
                       capture_output=True, timeout=120)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    names = zipfile.ZipFile(tmp_path / "paper-live-diagram.zip").namelist()
    for n in (".agents/skills/paper-live-diagram/SKILL.md", ".claude/skills/paper-live-diagram/SKILL.md",
              ".agents/skills/paper-live-diagram/scripts/live_server.py",
              ".codex/rules/paper-live-diagram.rules", "how_to_use.html"):
        assert n in names, n
    assert {n.split("/")[0] for n in names} == {".agents", ".claude", ".codex", "how_to_use.html"}   # 一番上に見えるのは使い方だけ
    assert not any("/tools/" in n or "/.github/" in n or "/examples/" in n or "/docs/" in n or "__pycache__" in n for n in names)
    # スキルの2組は、どちらもリポジトリの skills/paper-live-diagram/ と同じ中身（npx skills add で入る物と同じ）
    tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--", "skills/paper-live-diagram/"],
                             capture_output=True).stdout.decode("utf-8").split("\0")[:-1]
    for d in (".agents", ".claude"):
        got = sorted(n[len(d + "/skills/paper-live-diagram/"):] for n in names if n.startswith(d + "/"))
        assert set(n[len("skills/paper-live-diagram/"):] for n in tracked) <= set(got), d
        assert all((SKILL / n).is_file() for n in got), d
    # 一番上の使い方のページは、画像を中に埋めこんだ1つのファイル（zip の中で画像の場所が切れない）
    guide = zipfile.ZipFile(tmp_path / "paper-live-diagram.zip").read("how_to_use.html").decode("utf-8")
    srcs = re.findall(r'src="([^"]+)"', guide)
    assert srcs and all(s.startswith("data:image/") for s in srcs), [s[:40] for s in srcs]
    # 利用者に要らない物（テスト・変更の記録・引用の書き方・README・動画）は入れない。LICENSE は入れる
    for n in ("tests/conftest.py", "CHANGELOG.md", "CITATION.cff", "pytest.ini", "README.md", "docs/flow.gif"):
        assert ".agents/skills/paper-live-diagram/" + n not in names, n
    assert ".agents/skills/paper-live-diagram/LICENSE" in names


def test_skill_folder_holds_only_what_the_skill_uses():
    """`npx skills add` と zip が配るのは skills/paper-live-diagram/ だけ。中に置くのは、スキルを使うときに要る物と LICENSE の写し
    （リポジトリの一番上と同じ文）。README・CHANGELOG・動画や画像（docs/）・テスト・見本・道具は、リポジトリの一番上に置く"""
    if subprocess.run(["git", "-C", str(ROOT), "rev-parse"], capture_output=True).returncode != 0:
        pytest.skip("git のリポジトリではない")
    tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--", "skills/"], capture_output=True).stdout.decode("utf-8").split("\0")[:-1]
    top = {n.split("/")[2] for n in tracked}
    assert {n.split("/")[1] for n in tracked} == {"paper-live-diagram"}
    assert top == {"SKILL.md", "LICENSE", "requirements.txt", "scripts", "assets", "references"}, top
    norm = lambda p: p.read_bytes().replace(b"\r\n", b"\n")   # noqa: E731
    assert norm(SKILL / "LICENSE") == norm(ROOT / "LICENSE")
    assert not (ROOT / "SKILL.md").exists()   # 一番上に SKILL.md があると、スキルを探す道具が2つ見つける


def test_guide_page_and_readme_gif():
    """使い方のページ（how_to_use.html）の画像がリポジトリにあり、日英の節がそろう。README の一番上は流れの GIF"""
    guide = (ROOT / "how_to_use.html").read_text(encoding="utf-8")
    srcs = re.findall(r'src="([^"]+)"', guide)
    assert "docs/flow.gif" in srcs and "docs/flow-en.gif" in srcs
    for src in srcs:
        assert src.startswith("docs/") and (ROOT / src).is_file(), src
    assert guide.count('<div class="ja">') == guide.count('<div class="en">') >= 4
    for name, gif in (("README.ja.md", "docs/flow.gif"), ("README.md", "docs/flow-en.gif")):
        text = (ROOT / name).read_text(encoding="utf-8")
        first_img = re.search(r"!\[[^\]]*\]\(([^)]+)\)", text).group(1)
        assert first_img == gif, (name, first_img)
        assert "how_to_use.html" in text, name
