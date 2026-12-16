"""配布用の一式（スキルを入れ終わった、論文を読むフォルダ）を zip にする。

    python tools/make_starter.py                 # dist/paper-live-diagram.zip（名前は版で変えない）
    python tools/make_starter.py --out <フォルダ>  # zip の置き場所を変える

zip の中身（フォルダで包まずに一番上に置く。解凍ツールが zip の名前のフォルダを作って、その中に出す）：
    .agents/skills/paper-live-diagram/        スキル（Codex・Antigravity・Gemini CLI・VS Code の Copilot が読む）
    .claude/skills/paper-live-diagram/        同じスキル（Claude Code が読む。Windows の zip にはリンクを入れられないので2組）
    .codex/rules/paper-live-diagram.rules     Codex で、ライブのサーバー・待ち受け・画面なしのブラウザだけを外で動かす決まり
    how_to_use.html                           使い方のページ（画像 docs/ を中に埋めこんだ写し。1つのファイルで開ける）

スキルの2組は、リポジトリの skills/paper-live-diagram/ の、git が知っているファイル（コミット済みと、.gitignore に当たらない
新しいファイル）そのまま。`npx skills add` で入る物と同じ（配るスキルの中身は、このフォルダ1か所で決める）。
"""
from __future__ import annotations

import argparse
import base64
import re
import subprocess
import sys
import zipfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
NAME = "paper-live-diagram"
SKILL = f"skills/{NAME}/"          # リポジトリの中のスキルのフォルダ
SKILL_DIRS = (".agents/skills", ".claude/skills")
GUIDE = "how_to_use.html"          # リポジトリの一番上（画像は docs/）
RULES = "assets/codex/paper-live-diagram.rules"
MIME = {".png": "image/png", ".gif": "image/gif", ".jpg": "image/jpeg", ".webp": "image/webp", ".svg": "image/svg+xml"}


def git(*args) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True).stdout


def skill_files():
    """[(スキルのフォルダの中の場所, 中身)]：skills/paper-live-diagram/ の、git が知っているファイル。"""
    names = git("ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", SKILL).decode("utf-8").split("\0")
    out = []
    for n in sorted(set(names)):
        p = ROOT / n
        if n.startswith(SKILL) and p.is_file():
            out.append((n[len(SKILL):], p.read_bytes()))
    return out


def guide_page() -> bytes:
    """使い方のページの写し：docs/ の画像を data: で中に埋めこむ（zip の一番上に、ページ1つだけを置く）。"""
    text = (ROOT / GUIDE).read_text(encoding="utf-8")

    def embed(m):
        src = m.group(1)
        p = ROOT / src
        if not p.is_file() or p.suffix.lower() not in MIME:
            raise SystemExit(f"{GUIDE} の画像 {src} が見つからない")
        return 'src="data:%s;base64,%s"' % (MIME[p.suffix.lower()], base64.b64encode(p.read_bytes()).decode("ascii"))

    return re.sub(r'src="(docs/[^"]+)"', embed, text).encode("utf-8")


def build(out_dir: Path) -> Path:
    files = skill_files()
    by_name = dict(files)
    if RULES not in by_name or "SKILL.md" not in by_name:
        raise SystemExit(f"{SKILL} に SKILL.md・{RULES} のどれかが見つからない")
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
        add(z, GUIDE, guide_page())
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
