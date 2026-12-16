#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ライブ：まだ答えのないコメントが来るまで待ち、来たら中身を出して終わる。

使い方:
    python live_wait.py 作業フォルダ                 来るまで待つ（待つあいだは何も出さない）
    python live_wait.py 作業フォルダ --timeout 秒    その秒数待って来なければ「まだ来ていません」と出して、ふつうに終わる（0）。
                                                    秒の決め方は references/live.md「始める」の B（道具のコマンドの時間制限より短く）
    python live_wait.py 作業フォルダ --port 8765     live_server.py で --port を指定したとき
    python live_wait.py 作業フォルダ --off           ライブを終えるとき（AI が付いている印を消す）

回し方は道具で2通り（references/live.md「始める」。guide.py live 始める）:
    終わりの知らせが来る道具：バックグラウンドで走らせ、知らせが来るまで何もしない（待つあいだトークンを使わない）
    知らせが来ない道具：--timeout を付けて前景で走らせる。「まだ来ていません」と出たら、同じ命令をもう一度走らせる
        （1回の待ちは、道具のコマンドの時間制限より短くする）
出すものは comments_read.py と同じ（まだ答えていないコメントを、本文と並べて）。読むのは 作業フォルダ/comments/live.json。
順番も同じ：読む人のコメントがあれば全部（先に）、なければ AI の事前のコメントを1件だけ（livelib.pick）。
答えを書いたら（answers_add.py）、もう一度これを走らせて次を待つ。

終わりの番号:  0＝コメントが来た（または --timeout で時間切れ。「まだ来ていません」と出る）　2＝ライブのサーバーが動いていない
              3＝live.json か answers.json があるのに読めない（BAD_WAIT 秒読み直しても。空とみなして待ち続けない）
"""
import argparse
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import livelib  # noqa: E402

BAD_WAIT = 10.0      # 読めないファイルを読み直す長さ（秒）。同期や書きこみの途中なら、このあいだに読めるようになる


def alive(port, doc, work):
    """この作業フォルダのサーバーが動いているか（同じ論文の別の作業フォルダのサーバーは数えない）。
    同時に「待ち受けが動いている」と知らせる（ページが、届いたコメントにすぐ「回答中」と出せる）"""
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/live/hello?wait=1" % port, timeout=2) as r:
            h = json.loads(r.read().decode("utf-8"))
        return h.get("doc") == doc and Path(h.get("work", "")) == Path(work).resolve()
    except Exception:
        return False


def stat_key(p):
    try:
        s = p.stat()
        return (s.st_mtime_ns, s.st_size)
    except OSError:
        return None


def main():
    ap = argparse.ArgumentParser(description="ライブ：まだ答えのないコメントが来るまで待つ")
    ap.add_argument("work")
    ap.add_argument("--timeout", type=float, default=0, help="待つ長さ（秒）。0 は、来るまで")
    ap.add_argument("--port", type=int)
    ap.add_argument("--no-server", action="store_true", help="サーバーが動いているかを確かめない")
    ap.add_argument("--off", action="store_true", help="ライブを終える：AI が付いている印を消して終わる（待たない）")
    a = ap.parse_args()
    work = Path(a.work)
    if a.off:
        livelib.clear_working(work)
        print("ライブの印を消しました（このあとのコメントは「未回答」と出る）")
        return
    doc = livelib.doc_id(work)
    # ファイルで書ける形（ライブが立たないとき）：サーバーは無い。窓口（ダウンロードの専用フォルダ）のコメントを正本へ重ねて待つ
    import live_server
    html = live_server.find_html(work, doc)
    fmode = bool(html) and livelib.page_mode(html) == livelib.FILE_MODE
    if fmode:
        a.no_server = True
        livelib.dl_folder()     # HTML が選ぶ専用のフォルダ（--no-live で作ったはず。消されていても作り直す）
    port = a.port or livelib.default_port(work)
    lp = livelib.live_path(work)
    ap_ = work / "answers.json"
    server = 'python "%s" "%s" --detach' % (HERE / "live_server.py", a.work)
    if not a.no_server and not alive(port, doc, work):
        print("ライブのサーバーが動いていません。先に始める: %s" % server)
        sys.exit(2)

    t0 = time.monotonic()
    seen, todo, checked, bad_since = None, [], time.monotonic(), None
    pulled, told = 0.0, set()
    win = bool(html) and (fmode or not alive(port, doc, work))
    while True:
        # サーバーが動いていないとき（ファイルで書ける形・--no-server）は、ここで窓口と正本を合わせる（動いていれば、サーバーがする）
        if win and time.monotonic() - pulled > 2:
            pulled = time.monotonic()
            try:
                for m in live_server.sync_window(work, doc, html):
                    if m not in told:
                        print(m)
                        sys.stdout.flush()
                    if m == livelib.WINDOW_MISSING:
                        told.add(m)
            except livelib.Unreadable:      # 正本が読めない：下が言って止まる
                pass
        key = (stat_key(lp), stat_key(ap_))
        if key != seen:
            try:
                d = livelib.load_json(lp)
                answers = livelib.load_json(ap_, {})
                if not isinstance(answers, dict):
                    raise livelib.Unreadable("%s（{キー: 答え} の形ではない）" % ap_)
            except livelib.Unreadable as e:
                bad_since = bad_since or time.monotonic()
                if time.monotonic() - bad_since > BAD_WAIT:
                    print("読めないファイルがあります: %s\n直してから（同期の途中なら終わってから）、もう一度走らせる" % e)
                    sys.exit(3)
                time.sleep(0.5)
                continue
            seen, bad_since = key, None
            todo = livelib.pick(d.get("comments"), answers) if livelib.valid_export(d, doc) else []
            if todo:
                break
        if a.timeout and time.monotonic() - t0 > a.timeout:
            print("まだ来ていません（%d 秒のあいだ、新しいコメントはなし）。続けて待つなら、同じ命令をもう一度走らせる" % a.timeout)
            return
        if not a.no_server and time.monotonic() - checked > 10:
            checked = time.monotonic()
            if not alive(port, doc, work):
                print("ライブのサーバーが止まりました。もう一度始める: %s" % server)
                sys.exit(2)
        time.sleep(0.5)

    time.sleep(0.3)      # 続けて保存された分も入るよう、少しだけ待つ
    try:                 # ページに「回答中」と出す（拾ったコメントの控え。答えが付くと、ページの側で消える）
        livelib.write_working(work, todo)
    except OSError:
        pass
    print("ライブ：今回答えるコメント %d 件（%s。読む人のコメントが先、事前のコメントは1件ずつ）\n" % (len(todo), "・".join(todo)))
    sys.stdout.flush()
    r = subprocess.run([sys.executable, str(HERE / "comments_read.py"), str(work), "--file", str(lp)])
    print("\n答え方：図を描いて確かめてから、answers_add.json に文と図を一緒に書いて answers_add.py（すぐページに出る。guide.py live コメントが来るたび）")
    print("答えたら、もう一度 live_wait.py を走らせて、次を待つ（前と同じ回し方で）")
    sys.exit(r.returncode)


if __name__ == "__main__":
    main()
