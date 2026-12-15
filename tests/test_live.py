# -*- coding: utf-8 -*-
"""ライブ：live_server.py（コメントの保存・答えの変わり目の知らせ）と live_wait.py（未回答を拾って終わる）。

サーバーは 127.0.0.1 の空いているポートで起動し、テストの終わりに必ず止める（どの待ちにも timeout を付ける）。
"""
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

import pytest

from conftest import ASSETS, SCRIPTS, SHORT, export, run, write_json


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def get(port, path, timeout=10):
    with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, path), timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def post(port, obj, origin=None, timeout=10):
    req = urllib.request.Request("http://127.0.0.1:%d/live/comments" % port,
                                 data=json.dumps(obj, ensure_ascii=False).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Origin": origin or "http://127.0.0.1:%d" % port})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def popen(script, *args):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    return subprocess.Popen([sys.executable, str(SCRIPTS / script)] + [str(a) for a in args],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)


def stop(p):
    if p.poll() is None:
        p.kill()
    try:
        out, err = p.communicate(timeout=15)
    except (subprocess.TimeoutExpired, ValueError, OSError):      # 止まらない・もう読み終えている
        return ""
    return (out or b"").decode("utf-8", "replace") + (err or b"").decode("utf-8", "replace")


@pytest.fixture
def server(copy_built):
    """作業フォルダの1つ上から HTML を探して（--html なし）ライブを始める"""
    port = free_port()
    p = popen("live_server.py", copy_built["work"], "--port", port)
    t0 = time.monotonic()
    while True:
        try:
            h = get(port, "/live/hello", timeout=2)
            break
        except (urllib.error.URLError, ConnectionError, OSError):
            if p.poll() is not None or time.monotonic() - t0 > 30:
                pytest.fail("ライブのサーバーが始まらなかった:\n" + stop(p))
            time.sleep(0.2)
    assert h["live"] == 1 and h["doc"] == SHORT
    try:
        yield dict(copy_built, port=port, proc=p)
    finally:
        stop(p)


def first_p(work):
    data = json.loads((work / "paper.json").read_text(encoding="utf-8"))
    return next(b["id"] for b in data["blocks"] if b["type"] == "p")


def test_serves_html_and_saves_comments(server):
    port, work = server["port"], server["work"]
    with urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=10) as r:
        assert b"/live/state" in r.read()
    d = export([{"id": "c1", "n": 1, "block": first_p(work), "kind": "block", "comment": "要点は？"}])
    r = post(port, d)
    assert r["ok"] == 1 and r["n"] == 1
    saved = json.loads((work / "comments" / "live.json").read_text(encoding="utf-8"))
    assert saved["comments"][0]["comment"] == "要点は？"
    assert get(port, "/live/comments")["data"]["comments"][0]["id"] == "c1"


def test_rejects_other_origin_and_other_paper(server):
    port, work = server["port"], server["work"]
    # ほかのサイトのページからの保存は断る（本文を読まずに断るので、Windows では接続が切れて見えることもある）
    with pytest.raises((urllib.error.HTTPError, ConnectionError)) as e:
        post(port, export([]), origin="http://example.com")
    if isinstance(e.value, urllib.error.HTTPError):
        assert e.value.code == 403
    assert not (work / "comments" / "live.json").exists()
    with pytest.raises(urllib.error.HTTPError) as e:
        post(port, export([], doc="another_paper"))
    assert e.value.code == 400


def test_state_changes_when_answers_change(server):
    port, work = server["port"], server["work"]
    st = get(port, "/live/state?doc=%s" % SHORT)
    assert st["live"] == 1 and st["answers"] == {}
    got = {}

    def wait():       # ページと同じく、変わるまで待つ問い合わせ
        got["st"] = get(port, "/live/state?doc=%s&v=%s&wait=15" % (SHORT, st["v"]), timeout=30)

    th = threading.Thread(target=wait, daemon=True)
    th.start()
    time.sleep(0.5)
    write_json(work / "answers_add.json", {"#1": "ライブで足した答え。"})
    run("answers_add.py", work)
    th.join(timeout=30)
    assert not th.is_alive(), "答えの変わり目が知らされなかった"
    assert got["st"]["v"] != st["v"]
    assert got["st"]["answers"]["#1"] == "ライブで足した答え。"
    assert "#1" in got["st"]["fresh"]


