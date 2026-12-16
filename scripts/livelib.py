#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""いくつかのスクリプトが使う定義（論文の ID・訳すブロックの種類・答えの指紋・JSON の読み方・書き出しの探し方）と、
ライブ（HTML を開いたまま、コメントが保存され、答えが返る流れ）の小さな部品。同じ定義をほかのスクリプトに写さない。

置き場所の約束は次のとおり。

    作業フォルダ/comments/live.json   ライブのページが自動で保存するコメント（形は「書き出し」と同じ）
    作業フォルダ/answers.json         答え（ライブでも、ふだんの流れでも、ここ1つ。二重に持たない）
    作業フォルダ/ans/                 答えの図（名前.png・名前.js）
    作業フォルダ/comments/<ID>_ai_precomments.json   AI の事前のコメント（precomments.py。形は「書き出し」と同じ）
"""
import hashlib
import json
import os
import re
import secrets
import sys
import threading
import time
import zlib
from pathlib import Path

LIVE_NAME = "live.json"
TRANSLATE = ("h2", "h3", "p", "abstract", "caption")     # 訳すブロックの種類（ref・small・eq などは訳さない）


def doc_id(work):
    """論文の ID（HTML・書き出し・ライブのポートが使う。meta.short、なければ PDF の名前から）"""
    data = json.loads((Path(work) / "paper.json").read_text(encoding="utf-8"))
    return (data.get("meta") or {}).get("short") or re.sub(r"[^\w.-]+", "_", Path(data.get("pdf", "paper")).stem)


def page_key(work):
    """ページの鍵：論文の ID に、依頼の言語（日本語のほか）を足したもの。ブラウザのコメントの保存の鍵と、既定のポートに使う。
    同じ論文を日本語と英語で頼んだ2つの作業フォルダは、ID が同じなので、ID だけで分けると、ブラウザの保存とポートを分け合い、
    片方のページのコメントがもう片方の live.json に混ざった。日本語の依頼は ID のまま（前の版の保存とポートを変えない）"""
    import lang
    doc = doc_id(work)
    try:
        req = lang.plan(work)["request"]
    except ValueError:          # settings.json が読めない：日本語の依頼として扱う（next_step.py と同じ。そちらが読めないと出す）
        req = lang.DEFAULT_REQUEST
    return doc if req == lang.DEFAULT_REQUEST else "%s.%s" % (doc, req)


ID_NAME = "live_id"
ID_RE = re.compile(r"[0-9a-f]{16}")


def work_id(work, make=True):
    """作業フォルダの印：作業フォルダの live_id に置いた乱数（はじめて要るときに1回だけ作る。make=False なら、無ければ None）。
    場所からは作らない（HTML は公開されうる。場所にはユーザー名や所属が入り、場所から作った値は、場所の候補を当てれば確かめられる）。
    build_html.py がページに入れ（DOC.work）、ページがライブのサーバーに送り、サーバーが自分の作業フォルダの印と照らす。
    違うページ（同じ番地で前に動いていた、別の作業フォルダのライブのタブ）からの保存・読み出しは断る。ライブのページのブラウザの
    保存の鍵にも入れる。作業フォルダを丸ごと写すと、印も一緒に写る（写した HTML もそのまま使える）"""
    p = Path(work) / ID_NAME
    for _ in range(2):
        try:
            v = p.read_text(encoding="ascii").strip()
            if ID_RE.fullmatch(v):
                return v
        except (OSError, UnicodeDecodeError):
            pass
        if not make or not Path(work).is_dir():
            return None
        try:
            with open(p, "x", encoding="ascii", newline="\n") as f:    # 2つが同時に作っても、先に作ったほうの印になる
                f.write(secrets.token_hex(8) + "\n")
        except FileExistsError:
            continue
        except OSError:
            return None
    try:
        v = p.read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return v if ID_RE.fullmatch(v) else None


PORT0, PORTS = 8700, 200
SKILL = "paper-live-diagram"
DL_SUB = SKILL + "-comments"
DL_RE = re.compile(r"^" + re.escape(DL_SUB) + r"_.+_([0-9a-f]{8})\.(comments|answers)(?: ?\(\d+\))?\.json$")   # 「(1)」は、ブラウザが同じ名前を避けて付ける
DL_BAD = re.compile(r'[\\/:*?"<>|\s]+')       # ページが保存する専用のフォルダ（ダウンロードの中。ダウンロード全体の許可を出させないため）


def downloads_dir():
    """OS の既定のダウンロードのフォルダ（Windows は既知フォルダの API。取れなければ ~/Downloads）。
    環境変数 LIVE_DOWNLOADS があればそこ（テストが、使い手のダウンロードに触らないため）"""
    if os.environ.get("LIVE_DOWNLOADS"):
        return Path(os.environ["LIVE_DOWNLOADS"])
    if sys.platform == "win32":
        try:
            import ctypes
            import uuid
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("d1", wintypes.DWORD), ("d2", wintypes.WORD), ("d3", wintypes.WORD), ("d4", ctypes.c_ubyte * 8)]
            g = uuid.UUID("374DE290-123F-4565-9164-39C4925E467B")       # FOLDERID_Downloads
            guid = GUID(g.fields[0], g.fields[1], g.fields[2], (ctypes.c_ubyte * 8)(*g.bytes[8:]))
            out = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)) == 0:
                try:
                    return Path(out.value)
                finally:
                    ctypes.windll.ole32.CoTaskMemFree(out)
        except Exception:   # noqa: BLE001
            pass
    return Path.home() / "Downloads"


def dl_folder(make=True):
    """窓口：ライブが立たないときにページとやりとりする専用のフォルダ <ダウンロード>/<スキル名>-comments（AI が先に作っておく）。
    ダウンロード全体ではなくここを選ばせる：ファイルで開いたページは、ブラウザの中で保存の置き場（IndexedDB・許可）を分け合う
    （Chromium・Chrome・Edge で確かめた）ので、全体の許可を残すと、あとで開いた別のローカルの HTML がダウンロードの中を読み書きできうる。
    この PC の中だけ（OneDrive などでは同期されない）。正本は置き場で、ここは窓口"""
    d = downloads_dir() / DL_SUB
    if make:
        d.mkdir(parents=True, exist_ok=True)
    return d


def make_dl_base(doc, wid):
    """窓口のファイルの決まった名前の頭：<DL_SUB>_<論文の名前（短く・ファイル名に使える字に）>_<作業フォルダの印の頭8桁>。
    HTML が書くのは <頭>.comments.json、スクリプトが書くのは <頭>.answers.json。build_html.py が HTML に入れる（DOC.dl）"""
    return "%s_%s_%s" % (DL_SUB, DL_BAD.sub("_", doc or "")[:24] or "paper", (wid or "0")[:8])


def dl_base(html):
    """HTML に入っている決まった名前の頭（DOC.dl）。無ければ DOC の id と work から作る"""
    try:
        d = json.loads(DOC_RE.search(Path(html).read_text(encoding="utf-8")).group(1).replace("<\\/", "</"))
    except (OSError, AttributeError, ValueError):
        d = {}
    return d.get("dl") or make_dl_base(d.get("id"), d.get("work"))


def _wrote(x):
    return x.get("updated") or x.get("created") or ""


def _merge_rs(a, b, dele):
    out = [dict(r) for r in (a or []) if isinstance(r, dict) and r.get("id") not in dele]
    for r in b or []:
        if not isinstance(r, dict) or r.get("id") in dele:
            continue
        j = next((i for i, x in enumerate(out) if x.get("id") == r.get("id")), -1)
        if j >= 0:
            if _wrote(r) > _wrote(out[j]):
                k = dict(r)
                if "n" in out[j]:
                    k["n"] = out[j]["n"]
                else:
                    k.pop("n", None)
                out[j] = k
            continue
        k = dict(r)
        if any(x.get("n") == k.get("n") for x in out):
            k["n"] = max([x.get("n") or 0 for x in out], default=0) + 1
        out.append(k)
    return out


def merge_comments(a, b, dele, top0=0):
    """コメントを重ねる。ページの mergeC・mergeRs（2つのタブの決まり）と同じ：id の和・同じ id はあとで直した方
    （updated・created）・消した印 dele の id は戻さない。a の番号を残し、b にだけあって番号がぶつかる分は、続きの番号にする。
    top0：番号の下限（論文のページでは、答えの欄の番号）。テストが、ページの関数と同じ答えになることを確かめる"""
    out, by = [], {}
    for c in a or []:
        if not isinstance(c, dict) or c.get("id") in dele:
            continue
        k = {x: v for x, v in c.items() if x != "lost"}
        if isinstance(k.get("replies"), list):
            k["replies"] = _merge_rs(k["replies"], [], dele)
        out.append(k)
        by[k.get("id")] = k
    top = max([c.get("n") or 0 for c in out] + [top0])
    for c in b or []:
        if not isinstance(c, dict) or c.get("id") in dele:
            continue
        k = {x: v for x, v in c.items() if x != "lost"}
        o = by.get(c.get("id"))
        if o is None:
            if any(x.get("n") == k.get("n") for x in out):
                top += 1
                k["n"] = top
            else:
                top = max(top, k.get("n") or 0)
            if isinstance(k.get("replies"), list):
                k["replies"] = _merge_rs(k["replies"], [], dele)
            out.append(k)
            by[k.get("id")] = k
            continue
        rs = _merge_rs(o.get("replies"), k.get("replies"), dele) \
            if isinstance(o.get("replies"), list) or isinstance(k.get("replies"), list) else None
        if _wrote(k) > _wrote(o):
            n, had = o.get("n"), "n" in o
            o.clear()
            o.update(k)
            if had:
                o["n"] = n
        if rs is not None:
            o["replies"] = rs
        else:
            o.pop("replies", None)
    return out


def window_comments(wid, ok, dl=None):
    """窓口のコメント：ページが書いたコメントのファイル（専用のフォルダ。Firefox・Safari の「書き出し」はダウンロードの直下に落ちるので、
    直下はこの名前の形のファイルだけ開く）のうち、中身の印が wid で ok(中身) のもの、いちばん新しい (時刻, パス, 中身)。無ければ None。
    ほかのファイルには触らない"""
    if not wid or not ID_RE.fullmatch(wid):
        return None
    dl = Path(dl) if dl else downloads_dir()
    best = None
    for d in (dl / DL_SUB, dl):
        try:
            names = [p for p in d.iterdir() if (m := DL_RE.match(p.name)) and m.group(1) == wid[:8] and m.group(2) == "comments"]
        except OSError:
            continue
        for p in names:
            try:
                t = p.stat().st_mtime
                data = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):       # 書きかけ・別の物：飛ばす（次に見るときに読む）
                continue
            if ok(data) and (best is None or t > best[0]):
                best = (t, p, data)
    return best


def merge_store(work, data, ok, top0=0):
    """窓口のコメント data を正本（live.json）に重ねる（merge_comments：2つのタブと同じ決まり。消した印は両方の和）。
    変われば書いて True。live.json があるのに読めなければ Unreadable（書かない）"""
    lp = live_path(work)
    cur = load_json(lp, None)
    cur = cur if ok(cur) else None
    old = (cur or {}).get("comments") or []
    dele0 = {x for x in (cur or {}).get("deleted") or [] if isinstance(x, str)}
    dele = dele0 | {x for x in data.get("deleted") or [] if isinstance(x, str)}
    merged = merge_comments(old, data.get("comments"), dele, top0)
    if cur is not None and merged == old and dele == dele0:
        return False
    out = dict(cur) if cur is not None else {k: v for k, v in data.items() if k not in ("comments", "deleted")}
    out["comments"] = merged
    if dele:
        out["deleted"] = sorted(dele)
    else:
        out.pop("deleted", None)
    write_atomic(lp, json.dumps(out, ensure_ascii=False, indent=1))
    return True


def push_window(base, payload, dl=None):
    """正本 → 窓口：答えと正本のコメントの写しを、窓口の <base>.answers.json に書く（スクリプトだけが書くファイル。ページが書くのは
    <base>.comments.json：書く者ごとに分け、消し合わない）。同じなら書かない。書いた・同じなら True、窓口のフォルダが無ければ None"""
    d = (Path(dl) if dl else downloads_dir()) / DL_SUB
    if not d.is_dir():
        return None
    p = d / f"{base}.answers.json"
    text = json.dumps(payload, ensure_ascii=False)
    try:
        if p.read_text(encoding="utf-8") == text:
            return True
    except OSError:
        pass
    write_atomic(p, text)
    return True


WINDOW_MISSING = (f"！窓口のフォルダ（ダウンロードの {DL_SUB}）が無いので、答えをページへ写せませんでした。"
                  "正本（置き場）と HTML には入っています（ページを開き直すと見える）。"
                  "live_server.py --no-live をもう一度走らせると、フォルダを作り直します")


FILE_MODE = "file"
DOC_RE = re.compile(r"^const DOC=(\{.*?\});[ \t]*$", re.M)


def page_mode(html):
    """HTML の形：FILE_MODE（ファイルで書ける形。ライブが立たないとき）か ""（ふつう：ライブで書き、ファイルで開くと読むだけ）"""
    try:
        m = DOC_RE.search(Path(html).read_text(encoding="utf-8", errors="replace"))
        return (json.loads(m.group(1).replace("<\\/", "</")).get("mode") or "") if m else ""
    except (OSError, ValueError):
        return ""


def set_page_mode(html, mode):
    """HTML の形を切り替える（DOC の mode だけを書き換える。原子的）。変えたら True。DOC の無い HTML・同じなら False"""
    t = Path(html).read_text(encoding="utf-8")
    m = DOC_RE.search(t)
    if not m:
        return False
    d = json.loads(m.group(1).replace("<\\/", "</"))
    if (d.get("mode") or "") == mode:
        return False
    d["mode"] = mode
    write_atomic(html, t[:m.start(1)] + json.dumps(d, ensure_ascii=False).replace("</", "<\\/") + t[m.end(1):])
    return True


def html_work_id(html):
    """HTML に入っている作業フォルダの印（DOC.work。印の無い前の版の HTML・読めなければ None）"""
    try:
        m = re.search(rb'const DOC=\{[^\n]*?"work": "([0-9a-f]+)"', Path(html).read_bytes())
    except OSError:
        return None
    return m.group(1).decode() if m else None


def default_port(work, html=None):
    """作業フォルダごとに決まったポート（8700〜8899）：作業フォルダの印（HTML に入っている印、無ければ live_id）の頭8桁から。
    ファイルで開いたページも同じ計算（template.html の livePort）で、このページのサーバーの番地を知り、動いていればライブへ移る。
    毎回同じ番地なので、ブラウザが覚えた表示の設定がそのまま使える。200 の番号なので、別の論文と重なることはある
    （重なれば、あとから始めたほうが --port で別の番号にするよう言う）。印が作れなければ、ページの鍵から"""
    wid = (html_work_id(html) if html is not None else None) or work_id(work)
    if wid and ID_RE.fullmatch(wid):
        return PORT0 + int(wid[:8], 16) % PORTS
    return PORT0 + zlib.crc32(page_key(work).encode("utf-8")) % PORTS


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


def touch_working(work, max_age=7200, done=()):
    """ライブの最中なら、控えの時刻を今にする（答えを取りこんだ＝AI がまだ付いている）。ライブでなければ何もしない。
    done（いま答えを取りこんだキー）は控えから外す（答えたコメントを「いま答えている」と残さない）"""
    t = working_time(work)
    if t and time.time() - t < max_age:
        write_working(work, [k for k in read_working(work) if k not in set(done)])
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
    # 一時の名前は、プロセスとスレッドごとに別にする（ライブのサーバーは、2つのタブからの保存を別のスレッドで同時に受けうる。
    # 同じ名前だと、片方の書きかけを、もう片方が置きかえてしまう）
    tmp = path.with_name(path.name + ".tmp%d-%d" % (os.getpid(), threading.get_ident()))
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


AI_EXPORT = "%s_ai_precomments.json"     # 事前のコメント（precomments.py が書く。形は「書き出し」と同じ）


def ai_export_path(work, doc):
    return Path(work) / "comments" / (AI_EXPORT % doc)


def is_ai(c):
    """AI が事前に入れたコメントか（precomments.py が "by": "ai" を付ける。追加のコメントは、いつも読む人の物）"""
    return isinstance(c, dict) and c.get("by") == "ai"


def todo_split(comments, answers):
    """まだ答えのないキーを、読む人の物と、AI の事前のコメントに分ける → (読む人, AI)。
    AI の分は根の問いを先に、あとは番号の順（葉の答えが根の答えを引けるように）"""
    user, ai = [], []
    for c in comments or []:
        if not (answers.get(c.get("id")) or answers.get("#%s" % c.get("n"))):
            (ai if is_ai(c) else user).append(c)
        for r in c.get("replies") or []:
            if not (answers.get(r.get("id")) or answers.get("#%s-%s" % (c.get("n"), r.get("n")))):
                user.append({"n": "%s-%s" % (c.get("n"), r.get("n"))})
    ai.sort(key=lambda c: (not c.get("root"), int(c.get("n") or 0)))
    return ["#%s" % c.get("n") for c in user], ["#%s" % c.get("n") for c in ai]


def pick(comments, answers):
    """次に答えるキー：読む人のコメントがあれば、それを全部（先に）。なければ AI の事前のコメントを1件だけ
    （1件ずつ取りこむと、そのあいだに届いた読む人のコメントが、次の回で先に拾われる）"""
    user, ai = todo_split(comments, answers)
    return user if user else ai[:1]


def ans_fp(val):
    """答え1件の指紋（answers_log.json の fp。build_html.py が記録し、live_server.py が「今回の回答」を選ぶ）"""
    return hashlib.md5(json.dumps(val, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:12]


ANS_DIR = "ans"
ANS_EXT = (".png", ".gif", ".jpg", ".jpeg", ".webp", ".js")


def ans_file(work, rel):
    """答えの図（answers.json の fig・js。"ans/名前.png" の形）の、作業フォルダの ans/ の中の本当のパス。
    ans/ の外を指す（../・絶対パス・ans/ の外へのリンク）か、図でない種類なら None。
    答えの図は ans/ に置く約束：answers_add.py が取りこむときに確かめ、build_html.py（HTML に埋めこむ）と
    live_server.py（ページに出す）はこれを通して読む。通さないと、作業フォルダの外のファイルが HTML に入る・ライブで出る"""
    if not isinstance(rel, str) or not rel.strip():
        return None
    try:
        base = (Path(work) / ANS_DIR).resolve()
        p = (Path(work) / rel).resolve()          # リンクは、たどった先で比べる
        p.relative_to(base)
    except (OSError, ValueError, RuntimeError):
        return None
    return p if p.suffix.lower() in ANS_EXT else None


SKILL_FILE = "skill_path.txt"     # 作業フォルダに書くスキルの場所（assets/ans_figs_start.py の SKILL_FILE と同じ名前）


def note_skill(work):
    """作業フォルダに、いま使っているスキルのフォルダ（SKILL.md のある所）を書く。書きかえたら True。
    作業フォルダがスキルの外（一時フォルダ・別のドライブ）にあっても、W/ans_figs.py（assets/ans_figs_start.py の写し）が
    これを読んでスキルを見つける。next_step.py が走るたびに今の場所に合わせる（同期で別の PC に移っても、その PC の場所になる）"""
    work = Path(work)
    if not work.is_dir():
        return False
    p, here = work / SKILL_FILE, str(Path(__file__).resolve().parent.parent)
    try:
        if p.exists() and p.read_text(encoding="utf-8").strip() == here:
            return False
        p.write_text(here + "\n", encoding="utf-8")
        return True
    except OSError:
        return False


def place_ans_figs(work):
    """作業フォルダに、答えの図のスクリプト W/ans_figs.py が無ければ、ひな形（assets/ans_figs_start.py）を写して置く。置いたら True。
    あれば触らない（描いた図の関数が入っている）。前は、写すのが手順書の1行（figures.md）だけで、読まずに答え始めた担当には
    ans_figs.py が無く、略図を描けずに動かせる図だけを作った（英語の作業フォルダ）。next_step.py が走るたびに確かめる"""
    work = Path(work)
    dst = work / "ans_figs.py"
    if not work.is_dir() or dst.exists():
        return False
    src = Path(__file__).resolve().parent.parent / "assets" / "ans_figs_start.py"
    try:
        dst.write_bytes(src.read_bytes())
        return True
    except OSError:
        return False


def unchecked_js(answers):
    """まだ jsfig_check.py で確かめていない動かせる図（js はあるが、止まった図 fig がない答え）→ [(キー, js)]"""
    return [(k, v["js"]) for k, v in answers.items() if isinstance(v, dict) and v.get("js") and not v.get("fig")]
