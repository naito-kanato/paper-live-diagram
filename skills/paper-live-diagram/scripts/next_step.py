#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""今どこまで済んでいて、次に何をするか：作業フォルダの中のファイルから決める（覚えていなくても戻れるように）。

使い方:
    python next_step.py 作業フォルダ            済んだ手順と、次の1手（読む節つき）
    python next_step.py 作業フォルダ --short    次の1手だけ
    python next_step.py 作業フォルダ --start --request <依頼の言語>
        最初に1回：道具の読み替えと、最初の【質問】（読む人の詳しさ。ボタンで1問・3択）を出す（settings.json は書かない。
        paper.json を読まないので、取り出しと並べてよい）。依頼文に詳しさがはっきり書いてあれば、聞かずに次の形へ
    python next_step.py 作業フォルダ --start --request <依頼の言語> --level 初学者|多少|かなり [--file]
        答えを受けたら（取り出したあと）：設定を settings.json に書き、「この設定で進めます」の一覧と次の1手を出す
        （依頼の言語は依頼文の言語。--file は「ライブじゃなくて」と言われたとき）

始めるとき・迷ったとき・途中で止まったあと・別のエージェントに引き継いだときに走らせる。
判断はしない（ファイルの有無・日時・answers.json とコメントの突き合わせ・ライブのサーバーの応答だけを見る）。
「次」に書いた節を `guide.py` で読んでから進める。印：✔ 済み・□ まだ・⚠ 見る・✘ 直す。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import eta  # noqa: E402
import livelib  # noqa: E402
import lang  # noqa: E402
import precomments  # noqa: E402

S = "S"      # 出力の中のスキルのフォルダ（SKILL.md の「S」）
SLACK = 1.0  # 日時の比べの遊び（秒）


def _mtime(p: Path) -> float:
    return p.stat().st_mtime if p.exists() else 0.0


def find_html(work: Path, doc: str):
    import live_server
    return live_server.find_html(work, doc)


def live_state(work: Path, doc: str):
    """ライブのサーバーが、この作業フォルダの論文で動いていれば番地。動いていなければ None"""
    import live_server
    run = livelib.read_json(work / live_server.RUN_NAME, {}) or {}
    ports = [p for p in (run.get("port"), livelib.default_port(work)) if isinstance(p, int)]
    for port in dict.fromkeys(ports):
        h = live_server.hello(port)
        if h and h.get("live") and h.get("doc") == doc and Path(h.get("work", "")) == work.resolve():
            return "http://localhost:%d/" % port
    return None


def download_export(doc: str, downloads: Path, after: float):
    """ダウンロードフォルダに、この論文の書き出しで after より新しいものがあれば、そのパス"""
    if not downloads.is_dir():
        return None
    for p in sorted(downloads.glob("*.json"), key=_mtime, reverse=True):
        if ("コメント" in p.name or "comment" in p.name.lower()) and not livelib.DL_RE.match(p.name) and p.stat().st_mtime > after:   # ファイルで書ける形の保存は live_wait.py が写す
            if livelib.valid_export(livelib.read_json(p), doc):
                return p
    return None