def test_live_wait_picks_up_unanswered(server):
    port, work = server["port"], server["work"]
    w = popen("live_wait.py", work, "--port", port, "--timeout", 60)
    try:
        time.sleep(1.0)
        assert w.poll() is None          # まだコメントがないので、待っている
        post(port, export([{"id": "c1", "n": 1, "block": first_p(work), "kind": "block", "comment": "要点は？"}]))
        out, err = w.communicate(timeout=60)
    finally:
        rest = stop(w)
    text = out.decode("utf-8", "replace")
    assert w.returncode == 0, text + err.decode("utf-8", "replace") + rest
    assert "今回答えるコメント 1 件（#1。読む人のコメントが先" in text
    assert "コメント: 要点は？" in text
    working = json.loads((work / "live_working.json").read_text(encoding="utf-8"))
    assert working["keys"] == ["#1"]
    # 終えるとき：印を消す
    r = run("live_wait.py", work, "--off")
    assert "消しました" in r.out
    assert json.loads((work / "live_working.json").read_text(encoding="utf-8"))["keys"] == []


def test_live_wait_without_server(copy_built):
    work = copy_built["work"]
    r = run("live_wait.py", work, "--port", free_port(), check=False, timeout=60)
    assert r.returncode == 2 and "動いていません" in r.out
    r = run("live_wait.py", work, "--no-server", "--timeout", "1", timeout=60)
    assert "新しいコメントはなし" in r.out


def test_unreadable_files_are_not_empty(server):
    """answers.json・live.json があるのに読めないとき、サーバーは空とみなさない（前に読めた答えのまま、読めないと知らせる）"""
    port, work = server["port"], server["work"]
    write_json(work / "answers.json", {"#1": "前の答え。"})
    assert get(port, "/live/state?doc=%s" % SHORT)["answers"] == {"#1": "前の答え。"}
    (work / "answers.json").write_text('{"#1": "前の答え。"', encoding="utf-8")
    st = get(port, "/live/state?doc=%s" % SHORT)
    assert st["answers"] == {"#1": "前の答え。"} and st["unreadable"] == ["answers.json"]
    write_json(work / "answers.json", {"#1": "直した答え。"})
    st = get(port, "/live/state?doc=%s" % SHORT)
    assert st["answers"] == {"#1": "直した答え。"} and st["unreadable"] == []
    # 保存してあるコメントが読めない：空として返さない（ページが自分の分で上書きしてしまう）
    lp = work / "comments" / "live.json"
    lp.parent.mkdir(exist_ok=True)
    lp.write_text('{"format": "paper-comments"', encoding="utf-8")
    with pytest.raises(urllib.error.HTTPError) as e:
        get(port, "/live/comments")
    assert e.value.code == 503


BROKEN_LIVE = '{"format": "paper-comments", "comments": [{"id": "c'      # 途中で切れた（同期の途中・書きかけ）


def post_status(port, obj):
    try:
        post(port, obj)
        return 200
    except urllib.error.HTTPError as e:
        return e.code


