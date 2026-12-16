#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""今回書いた答え（作業フォルダの answers_add.json）を確かめてから、answers.json に取りこむ。

使い方:
    python answers_add.py 作業フォルダ              確かめて取りこむ
    python answers_add.py 作業フォルダ --replace    前に書いた答えを書きかえるとき（同じキーがあっても進める）
    python answers_add.py 作業フォルダ --dry        確かめるだけ（取りこまない）
    python answers_add.py 作業フォルダ --fig "#12" 名前 --alt "図が何を示すかの1文"
                                                    あとから図を足す：前に取りこんだ答えの文はそのままで、ans/名前.png（と、あれば ans/名前.js）を付ける

answers_add.json の形（answers.json と同じ）:
    {"#12": "答えの文", "#12-1": {"text": "答えの文", "fig": "ans/名前.png", "alt": "図が何を示すかの1文"}}
    動かせる図は、"js": "ans/名前.js" を足す（fig は、jsfig_check.py が作る止まった図 ans/名前.png）。
    出典は "src": ["著者 (年) 雑誌 巻, 頁", "https://…", …]（論文の外の事実を使ったとき。ページでは答えの下に、閉じた折りたたみで出る）。
キーは、コメントの番号（"#12"）、追加のコメントの番号（"#12-1"）、または書き出しにある id。

確かめること（✘ があれば取りこまない）:
    ✘ 答えの文が空 ／ 図のファイルがない ／ 図に alt がない ／ 同じキーの答えが前にある（--replace なし）
    ✘ 動かせる図（js）のファイルがない ／ 止まった図（fig）が付いていない ／ js と fig の名前が違う
    ✘ src が文字列の一覧でない ／ 根の問い（AI の事前のコメントの "root"）への答えに src がない
      （根の問いの答えは、分野の前提・前の研究など論文の外の事実に立つので、出典を付けるのが前提）
    ⚠ キーが、いちばん新しい書き出しのどのコメントにも当たらない（番号の打ち間違いかもしれない）
answers.json があるのに読めない（壊れた・同期中）ときは、確かめも取りこみもせずに止まる（前の答えを消さないため）。
取りこんだあと、書き出しの中でまだ答えのないコメントの数を出す。
答えは、HTML の写し（ファイルで開いたページが出すもの）にも入る：ライブのサーバーが動いていなければ、ここですぐ
（build_html.put_copy）。動いていれば、サーバーがコメントと同じく少し間を置いて入れる（止めるときも）。

あとから図を足す（ライブで、文を先に返したあと）:
    --fig キー 名前、または answers_add.json に文のない項目 {"#12": {"fig": "ans/名前.png", "alt": "…"}} を書く。
    前に取りこんだ答えの文はそのまま残り、図だけが付く（--replace は要らない）。
    --fig で、ans/名前.js だけがあって ans/名前.png がまだないとき（jsfig_check.py の前）は、⚠ を出して js だけを付ける。
    ライブのページにはすぐ出る。jsfig_check.py で確かめたあと、同じ命令をもう一度走らせると、止まった図（fig）も付く。
