"""配布用の一式（スキルを入れ終わった、論文を読むフォルダ）を zip にする。

    python tools/make_starter.py                 # dist/paper-live-diagram.zip（名前は版で変えない）
    python tools/make_starter.py --out <フォルダ>  # zip の置き場所を変える

zip の中身（フォルダで包まずに一番上に置く。解凍ツールが zip の名前のフォルダを作って、その中に出す）：
    .agents/skills/paper-live-diagram/        スキル（Codex・Antigravity・Gemini CLI・VS Code の Copilot が読む）
    .claude/skills/paper-live-diagram/        同じスキル（Claude Code が読む。Windows の zip にはリンクを入れられないので2組）
    .codex/rules/paper-live-diagram.rules     Codex で、ライブのサーバー・待ち受け・画面なしのブラウザだけを外で動かす決まり
    はじめに.md                                使い方の短い案内

入れるのは git が知っているファイル（コミット済みと、.gitignore に当たらない新しいファイル）のうち、スキルを使うのに要る物だけ。
リポジトリを作る・確かめる・説明するための物（LEAVE_OUT：tools/・.github/・examples/・docs/・tests/・README・CHANGELOG・CITATION など）は入れない。
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import zipfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
NAME = "paper-live-diagram"
SKILL_DIRS = (".agents/skills", ".claude/skills")
LEAVE_OUT = ("tools/", ".github/", "examples/", "docs/", "tests/", "pytest.ini", "README.md", "README.ja.md",
             "CHANGELOG.md", "CITATION.cff", ".gitattributes", ".gitignore")
RULES = "assets/codex/paper-live-diagram.rules"

GUIDE = """# はじめに

このフォルダは、論文を読むための作業フォルダです。スキル（paper-live-diagram）が入っています。

1. Python 3.10 以上を入れ、このフォルダで一度だけ部品を入れる
   - Windows：`python -m pip install -r .agents\\skills\\paper-live-diagram\\requirements.txt`
   - Mac・Linux：`python3 -m pip install -r .agents/skills/paper-live-diagram/requirements.txt`
   - AI に「部品を入れて」と頼んでもかまいません
2. 論文の PDF をこのフォルダに置き、AI エージェントでこのフォルダを開いて頼む（「paper.pdf を全文訳して、読める HTML にして」）
   - Codex：このフォルダを「信頼する」にする（`.codex/rules/` の決まりが読まれ、ライブのサーバーなどだけがサンドボックスの外で動く）
   - Claude Code：`.claude/skills/` を読む
   - Antigravity・Gemini CLI・VS Code の Copilot：`.agents/skills/` を読む
   - GitHub Copilot の CLI：`.agents/skills/paper-live-diagram` を `.github/skills/paper-live-diagram` に写す（答えの図のスクリプトは、そこも探す）
3. コメントを付けたら「コメントの回答を再開して」、開いたまま答えてほしいときは「ライブで答えて」

手順書は、どのエージェントでも読めるように中立の言葉で書いてあります（`.agents/skills/paper-live-diagram/references/agents.md`）。
"""


def git(*args) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True).stdout


def skill_files():
    """[(リポジトリの中の場所, 中身)]：git が知っているファイル（LEAVE_OUT を除く）。"""
    names = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").decode("utf-8").split("\0")
    out = []
    for n in sorted(set(names)):
        p = ROOT / n
        if n and not n.startswith(LEAVE_OUT) and p.is_file():
            out.append((n, p.read_bytes()))
    return out


def build(out_dir: Path) -> Path:
    files = skill_files()
    by_name = dict(files)
    if RULES not in by_name or "SKILL.md" not in by_name:
        raise SystemExit(f"{RULES} か SKILL.md が見つからない")
    out_dir.mkdir(parents=True, exist_ok=True)
    zpath = out_dir / f"{NAME}.zip"

    def add(z, arc, data, exe=False):
        info = zipfile.ZipInfo(arc, date_time=(2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = ((0o755 if exe else 0o644) | 0o100000) << 16
        z.writestr(info, data)

    with zipfile.ZipFile(zpath, "w") as z:
        for d in SKILL_DIRS:
            for n, b in files:
                add(z, f"{d}/{NAME}/{n}", b, exe=n.endswith(".sh"))
        add(z, f".codex/rules/{NAME}.rules", by_name[RULES])
        add(z, "はじめに.md", GUIDE.encode("utf-8"))
    print(f"{zpath}（{zpath.stat().st_size / 1e6:.1f} MB、{len(files)} ファイル × {len(SKILL_DIRS)} 組）")
    return zpath


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(ROOT / "dist"), help="zip を置くフォルダ（既定は dist/）")
    a = ap.parse_args(argv)
    build(Path(a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
