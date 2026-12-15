# -*- coding: utf-8 -*-
"""外から入るもので、ページやサーバーが思わぬことをしないか（攻撃の形をテストで固定する）。

- コメントの id・場所・番号に HTML を入れても、ページで要素にならない（読み込んだファイル・live.json・最初のコメント）
- answers.json の図が ans/ の外（../ やリンク）を指しても、HTML に埋めこまない・ライブで出さない・取りこまない
- 大きすぎる保存は断る。2つのタブの保存が同時に来ても、live.json が壊れない
"""
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.error
from pathlib import Path

import pytest

from conftest import ASSETS, SCRIPTS, SHORT, export, run, write_json
from test_live import get, post, server  # noqa: F401  （server は fixture）

BAD_ID = 'x" data-pwn="1'
BAD_BLOCK = 'b001"><i class="pwned">'


def first_p(work):
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    return next(b["id"] for b in data["blocks"] if b["type"] == "p")


def crafted(work):
    p = first_p(work)
    return export([
        {"id": "cok1", "n": 1, "block": p, "kind": "block", "comment": "ふつうのコメント"},
        {"id": BAD_ID, "n": 2, "block": p, "kind": "block", "comment": "id に属性"},
        {"id": "c3", "n": 3, "block": BAD_BLOCK, "kind": "block", "comment": "場所に要素"},
        {"id": "c4", "n": '<b class="pwned">', "block": p, "kind": "block", "comment": "番号に要素"},
        {"id": "c5", "n": 5, "block": p, "kind": "block", "comment": "追加のコメントの id",
         "replies": [{"id": '"><i class="pwned">', "n": 1, "comment": "x"}]},
    ])


# ---------------------------------------------------------------- ページ（template.html）

@pytest.mark.skipif(not shutil.which("node"), reason="node がない")
def test_comment_shape_check_in_template(tmp_path):
    """コメントの形の確かめ（okC。読み込み・live.json・このブラウザの保存・最初のコメントが通る1つの定義）"""
    t = (ASSETS / "template.html").read_text(encoding="utf-8")
    a, b = t.index("  const ID_RE="), t.index("  function cleanC(")
    js = tmp_path / "ok.js"
    js.write_text("const C=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8')).comments;"
                  + t[a:b] + "\nconsole.log(JSON.stringify(C.map(okC)));", encoding="utf-8")
    data = tmp_path / "c.json"
    data.write_text(json.dumps(crafted_plain()), encoding="utf-8")
    r = subprocess.run(["node", str(js), str(data)], capture_output=True, timeout=60)
    assert json.loads(r.stdout.decode("utf-8")) == [True, False, False, False, False, True, True], r.stderr


def crafted_plain():
    d = export([
        {"id": "cok1", "n": 1, "block": "b003", "kind": "block", "comment": "ok"},
        {"id": BAD_ID, "n": 2, "block": "b003"},
        {"id": "c3", "n": 3, "block": BAD_BLOCK},
        {"id": "c4", "n": "4", "block": "b003"},
        {"id": "c5", "n": 5, "block": "b003", "replies": [{"id": '"><i>', "n": 1}]},
        {"id": "ai-H1", "n": 6, "block": "b012a", "lang": "tr", "replies": [{"id": "c7x", "n": 1}]},
        {"id": "f-fig1.2:x", "n": 7, "block": "f-fig1"},
    ])
    return d


def browsers():
    sys.path.insert(0, str(SCRIPTS))
    import jsfig_check
    return jsfig_check.find_browsers()


@pytest.mark.skipif(not browsers(), reason="Edge も Chrome も見つからない")
def test_crafted_comments_do_not_become_elements(copy_built, tmp_path):
    """細工したコメント（id・場所・番号に HTML）を入れた HTML を、画面なしのブラウザで開く：要素にも属性にもならず、ふつうのコメントは出る"""
    work, out = copy_built["work"], copy_built["out"]
    write_json(tmp_path / "c.json", crafted(work))
    page = out / "crafted.html"
    run("build_html.py", work, page, "--comments", tmp_path / "c.json")
    dom = ""
    for k, exe in enumerate(browsers()):
        prof = tempfile.mkdtemp(prefix="pld_sec_")
        try:
            r = subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-first-run", "--user-data-dir=" + prof,
                                "--virtual-time-budget=3000", "--dump-dom", page.as_uri()], capture_output=True, timeout=120)
            dom = r.stdout.decode("utf-8", "replace")
        except Exception:
            dom = ""
        finally:
            shutil.rmtree(prof, ignore_errors=True)
        if 'id="list-items"' in dom:
            break
    if 'id="list-items"' not in dom:
        pytest.skip("ブラウザから DOM が返らなかった")
    body = re.sub(r"<script\b.*?</script>", "", dom, flags=re.S)     # 埋めこんだ JSON（SEED）の中の文字は数えない
    items = body[body.index('id="list-items"'):]
    assert 'data-id="cok1"' in items and "ふつうのコメント" in items
    assert 'class="pwned"' not in body and "data-pwn" not in body, re.findall(r".{80}(?:pwned|data-pwn).{40}", body)
    assert "形の合わないコメント 4 件" in dom          # 黙って捨てず、何件入れなかったかを出す