def status(work, downloads=None, live=True):
    """作業フォルダの状態（next_step と check_done が使う）"""
    work = Path(work)
    st = {"work": work, "paper": (work / "paper.json").exists()}
    if not st["paper"]:
        return st
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    doc = livelib.doc_id(work)
    unreadable = []          # あるのに読めないファイル（空や 0 件とみなさない。check_done は ✘）
    try:
        p = lang.plan(work, data)
    except ValueError:
        unreadable.append(work / lang.SETTINGS)
        p = dict(lang.plan(work / "_none", data), settings=False)
    try:
        answers = livelib.load_json(work / "answers.json", {})
    except livelib.Unreadable:
        answers = None
    if not isinstance(answers, dict):
        unreadable.append(work / "answers.json")
        answers = {}
    st.update(doc=doc, plan=p, mono=p["mono"], answers=answers, answers_ok=work / "answers.json" not in unreadable,
              edits=(work / "edits.json").exists(),
              edits_newer=_mtime(work / "edits.json") > _mtime(work / "paper.json") + SLACK,
              tr=bool(p["tr"]) and (work / p["tr"]).exists(),
              tr_parts=[x.name for x in lang.tr_parts(work, p)])
    # 通し読み（guide.py steps 2b）：訳さない OCR の論文は、印の付かない読み違い（濁点・字の落ち）を読む人がいない。
    # 跡は edits.json の doubts（直さなかった疑い。無くても {}）。中身の良し悪しは見ない（読んだかは意味の判断。check_done は ⚠ まで）
    ed = livelib.read_json(work / "edits.json", {}) if st["edits"] else {}
    st["doubts"] = ed.get("doubts") if isinstance(ed, dict) and isinstance(ed.get("doubts"), dict) else None
    st["need_read"] = bool(data.get("ocr")) and p["mono"] and st["doubts"] is None
    html = find_html(work, doc)
    st["html"] = html
    ai_path = livelib.ai_export_path(work, doc)
    st["ai"] = ai_path if ai_path.exists() else None
    st["holes"], st["roots"] = (work / precomments.HOLES).exists(), (work / precomments.ROOTS).exists()
    st["ai_stale"] = bool(st["ai"]) and max(_mtime(work / precomments.HOLES), _mtime(work / precomments.ROOTS)) > _mtime(ai_path) + SLACK
    inputs = [work / "paper.json", work / "answers.json", ai_path] + ([work / p["tr"]] if p["tr"] else [])
    st["html_stale"] = bool(html) and max(_mtime(x) for x in inputs) > _mtime(html) + SLACK
    path, exp, bad = livelib.newest_export(work, doc)
    st["unreadable"] = unreadable + bad
    st["export"] = path
    st["comments"] = (exp or {}).get("comments") or []
    st["todo"] = livelib.todo_keys(st["comments"], answers)
    st["todo_user"], st["todo_ai"] = livelib.todo_split(st["comments"], answers)
    st["download"] = download_export(doc, Path(downloads) if downloads else Path.home() / "Downloads",
                                     _mtime(path) if path else 0.0)
    st["unchecked_js"] = livelib.unchecked_js(answers)
    missing = []
    for k, v in answers.items():
        if isinstance(v, dict):
            for f in (v.get("fig"), v.get("js")):
                if f and not (work / f).exists():
                    missing.append((k, f))
    st["missing_figs"] = missing
    st["live"] = live_state(work, doc) if live else None
    return st


def lang_row(p):
    """設定の1行（言語・詳しさ・渡し方）"""
    tr = "%s → %s に訳す" % (lang.name(p["src"]), lang.name(p["to"])) if p["to"] else \
        "訳さない（論文も依頼も%s）" % lang.name(p["src"])
    return "%s・詳しさ %s・%s" % (tr, p["level"], "ライブ" if p["delivery"] == "live" else "ファイルで渡す")


