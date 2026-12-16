"""見本（examples/gw150914）を、クローンしたその場でライブで試す。

    python tools/try_sample.py            # 見本を一時のフォルダに写して、ライブで開く（ブラウザが開く）。止めるのは Ctrl+C
    python tools/try_sample.py --no-open  # ブラウザを開かない（アドレスだけ出す。テスト用）

リポジトリの見本は書き換えない：ライブはコメントを作業フォルダの comments/live.json に保存し、HTML にもコメントと答えを
入れるので、見本をそのまま出すとクローンが「変更あり」になる。だから、OS の一時フォルダに写してから、その写しを出す。
写しは止めたあとも残る（場所を出す。消してかまわない）。AI はつながっていないので、書いたコメントに答えは付かない。
"""
from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import webbrowser
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "gw150914"
SCRIPTS = ROOT / "skills" / "paper-live-diagram" / "scripts"
# 写さない物：ライブの記録（前に見本の場所でライブを動かしたときの残り）と、PDF から作り直せる大きな物
SKIP = ("live_server.log", "live_server.json", "live_working.json", "pages", "pages_hi", "*.pdf")


def free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def pick_port(work: Path) -> int:
    """作業フォルダごとに決まったポート（ライブと同じ計算。ブラウザが覚えた表示の設定がそのまま使える）。ふさがっていれば空きを探す"""
    sys.path.insert(0, str(SCRIPTS))
    import livelib
    p0 = livelib.default_port(work)
    for p in [p0] + [livelib.PORT0 + (p0 - livelib.PORT0 + i) % livelib.PORTS for i in range(1, livelib.PORTS)]:
        if free(p):
            return p
    sys.exit("8700〜8899 のポートが全部ふさがっています")


def main() -> int:
    ap = argparse.ArgumentParser(description="見本を一時のフォルダに写して、ライブで開く（Ctrl+C で止める）")
    ap.add_argument("--no-open", action="store_true", help="ブラウザを開かない（アドレスだけ出す）")
    a = ap.parse_args()

    dst = Path(tempfile.mkdtemp(prefix="paper-live-diagram-sample-")) / SAMPLE.name
    shutil.copytree(SAMPLE, dst, ignore=shutil.ignore_patterns(*SKIP))
    work = dst / "_paper_work"
    port = pick_port(work)
    url = "http://localhost:%d/" % port
    log = dst / "live_server.log"
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    # サーバーの出力（AI 向けの案内）は画面に出さず、写しの中の記録へ
    with open(log, "wb") as out:
        p = subprocess.Popen([sys.executable, str(SCRIPTS / "live_server.py"), str(work), "--port", str(port)],
                             stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, cwd=str(dst))
    t0 = time.monotonic()
    while time.monotonic() - t0 < 30:
        if p.poll() is not None:
            break
        try:
            with urllib.request.urlopen(url + "live/hello", timeout=1.5):
                break
        except Exception:
            time.sleep(0.3)
    if p.poll() is not None:
        print(log.read_text(encoding="utf-8", errors="replace").strip())
        print("見本のライブを始められませんでした（記録: %s）" % log)
        return 1

    print("見本（重力波の初観測の論文）を、一時のフォルダに写してライブで開きました。")
    print("  アドレス: %s（Chrome か Edge で開く）" % url)
    print("  止める: この画面で Ctrl+C")
    print("  写し: %s（リポジトリの見本は書き換えません。AI はつながっていないので、書いたコメントに答えは付きません）" % dst)
    sys.stdout.flush()
    if not a.no_open:
        webbrowser.open(url)
    try:
        return p.wait()
    except KeyboardInterrupt:
        try:
            p.wait(timeout=10)      # Ctrl+C はサーバーにも届く。止まりきる（HTML に入れ残さない）のを待つ
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            p.kill()
        print("止めました。")
        return 0


if __name__ == "__main__":
    sys.exit(main())