def test_save_is_refused_while_live_json_is_unreadable(server):
    """live.json があるのに読めないあいだは、保存（POST）も 503 で、ファイルを書きかえない（ページの分だけで上書きすると、
    ページに無いコメントが消える）。ページの「ライブ」の行に出るよう、状態にも読めないと載せる。直れば保存できる"""
    port, work = server["port"], server["work"]
    p = first_p(work)
    lp = work / "comments" / "live.json"
    lp.parent.mkdir(exist_ok=True)
    lp.write_text(BROKEN_LIVE, encoding="utf-8")
    raw = lp.read_bytes()
    assert post_status(port, export([{"id": "c9", "n": 9, "block": p, "kind": "block", "comment": "このタブだけ"}])) == 503
    assert lp.read_bytes() == raw
    assert get(port, "/live/state?doc=%s" % SHORT)["unreadable"] == ["live.json"]
    write_json(lp, export([{"id": "c1", "n": 1, "block": p, "kind": "block", "comment": "前から"}]))
    assert post_status(port, export([{"id": "c1", "n": 1, "block": p, "kind": "block", "comment": "前から"},
                                     {"id": "c2", "n": 2, "block": p, "kind": "block", "comment": "新しい"}])) == 200
    assert [c["id"] for c in json.loads(lp.read_text(encoding="utf-8"))["comments"]] == ["c1", "c2"]
    assert get(port, "/live/state?doc=%s" % SHORT)["unreadable"] == []