def plan(st):
    """[(印, 文)] と 次の1手（文, 読む節）"""
    w = st["work"]
    rows = []
    if not st["paper"]:
        return rows, ("取り出す：python %s/scripts/extract.py 論文.pdf %s" % (S, w), "guide.py steps 1")
    rows.append(("✔", "1. 取り出す（paper.json）"))
    if st["unreadable"]:
        rows += [("✘", "読めないファイル：%s" % p.name) for p in st["unreadable"]]
        return rows, ("読めないファイルを直す（同期の途中なら終わってからもう一度。壊れていれば前の版に戻す）。"
                      "直すまで答えを取りこまない・作り直さない", "guide.py answers 5")
    p = st["plan"]
    if not p["settings"]:
        rows.append(("□", "1. 設定（settings.json がまだ）"))
        return rows, ("python %s/scripts/next_step.py %s --start --request <依頼の言語> で最初の【質問】（読む人の詳しさ）を出して聞き、"
                      "答えで --level <詳しさ> を付けてもう一度（設定を書き、「この設定で進めます」と伝えて、待たずに進む）" % (S, w),
                      "guide.py steps 設定")
    rows.append(("✔", "1. 設定：%s" % lang_row(p)))
    if not st["edits"]:
        rows.append(("□", "2. 見直す（edits.json がまだ）"))
        return rows, ("outline.md と頁の画像を見て edits.json を書き、extract.py %s --no-pages で取り出し直す" % w,
                      "guide.py steps 2（書き方は guide.py edits）")
    if st["edits_newer"]:
        rows.append(("□", "2. 見直す（edits.json が paper.json より新しい）"))
        return rows, ("取り出し直す：python %s/scripts/extract.py 論文.pdf %s --no-pages（警告！がなくなるまで）" % (S, w),
                      "guide.py steps 2")
    rows.append(("✔", "2. 見直す（edits.json）"))
    if st["need_read"]:          # 止めない（次の1手は変えない）。跡を書かせるための線にしない
        rows.append(("⚠", "2b. 通し読みの跡が無い（訳さない OCR の論文。印の付かない読み違いを読む：guide.py steps 2b）"))
    if st["mono"]:
        rows.append(("✔", "3. 訳す：論文と依頼が同じ言語（%s）なので訳さない" % lang.name(p["src"])))
    elif st["tr_parts"]:
        rows.append(("□", "3. 訳す（分けた訳 %s がまだまとまっていない）" % "・".join(st["tr_parts"])))
        return rows, ("python %s/scripts/check.py %s（%s_*.json をまとめて突き合わせる）" % (S, w, p["to"]), "guide.py steps 4")
    elif not st["tr"]:
        rows.append(("□", "3. 訳す（%s がまだ。%s → %s）" % (p["tr"], lang.name(p["src"]), lang.name(p["to"]))))
        return rows, ("glossary.md を作ってから %s に訳す（長ければ分けて【並行して頼む】）" % lang.name(p["to"]), "guide.py steps 3")
    else:
        rows.append(("✔", "3. 訳す（%s）" % p["tr"]))
    if not st["html"]:
        rows.append(("□", "5. HTML（まだ）"))
        return rows, ("python %s/scripts/check.py %s → build_html.py で <出力フォルダ>/%s を作り、【ブラウザで見る】"
                      % (S, w, lang.html_name("<short>", p)), "guide.py steps 4 5")
    if not st["ai"] or st["ai_stale"]:
        rows.append(("□", "5b. 事前のコメント（%s）" % ("穴と根を書き直した。入れ直す" if st["ai_stale"] else "まだ")))
        if not st["holes"]:
            return rows, ("穴探しの担当に【並行して頼む】（依頼文は guide.py 穴探しの担当。詳しさ %s）" % p["level"],
                          "guide.py steps 5b")
        if not st["roots"]:
            return rows, ("根の担当に【並行して頼む】（依頼文は guide.py 根の担当。穴の一覧だけを読む）", "guide.py steps 5b")
        return rows, ("python %s/scripts/precomments.py %s（✘ は、その行を書いた担当に続けて直してもらう）" % (S, w),
                      "guide.py steps 5b")
    nroot = sum(1 for c in st["comments"] if livelib.is_ai(c) and c.get("root"))
    rows.append(("✔", "5b. 事前のコメント（%d 件・根の問い %d）" % (sum(1 for c in st["comments"] if livelib.is_ai(c)), nroot)))
    if st["html_stale"]:
        rows.append(("□", "5. HTML（%s は、訳か答えか事前のコメントより古い）" % st["html"].name))
        return rows, ("python %s/scripts/check.py %s → build_html.py %s \"%s\"（同じ名前に作り直す）"
                      % (S, w, w, st["html"]), "guide.py steps 4 5")
    rows.append(("✔", "5. HTML（%s）" % st["html"].name))
    bad = [("✘", "答え %s の図 %s がない" % kv) for kv in st["missing_figs"]]
    bad += [("✘", "答え %s の動かせる図 %s を、まだ確かめていない（jsfig_check.py）" % kv) for kv in st["unchecked_js"]]
    rows += bad
    live = p["delivery"] == "live"
    if st["live"]:
        rows.append(("✔", "ライブ：動いている %s" % st["live"]))
    elif live:
        rows.append(("□", "ライブ：動いていない"))
    if bad:
        return rows, ("答えの図を直して answers_add.py で取りこみ直す", "guide.py figures")
    if st["download"]:
        rows.append(("⚠", "ダウンロードに新しい書き出し：%s" % st["download"].name))
        return rows, ("python %s/scripts/comments_read.py %s で拾って答える" % (S, w), "guide.py answers")
    deliver = ("渡す：python %s/scripts/check_done.py %s → %s →「完成品ができました」と伝える（番地と HTML のパス）。"
               "伝えてから、回答の担当に【並行して頼む】（guide.py 回答の担当。答えの文と図をメインの会話に入れない）" % (S, w, "ライブのサーバーを始める" if live else "live_server.py %s --no-live でファイルで書ける形にして、HTML のパスと使い方" % w))
    if live and not st["live"] and not st["todo_user"]:      # 読む人のコメントがあれば、もう渡してある
        if st["todo_ai"]:
            rows.append(("□", "事前のコメント %d 件：渡したあとで答える" % len(st["todo_ai"])))
        return rows, (deliver, "guide.py steps 6")
    if st["todo_user"]:
        rows.append(("⚠", "読む人のコメントで、まだ答えていないもの %d 件（%s）：先に答える"
                     % (len(st["todo_user"]), "・".join(st["todo_user"][:12]))))
    if st["todo_ai"]:
        rows.append(("⚠", "事前のコメントで、まだ答えていないもの %d 件（%s）"
                     % (len(st["todo_ai"]), "・".join(st["todo_ai"][:12]))))
    if st["todo"]:
        if st["live"]:
            how = ("回答の担当に頼む（動いていれば任せたまま。担当が live_wait.py %s で拾って答える。読む人のコメントが先、"
                   "事前のコメントは1件ずつ）" % w)
            return rows, (how, "guide.py 回答の担当")
        how = ("（まだ渡していなければ、先に %s）回答の担当に頼む（担当が comments_read.py %s で拾って答える。読む人のコメントが先、"
               "事前のコメントは1件ずつ）" % (deliver, w))
        return rows, (how, "guide.py answers")
    rows.append(("✔", "コメント %d 件・まだ答えていないもの 0 件" % len(st["comments"])))
    if st["live"]:
        return rows, ("待つ：live_wait.py %s（番地 %s。渡していなければ、先に番地と HTML のパスを伝える）" % (w, st["live"]),
                      "guide.py live 始める")
    return rows, ("渡す：python %s/scripts/check_done.py %s → %s" % (S, w, "ライブのサーバーを始めて、番地と HTML のパスを伝える"
                                                              if live else "HTML のパスを伝える"), "guide.py steps 6")