ライブのサーバー（live_server.py）が動いていれば、取りこんだ答えは、開いているページにそのまま出る。
"""
import argparse
import json
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, str(Path(__file__).resolve().parent))
import livelib  # noqa: E402


# 答えの文の記法（行の頭の印）。template.html の ansRich と同じもの
MATH_CMD = set("""frac dfrac tfrac sqrt overline bar dot ddot hat widehat tilde widetilde vec mathcal mathscr left right quad qquad text mathrm mathit mathbf operatorname
alpha beta gamma delta epsilon varepsilon zeta eta theta kappa lambda mu nu xi pi rho sigma tau phi varphi chi psi omega
Gamma Delta Theta Lambda Sigma Phi Psi Omega hbar infty partial ell
propto approx simeq sim times cdot pm mp le leq ge geq ll gg neq ne to rightarrow leftarrow Rightarrow cdots ldots langle rangle equiv sum int prod mid lvert rvert odot
sin cos tan exp log ln sinh cosh tanh max min lim arcsin arccos arctan""".split())
FORM_MARK = re.compile(r"^(?:【.+】|〈.+〉|\s*・|\d{1,2}[.．]\s|[\[［](?:要点|例|注|式)[\]］]|\|.*\|$|\*\*[^*]+\*\*[：。])", re.M)


# 英語で書いてしまいがちな行の頭の印 → 日本語の印（印の定義は template.html の ANSTAG と references/answer-forms.md 1）
EN_MARKS = {"note": "注", "notes": "注", "eq": "式", "equation": "式", "formula": "式", "math": "式",
            "example": "例", "ex": "例", "e.g.": "例", "point": "要点", "keypoint": "要点", "key": "要点", "summary": "要点"}
EN_MARK = re.compile(r"^[ \t　]*[\[［](note|notes|eq|equation|formula|math|example|ex|e\.g\.|point|key ?point|key|summary)[\]］]", re.I)


def main():
    ap = argparse.ArgumentParser(description="今回の答えを確かめて answers.json に取りこむ")
    ap.add_argument("work")
    ap.add_argument("--file", help="取りこむファイル（既定は 作業フォルダ/answers_add.json）")
    ap.add_argument("--replace", action="store_true", help="前の答えを書きかえる")
    ap.add_argument("--dry", action="store_true", help="確かめるだけ")
    ap.add_argument("--fig", nargs=2, metavar=("キー", "名前"),
                    help="あとから図を足す：前に取りこんだ答え（キー）に、ans/名前.png（と、あれば ans/名前.js）を付ける")
    ap.add_argument("--alt", help="--fig の図が何を示すかの1文（前の図の alt をそのまま使うなら、書かなくてよい）")
    a = ap.parse_args()
    work = Path(a.work)
    if a.fig:
        key, name = a.fig[0], Path(a.fig[1]).stem
        one = {}
        if (work / "ans" / (name + ".png")).exists():
            one["fig"] = "ans/%s.png" % name
        if (work / "ans" / (name + ".js")).exists():
            one["js"] = "ans/%s.js" % name
        if not one:
            sys.exit("図のファイルがありません: %s（.png か .js）" % (work / "ans" / name))
        if a.alt:
            one["alt"] = a.alt
        add = {key: one}
    else:
        src = Path(a.file) if a.file else work / "answers_add.json"
        if not src.exists():
            sys.exit("取りこむファイルがありません: %s" % src)
        try:
            add = json.loads(src.read_text(encoding="utf-8"))
        except Exception as e:
            sys.exit("JSON として読めません: %s（%s）" % (src, e))
    ans_path = work / "answers.json"
    try:
        answers = livelib.load_json(ans_path, {})
        why = "" if isinstance(answers, dict) else "%s（{キー: 答え} の形ではない）" % ans_path
    except livelib.Unreadable as e:
        why = e
    if why:
        sys.exit("✘ answers.json が読めません: %s\n"
                 "  前の答えを消さないよう、取りこまずに止めました。同期の途中なら終わってからもう一度。"
                 "壊れていれば、前の版（同期の履歴・衝突でできた写し）に戻してから" % why)
    exp_path, exp, unreadable = (livelib.newest_export(work, livelib.doc_id(work)) if (work / "paper.json").exists()
                                 else (None, None, []))

    # 書き出しにあるキー（番号と id の両方）と、それぞれの「同じ相手」を指す別名
    alias, known, roots = {}, set(), set()
    if exp:
        for c in exp.get("comments") or []:
            ks = ["#%s" % c.get("n"), c.get("id")]
            if livelib.is_ai(c) and c.get("root"):
                roots.update(ks)
            for k in ks:
                known.add(k)
                alias[k] = ks
            for r in c.get("replies") or []:
                ks = ["#%s-%s" % (c.get("n"), r.get("n")), r.get("id")]
                for k in ks:
                    known.add(k)
                    alias[k] = ks

    bad, final, figs_added = [], {}, []
    warn = ["読めない書き出し：%s（キーの確かめは、読めた中でいちばん新しい書き出しで）" % p.name for p in unreadable]
    for key, val in add.items():
        text = val.get("text", "") if isinstance(val, dict) else val
        same = [k for k in alias.get(key, [key]) if k in answers]
        old = answers[same[0]] if same else None
        # あとから図を足す：文のない項目は、前に取りこんだ答えの文をそのまま使い、図（fig・js・alt）だけを付ける
        if isinstance(val, dict) and not (isinstance(text, str) and text.strip()) and (val.get("fig") or val.get("js")) and old is not None:
            old_d = {"text": old} if isinstance(old, str) else dict(old)
            new = {k: v for k, v in old_d.items() if k not in ("fig", "js", "alt")}
            new.update({k: val[k] for k in ("fig", "js") if val.get(k)})
            new["alt"] = val.get("alt") or old_d.get("alt") or ""
            new.update({k: v for k, v in val.items() if k not in ("text", "fig", "js", "alt")})
            val, text = new, new.get("text", "")
            figs_added.append(key)
        final[key] = val
        if not isinstance(text, str) or not text.strip():
            bad.append("%s：答えの文が空%s" % (key, "（図だけを足すのは、文を取りこんだあと）" if isinstance(val, dict) and (val.get("fig") or val.get("js")) else ""))
        srcs = val.get("src") if isinstance(val, dict) else None
        if srcs is not None and not (isinstance(srcs, list) and all(isinstance(x, str) and x.strip() for x in srcs)):
            bad.append("%s：src は文字列の一覧にする（[\"著者 (年) 雑誌 巻, 頁\", \"https://…\"]）" % key)
        if key in roots and not srcs and key not in figs_added:
            bad.append("%s：根の問いへの答えに出典（src）がない（論文の外の事実に立つ答えなので、確かめた出典を付ける。"
                       "論文の中だけで答えたなら、論文の節・図を src に書く）" % key)
        for k in ("fig", "js"):          # 答えの図は ans/ に置く（外を指すと、HTML に作業フォルダの外のファイルが入る）
            if isinstance(val, dict) and val.get(k) and livelib.ans_file(work, val[k]) is None:
                bad.append("%s：%s は作業フォルダの ans/ の中の図にする（ans/名前.png・ans/名前.js）：%s" % (key, k, val[k]))
        if isinstance(val, dict) and val.get("fig"):
            if not (work / val["fig"]).exists():
                bad.append("%s：図のファイルがない（%s）" % (key, val["fig"]))
            if not (val.get("alt") or "").strip():
                bad.append("%s：図に alt がない（図が何を示すかの1文を書く）" % key)
        if isinstance(val, dict) and val.get("js"):
            if not (work / val["js"]).exists():
                bad.append("%s：動かせる図のファイルがない（%s）" % (key, val["js"]))
            if not val.get("fig") and a.fig:
                warn.append("%s：まだ確かめていない動かせる図（%s）。ライブのページには出る。jsfig_check.py で確かめたあと、同じ命令をもう一度（止まった図が付く）"
                            % (key, val["js"]))
            elif not val.get("fig"):
                bad.append("%s：動かせる図には、止まった図（fig）も付ける（jsfig_check.py が ans/名前.png を作る）" % key)
            elif Path(val["fig"]).stem != Path(val["js"]).stem:
                bad.append("%s：js（%s）と fig（%s）の名前が違う" % (key, val["js"], val["fig"]))
        if same and not a.replace:
            if (old.get("text") if isinstance(old, dict) else old) != text:
                bad.append("%s：前の答えがある（書きかえるなら --replace。足すなら、追加のコメントのキーで）" % key)
        # 行の頭の印は、答えの言語によらず日本語の形（[注]・[式]・[要点]・[例]。ページは表示の言語で「Note」などと出す）。
        # 英語の印で書くと、印として読まれず、そのまま文に出る
        if isinstance(text, str):
            for ln in text.split("\n"):
                m = EN_MARK.match(ln)
                if m:
                    bad.append("%s：行の頭の印は、英語の答えでも日本語の形で書く（[%s] → [%s]。ページでは表示の言語で出る）：%s"
                               % (key, m.group(1), EN_MARKS[m.group(1).lower().replace(" ", "")], ln.strip()[:40]))
        # 式：ページが組める書き方か（template.html の ansMath が知っている命令だけ・$ と { } が対）。文字で並べた式は ⚠
        if isinstance(text, str):
            for ln in text.split("\n"):
                m = re.match(r"^[ \t　]*[\[［]式[\]］]\s*(.*)$", ln)
                parts = [m.group(1)] if m else re.findall(r"\$([^$\n]+)\$", ln)
                if not m and ln.count("$") % 2:
                    bad.append("%s：$ の数が合わない（式は $…$ で囲む）：%s" % (key, ln.strip()[:40]))
                if any("$" in g for g in re.findall(r"\*\*(.+?)\*\*", ln)):
                    bad.append("%s：太字（**…**）の中に式（$…$）を入れない（太字にならず、** がそのまま出る）：%s" % (key, ln.strip()[:40]))
                for x in parts:
                    if x.count("{") != x.count("}"):
                        bad.append("%s：式の { } が閉じていない：%s" % (key, x.strip()[:40]))
                    unk = sorted(set(re.findall(r"\\([A-Za-z]+)", x)) - MATH_CMD)
                    if unk:
                        bad.append("%s：ページが組めない式の命令 %s（references/answer-forms.md「数式の書き方」）" % (key, " ".join("\\" + u for u in unk)))
                if not m and re.search(r"[₀-₉√]|[A-Za-zα-ωΔ]\s*[=∝≈]\s*[A-Za-zα-ωΔ0-9(]", re.sub(r"\$[^$\n]+\$", "", ln)):
                    warn.append("%s：式が文字で書いてある（[式] の行か $…$ で組んで出す）：%s" % (key, ln.strip()[:40]))
        # 見た目：長い答えが、見出しも箇条もない文の並びになっていないか（references/answer-forms.md の型を選ぶ）
        if isinstance(text, str) and len(text) >= 500 and not FORM_MARK.search(text):
            warn.append("%s：%d 字の答えに、見出しも式の行もない（長い答えは、話の変わり目に見出しを1〜2個。references/answer-forms.md）" % (key, len(text)))
        if exp and key not in known:
            warn.append("%s：いちばん新しい書き出し（%s）に、このキーのコメントがない" % (key, exp_path.name))
    for m in warn:
        print("⚠ " + m)
    for m in bad:
        print("✘ " + m)
    add = final
    figs = sorted({v.get("js") or v["fig"] for v in add.values() if isinstance(v, dict) and (v.get("fig") or v.get("js"))})
    print("今回の答え %d 件・図 %d 枚・✘ %d・⚠ %d%s" % (len(add), len(figs), len(bad), len(warn),
                                                 "（あとから図を足す: %s）" % "・".join(figs_added) if figs_added else ""))
    if bad:
        sys.exit(1)
    if a.dry:
        print("（確かめただけ。取りこんでいない）")
        return
    for key, val in add.items():
        for k in alias.get(key, [key]):      # 同じ相手の古い答え（別名のキー）は消して、1つにする
            if k != key:
                answers.pop(k, None)
        answers[key] = val
    # 別の名前で書いてから置きかえる（ライブのサーバーが、書きかけの answers.json を読まないように）
    livelib.write_atomic(ans_path, json.dumps(answers, ensure_ascii=False, indent=1))
    try:                                     # ライブの最中なら、AI がまだ付いていると知らせる（次のコメントに、すぐ「回答中」が出る）
        live = livelib.touch_working(work, done={x for k in answers for x in alias.get(k, [k])})
    except OSError:
        live = False
    print("取りこみ: %s（全部で %d 件）" % (ans_path, len(answers)))
    import build_html
    import live_server      # サーバーが動いていなければ、ここで HTML の写しと窓口（ダウンロードの専用フォルダ）へ答えを写す（動いていれば、サーバーが写す）
    import live_wait
    doc = livelib.doc_id(work)
    copied = None
    if live_wait.alive(livelib.default_port(work), doc, work):
        print("ライブのページにはすぐ出る（HTML の写しには、サーバーが少し間を置いて入れる）")
    else:
        html = live_server.find_html(work, doc)
        try:
            r = build_html.put_copy(html, work, doc) if html else None
            if r and r[1]:
                print("！%s は前の版の build_html.py で作った HTML なので、答えを入れられない（check.py → build_html.py で作り直すと入る）" % html.name)
            elif r:
                copied = html
                print("HTML に入れた：%s（開き直すと出る）" % html.name)
            for m in live_server.sync_window(work, doc, html, pull=False):
                print(m)
        except livelib.Unreadable as e:
            print("！%s が読めないので、HTML に答えを入れていない（直してから、もう一度 answers_add.py か build_html.py）" % e)
        except OSError:
            pass
    # 取りこんだ answers_add.json は消す（中身は answers.json に入った。残すと、次の答えを書くときに前の答えが混ざる・
    # 取りこみ済みかが分からない）。--file で渡したファイル（ユーザーの物かもしれない）は消さない
    if not a.fig and not a.file:
        try:
            src.unlink()
            print("（取りこんだ %s は消しました）" % src.name)
        except OSError:
            pass
    un = livelib.unchecked_js(answers)
    if un:
        print("まだ確かめていない動かせる図 %d 枚: %s（jsfig_check.py → answers_add.py --fig キー 名前）"
              % (len(un), "・".join("%s %s" % x for x in un)))
    if exp:
        left = [k for k in sorted({ks[0] for ks in alias.values()}, key=lambda s: [int(x) for x in s[1:].split("-")])
                if not any(x in answers for x in alias[k])]
        if left:
            print("まだ答えのないコメント %d 件: %s" % (len(left), "・".join(left)))
        else:
            print("書き出しのコメントは全部答え済み。%s" % (
                "ライブのページには、もう出ている（作り直しは区切りで、頼んだ側が：guide.py live 区切りと終わり方）" if live
                else "HTML にも入っている（開き直すと出る）" if copied else "check.py → build_html.py で作り直す"))


if __name__ == "__main__":
    main()