# ---------------------------------------------------------------- 答えの図は ans/ の中だけ

def outside_files(work):
    (work / "ans").mkdir(exist_ok=True)
    (work / "secret.png").write_bytes(b"\x89PNG\r\n\x1a\nSECRET-IN-WORK")
    (work.parent / "outside.png").write_bytes(b"\x89PNG\r\n\x1a\nSECRET-OUTSIDE")
    return {"#1": {"text": "答え。", "fig": "secret.png", "alt": "図"},
            "#2": {"text": "答え。", "fig": "../outside.png", "alt": "図"},
            "#3": {"text": "答え。", "fig": "ans/../../outside.png", "alt": "図"}}


def test_answers_add_rejects_figures_outside_ans(copy_built):
    work = copy_built["work"]
    write_json(work / "answers_add.json", outside_files(work))
    r = run("answers_add.py", work, "--dry", check=False)
    assert r.returncode != 0
    assert len(re.findall(r"fig は作業フォルダの ans/ の中の図にする", r.out)) == 3, r.out


def test_build_html_does_not_embed_files_outside_ans(copy_built):
    work = copy_built["work"]
    write_json(work / "answers.json", outside_files(work))
    page = copy_built["out"] / "x.html"
    r = run("build_html.py", work, page)
    assert r.out.count("ans/ の外を指すので入れません") == 3, r.out
    text = page.read_text(encoding="utf-8")
    import base64
    for secret in (b"SECRET-IN-WORK", b"SECRET-OUTSIDE"):
        assert base64.b64encode(b"\x89PNG\r\n\x1a\n" + secret).decode()[:20] not in text


def test_live_does_not_serve_files_outside_ans(server):  # noqa: F811
    port, work = server["port"], server["work"]
    write_json(work / "answers.json", outside_files(work))
    st = get(port, "/live/state?doc=%s" % SHORT)
    assert st["files"] == {}, st["files"]
    for path in ("/live/ans/..%2Fsecret.png", "/live/ans/%2E%2E%5Csecret.png", "/live/ans/.hidden.png"):
        with pytest.raises(urllib.error.HTTPError) as e:
            get(port, path)
        assert e.value.code == 404


def test_live_does_not_follow_links_out_of_ans(server):  # noqa: F811
    port, work = server["port"], server["work"]
    (work / "ans").mkdir(exist_ok=True)
    (work / "secret.png").write_bytes(b"\x89PNG\r\n\x1a\nSECRET")
    try:
        os.symlink(work / "secret.png", work / "ans" / "link.png")
    except (OSError, NotImplementedError):
        pytest.skip("この PC では、リンクを作れない（Windows の開発者モードか管理者が要る）")
    with pytest.raises(urllib.error.HTTPError) as e:
        get(port, "/live/ans/link.png")
    assert e.value.code == 404


# ---------------------------------------------------------------- 保存の大きさ・同時の保存

def test_live_rejects_too_large_post(server):  # noqa: F811
    """上限より大きい保存は、本文を読まずに断る（全部をメモリに読まない）"""
    sys.path.insert(0, str(SCRIPTS))
    import live_server
    port = server["port"]
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.putrequest("POST", "/live/comments")
    c.putheader("Host", "127.0.0.1:%d" % port)
    c.putheader("Origin", "http://127.0.0.1:%d" % port)
    c.putheader("Content-Type", "application/json")
    c.putheader("Content-Length", str(live_server.POST_MAX + 1))
    c.endheaders()
    r = c.getresponse()
    assert r.status == 413
    c.close()
    assert not (server["work"] / "comments" / "live.json").exists()


def test_concurrent_saves_keep_live_json_whole(server):  # noqa: F811
    """2つのタブの保存が同時に来ても、live.json は、どちらかの全体のまま（書きかけ・混ざりにならない）"""
    port, work = server["port"], server["work"]
    p = first_p(work)
    errs = []

    def tab(name):
        for i in range(12):
            d = export([{"id": "c%s%d" % (name, j), "n": j + 1, "block": p, "kind": "block", "comment": name * 2000}
                        for j in range(20)])
            try:
                post(port, d)
            except Exception as e:      # 断られるのは困らない（ページは送り直す）。壊れるのが困る
                errs.append(e)
    ts = [threading.Thread(target=tab, args=(n,)) for n in ("a", "b")]
    for t in ts:
        t.start()
    for t in ts:
        t.join(120)
    saved = json.loads((work / "comments" / "live.json").read_text(encoding="utf-8"))
    names = {c["comment"][0] for c in saved["comments"]}
    assert len(saved["comments"]) == 20 and len(names) == 1
    assert not list((work / "comments").glob("live.json.tmp*"))
    assert len(errs) < 24
