#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""いくつかのスクリプトが使う定義（論文の ID・訳すブロックの種類・答えの指紋・JSON の読み方・書き出しの探し方）と、
ライブ（HTML を開いたまま、コメントが保存され、答えが返る流れ）の小さな部品。同じ定義をほかのスクリプトに写さない。

置き場所の約束は次のとおり。

    作業フォルダ/comments/live.json   ライブのページが自動で保存するコメント（形は「書き出し」と同じ）
    作業フォルダ/answers.json         答え（ライブでも、ふだんの流れでも、ここ1つ。二重に持たない）
    作業フォルダ/ans/                 答えの図（名前.png・名前.js）
"""
import hashlib
import json
import os
import re
import time
import zlib
from pathlib import Path

LIVE_NAME = "live.json"
TRANSLATE = ("h2", "h3", "p", "abstract", "caption")     # 訳すブロックの種類（ref・small・eq などは訳さない）


def doc_id(work):
    """論文の ID（HTML・書き出し・ライブのポートが使う。meta.short、なければ PDF の名前から）"""
    data = json.loads((Path(work) / "paper.json").read_text(encoding="utf-8"))
    return (data.get("meta") or {}).get("short") or re.sub(r"[^\w.-]+", "_", Path(data.get("pdf", "paper")).stem)


def default_port(doc):
    """論文ごとに決まったポート（8700〜8899）。毎回同じ番地になるので、ブラウザが覚えた表示の設定がそのまま使える"""
    return 8700 + zlib.crc32(doc.encode("utf-8")) % 200


def live_path(work):
    return Path(work) / "comments" / LIVE_NAME


WORK_NAME = "live_working.json"


def working_path(work):
    """AI がいま答えを書いているコメントの控え（作業フォルダの直下。comments/ には置かない：書き出しと混ざらないように）"""
    return Path(work) / WORK_NAME


def read_working(work, max_age=3600):
    """いま答えを書いているコメントのキー（"#12"・"#12-1"）。古い控え（1時間より前）は、ないものとする"""
    d = read_json(working_path(work), {}) or {}
    if not isinstance(d, dict) or time.time() - float(d.get("t") or 0) > max_age:
        return []
    return [k for k in d.get("keys") or [] if isinstance(k, str)]


def write_working(work, keys):
    write_atomic(working_path(work), json.dumps({"keys": list(keys), "t": time.time()}, ensure_ascii=False))


ATTEND_AGE = 1800     # 控えの時刻がこれより新しければ、AI がライブに付いている（答えを書いている最中）とみなす
WAIT_AGE = 45         # 待ち受け（live_wait.py）の知らせがこれより新しければ、付いているとみなす


def working_time(work):
    d = read_json(working_path(work), {}) or {}
    try:
        return float(d.get("t") or 0) if isinstance(d, dict) else 0.0
    except (TypeError, ValueError):
        return 0.0


def touch_working(work, max_age=7200):
    """ライブの最中なら、控えの時刻を今にする（答えを取りこんだ＝AI がまだ付いている）。ライブでなければ何もしない"""
    t = working_time(work)
    if t and time.time() - t < max_age:
        write_working(work, read_working(work))
        return True
    return False


def clear_working(work):
    """ライブを終えるとき：AI が付いている印を消す（このあとのコメントは「未回答」と出る）"""
    write_atomic(working_path(work), json.dumps({"keys": [], "t": 0}, ensure_ascii=False))


class Unreadable(Exception):
    """ファイルはあるのに、JSON として読めない（壊れた・書きかけ・同期中のまま）"""


def load_json(path, missing=None):
    """JSON を読む。ファイルが無ければ missing。あるのに読めなければ、少し待って読み直し、それでも駄目なら Unreadable。
    「無い」と「読めない」を分ける：読めないファイルを空とみなして上書きすると、中身が消える"""
    path = Path(path)
    err = None
    for i in range(6):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return missing
        except (ValueError, OSError) as e:
            err = e
            time.sleep(0.05 * (i + 1))
    raise Unreadable("%s（%s）" % (path, err))


def read_json(path, default=None):
    """読めなくても困らないファイル（AI が付いている印・サーバーの記録）だけに使う：無い・読めないときは default"""
    try:
        return load_json(path, default)
    except Unreadable:
        return default


def write_atomic(path, text):
    """別の名前で書いてから置きかえる（読む側が、書きかけのファイルを見ないように）。
    OneDrive などがつかんでいて置きかえられないときは、少し待ってやり直す"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp%d" % os.getpid())
    tmp.write_text(text, encoding="utf-8")
    for i in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.05 * (i + 1))
    path.write_text(text, encoding="utf-8")      # 最後の手：じかに書く
    try:
        tmp.unlink()
    except OSError:
        pass


def valid_export(d, doc):
    return isinstance(d, dict) and d.get("format") == "paper-comments" and d.get("doc") == doc \
        and isinstance(d.get("comments"), list)


def newest_export(work, doc):
    """comments/ の中の、この論文のいちばん新しい書き出し（live.json も数える）→ (パス, 中身, 読めないファイル)。
    読めないファイルは飛ばさずに返す（呼ぶ側が知らせる。それが最新の書き出しかもしれない）"""
    files = sorted((Path(work) / "comments").glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    bad = []
    for p in files:
        try:
            d = load_json(p)
        except Unreadable:
            bad.append(p)
            continue
        if valid_export(d, doc):
            return p, d, bad
    return None, None, bad


def todo_keys(comments, answers):
    """まだ答えのないコメント・追加のコメントのキー（"#12"・"#12-1"）"""
    out = []
    for c in comments or []:
        if not (answers.get(c.get("id")) or answers.get("#%s" % c.get("n"))):
            out.append("#%s" % c.get("n"))
        for r in c.get("replies") or []:
            key = "#%s-%s" % (c.get("n"), r.get("n"))
            if not (answers.get(r.get("id")) or answers.get(key)):
                out.append(key)
    return out


def ans_fp(val):
    """答え1件の指紋（answers_log.json の fp。build_html.py が記録し、live_server.py が「今回の回答」を選ぶ）"""
    return hashlib.md5(json.dumps(val, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:12]


def unchecked_js(answers):
    """まだ jsfig_check.py で確かめていない動かせる図（js はあるが、止まった図 fig がない答え）→ [(キー, js)]"""
    return [(k, v["js"]) for k, v in answers.items() if isinstance(v, dict) and v.get("js") and not v.get("fig")]
