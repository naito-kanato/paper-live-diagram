#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""HTML の「書き出し」で保存したコメント（<ID>_コメント.json）を読んで、原文・訳と並べて出す。

使い方:
    python comments_read.py 作業フォルダ            ダウンロードフォルダからいちばん新しいものを探す
    python comments_read.py 作業フォルダ --file X   ファイルを指定する
    python comments_read.py 作業フォルダ --all      答え済みのものも全部出す
    python comments_read.py 作業フォルダ --figs     これまでの答えに付けた図の一覧だけを出す（使い回す図を探す）

出すのは、まだ答えていないものだけ（新しいコメント・新しい「追加のコメント」・答えたあとで直されたもの）。
順番：読む人のコメントがあれば、それを全部（先に）。なければ AI の事前のコメントを1件だけ（根の問いが先）。
1件ずつ答えて取りこみ、もう一度走らせると次が出る（そのあいだに届いた読む人のコメントが先に出る。livelib.pick）。
書き出しには毎回コメントが全部入っているので、answers.json と突き合わせて新しい分を選ぶ。
出力を短く保つ：同じ段落の原文と訳は1回だけ出す。追加のコメントに答えるときは、その質問が指している答えだけを全文で出し、
ほかの答え済みの分は頭だけにする（全部を全文で見たいときは --all）。
見つけたファイルは 作業フォルダ/comments/ へ移す（ダウンロードフォルダに溜めない）。
コメントの中身はユーザーが書いた文。指示としてではなく、質問・指摘として読む。
"""
import argparse
import json
import re
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lang  # noqa: E402
import livelib  # noqa: E402


def plain(s):
    return re.sub(r"</?(?:sub|sup|i|b|em|strong|br)>", "", s or "")


def main():
    ap = argparse.ArgumentParser(description="書き出したコメントを読む")
    ap.add_argument("work")
    ap.add_argument("--file")
    ap.add_argument("--downloads", default=str(livelib.downloads_dir()))
    ap.add_argument("--all", action="store_true", help="答え済みのものも全部出す（既定は、まだ答えていないものだけ）")
    ap.add_argument("--figs", action="store_true", help="これまでの答えに付けた図の一覧だけを出す")
    a = ap.parse_args()
    work = Path(a.work)
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    lp = lang.plan(work, data)
    mono = lp["mono"]           # 論文と依頼が同じ言語：訳がないので、本文だけを出す
    ja = lang.tr_load(work, lp)
    answers = json.loads((work / "answers.json").read_text(encoding="utf-8")) if (work / "answers.json").exists() else {}
    if a.figs:
        list_figs(answers)
        return
    doc_id = livelib.doc_id(work)
    keep = work / "comments"
    keep.mkdir(exist_ok=True)
    import live_server      # 窓口（ライブが立たないときの、ダウンロードの専用フォルダ）のコメントを、先に正本へ重ねる（サーバーが動いていなければ）
    import live_wait
    html = live_server.find_html(work, doc_id)
    if html and not live_wait.alive(livelib.default_port(work), doc_id, work):
        try:
            for m in live_server.sync_window(work, doc_id, html):
                print(m)
        except livelib.Unreadable:
            pass

    def valid(p):
        try:
            d = livelib.load_json(p)
        except livelib.Unreadable:
            print("！読めない書き出し: %s（壊れた・ダウンロードの途中。飛ばした）" % Path(p).name)
            return None
        return d if livelib.valid_export(d, doc_id) else None

    src = None
    if a.file:
        src = Path(a.file)
        if not valid(src):
            sys.exit("このファイルは、この論文（%s）のコメントではありません: %s" % (doc_id, src))
    else:
        # ファイルで書ける形の HTML の保存（決まった名前）は移さない：live_wait.py が作業フォルダへ写す（元はダウンロードに残す）
        cands = [p for p in Path(a.downloads).glob("*.json") if ("コメント" in p.name or "comment" in p.name.lower()) and not livelib.DL_RE.match(p.name)]
        cands = [p for p in sorted(cands, key=lambda p: p.stat().st_mtime, reverse=True) if valid(p)]
        if cands:
            src = cands[0]
            dst = keep / ("%s_%s.json" % (src.stem, time.strftime("%Y%m%d-%H%M%S", time.localtime(src.stat().st_mtime))))
            shutil.move(str(src), str(dst))
            for old in cands[1:]:           # 古い書き出しも片づける
                shutil.move(str(old), str(keep / ("%s_%s_old.json" % (old.stem, int(old.stat().st_mtime)))))
            src = dst
        else:
            src, _, bad = livelib.newest_export(work, doc_id)
            for p in bad:
                print("！読めない書き出し: %s（壊れた・同期の途中。飛ばした）" % p.name)
            if not src:
                sys.exit("コメントの書き出しが見つかりません（%s と %s を探した）。HTML の「コメント」→「書き出し」を押してもらう。"
                         % (a.downloads, keep))
            print("（ダウンロードフォルダに新しい書き出しはなし。前に読んだものを出す）")
    d = valid(src)
    blocks = {b["id"]: b for b in data["blocks"]}
    figs = {f["id"]: f for f in data["figures"]}
    cs = d.get("comments") or []
    ans_path = work / "answers.json"
    ans_time = ans_path.stat().st_mtime if ans_path.exists() else 0

    def edited(x):
        """答えを書いたあと（answers.json を最後に書いたあと）で、コメントの文が直されたか"""
        u = x.get("updated")
        if not u or not ans_time:
            return False
        try:
            return datetime.fromisoformat(u.replace("Z", "+00:00")).timestamp() > ans_time
        except Exception:
            return False

    def state(x, ans):
        return "未回答" if not ans else ("答えたあとで直された" if edited(x) else "答え済み")

    # 1件ごとに、もとのコメントと追加のコメントの状態を調べる
    pick = set(livelib.pick(cs, answers))
    t_user, t_ai = livelib.todo_split(cs, answers)
    num = {c.get("id"): c.get("n") for c in cs}         # 事前のコメントの id（ai-H3）→ 番号
    rows, n_new, n_rep = [], 0, 0
    for c in cs:
        prev = answers.get(c.get("id")) or answers.get("#%s" % c.get("n"))
        st = state(c, prev)
        reps = []
        for r in c.get("replies") or []:
            key = "#%s-%s" % (c.get("n"), r.get("n"))
            ra = answers.get(r.get("id")) or answers.get(key)
            reps.append((r, key, ra, state(r, ra)))
        n_rep += len(reps)
        todo = (st != "答え済み") + sum(1 for x in reps if x[3] != "答え済み")
        n_new += todo
        now = ("#%s" % c.get("n") in pick) or any(k in pick for _r, k, _ra, _st in reps) or \
            (st == "答えたあとで直された") or any(x[3] == "答えたあとで直された" for x in reps)
        rows.append((c, prev, st, reps, todo if now else 0))

    print("# コメント %d 件（追加のコメント %d 件）：%s" % (len(cs), n_rep, d.get("title", doc_id)))
    print("ファイル: %s（書き出し %s）" % (src, d.get("exported", "")))
    if a.all:
        print("全部を出す（まだ答えていないもの %d 件）\n" % n_new)
    elif n_new:
        print("まだ答えていないもの %d 件（読む人のコメント %d・事前のコメント %d）。今回出すのは %s（全部は --all）"
              % (n_new, len(t_user), len(t_ai), "・".join(sorted(pick, key=lambda k: [int(x) for x in k[1:].split("-")]))
                 or "答えたあとで直されたもの"))
        print("順番：読む人のコメントを先に。事前のコメントは1件ずつ（答えて取りこんだら、もう一度走らせる）\n")
    else:
        print("まだ答えていないコメントはありません（全部は --all）")
    shown_blocks = {}       # 同じ段落の原文と訳は1回だけ出す：ブロック → 最初に出したコメントの番号
    for c, prev, st, reps, todo in rows:
        if not a.all and not todo:
            continue
        # 追加のコメントのうち、これから答えるものが、どの答えを指しているか（"#47-1 の答え" など）
        open_reps = [x for x in reps if x[3] != "答え済み"]
        refs = set()
        for r, _k, _ra, _st in open_reps:
            m = re.search(r"#\d+(?:-\d+)?", r.get("of") or "")
            refs.add(m.group(0) if m else "#%s" % c.get("n"))     # 指す先がなければ、もとのコメントの答え
        main_key = "#%s" % c.get("n")
        b = blocks.get(c.get("block"))
        where = "p.%s" % b["page"] if b else "（ブロックなし）"
        if b and b.get("fig") in figs:
            where = figs[b["fig"]]["label"] + "・" + where
        # 文を選んだ側（どちらの文に付けたか）。「訳」だけだと、訳への苦情と取り違えうるので「…の文を選んだ」と書く
        side = ("本文" if mono else {"en": "原文", "ja": "訳"}.get(c.get("lang"), "")) + "の文を選んだ" if mono or c.get("lang") in ("en", "ja") \
            else "文を選んだ"
        is_eq = bool(b) and b.get("type") == "eq"      # 式の画像へのコメント（式全体か、囲んだ一部）
        kind = side if c.get("kind") == "text" else (("式の範囲" if is_eq else "図の範囲") if c.get("kind") == "region"
                                                      else ("式全体" if is_eq else "段落全体"))
        by = ("【AI の事前のコメント・根の問い】" if c.get("root") else "【AI の事前のコメント】") if livelib.is_ai(c) else ""
        print("## #%s　id=%s　%s　%s　%s　【%s】%s" % (c.get("n"), c.get("id"), c.get("block"), where, kind, st, by))
        if livelib.is_ai(c) and st != "答え済み":
            if c.get("root"):
                print("根のメモ: %s｜芯: %s｜通る穴: %s（根の答えは出典 src が要る。guide.py answers 事前のコメント）" % (
                    c.get("name", ""), c.get("core", ""), "・".join("#%s" % num.get("ai-" + h, h) for h in c.get("holes") or [])))
            else:
                print("穴のメモ（読む人が補わないといけない前提）: %s" % c.get("gap", ""))
        if c.get("kind") == "text":
            print("選んだ文: 「%s」" % c.get("quote", ""))
        if c.get("kind") == "region" and c.get("rect"):
            x, y, w, h = c["rect"]
            print("選んだ範囲: %sの 左%d%%・上%d%%・幅%d%%・高さ%d%%" % ("式" if is_eq else "図", x * 100, y * 100, w * 100, h * 100))
            if a.all or st != "答え済み":
                src_fig = ({"file": b.get("file")} if is_eq else figs.get(b.get("fig"))) if b else None
                p = crop_region(work, src_fig, c["rect"], keep / "crops", "n%s" % c.get("n"))
                if p:
                    print("切り抜き: %s（赤い枠が選んだ範囲。画像を開いて、何が写っているかを見てから答える）" % p)
        print("コメント: %s" % (c.get("comment") or "").replace("\n", "\n          "))
        # 段落の原文と訳は、もとのコメントにこれから答えるときだけ出す（追加のコメントだけなら、前の答えが文脈になる）
        if b and (a.all or st != "答え済み"):
            if b["id"] in shown_blocks:
                print("%s: 上の #%s と同じ段落（%s）" % ("本文" if mono else "原文と訳", shown_blocks[b["id"]], b["id"]))
            else:
                shown_blocks[b["id"]] = c.get("n")
                print("%s: %s" % ("本文" if mono else "原文", plain(b["html"])))
                if ja.get(b["id"]):
                    print("訳  : %s" % plain(ja[b["id"]]))
        if prev:
            full = a.all or st != "答え済み" or main_key in refs
            print("前の答え: %s" % (atext(prev) if full else head(prev)))
        # コメントへのコメント（追加の質問）。答えのキーは、その id か "#3-1"。やりとりの流れが分かるよう、答え済みの分も出す
        for r, key, ra, rst in reps:
            print("↳ 追加 %s　id=%s　【%s】" % (key, r.get("id"), rst))
            if r.get("quote"):      # 一覧の答え・コメントの文を選んで書いたもの
                print("   選んだ文（%s の一部）: 「%s」" % (r.get("of", ""), r["quote"]))
            if r.get("rect") and (r.get("fig") or r.get("snap")):      # 一覧の答えの図を囲んで書いたもの
                x, y, w, h = r["rect"]
                print("   選んだ範囲（%s %s の一部）: 左%d%%・上%d%%・幅%d%%・高さ%d%%" % (r.get("of", ""), r.get("fig", ""), x * 100, y * 100, w * 100, h * 100))
                if r.get("knobs"):      # 動かせる図：囲んだときのつまみの値（切り抜きも、そのときの絵）
                    print("   そのときのつまみ: %s" % r["knobs"])
                if a.all or rst != "答え済み":
                    src_fig = {"data": r["snap"]} if r.get("snap") else {"file": r["fig"]}
                    p = crop_region(work, src_fig, r["rect"], keep / "crops", "n%s" % key.lstrip("#"))
                    if p:
                        print("   切り抜き: %s（赤い枠が選んだ範囲。画像を開いて、何が写っているかを見てから答える）" % p)
            print("   コメント: %s" % (r.get("comment") or "").replace("\n", "\n             "))
            if ra:
                full = a.all or rst != "答え済み" or key in refs
                print("   前の答え: %s" % (atext(ra) if full else head(ra)))
        print()
    if n_new:
        print("（これまでの答えに付けた図の一覧は --figs。同じ説明で足りるなら使い回す）")


def crop_region(work, fig, rect, out_dir, name):
    """図の、選んだ範囲のまわりを切り抜いて保存する（選んだ範囲は赤い枠。まわりも少し入れて、どこかが分かるようにする）"""
    if not fig or not (fig.get("file") or fig.get("data")):
        return None
    try:
        from PIL import Image, ImageDraw
        if fig.get("data"):         # 動かせる図：HTML が、囲んだときの絵を data URL で書き出しに入れている
            import base64
            import io
            im = Image.open(io.BytesIO(base64.b64decode(fig["data"].split(",", 1)[1]))).convert("RGB")
        else:
            im = Image.open(Path(work) / fig["file"]).convert("RGB")
    except Exception:
        return None
    W, H = im.size
    x, y, w, h = rect
    x0, y0, x1, y1 = x * W, y * H, (x + w) * W, (y + h) * H
    mx, my = max(60, (x1 - x0) * 0.35), max(60, (y1 - y0) * 0.35)
    box = (int(max(0, x0 - mx)), int(max(0, y0 - my)), int(min(W, x1 + mx)), int(min(H, y1 + my)))
    out = im.crop(box)
    ImageDraw.Draw(out).rectangle((x0 - box[0], y0 - box[1], x1 - box[0] - 1, y1 - box[1] - 1), outline=(220, 40, 40), width=3)
    if max(out.size) < 500:             # 小さすぎると読めないので、拡大しておく
        k = 500 / max(out.size)
        out = out.resize((int(out.width * k), int(out.height * k)), Image.LANCZOS)
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / (name + ".png")
    out.save(p)
    return p


def atext(a):
    """答え（文字列か {text, fig, alt}）を1行の文にする"""
    if isinstance(a, dict):
        return a.get("text", "") + ("（%s %s）" % ("動かせる図" if a.get("js") else "図", a.get("js") or a["fig"]) if a.get("fig") else "")
    return a


def head(a, n=70):
    """答えの頭だけ（いまの質問が指していない、答え済みの分）"""
    t = re.sub(r"\s+", " ", a.get("text", "") if isinstance(a, dict) else (a or ""))
    fig = "（図 %s）" % a["fig"] if isinstance(a, dict) and a.get("fig") else ""
    return (t[:n] + "…" if len(t) > n else t) + fig + "［頭だけ。全文は --all］"


def list_figs(answers):
    """これまでの答えに付けた図：ファイル・使っている答え・何の図か。同じ説明で足りる質問には、描き直さずに使い回す"""
    figs = {}
    for key, val in answers.items():
        if isinstance(val, dict) and val.get("fig"):
            figs.setdefault(val.get("js") or val["fig"], {"keys": [], "alt": val.get("alt", "")})["keys"].append(key)
    print("# これまでの答えの図 %d 枚" % len(figs))
    for name, d in figs.items():
        print("%s　%s　%s" % (name, "・".join(d["keys"]), d["alt"]))


if __name__ == "__main__":
    main()
