#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ライブ用の小さなサーバー：HTML を開いたまま、コメントが作業フォルダに保存され、答えと図がページに出る。

使い方:
    python live_server.py 作業フォルダ                 止めるまで動き続ける（前景。バックグラウンドで走らせられる道具向け）
    python live_server.py 作業フォルダ --detach        自分を切り離して起動し、番地を出してすぐ戻る（どの道具でも使える）
    python live_server.py 作業フォルダ --stop          動いているライブを止める（--detach で始めたものも、前景のものも）
    python live_server.py 作業フォルダ --html X.html   出す HTML を指定する（既定は、作業フォルダの1つ上から、この論文の HTML を探す）
    python live_server.py 作業フォルダ --port 8765     ポートを指定する（既定は、論文ごとに決まった番号）

--detach の記録は 作業フォルダ/live_server.log（サーバーの出力）と live_server.json（プロセスの番号・ポート）。

読み手は、始まりに出る番地（http://localhost:ポート/）をブラウザで開く。ファイルで開いたページ（file://）は読むだけ（--no-live で作った形だけ、ダウンロードの中の専用フォルダを窓口にして書ける）。

すること（この PC の中だけ。外からはつながらない）:
    /                     HTML（build_html.py で作ったもの。開くたびに、いまのファイルを出す）
    /live/state           答え（answers.json）と図（ans/）のいまの状態。変わるまで最大 20 秒待って返す（ページは、これをくり返し呼ぶ）
    /live/comments        GET：保存してあるコメント ／ POST：ページのコメントを 作業フォルダ/comments/live.json に保存
                          （live.json があるのに読めないときは、どちらも 503。保存は上書きしない。
                          POST は ?base=ページが最後に読んだ・書いた版（cv）を添え、いまの版と違えば 409 で断る：
                          ページは読みこんで重ねてから送り直す。別のタブが先に保存した分を、上書きで消さない）
    どの求めも ?work=作業フォルダの印（ページの DOC.work）を添え、このサーバーのものと違えば断る（state は live 0・other 1、
    comments は 421）。同じ番地で前に動いていた、別の作業フォルダのライブのタブが、コメントを混ぜないように
    /live/ans/名前        答えの図（ans/名前.png・ans/名前.js）
    /live/jsfig.js        動かせる図の部品（assets/jsfig.js）
    /live/ping.png        ファイルで開いたページ（読むだけ）の問い合わせ：?work= の印がこのサーバーの作業フォルダの印なら小さな画像、
                          違えば 404。ページは画像を1枚読むだけで、このページのライブが動いているかを知り、動いていればライブの番地へ移る。
                          答えるのは「このページのサーバーか」だけ（コメント・作業フォルダの場所は返さない。印は乱数なので、ほかのサイトは当てられない）

