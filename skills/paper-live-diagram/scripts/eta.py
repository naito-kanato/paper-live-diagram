#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""終わりの目安：段ごとの時間の比と、この作業フォルダで終わった段の実際の時間から、
「〇〇の終わり HH:MM ごろ・渡せる HH:MM ごろ」を出す（時刻は PC の時計）。幅のある見積もりで、外れても止めない・検査にしない。

    python eta.py 作業フォルダ     # 今の目安と、使った記録（渡し終えた作業フォルダの直近10個）

出す所：next_step.py の「次：」の行の終わり（作る段のあいだだけ。設定を書いたあと〜渡す前の確認が ✘ 0 になるまで）。
メインは、ユーザーに伝える一言に、その目安をそのまま添える（「次：」の行に書いてある）。

段（FLOW）：取り出し → 見直し → 訳（論文と依頼の言語が違うときだけ）→ 仕上げ（HTML・事前のコメント・渡す前の確認）。
コメントへの答え（ライブ）は終わりが決まらないので見積もらない。

比：段ごとの時間を、見直しを1とした比で持つ。同じ親フォルダ（出力フォルダの置き場。作業フォルダの2つ上）の下、
2〜3段下にある作業フォルダのうち、渡し終えたものの直近10個の記録から、出すたびに計算し直す（モデル・流れが変わっても
追いつくように、古い記録は使わない）。記録の無い段だけ、下の DEFAULT_RATIOS。
1ページあたり：取り出しと訳の時間はページ数でほぼ決まるので、この2つは1ページあたりの時間で比を持ち、論文のページ数を掛ける。
合わせ方：この作業フォルダで終わった段の実際の時間 ÷ その比の和 ＝ 見直し1つ分の時間。まだ何も終わっていなければ、
直近の記録の見直しの時間（中央値）。どちらも無ければ時刻は出さず「見直しが終わると目安が出ます」。
取り出しは合わせに使わない（スクリプトの時間で、OCR の有無で大きく変わり、AI の段の速さを表さない）。

記録（eta_log.jsonl。取り出しの最初の実行で作り、ほかのスクリプトは、あるときだけ足す。無い作業フォルダ（前の版・見本）には書かない）：
  - {"ev": "extract", "at": "start"|"end", "pages": N}：extract.py の頁の画像を作る実行（--no-pages でない）の始めと終わり。設定より前の分だけが取り出し
  - {"ev": "settings", "mono": 真偽}：next_step.py --start --level（設定を書いた時）。見直しの始め。取り出しの終わりからここまで（詳しさの
    【質問】の答えを待つ時間）は数えない
  - 訳の始め：W/glossary.md ができた時刻（訳の最初の手。最初の build の行に "glossary" として残す。まだ build が無ければファイルから読む）
  - {"ev": "build", "mono": 真偽, "glossary": 時刻}：build_html.py の最初の実行。訳の終わり（訳さなければ見直しの終わり）＝仕上げの始め
  - {"ev": "done"}：check_done.py が ✘ 0（最初の1つだけ）。渡した。この作業フォルダが次の見積もりの記録に入る

上半分（「写して使える部分」）は、sensei-slides の eta.py の写し（標準ライブラリだけ。段の名前と既定の比は呼ぶ側が渡す）。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# ===== 写して使える部分（標準ライブラリだけ。段の名前・既定の比は呼ぶ側が渡す） =====

RECENT = 10   # 比と1つ分の時間に使う記録：終わった作業の直近この数だけ（古い記録は、モデル・流れが変わると合わない）


def read_rows(path) -> list:
    """JSON Lines を読む（壊れた行は飛ばす）。"""
    p = Path(path)
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict):
            out.append(r)
    return out


def append_row(path, row: dict, ts: float | None = None):
    ts = time.time() if ts is None else ts
    row = {"t": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)), "ts": ts, **row}
    with Path(path).open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def median(xs):
    xs = sorted(xs)
    if not xs:
        return None
    k = len(xs) // 2
    return xs[k] if len(xs) % 2 else (xs[k - 1] + xs[k]) / 2