def tool_lines():
    """references/agents.md「道具」の表を、道具ごとの1行にする（メインが表を丸ごと読まずに、自分の道具の行だけ見る。sensei-slides と同じ形）"""
    import guide
    t = guide.section("agents", "道具") or ""
    rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in t.splitlines() if ln.startswith("|")]
    if len(rows) < 3:
        return []
    head, body = rows[0], [r for r in rows[2:] if len(r) == len(rows[0])]
    return ["- %s：" % tool + "／".join("%s＝%s" % (r[0], r[j]) for r in body) for j, tool in enumerate(head[2:], start=2)]


def ask(work, request, file_mode):
    """詳しさ（--level）が無いときの --start：最初の【質問】（読む人の詳しさ。ボタンで1問・3択）を出す。settings.json は書かない
    （答えを受けてから --level を付けてもう一度）。paper.json は読まないので、取り出しと並べて走らせてよい。
    前は聞かずに依頼から推して「この設定で進めます」と進めていた（詳しさは事前のコメントの穴の物差しで、推し違いはページ全体の問いを
    ずらす。ボタンの1問なら、使い手の手間は小さい）"""
    code = lang.norm(request)
    if not code:
        sys.exit("依頼の言語が読めません：%s（ja・en・日本語・English など）" % request)
    print("## 始める（この出力のとおりに。道具の対応表を別に読まなくてよい）")
    print()
    print("道具の読み替え（【】の言葉を、使っている道具の行で読む。表に無い道具・細部は guide.py agents）：")
    for ln in tool_lines():
        print(ln)
    print()
    print("最初の【質問】（ボタンで1回・1問・3択。依頼の言語で。ほかの設定は聞かない。依頼文に読む人の詳しさがはっきり書いてあれば、"
          "聞かずに --level を付けて次の行へ）：")
    if code == "ja":
        print("  問い：この論文を読む人（あなた）は、この分野にどのくらい詳しいですか？（詳しさに合わせて、つまずきそうな所に AI が先に問いを入れます）")
        for lv in lang.LEVELS:
            print("  - %s：%s" % (lv, lang.LEVEL_MEANING[lv]))
    else:
        print("  （英語で出す。英語でもなければ、依頼の言語に訳して出す）")
        print("  Question: How familiar is the reader (you) with this field? (The AI adds its own questions where such a reader may get stuck.)")
        for lv in lang.LEVELS:
            print("  - %s: %s" % lang.LEVEL_EN[lv])
    print("  「その他」で書かれたら、いちばん近い段にする")
    print()
    print("次：答えを受けたら python %s/scripts/next_step.py %s --start --request %s --level <答えの段>%s で設定を書き、"
          "出た「この設定で進めます」の一覧を依頼の言語で一度だけ伝えて、待たずに進む（取り出しがまだなら先に extract.py）"
          % (S, work, code, " --file" if file_mode else ""))