答えは answers.json の1つだけ（ライブ用の別の置き場は作らない）。answers_add.py で足すと、ページに出る。
区切りで build_html.py を走らせると、ライブで足した分も HTML に入る。
コメント（まだ答えていない分も）は、保存が HTML_QUIET 秒とだえたら、HTML のコメントの欄（SEED）に入れる（止めるときも）。
ファイルで開いた読むだけのページが、コメントを全部出せるように（答えは build_html.py の作り直しで入る）。
"""
import argparse
import base64
import hashlib
import json
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, str(Path(__file__).resolve().parent))
import livelib  # noqa: E402

LIB = Path(__file__).resolve().parent.parent / "assets" / "jsfig.js"
MIME = {".png": "image/png", ".gif": "image/gif", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
        ".js": "text/javascript; charset=utf-8"}
WAIT_MAX = 20.0      # 状態が変わるのを待つ長さ（秒）
TICK = 0.25          # ファイルを見に行く間隔（秒）
# HTML にコメントを入れるのは、コメントの保存がこれだけとだえてから（秒）。書くたびに入れない：HTML は図を埋めこんだ数 MB の
# ファイルで、OneDrive などの同期は書き換えのたびに丸ごと送り直す。読みながら続けて書くあいだは待ち、ひと区切り（1分の静けさ）で
# 1回にまとめる。続けて書き続けても HTML_MAX 秒で1回は入れ、止めるときにも入れる（入れ残さない）
HTML_QUIET = 60.0
HTML_MAX = 600.0
SEED_HEAD = "const SEED="
PING_PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c63606060"
                         "60000000050001a5f645400000000049454e44ae426082")   # 1×1 の透明な画像
# 受けるコメントの大きさの上限。コメントの文は小さいが、動かせる図を囲んだ追加のコメントは、その図の絵
# （幅 960px の WebP。1枚 数十〜100 KB 程度）を持つので、数 MB では足りないことがある。数百枚分を上限にする
POST_MAX = 32 * 1024 * 1024
SOCK_TIMEOUT = 60    # 1つのつなぎで、読み書きが止まったまま待つ長さ（秒）。/live/state の待ち（20 秒）より長く


def png_size(path):
    try:
        with open(path, "rb") as f:
            head = f.read(24)
        if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
            return [int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")]
        if head[:6] in (b"GIF87a", b"GIF89a"):
            return [int.from_bytes(head[6:8], "little"), int.from_bytes(head[8:10], "little")]
    except OSError:
        pass
    return None


def stat_key(p):
    try:
        s = Path(p).stat()
        return (s.st_mtime_ns, s.st_size)
    except OSError:
        return None


class Live:
    """作業フォルダのいまの状態。ファイルの時刻と大きさが変わったときだけ読み直す"""

    def __init__(self, work, doc, html):
        self.work, self.doc, self.html = Path(work), doc, Path(html)
        self.ans_path = self.work / "answers.json"
        self.log_path = self.work / "answers_log.json"
        self.live_path = livelib.live_path(self.work)
        self.lock = threading.Lock()
        self._json = {}         # パス → (時刻と大きさ, 中身)
        self._snap = (None, None)
        self.wait_t = 0.0       # 待ち受け（live_wait.py）が最後に知らせてきた時刻
        self.bad = set()        # あるのに読めないファイルの名前（サーバーの出力と、ページの「ライブ」の行に出す）
        self.win_sig = None     # 窓口（ダウンロードの専用フォルダ）へ最後に写した状態の指紋
        self.outside = set()    # answers.json の図のうち、ans/ の外を指すもの（出さない。サーバーの出力に1回だけ）
        self.wid = livelib.work_id(self.work)
        self._hw = (None, None)  # 出している HTML の時刻と大きさ → その HTML に入っている作業フォルダの印
        self.page_t = (0.0, 0.0)  # HTML にまだ入れていないコメントの保存（最初の時刻, 最後の時刻）。(0, 0) なら無し
        self.page_lock = threading.Lock()
        self._own = (None, 0)    # このサーバーがコメントを入れたあとの HTML の時刻と大きさ → ページに伝える HTML の時刻（入れる前の）

    def html_wid(self):
        """出している HTML に入っている作業フォルダの印（DOC.work。前の版で作った HTML には無いので None）"""
        k = stat_key(self.html)
        if self._hw[0] != k:
            wid = None
            try:
                m = re.search(rb"const DOC=(\{.*?\});\s*$", self.html.read_bytes(), re.M)
                wid = (json.loads(m.group(1).decode("utf-8")).get("work") if m else None) or None
            except (OSError, ValueError, AttributeError):
                pass
            self._hw = (k, wid)
        return self._hw[1]

    def mine(self, q):
        """求めが、この作業フォルダのページからか（?work= の印で照らす）。印は、作業フォルダの live_id か、出している HTML に
        入っているもの（--html で渡した HTML など）。印の無い求め（前の版で作った HTML のページ）は、出している HTML にも
        印が無いときだけ受ける"""
        w = (q.get("work") or [None])[0]
        hw = self.html_wid()
        if w is None:
            return hw is None
        return w in (self.wid, hw)

    def attend(self):
        """AI がライブに付いているか：待ち受けが動いている、または、答えを書いている最中（控えの時刻が新しい）。
        付いているあいだに届いたコメントには、拾う前でも、ページが「回答中」「順番待ち」と出す"""
        now = time.time()
        if now - self.wait_t < livelib.WAIT_AGE:
            return True
        try:
            t = float((self._load(livelib.working_path(self.work)) or {}).get("t") or 0)
        except (TypeError, ValueError):
            t = 0.0
        return 0 < now - t < livelib.ATTEND_AGE

    def _bad(self, name, bad):
        """読めない・読めるようになったを、変わったときに1回だけ出す"""
        if bad and name not in self.bad:
            self.bad.add(name)
            print("！%s が読めません（壊れた・同期の途中）。空とはみなさず、前に読めた分を出しています%s"
                  % (name, "（読めるまで、ページのコメントの保存を断ります）" if name == livelib.LIVE_NAME else ""), flush=True)
        elif not bad and name in self.bad:
            self.bad.discard(name)
            print("%s が読めるようになりました" % name, flush=True)

    def _load(self, p):
        """JSON を読む（変わっていなければ前のもの）。あるのに読めなければ、前に読めたもの（なければ None）を使い、
        空とはみなさない（空にすると、ページの答えが消えて見える）"""
        k = stat_key(p)
        old = self._json.get(p)
        if old and old[0] == k:
            return old[1]
        if k is None:
            self._json[p] = (None, {})
            self._bad(p.name, False)
            return {}
        try:
            d = livelib.load_json(p)
        except livelib.Unreadable:
            d = None
        if not isinstance(d, dict):
            self._bad(p.name, True)
            d = old[1] if old else None
            self._json[p] = (k, d)          # 同じファイルを何度も読み直さない（変わったら、また読む）
            return d
        self._bad(p.name, False)
        self._json[p] = (k, d)
        return d

    def _files(self, answers):
        """答えの図の名前（"ans/名前.png"）。ans/ の外を指すものは入れない（ページに出さない。answers_add.py は取りこむときに断る）"""
        out = []
        for v in answers.values():
            if isinstance(v, dict):
                for f in (v.get("fig"), v.get("js")):
                    if not f or f in out:
                        continue
                    if livelib.ans_file(self.work, f) is None:
                        if f not in self.outside:
                            self.outside.add(f)
                            print("！answers.json の図 %s は ans/ の外を指すので出しません" % f, flush=True)
                        continue
                    out.append(f)
        return out

    def sig(self):
        """状態の指紋：答え・答えの記録・コメント・HTML・答えの図のどれかが変わると変わる"""
        with self.lock:
            answers = self._load(self.ans_path)
            parts = [stat_key(self.ans_path), stat_key(self.log_path), stat_key(self.live_path), stat_key(self.html),
                     stat_key(livelib.working_path(self.work)), self.attend(), sorted(self.bad)]
            parts += [(f, stat_key(self.work / f)) for f in self._files(answers or {})]
        return hashlib.md5(repr(parts).encode("utf-8")).hexdigest()[:16]

    def cv(self):
        k = stat_key(self.live_path)
        return "%d-%d" % k if k else ""

    def snapshot(self):
        sig = self.sig()
        with self.lock:
            if self._snap[0] == sig:
                return self._snap[1]
            answers = self._load(self.ans_path)          # None：読めない（ページは前の答えを出したまま）
            log = self._load(self.log_path) or {}
            files = {}
            for f in self._files(answers or {}):
                k = stat_key(self.work / f)
                if not k:
                    continue
                info = {"t": k[0] // 1000000}
                if not f.endswith(".js"):
                    wh = png_size(self.work / f)
                    if wh:
                        info["w"], info["h"] = wh
                files[f] = info
            # 前の作り直しのあとで足した・直した答え（ページの「今回の回答」に出す）
            fresh = [k for k, v in (answers or {}).items() if (log.get(k) or {}).get("fp") != livelib.ans_fp(v)]
            snap = {"live": 1, "doc": self.doc, "v": sig, "cv": self.cv(), "answers": answers, "files": files,
                    "fresh": fresh, "html": self.html_t(),
                    "attend": self.attend(), "unreadable": sorted(self.bad),
                    "working": livelib.read_working(self.work)}      # AI がいま答えを書いているコメント（ページに「回答中」と出す）
            self._snap = (sig, snap)
            return snap

    def _read_live(self):
        """保存してあるコメント（無ければ None）。あるのに読めなければ Unreadable（lock の中で呼ぶ）"""
        try:
            d = livelib.load_json(self.live_path)
        except livelib.Unreadable:
            self._bad(self.live_path.name, True)
            raise
        self._bad(self.live_path.name, False)
        return d

    def comments(self):
        """保存してあるコメント。あるのに読めなければ Unreadable（空として返すと、ページが自分の分で上書きする）。
        読み書きは lock の中で：2つのタブの保存と読み込みが同時に来ても、書きかけを読まない・混ぜない"""
        with self.lock:
            d = self._read_live()
        return d if livelib.valid_export(d, self.doc) else None

    def save_comments(self, d, base=None):
        """ページのコメントを保存する。今の live.json があるのに読めなければ Unreadable で、書かない
        （ページはそれを読みこめていないので、上書きすると、ページに無いコメントが消える。ページは 503 を受けて、
        読めるようになってから読みこんで重ねてから送り直す）。
        base（ページが最後に読んだ・書いた版）が、いまの版と違えば Stale で、書かない（そのあいだに別のタブが保存した。
        ページは 409 を受けて、読みこんで重ねてから送り直す）。base の無い保存（前の版のページ）は、今までどおり書く"""
        with self.lock:
            self._read_live()
            if base is not None and base != self.cv():
                raise Stale(self.cv())
            livelib.write_atomic(self.live_path, json.dumps(d, ensure_ascii=False, indent=1))
            now = time.time()
            self.page_t = (self.page_t[0] or now, now)
            return self.cv()

    def html_t(self):
        """ページに伝える HTML の時刻（作り直しの知らせ用）。このサーバーがコメントを入れただけの書き換えは、作り直しと数えない"""
        hk = stat_key(self.html)
        if not hk:
            return 0
        return self._own[1] if hk == self._own[0] else hk[0] // 1000000

    def write_page(self):
        """保存してあるコメント（live.json）を、HTML のコメントの欄（const SEED=…;）に入れる（seed_put）。ファイルで開いても全部見えるように。
        live.json が無い・読めない・HTML に欄が無ければ書かない（読めなければ False：あとでやり直す）"""
        with self.page_lock:
            try:
                d = self.comments()
            except livelib.Unreadable:
                return False
            if d is None:
                return True
            shown = self.html_t()
            r = seed_put(self.html, d)
            if r:
                self._own = (stat_key(self.html), shown)
            return r is not None

    def window_tick(self):
        """窓口（ダウンロードの専用フォルダ。ライブが立たなかった日に HTML が書いた所）と正本（作業フォルダ）を合わせる。
        始めと、page_writer が数秒おきに呼ぶ。窓口のコメント（<頭>.comments.json）を正本へ重ね（2つのタブと同じ決まり。鍵の中で、
        ページの保存と混ぜない）、正本・答えが変わったら、窓口のフォルダがあれば <頭>.answers.json を書き直す（無ければ何もしない）"""
        wid = livelib.work_id(self.work)
        try:
            with self.lock:
                got = livelib.window_comments(wid, lambda d: livelib.valid_export(d, self.doc) and d.get("work") == wid)
                if got and livelib.merge_store(self.work, got[2], lambda d: livelib.valid_export(d, self.doc), ans_top(self.work)):
                    now = time.time()
                    self.page_t = (self.page_t[0] or now, now)      # HTML の写しも、少し間を置いて書き直す
                    print("窓口の %s を、正本に重ねた" % got[1].name, flush=True)
            sig = self.sig()
            if sig != self.win_sig and livelib.push_window(livelib.dl_base(self.html), window_payload(self.work, self.doc, self.html)):
                self.win_sig = sig
        except (livelib.Unreadable, OSError):       # 読めない・書けない：次の回にもう一度
            pass

    def flush_page(self, force=False):
        """コメントの保存がとだえて HTML_QUIET 秒（か、最初から HTML_MAX 秒）たったら、HTML に入れる。force なら今すぐ（止めるとき）"""
        t0, t1 = self.page_t
        now = time.time()
        if not t1 or not (force or now - t1 >= HTML_QUIET or now - t0 >= HTML_MAX):
            return
        self.page_t = (0.0, 0.0)
        if not self.write_page():
            self.page_t = (t0, now)       # 読めなかった：あとでもう一度


def seed_put(html, d):
    """コメント d（live.json の中身）を、HTML のコメントの欄（const SEED=…;）に入れる。同じなら書かない。書き換えは原子的。
    書いたら True・同じ・欄が無ければ False・HTML が読めなければ None"""
    try:
        t = Path(html).read_text(encoding="utf-8")
    except OSError:
        return None
    i = t.find("\n" + SEED_HEAD)
    if i < 0:
        return False
    i += 1 + len(SEED_HEAD)
    try:
        _, j = json.JSONDecoder().raw_decode(t, i)
    except ValueError:
        return False
    seed = [{k: v for k, v in c.items() if k not in ("page", "lost")} for c in d.get("comments") or [] if isinstance(c, dict) and c.get("id")]
    new = json.dumps(seed, ensure_ascii=False).replace("</", "<\\/")
    if t[i:j] == new:
        return False
    livelib.write_atomic(html, t[:i] + new + t[j:])
    return True


def ans_top(work):
    """答えの欄の番号の上限（ページの ANS_MAXN と同じ：answers.json のキー "#3" の番号のいちばん大きいもの）。重ねるときの番号の下限"""
    a = livelib.read_json(Path(work) / "answers.json", {})
    return max([int(m.group(1)) for k in (a if isinstance(a, dict) else {}) for m in [re.match(r"^#(\d+)", k)] if m] or [0])


def window_payload(work, doc, html):
    """窓口の answers ファイルの中身：答え（answers.json）・この HTML を作ったあとに描いた答えの図（data URL・動かせる図はスクリプトの文）・
    正本のコメントの写しと消した印・作業フォルダの印。ページは、ライブの /live/state と同じように答えを出す"""
    work = Path(work)
    answers = livelib.load_json(work / "answers.json", {})
    answers = answers if isinstance(answers, dict) else {}
    lv = livelib.load_json(livelib.live_path(work), {})
    lv = lv if livelib.valid_export(lv, doc) else {}
    try:
        built = json.loads(livelib.DOC_RE.search(Path(html).read_text(encoding="utf-8")).group(1).replace("<\\/", "</")).get("built") or 0
    except (OSError, AttributeError, ValueError):
        built = 0
    figs, js = {}, False
    for v in answers.values():
        for f in ((v.get("fig"), v.get("js")) if isinstance(v, dict) else ()):
            p = livelib.ans_file(work, f) if f else None
            k = stat_key(p) if p else None
            if not k or f in figs or k[0] // 1000000000 < built:
                continue
            t = k[0] // 1000000
            if f.endswith(".js"):
                figs[f] = {"t": t, "js": p.read_text(encoding="utf-8")}
                js = True
                continue
            mime = {".png": "image/png", ".svg": "image/svg+xml", ".gif": "image/gif", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}.get(p.suffix.lower(), "application/octet-stream")
            figs[f] = {"t": t, "data": "data:%s;base64,%s" % (mime, base64.b64encode(p.read_bytes()).decode("ascii"))}
            wh = png_size(p)
            if wh:
                figs[f]["w"], figs[f]["h"] = wh
    out = {"format": "paper-window", "doc": doc, "work": livelib.work_id(work), "answers": answers, "figs": figs,
           "comments": lv.get("comments") or [], "deleted": lv.get("deleted") or []}
    if js:
        out["jsfig"] = LIB.read_text(encoding="utf-8")
    return out


def sync_window(work, doc, html, pull=True):
    """窓口（ダウンロードの専用フォルダ）と正本（作業フォルダ）を合わせる。サーバーが動いていないとき（live_wait.py・answers_add.py・
    comments_read.py）に呼ぶ（動いているときは、サーバーが同じことを自分の鍵の中でする）。
    pull：窓口のコメントを正本へ重ね、変わったら HTML のコメントの欄も書き直す（HTML の写しを最新に。OneDrive でほかの所から開いても見える）。
    そのあと、窓口のフォルダがあれば <頭>.answers.json を書き直す。知らせの文の list を返す（無いフォルダを言うのは、ファイルで書ける形のときだけ）"""
    msgs = []
    wid = livelib.work_id(work)
    if pull:
        got = livelib.window_comments(wid, lambda d: livelib.valid_export(d, doc) and d.get("work") == wid)
        if got and livelib.merge_store(work, got[2], lambda d: livelib.valid_export(d, doc), ans_top(work)):
            msgs.append("窓口の %s を、正本（%s）に重ねた" % (got[1].name, livelib.live_path(work)))
            if html:
                seed_put(html, livelib.load_json(livelib.live_path(work), {}))
    if html and livelib.push_window(livelib.dl_base(html), window_payload(work, doc, html)) is None and livelib.page_mode(html) == livelib.FILE_MODE:
        msgs.append(livelib.WINDOW_MISSING)
    return msgs


class Stale(Exception):
    """ページが送ってきた版（base）が、いまの live.json の版と違う"""


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "paper-live"
    timeout = SOCK_TIMEOUT      # 送りかけで止まったつなぎを、いつまでも抱えない

    def log_message(self, *a):      # 1件ごとの記録は出さない（待つあいだ、何も書かない）
        pass

    def reply(self, code, body=b"", ctype="application/json; charset=utf-8", cache="no-store"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def local(self):
        """この PC の、このサーバーあての求めだけを受ける（ほかのサイトのページからの求めは断る）"""
        if (self.headers.get("Host") or "").lower() not in self.server.hosts:
            return False
        o = self.headers.get("Origin")
        return o is None or o.lower() in self.server.origins

    def do_GET(self):
        live = self.server.live
        if not self.local():
            return self.reply(403, {"error": "local only"})
        u = urlparse(self.path)
        q = parse_qs(u.query)
        path = unquote(u.path)
        if path in ("/", "/index.html") or (path.endswith(".html") and "/" not in path[1:]):
            try:
                return self.reply(200, live.html.read_bytes(), "text/html; charset=utf-8")
            except OSError as e:
                return self.reply(404, "HTML が読めません: %s（%s）" % (live.html, e), "text/plain; charset=utf-8")
        if path == "/live/hello":
            if q.get("wait"):       # 待ち受けからの知らせ（AI が付いている）
                live.wait_t = time.time()
            return self.reply(200, {"live": 1, "doc": live.doc, "work": str(live.work.resolve()), "pid": os.getpid()})
        if path == "/live/state":
            if (q.get("doc") or [live.doc])[0] != live.doc:
                return self.reply(200, {"live": 0, "doc": live.doc})
            if not live.mine(q):        # 同じ論文の、別の作業フォルダのページ（言語違い・写し）
                return self.reply(200, {"live": 0, "doc": live.doc, "other": 1})
            have = (q.get("v") or [""])[0]
            try:
                wait = min(WAIT_MAX, max(0.0, float((q.get("wait") or ["0"])[0])))
            except ValueError:
                wait = 0.0
            end = time.monotonic() + wait
            while have and live.sig() == have and time.monotonic() < end:
                time.sleep(TICK)
            if have and live.sig() == have:
                return self.reply(200, {"live": 1, "doc": live.doc, "v": have, "same": 1})
            return self.reply(200, live.snapshot())
        if path == "/live/comments":
            if not live.mine(q):
                return self.reply(421, {"error": "別の作業フォルダのページです", "other": 1})
            try:
                return self.reply(200, {"cv": live.cv(), "data": live.comments()})
            except livelib.Unreadable:
                return self.reply(503, {"error": "%s が読めません" % livelib.LIVE_NAME})
        if path == "/live/ping.png":    # ファイルで開いたページの問い合わせ：このページのサーバーか、だけを答える
            w = (q.get("work") or [""])[0]
            if livelib.ID_RE.fullmatch(w) and w in (live.wid, live.html_wid()):
                return self.reply(200, PING_PNG, "image/png")
            return self.reply(404, b"", "text/plain; charset=utf-8")
        if path == "/live/jsfig.js":
            return self.reply(200, LIB.read_bytes(), MIME[".js"])
        if path.startswith("/live/ans/"):
            name = path[len("/live/ans/"):]
            # ans/ の直下の図だけ。リンクは、たどった先が ans/ の中のときだけ（livelib.ans_file）
            p = None if (not name or "/" in name or "\\" in name or name.startswith(".")) \
                else livelib.ans_file(live.work, "ans/" + name)
            if p is None or p.suffix.lower() not in MIME or not p.is_file():
                return self.reply(404, {"error": "not found"})
            # 番地に ?v=時刻 が付くので、同じ番地の中身は変わらない（ブラウザに覚えさせてよい）
            return self.reply(200, p.read_bytes(), MIME[p.suffix.lower()],
                              "public, max-age=31536000, immutable" if q.get("v") else "no-store")
        if path == "/favicon.ico":
            return self.reply(204)
        return self.reply(404, {"error": "not found"})

    do_HEAD = do_GET

    def do_POST(self):
        live = self.server.live
        if not self.local() or self.headers.get("Origin") is None:
            return self.reply(403, {"error": "local only"})
        u = urlparse(self.path)
        if u.path != "/live/comments":
            return self.reply(404, {"error": "not found"})
        q = parse_qs(u.query, keep_blank_values=True)
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            return self.reply(415, {"error": "json only"})
        try:
            n = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            n = 0
        if n <= 0 or n > POST_MAX:
            self.close_connection = True        # 本文を読まずに断るので、このつなぎは使い回さない
            return self.reply(413, {"error": "size", "max": POST_MAX})
        try:
            d = json.loads(self.rfile.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return self.reply(400, {"error": "json"})
        if not livelib.valid_export(d, live.doc):
            return self.reply(400, {"error": "この論文（%s）のコメントではありません" % live.doc})
        if not live.mine(q):
            return self.reply(421, {"error": "別の作業フォルダのページです（上書きしていません）", "other": 1})
        try:
            cv = live.save_comments(d, (q.get("base") or [None])[0])
        except Stale as e:
            return self.reply(409, {"error": "別のタブが先に保存しました（上書きしていません）", "cv": e.args[0]})
        except livelib.Unreadable:
            return self.reply(503, {"error": "%s が読めません（上書きしていません）" % livelib.LIVE_NAME})
        except OSError as e:
            return self.reply(500, {"error": "保存できませんでした: %s" % e})
        return self.reply(200, {"ok": 1, "cv": cv, "n": len(d["comments"])})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False      # Windows では、同じポートに2つ目が黙って付いてしまうので、使い回さない

    def handle_error(self, request, client_address):
        e = sys.exc_info()[1]
        if isinstance(e, (ConnectionError, TimeoutError, OSError)):     # ページを閉じた・読み込み直した
            return
        super().handle_error(request, client_address)


class Server6(Server):
    address_family = socket.AF_INET6


def find_html(work, doc, other=False):
    """作業フォルダの1つ上（出力フォルダ）から、この論文の HTML を探す（いちばん新しいもの）。
    この作業フォルダの印（DOC.work）の入った HTML を先に。無ければ、印の無い HTML（前の版で作った物）か、
    隣の作業フォルダの物でない印の HTML（印のファイルを消したあとで作った作業フォルダの、前の HTML など）。
    隣の作業フォルダの印の HTML（同じ論文を別の言語で頼んだ物）は選ばない。other=True なら、その選ばなかった HTML を返す（知らせる用）"""
    work = Path(work).resolve()
    mark = ("const DOC=" + json.dumps({"id": doc}, ensure_ascii=False)[:-1]).encode("utf-8")
    wid = livelib.work_id(work)
    near = set()                    # 隣の作業フォルダ（paper.json のあるフォルダ）の印
    try:
        near = {livelib.work_id(d, make=False) for d in work.parent.iterdir() if d.is_dir() and d != work and (d / "paper.json").exists()} - {None}
    except OSError:
        pass
    own, rest, others = [], [], []
    for p in work.parent.glob("*.html"):
        try:
            b = p.read_bytes()
        except OSError:
            continue
        if mark not in b:
            continue
        m = re.search(rb'const DOC=\{[^\n]*?"work": "([0-9a-f]+)"', b)
        w = m.group(1).decode() if m else None
        (own if w == wid else others if w in near else rest).append(p)
    hits = others if other else (own or rest)
    return max(hits, key=lambda p: p.stat().st_mtime) if hits else None


def hello(port):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/live/hello" % port, timeout=1.5) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


LOG_NAME = "live_server.log"      # --detach で始めたサーバーの出力（回ごとに足していく）
LOG_MAX = 1024 * 1024             # 記録がこれより大きくなったら、次に始めるときに消して始めから
RUN_NAME = "live_server.json"     # --detach で始めたサーバーの番号とポート（--stop が読む）


def same_live(h, doc, work):
    return bool(h and h.get("live") and h.get("doc") == doc and Path(h.get("work", "")) == Path(work).resolve())


def detach(a, work, doc, port):
    """自分を切り離して起動し、番地が答えるまで待って戻る。親（エージェントのコマンド）が終わっても動き続ける"""
    url = "http://localhost:%d/" % port
    h = hello(port)
    if same_live(h, doc, work):
        print("すでに動いています: %s" % url)
        return 0
    if h and h.get("live"):
        print("ポート %d は、別のライブ（%s・%s）が使っています。--port で別の番号を指定する。" % (port, h.get("doc"), h.get("work")))
        return 1
    log = work / LOG_NAME
    cmd = [sys.executable, str(Path(__file__).resolve()), str(work.resolve()), "--port", str(port)]
    if a.html:
        cmd += ["--html", str(Path(a.html).resolve())]
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    kw = dict(stdin=subprocess.DEVNULL, stderr=subprocess.STDOUT, env=env, close_fds=True, cwd=str(work.resolve()))
    # 記録は前の回の分に足していく（前のサーバーが落ちた理由を、作り直しで消さない）。大きくなりすぎたら始めから
    try:
        start = log.stat().st_size
    except OSError:
        start = 0
    if start > LOG_MAX:
        log.unlink()
        start = 0
    with open(log, "ab") as out:
        out.write(("\n---- %s 始める\n" % time.strftime("%Y-%m-%d %H:%M:%S")).encode("utf-8"))
        out.flush()
        start = out.tell()
        if os.name == "nt":
            flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            try:        # 道具がコマンドをジョブにまとめて、終わりにまとめて止めるときも残るように
                p = subprocess.Popen(cmd, stdout=out, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, **kw)
            except OSError:
                p = subprocess.Popen(cmd, stdout=out, creationflags=flags, **kw)
        else:
            p = subprocess.Popen(cmd, stdout=out, start_new_session=True, **kw)
    t0 = time.monotonic()
    while time.monotonic() - t0 < 30:
        if p.poll() is not None:
            break
        if same_live(hello(port), doc, work):
            break
        time.sleep(0.3)
    text = ""
    for _ in range(25):         # 始まりの出力（番地・コメントの数）が書かれるのを少し待つ（この回の分だけ読む）
        try:
            with open(log, "rb") as f:
                f.seek(start)
                text = f.read().decode("utf-8", errors="replace")
        except OSError:
            text = ""
        if "ライブを始めました" in text or p.poll() is not None:
            break
        time.sleep(0.2)
    if p.poll() is not None or not same_live(hello(port), doc, work):
        print(text.strip())
        print("ライブを始められませんでした（記録: %s）" % log)
        if p.poll() is None:
            p.kill()
        return 1
    livelib.write_atomic(work / RUN_NAME, json.dumps({"pid": p.pid, "port": port, "url": url}, ensure_ascii=False))
    print(text.strip())
    print("  切り離して動いています（プロセス %d・記録 %s）。止める: python \"%s\" \"%s\" --stop"
          % (p.pid, log, Path(__file__).resolve(), a.work))
    return 0


def no_live(a, work, doc):
    """ライブが立たないとき：HTML を「ファイルで開いても書ける形」にする。サーバーは立てない。
    窓口＝ダウンロードの中の専用のフォルダ（livelib.dl_folder。ここで作る）。HTML はそこへコメントを決まった名前で保存し（Chrome・Edge は
    最初の保存でフォルダを選ばせて、以後は自動で上書き。Firefox・Safari は「書き出し」）、スクリプトが書く答えのファイルを数秒おきに読む。
    正本は作業フォルダの comments/live.json。live_wait.py が、中身の印がこの作業フォルダのものだけを正本へ重ねる"""
    html = Path(a.html) if a.html else find_html(work, doc)
    if not html or not html.exists():
        sys.exit("この論文（%s）の、この作業フォルダの HTML が見つかりません。先に build_html.py で作るか、--html で場所を指定する。" % doc)
    if '"mode": ' not in html.read_text(encoding="utf-8", errors="replace"):
        sys.exit("%s は、ファイルで書ける形に対応する前の build_html.py で作った HTML。build_html.py で作り直してから、もう一度" % html.name)
    wid = livelib.work_id(work)
    changed = livelib.set_page_mode(html, livelib.FILE_MODE)
    print(("HTML を、ファイルで開いても書ける形にした" if changed else "HTML は、もうファイルで書ける形") + ": %s" % html)
    base = livelib.dl_base(html)
    print("  窓口（いま作った専用のフォルダ。この PC の中だけ）: %s" % livelib.dl_folder())
    print("    HTML が書く: %s.comments.json（最初にコメントを保存したとき、HTML が案内を出してこのフォルダを選ばせる。"
          "Firefox・Safari は「書き出し」でダウンロードの直下へ）" % base)
    print("    スクリプトが書く: %s.answers.json（答えと正本のコメントの写し。HTML が数秒おきに読む）" % base)
    for m in sync_window(work, doc, html):
        print("  " + m)
    print('  待つ: python "%s" "%s"（窓口のコメントを正本へ重ねて、今回答えるコメントを出す。答えは answers_add.py で入れると、開いた HTML に出る）'
          % (Path(__file__).with_name("live_wait.py"), Path(a.work).as_posix()))
    return 0


def flush_on_stop(a, work, doc):
    """止めたあと、保存してあるコメントを HTML に入れる（サーバーは止めるときにも入れるが、Windows では止め方がプロセスを
    じかに終わらせるので、サーバーの後始末が走らない。ここで同じ関数を使って入れる）"""
    html = Path(a.html) if a.html else find_html(work, doc)
    if not html or not html.exists():
        return
    try:
        Live(work, doc, html).write_page()
    except Exception as e:      # 入れられなくても、止めるのは済んでいる。次にライブを始めたとき・build_html.py で入る
        print("！HTML にコメントを入れられなかった: %s（次にライブを始めたときに入る）" % e)


def stop(a, work, doc):
    """動いているライブを止める。番地に聞いて、この作業フォルダのサーバーだと確かめてから止める"""
    ports = [a.port] if a.port else []
    rec = livelib.read_json(work / RUN_NAME, {}) or {}
    if isinstance(rec, dict) and rec.get("port"):
        ports.append(int(rec["port"]))
    ports.append(livelib.default_port(work))
    for port in dict.fromkeys(ports):
        h = hello(port)
        if not same_live(h, doc, work):
            continue
        pid = int(h["pid"])
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError as e:
            print("止められませんでした（プロセス %d: %s）" % (pid, e))
            return 1
        t0 = time.monotonic()
        while time.monotonic() - t0 < 10 and hello(port):
            time.sleep(0.2)
        try:
            (work / RUN_NAME).unlink()
        except OSError:
            pass
        print("ライブを止めました（http://localhost:%d/・プロセス %d）" % (port, pid))
        flush_on_stop(a, work, doc)
        return 0
    print("この作業フォルダのライブは動いていません")
    return 0


def main():
    ap = argparse.ArgumentParser(description="ライブ用のサーバー（HTML を開いたまま、コメントの保存と答えの表示）")
    ap.add_argument("work")
    ap.add_argument("--html", help="出す HTML（既定は、作業フォルダの1つ上から探す）")
    ap.add_argument("--port", type=int, help="ポート（既定は、論文ごとに決まった番号）")
    ap.add_argument("--detach", action="store_true", help="自分を切り離して起動し、番地を出してすぐ戻る")
    ap.add_argument("--stop", action="store_true", help="動いているライブを止める")
    ap.add_argument("--no-live", action="store_true",
                    help="ライブが立たないとき：サーバーは立てず、HTML を「ファイルで開いても書ける形」にする（ライブを始めると元に戻る）")
    a = ap.parse_args()
    work = Path(a.work)
    if not (work / "paper.json").exists():
        sys.exit("作業フォルダに paper.json がありません: %s" % work)
    doc = livelib.doc_id(work)
    if a.stop:
        sys.exit(stop(a, work, doc))
    if a.no_live:
        sys.exit(no_live(a, work, doc))
    port = a.port or livelib.default_port(work)
    if a.detach:
        sys.exit(detach(a, work, doc, port))
    url = "http://localhost:%d/" % port
    h = hello(port)
    if h and h.get("live"):
        if h.get("doc") == doc and Path(h.get("work", "")) == work.resolve():
            print("すでに動いています: %s" % url)
            return
        sys.exit("ポート %d は、別のライブ（%s・%s）が使っています。--port で別の番号を指定する。" % (port, h.get("doc"), h.get("work")))
    html = Path(a.html) if a.html else find_html(work, doc)
    if not html or not html.exists():
        other = None if a.html else find_html(work, doc, other=True)
        sys.exit("この論文（%s）の、この作業フォルダの HTML が見つかりません。先に build_html.py で作るか、--html で場所を指定する。%s"
                 % (doc, "（隣の作業フォルダ（同じ論文の別の言語など）の HTML ならある：%s。そちらは使わない）" % other.name if other else ""))

    if livelib.page_mode(html) == livelib.FILE_MODE and livelib.set_page_mode(html, ""):
        print("HTML を、ふつうの形（ライブで書き、ファイルで開くと読むだけ）に戻した: %s" % html.name)

    # はじめてのとき：いちばん新しい書き出しを、ライブのコメントの出発点にする
    lp = livelib.live_path(work)
    newest, d, bad = livelib.newest_export(work, doc)
    for p in bad:
        print("！読めない書き出し: %s（壊れた・同期の途中。ライブの出発点にも比べにも使っていない）" % p.name)
    if not lp.exists() and d:
        livelib.write_atomic(lp, json.dumps(d, ensure_ascii=False, indent=1))
        print("コメントの出発点: %s（%d 件）を %s に写した" % (newest.name, len(d["comments"]), lp.name))
    elif lp.exists() and newest and newest != lp:
        print("！%s より新しい書き出しがあります（%s）。ライブのページには入っていません。要るなら、ページの「読み込み」で足す。"
              % (lp.name, newest.name))

    live = Live(work, doc, html)
    try:
        srv = Server(("127.0.0.1", port), Handler)
    except OSError as e:
        sys.exit("ポート %d が使えません（%s）。--port で別の番号を指定する。" % (port, e))
    servers = [srv]
    try:
        servers.append(Server6(("::1", port), Handler))      # localhost が IPv6 に向くブラウザのため
    except OSError:
        pass
    names = ["localhost:%d" % port, "127.0.0.1:%d" % port, "[::1]:%d" % port]
    for s in servers:
        s.live = live
        s.hosts = set(names)
        s.origins = {"http://" + n for n in names}
    for s in servers[1:]:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    halt = threading.Event()
    now = time.time()
    live.page_t = (now - HTML_MAX, now - HTML_QUIET)     # 始めに1回、live.json と HTML を合わせる（同じなら書かない）

    live.window_tick()      # 始めに1回、窓口のコメントを正本へ重ねる

    def page_writer():
        while not halt.wait(2.0):
            live.window_tick()
            live.flush_page()
    threading.Thread(target=page_writer, daemon=True).start()

    try:
        cs = (live.comments() or {}).get("comments") or []
    except livelib.Unreadable as e:     # 0 件とは数えない（読めないことを言う。ページの保存は、直るまで断る）
        cs = None
        unread = e
    print("ライブを始めました: %s" % url)
    print("  作業フォルダ: %s" % work.resolve())
    print("  HTML: %s" % html)
    if cs is None:
        print("  ！読めないファイル: %s（空とはみなさない。同期の途中なら終わるのを待ち、壊れていれば前の版に戻す）" % unread)
    else:
        todo = livelib.todo_keys(cs, live.snapshot()["answers"] or {})
        print("  コメント %d 件・まだ答えのないもの %d 件%s" % (len(cs), len(todo), "（%s）" % "・".join(todo[:12]) if todo else ""))
    wait = 'python "%s" "%s"' % (Path(__file__).with_name("live_wait.py"), a.work)
    print("  待つ: %s（終わりの知らせが来る道具）" % wait)
    print("        %s --timeout <秒>（知らせが来ない道具。秒は guide.py live 始める（B）。「まだ来ていません」と出たら、同じ命令をもう一度）" % wait)
    sys.stdout.flush()

    def on_term(*_):      # --stop（SIGTERM）で止められたとき
        raise KeyboardInterrupt
    try:
        signal.signal(signal.SIGTERM, on_term)
    except (ValueError, OSError):
        pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("止めました")
    finally:
        halt.set()
        live.flush_page(force=True)      # 入れ残さない
        for s in servers[1:]:       # 別のスレッドで動いている IPv6 の側は、止めてから閉じる
            s.shutdown()
        for s in servers:
            s.server_close()


if __name__ == "__main__":
    main()