def durations(events, done_at=None):
    """events：[(ts, 種類, 段)]（種類は "start"・"end"・"done"、段は start のときだけ）。
    → ({段: 分}（終わった段。同じ段が2回あれば足す）, (動いている段, 始めの ts) か None)。
    段の終わり：次の start までの最後の end。無ければ次の start（印の無い記録）。最後の段は、そのあとの最初の done か最後の end。
    done_at：最後の段の終わりを外から渡す（印の無い記録の制作の終わりなど）。"""
    ev = sorted(events, key=lambda e: e[0])
    starts = [i for i, e in enumerate(ev) if e[1] == "start"]
    done, running = {}, None
    for n, i in enumerate(starts):
        t0, _, stage = ev[i]
        nxt = starts[n + 1] if n + 1 < len(starts) else None
        between = ev[i + 1:nxt] if nxt is not None else ev[i + 1:]
        fin = next((e[0] for e in between if e[1] == "done"), None)
        ends = [e[0] for e in between if e[1] in ("end", "done")]
        if fin is None and ends:
            fin = ends[-1]
        if fin is None and nxt is None and done_at and done_at > t0:
            fin = done_at
        if fin is None and nxt is not None:
            fin = ev[nxt][0]
        if fin is None:
            running = (stage, t0)
            continue
        done[stage] = done.get(stage, 0.0) + max(0.0, fin - t0) / 60
    return done, running


def ratios(history, base: str, defaults: dict) -> dict:
    """history：終わった作業の [{段: 分}]（古い順）。直近 RECENT 個で、段ごとに base を1とした比の中央値。記録の無い段は defaults。"""
    recent = history[-RECENT:]
    out = dict(defaults)
    for stage in set(defaults) | {s for h in recent for s in h}:
        if stage == base:
            continue
        rs = [h[stage] / h[base] for h in recent if h.get(stage) and h.get(base)]
        if rs:
            out[stage] = median(rs)
    out[base] = 1.0
    return out


def unit(done: dict, rat: dict, history, base: str):
    """設計の段1つ分の時間（分）：終わった段の実際の時間で合わせる。何も終わっていなければ直近の記録の base の中央値。無ければ None。"""
    have = [(m, rat[s]) for s, m in done.items() if s in rat and m > 0]
    if have and sum(r for _, r in have) > 0:
        return sum(m for m, _ in have) / sum(r for _, r in have)
    return median([h[base] for h in history[-RECENT:] if h.get(base)])


def forecast(now: float, running, todo, rat: dict, u: float) -> list:
    """running：(段, 始めの ts) か None、todo：まだ始めていない段（順に）。→ [(段, 終わりの ts)]。"""
    out, t = [], now
    if running:
        stage, t0 = running
        t = max(now, t0 + rat.get(stage, 1.0) * u * 60)
        out.append((stage, t))
    for s in todo:
        t += rat.get(s, 1.0) * u * 60
        out.append((s, t))
    return out


def clock(ts: float, now: float | None = None) -> str:
    """5分単位に丸めた時刻（PC の時計）。日が違えば日付も。"""
    ts = round(ts / 300) * 300
    lt, ln = time.localtime(ts), time.localtime(time.time() if now is None else now)
    hm = f"{lt.tm_hour}:{lt.tm_min:02d}"
    return hm if lt[:3] == ln[:3] else f"{lt.tm_mon}/{lt.tm_mday} {hm}"


def minutes_text(m: float) -> str:
    return f"約{max(5, int(round(m / 5) * 5))}分"


# ===== ここから paper-live-diagram の流れ =====

LOG = "eta_log.jsonl"
BASE = "見直し"
FLOW = ("取り出し", "見直し", "訳", "仕上げ")   # 仕上げ：HTML を作る → 事前のコメント（穴探し・根）→ 作り直す → 渡す前の確認
PER_PAGE = {"取り出し", "訳"}   # 時間がページ数でほぼ決まる段：比を1ページあたりで持ち、論文のページ数を掛ける
# 既定の比（見直しを1。取り出し・訳は1ページあたり）。同じ親フォルダの下に、その段の記録が無いときだけに使う。記録があれば、そちらで出すたびに計算し直す
DEFAULT_RATIOS = {"取り出し": 0.01, "見直し": 1.0, "訳": 0.2, "仕上げ": 1.0}
NAMES = {"取り出し": "取り出し", "見直し": "見直し", "訳": "訳", "仕上げ": "HTML と AI の問い"}
TELL = "ユーザーに伝える一言に、この目安をそのまま添える（依頼の言語で）"