# ページの保存の部分（template.html の livePush〜liveComments と、コメントの形の確かめ）を node で動かし、本物のサーバーに当てる
PAGE_SAVE_JS = r"""
const fs=require('fs');const [,,tpl,base,lp,good,blk]=process.argv;const t=fs.readFileSync(tpl,'utf8');
const cut=(a,b)=>t.slice(t.indexOf(a),t.indexOf(b));
const gf=globalThis.fetch;let log=[];
const fetch=(u,o={})=>{log.push((o.method||'GET')+' '+u.split('?')[0]);
  return gf(base+u,Object.assign({},o,{headers:Object.assign({},o.headers,{Origin:base})}))};
const LIVE={on:true,v:'',cv:null},DQ='doc=x',toast=()=>{},saveLocal=()=>{},liveNote=()=>{};let renders=0;const liveRender=()=>{renders++};
let C=[{id:'cmine',n:2,block:blk,kind:'block',comment:'読めないあいだに書いた',created:'2026-12-15T10:00:00.000Z'}];
const exportData=()=>({format:'paper-comments',version:1,doc:DOC_ID,title:'t',exported:new Date().toISOString(),comments:C});
const DOC_ID=process.env.DOC_ID;
eval(cut('  const ID_RE=','  function load(){')+cut('  function livePush(){','  function liveLib(){'));
const step=async()=>{log=[];LIVE.dirty=true;await liveSend();clearTimeout(LIVE.pushT);return {log,resync:!!LIVE.resync,saved:LIVE.saved}};
(async()=>{const raw=fs.readFileSync(lp);const out={};
  out.first=await step();out.first.same=fs.readFileSync(lp).equals(raw);        // 保存が 503
  out.again=await step();out.again.same=fs.readFileSync(lp).equals(raw);        // まだ読めない：送らずに読みにだけ行く
  fs.copyFileSync(good,lp);                                                      // 読めるようになった（別のタブのコメントがある）
  out.fixed=await step();await new Promise(r=>setTimeout(r,800));clearTimeout(LIVE.pushT);
  out.fixed.log=log;out.fixed.renders=renders;out.fixed.ids=C.map(c=>c.id);
  console.log(JSON.stringify(out));process.exit(0)})();
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node がない")
def test_page_resyncs_before_saving_after_an_unreadable_live_file(server, tmp_path):
    """ページ：保存が 503（live.json が読めない）なら印を付け、次からは送る前に作業フォルダのコメントを読みに行く。
    読めないあいだは送らない。読めるようになったら、読みこんで重ねて（別のタブの分も残して）から送る"""
    port, work = server["port"], server["work"]
    p = first_p(work)
    lp = work / "comments" / "live.json"
    lp.parent.mkdir(exist_ok=True)
    lp.write_text(BROKEN_LIVE, encoding="utf-8")
    good = tmp_path / "good.json"
    write_json(good, export([{"id": "cother", "n": 1, "block": p, "kind": "block", "comment": "別のタブで書いた"}]))
    js = tmp_path / "save.js"
    js.write_text(PAGE_SAVE_JS, encoding="utf-8")
    r = subprocess.run(["node", str(js), str(ASSETS / "template.html"), "http://127.0.0.1:%d" % port, str(lp), str(good), p],
                       capture_output=True, timeout=120, env=dict(os.environ, DOC_ID=SHORT))
    out = json.loads(r.stdout.decode("utf-8") or "null")
    assert out, r.stderr.decode("utf-8", "replace")
    f, a, x = out["first"], out["again"], out["fixed"]
    assert f["log"] == ["POST /live/comments"] and f["resync"] and f["saved"] is False and f["same"]
    assert a["log"] == ["GET /live/comments"] and a["resync"] and a["same"]
    assert x["log"][:2] == ["GET /live/comments", "POST /live/comments"] and not x["resync"] and x["saved"] is True
    assert x["renders"] >= 1 and sorted(x["ids"]) == ["cmine", "cother"]
    saved = json.loads(lp.read_text(encoding="utf-8"))
    assert sorted(c["id"] for c in saved["comments"]) == ["cmine", "cother"]


def test_live_wait_stops_on_unreadable(copy_built):
    """待ち受けは、読めない live.json を「コメントなし」として待ち続けない（読み直しても駄目なら 3 で終わる）"""
    work = copy_built["work"]
    (work / "comments").mkdir(exist_ok=True)
    (work / "comments" / "live.json").write_text('{"format": "paper-comments"', encoding="utf-8")
    r = run("live_wait.py", work, "--no-server", "--timeout", "60", check=False, timeout=90)
    assert r.returncode == 3 and "読めないファイルがあります" in r.out, r.out + r.err


def test_port_is_fixed_per_paper():
    sys.path.insert(0, str(SCRIPTS))
    import livelib
    p = livelib.default_port(SHORT)
    assert p == livelib.default_port(SHORT) and 8700 <= p < 8900
    assert livelib.todo_keys([{"id": "a", "n": 1, "replies": [{"id": "r", "n": 1}]}], {"#1": "x"}) == ["#1-1"]


def test_detach_and_stop(copy_built):
    """知らせの来ない道具の回し方：--detach で切り離して起動し、すぐ戻る。--stop で止める（記録からポートを読む）"""
    work = copy_built["work"]
    port = free_port()
    r = run("live_server.py", work, "--port", port, "--detach", timeout=90)
    pid = 0
    try:
        assert "ライブを始めました: http://localhost:%d/" % port in r.out, r.out + r.err
        assert "--stop" in r.out
        h = get(port, "/live/hello")
        pid = h["pid"]
        assert h["doc"] == SHORT and pid > 0
        rec = json.loads((work / "live_server.json").read_text(encoding="utf-8"))
        assert rec["port"] == port and rec["pid"] == pid
        assert (work / "live_server.log").exists()
        # 2回目は、もう動いているので何もしない
        assert "すでに動いています" in run("live_server.py", work, "--port", port, "--detach", timeout=60).out
        # --port なしでも、記録から止める
        s = run("live_server.py", work, "--stop", timeout=60)
        assert "止めました" in s.out, s.out + s.err
        with pytest.raises((urllib.error.URLError, ConnectionError, OSError)):
            get(port, "/live/hello", timeout=2)
        assert not (work / "live_server.json").exists()
        assert "動いていません" in run("live_server.py", work, "--stop", timeout=60).out
        pid = 0
    finally:
        if pid:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass


def test_live_wait_timeout_is_normal_end(server):
    """前景でくり返す回し方：--timeout で来なければ「まだ来ていません」と出して 0 で終わる"""
    port, work = server["port"], server["work"]
    r = run("live_wait.py", work, "--port", port, "--timeout", "2", timeout=60)
    assert r.returncode == 0
    assert "まだ来ていません" in r.out
    assert not (work / "live_working.json").exists()       # 何も拾っていない
