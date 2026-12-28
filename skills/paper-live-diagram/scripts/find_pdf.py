#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""論文の PDF の候補を、決まった順に探して並べる（ユーザーが場所を言わなかった・言った名前が見つからないときだけ使う）。

使い方:
    python find_pdf.py              今開いているフォルダの直下 → 1つも無ければダウンロードフォルダ
    python find_pdf.py 名前の一部    ファイル名で絞る（大文字小文字・全角半角・空白や _ - の違いは見ない）

下の階層は掘らない。どちらも新しい順に5つまで（残りは数だけ）。最後の「次：」の行に従う。
"""
import argparse
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, str(Path(__file__).resolve().parent))
import livelib  # noqa: E402

LIMIT = 5


def norm(s):
    return re.sub(r"[\s_\-‐-―]+", "", unicodedata.normalize("NFKC", s).casefold())


def pdfs(folder, name):
    """フォルダの直下の PDF（名前で絞り、新しい順）。[(パス, 更新の時刻)]"""
    key, out = norm(re.sub(r"\.pdf$", "", re.split(r"[\\/]", name)[-1].strip(), flags=re.I)), []
    try:
        for p in folder.iterdir():
            if p.suffix.lower() == ".pdf" and key in norm(p.stem) and p.is_file():
                out.append((p, p.stat().st_mtime))
    except OSError as e:
        print("！フォルダを読めません：%s（%s）" % (folder, e.__class__.__name__))
    return sorted(out, key=lambda x: -x[1])


def peek(path):
    """(読めたか, 頁数と、題か最初の行)。読めなくても止まらない"""
    try:
        import fitz
    except ImportError:
        return False, "中身は見ていません（PyMuPDF が無い。`guide.py tools コマンドの書き方`）"
    try:
        fitz.TOOLS.mupdf_display_errors(False)
        with fitz.open(str(path), filetype="pdf") as doc:
            if doc.needs_pass:
                return False, "読めません（パスワードつき）"
            if not doc.page_count:
                return False, "読めません（頁が無い）"
            title = (doc.metadata or {}).get("title") or ""
            if not title.strip():
                title = next((s for s in doc[0].get_text().splitlines() if s.strip()), "（文字の層が無い。スキャンかもしれません）")
            return True, "%d頁・%s" % (doc.page_count, " ".join(title.split())[:100])
    except Exception:   # noqa: BLE001  壊れた PDF が1つあっても、ほかの候補を出す
        return False, "読めません（壊れているか、PDF ではない）"


def main():
    ap = argparse.ArgumentParser(description="論文の PDF の候補を探す")
    ap.add_argument("name", nargs="?", default="", help="ファイル名の一部")
    a = ap.parse_args()

    here, dl = Path.cwd(), livelib.downloads_dir()
    where, found = "今開いているフォルダの直下", pdfs(here, a.name)
    in_dl = not found
    if in_dl:
        where, found = "ダウンロードフォルダ", pdfs(dl, a.name)
    if not found:
        print("%sPDF は、今開いているフォルダの直下（%s）にも、ダウンロードフォルダ（%s）にもありません。"
              % ("名前に「%s」が入る " % a.name if a.name else "", here, dl))
        print("次：PDF の場所をユーザーに聞く（ほかのフォルダを探し回らない）")
        return

    print("%s：%d個%s" % (where, len(found), "（新しい順に%dつまで）" % LIMIT if len(found) > LIMIT else ""))
    ok = False
    for p, t in found[:LIMIT]:
        ok, info = peek(p)
        print("- %s｜%s｜%s" % (p, datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M"), info))
    if len(found) == 1 and not in_dl and ok:
        print("次：この PDF を使う")
    else:
        print("次：どれを使うか（1つなら、これでよいか）を、使う前に【質問】で確かめる")


if __name__ == "__main__":
    main()