def note(work, ev: str, create: bool = False, ts: float | None = None, **kw):
    """記録の行を足す。create（取り出しの最初の実行）でなければ、記録がある作業フォルダだけ（前の版・見本の作業フォルダには書かない）。
    build・done は最初の1つだけ（作り直し・渡したあとの確認で、段の終わりを動かさない）。書けなくても止めない（目安は見積もり）"""
    work = Path(work)
    p = work / LOG
    if not work.is_dir() or not (create or p.exists()):
        return
    if ev in ("build", "done") and any(r.get("ev") == ev for r in read_rows(p)):
        return
    try:
        append_row(p, {"ev": ev, **kw}, ts)
    except OSError:
        pass


def _times(path) -> list:
    """ファイルを作った時刻と書いた時刻（作った時刻を持たない OS は書いた時刻だけ）"""
    try:
        st = Path(path).stat()
    except OSError:
        return []
    return [t for t in (getattr(st, "st_birthtime", None), st.st_mtime) if t]


def _settings_ts(rows):
    return next((r["ts"] for r in rows if r.get("ev") == "settings"), None)


def mark_build(work, mono: bool):
    """build_html.py の最初の実行：仕上げの始め。訳の始め（glossary.md ができた時刻）もここで残す（あとで用語集を直しても動かない）"""
    t_set = _settings_ts(read_rows(Path(work) / LOG))
    g = [t for t in _times(Path(work) / "glossary.md") if t_set is not None and t > t_set]
    note(work, "build", mono=bool(mono), **({"glossary": min(g)} if g and not mono else {}))


def info(work):
    """記録 → ([(ts, 種類, 段)], ページ数, 訳さないか（設定がまだなら None））"""
    rows = [r for r in read_rows(Path(work) / LOG) if isinstance(r.get("ts"), (int, float))]
    t_set = _settings_ts(rows)
    ev, pages, mono = [], None, None
    for r in rows:
        if r.get("ev") == "extract":
            pages = r.get("pages") or pages
            if t_set is None or r["ts"] < t_set:   # 設定のあとの取り出し直し（OCR で読み直すなど）は見直しの中
                ev.append((r["ts"], "start", "取り出し") if r.get("at") == "start" else (r["ts"], "end", None))
        if "mono" in r:
            mono = bool(r["mono"])
    if t_set is None:
        return ev, pages, mono
    ev.append((t_set, "start", "見直し"))
    builds = [r for r in rows if r.get("ev") == "build" and r["ts"] > t_set]
    t_build = builds[0]["ts"] if builds else None
    if not mono:
        cands = [builds[0].get("glossary")] if builds else _times(Path(work) / "glossary.md")
        ok = [t for t in cands if isinstance(t, (int, float)) and t > t_set and (t_build is None or t <= t_build)]
        if ok:
            ev.append((min(ok), "start", "訳"))
    if t_build is not None:
        ev.append((t_build, "start", "仕上げ"))
        fin = next((r["ts"] for r in rows if r.get("ev") == "done" and r["ts"] >= t_build), None)
        if fin is not None:
            ev.append((fin, "done", None))
    return ev, pages, mono


def per_page(done: dict, pages) -> dict:
    return {s: (m / pages if s in PER_PAGE else m) for s, m in done.items()}


def folder_record(work):
    """渡し終えた作業フォルダの ({段: 分}, ページ数, 渡した時刻)。まだ・記録が足りないなら None"""
    ev, pages, mono = info(work)
    fin = next((e[0] for e in ev if e[1] == "done"), None)
    if fin is None or not pages:
        return None
    done, running = durations(ev)
    if running or not done.get(BASE) or not done.get("仕上げ") or (mono is False and not done.get("訳")):
        return None   # 訳す論文で訳の始めが分からない（glossary.md が無い）ものは、見直しに訳が混ざるので使わない
    return done, pages, fin