def start(work, request, level, file_mode):
    """設定を settings.json に書き、「この設定で進めます」の一覧を出す（最初の【質問】の答えのあと。ここからは聞いて待たない。
    変えたいと言われたら、もう一度 --start）"""
    work = Path(work)
    if not (work / "paper.json").exists():
        sys.exit("先に取り出す：python %s/scripts/extract.py 論文.pdf %s（論文の言語は、取り出した本文から決める）" % (S, work))
    code = lang.norm(request)
    if not code:
        sys.exit("依頼の言語が読めません：%s（ja・en・日本語・English など）" % request)
    lv = lang.norm_level(level)
    if not lv:
        sys.exit("詳しさが読めません：%s（%s）" % (level, "・".join(lang.LEVELS)))
    st = {"request": code, "level": lv, "delivery": "file" if file_mode else "live"}
    (work / lang.SETTINGS).write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    p = lang.plan(work, data)
    eta.note(work, "settings", mono=p["mono"])    # 終わりの目安の記録：見直しの始め（詳しさの答えを待つ時間は数えない）
    short = (data.get("meta") or {}).get("short") or livelib.doc_id(work)
    print("この設定で進めます（ユーザーに、依頼の言語で一度だけ伝えて、待たずに進む。変えたいと言われたら --start をもう一度）")
    print("  - 論文の言語：%s（%s から。違えば edits.json の meta.lang に書く）" % (lang.name(p["src"]), lang.lang_source(data)))
    print("  - 依頼の言語：%s" % lang.name(p["request"]))
    print("  - 訳：%s" % ("%s → %s に全文を訳す（原文とボタンで切り替え）" % (lang.name(p["src"]), lang.name(p["to"]))
                         if p["to"] else "訳さない（論文と依頼が同じ言語。原文・図・コメントだけ）"))
    print("  - ページの表示（ボタン・案内）：%s" % lang.name(p["ui"]))
    print("  - 読む人の詳しさ：%s（%s。AI の問いを、この人の目で作る）" % (p["level"], lang.LEVEL_MEANING[p["level"]]))
    print("  - AI の問い：HTML ができたら、読む人がつまずきそうな所（多くのつまずきが通る大もとの「土台の問い」を必ず含む）に AI が先に問いを入れ、渡したあとで答える")
    print("  - ページの開き方：%s" % ("ライブ（アドレス（URL）と HTML のパスを伝える。開いたページに答えがそのまま出る）" if p["delivery"] == "live"
                          else "ファイル（ファイルで開いても書ける HTML のパスを伝える。コメントはダウンロードの中の専用フォルダを通る。答えは開いたページにも、作り直した HTML にも入る）"))
    print("  - HTML：<出力フォルダ>/%s" % lang.html_name(short, p))


def main(argv=None):
    ap = argparse.ArgumentParser(description="作業フォルダの、済んだ手順と次の1手")
    ap.add_argument("work")
    ap.add_argument("--short", action="store_true", help="次の1手だけ")
    ap.add_argument("--downloads", help="書き出しを探すダウンロードフォルダ（既定はホームの Downloads）")
    ap.add_argument("--no-live", action="store_true", help="ライブのサーバーに問い合わせない")
    ap.add_argument("--start", action="store_true",
                    help="最初に1回：--level が無ければ最初の【質問】を出す。あれば設定を書いて「この設定で進めます」の一覧を出す")
    ap.add_argument("--request", help="--start：依頼の言語（依頼文の言語。ja・en・日本語・English など）")
    ap.add_argument("--level", help="--start：読む人の詳しさ（初学者・多少・かなり。最初の【質問】の答え）")
    ap.add_argument("--file", action="store_true", help="--start：ライブにせず、ファイルで渡す")
    a = ap.parse_args(argv)
    if livelib.note_skill(a.work):     # 答えの図のスクリプト（W/ans_figs.py）が、作業フォルダの置き場所によらずスキルを見つけるため
        print("（スキルの場所を %s に書きました：答えの図のスクリプトがここからスキルを読む）" % (Path(a.work) / livelib.SKILL_FILE))
    if livelib.place_ans_figs(a.work):
        print("（答えの図のスクリプトのひな形を %s に置きました：略図はここに描く）" % (Path(a.work) / "ans_figs.py"))
    if a.start:
        if not a.request:
            sys.exit("--start には --request <依頼の言語> を付ける（依頼文の言語）")
        if not a.level:
            ask(a.work, a.request, a.file)
            return 0
        start(a.work, a.request, a.level, a.file)
    st = status(a.work, a.downloads, live=not a.no_live)
    rows, (todo, read) = plan(st)
    if not a.short and not a.start:
        print("作業フォルダ：%s" % Path(a.work))
        for mark, text in rows:
            print("  %s %s" % (mark, text))
    # 作る段（steps の節を読む手）のあいだは、終わりの目安（eta.py）を行の終わりに付ける。コメントへの答えは見積もらない
    print("次：%s（読む：python %s/scripts/%s）%s" % (todo, S, read, eta.suffix(a.work) if read.startswith("guide.py steps") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