def history(work) -> list:
    """同じ親フォルダ（作業フォルダの2つ上）の下の、ほかの渡し終えた作業フォルダの {段: 分（取り出し・訳は1ページあたり）}
    （渡した時刻の古い順）。出力フォルダは、そのまま（<親>/<論文>/W）か、資料のフォルダの中（<親>/<資料>/<論文>/W）にある"""
    work = Path(work).resolve()
    root = work.parent.parent
    rows, seen = [], {work}
    for pat in ("*/*/" + LOG, "*/*/*/" + LOG):
        if not root.is_dir():
            break
        for p in root.glob(pat):
            d = p.parent.resolve()
            if d in seen:
                continue
            seen.add(d)
            try:
                rec = folder_record(d)
            except Exception:
                rec = None
            if rec:
                done, pages, fin = rec
                rows.append((per_page(done, pages), fin))
    return [d for d, _ in sorted(rows, key=lambda x: x[1])]


def _making(ev) -> bool:
    """作る段のあいだ（設定を書いた〜渡す前の確認が ✘ 0 になる前）"""
    return any(e[1] == "start" and e[2] == BASE for e in ev) and not any(e[1] == "done" for e in ev)


def plan(work, now: float | None = None, hist=None):
    """[(段, 終わりの ts)]（動いている段から、渡すまで）。作る段のあいだでない・記録もこの回の終わった段も無いなら None"""
    now = time.time() if now is None else now
    ev, pages, mono = info(work)
    if not pages or not _making(ev):
        return None
    done, running = durations(ev)
    hist = history(work) if hist is None else hist
    rat = ratios(hist, BASE, DEFAULT_RATIOS)
    # 取り出しは合わせに使わない（スクリプトの時間で、OCR の有無で大きく変わる）
    u = unit({s: m for s, m in per_page(done, pages).items() if s != "取り出し"}, rat, hist, BASE)
    if not u:
        return None
    last = max(FLOW.index(e[2]) for e in ev if e[1] == "start")   # 始めの分からない段（用語集の無い訳）は、先の段が始まっていれば済んだとみなす
    todo = [s for s in FLOW[last + 1:] if not (s == "訳" and mono)]
    eff = {s: r * (pages if s in PER_PAGE else 1) for s, r in rat.items()}
    return forecast(now, running, todo, eff, u)


def times_text(pl, now: float) -> str:
    """[(段, 終わりの ts)] → 「〇〇の終わり HH:MM ごろ・渡せる HH:MM ごろ」（最後の段なら「〇〇の終わり＝渡せる HH:MM ごろ」）"""
    (stage, end_s), end_all = pl[0], pl[-1][1]
    if len(pl) == 1:
        return "%sの終わり＝渡せる %s ごろ" % (NAMES.get(stage, stage), clock(end_all, now))
    return "%sの終わり %s ごろ・渡せる %s ごろ" % (NAMES.get(stage, stage), clock(end_s, now), clock(end_all, now))


def suffix(work, now: float | None = None) -> str:
    """next_step.py の「次：」の行の終わりに足す目安（作る段のあいだだけ。ほかは ""）"""
    work = Path(work)
    if not (work / LOG).exists():
        return ""
    now = time.time() if now is None else now
    try:
        if not _making(info(work)[0]):
            return ""
        pl = plan(work, now)
    except Exception:
        return ""
    if not pl:
        return "（目安：渡し終えた記録がまだ無いので、%sが終わると、終わりの時刻の目安が出ます（記録は作業フォルダに残り、同じ置き場で次に作るときは最初から出ます）。%s）" % (NAMES[BASE], TELL)
    return "（目安：%s。%s）" % (times_text(pl, now), TELL)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    work = Path(argv[0]).resolve()
    hist = history(work)
    rat = ratios(hist, BASE, DEFAULT_RATIOS)
    ev, pages, mono = info(work)
    print("記録：渡し終えた作業フォルダ %d 個（直近 %d 個を使う）" % (len(hist), min(len(hist), RECENT)))
    print("比（見直しを1。取り出し・訳は1ページあたり）：" + "・".join(
        "%s %.2f%s" % (NAMES[s], rat[s], "/頁" if s in PER_PAGE else "") for s in FLOW))
    done, running = durations(ev)
    if pages:
        print("この論文：%d ページ%s" % (pages, "・訳さない" if mono else ""))
    if done:
        print("この作業フォルダで終わった段：" + "・".join("%s %.0f分" % (NAMES.get(s, s), m) for s, m in done.items()))
    pl = plan(work, hist=hist)
    print("目安：%s" % times_text(pl, time.time()) if pl else "目安：出せない（作る段のあいだでない・記録もこの回の終わった段も無い）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
