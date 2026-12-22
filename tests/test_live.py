# -*- coding: utf-8 -*-
"""ライブ：live_server.py（コメントの保存・答えの変わり目の知らせ）と live_wait.py（未回答を拾って終わる）。

サーバーは 127.0.0.1 の空いているポートで起動し、テストの終わりに必ず止める（どの待ちにも timeout を付ける）。
"""
import json
import os
import re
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


# ライブのページは、作業フォルダの印（DOC.work）を ?work= で送る（サーバーが、自分のページかを照らす）。server の固定具が入れる
WORK = {"q": ""}


def withq(path):
    """/live/state・/live/comments の求めに、作業フォルダの印を足す（ページと同じ）"""
    if WORK["q"] and path.startswith(("/live/state", "/live/comments")) and "work=" not in path:
        path += ("&" if "?" in path else "?") + WORK["q"]
    return path


def get(port, path, timeout=10):
    with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, withq(path)), timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def post(port, obj, origin=None, timeout=10, query=""):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, withq("/live/comments" + query)),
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
    sys.path.insert(0, str(SCRIPTS))
    import livelib
    WORK["q"] = "work=" + livelib.work_id(copy_built["work"])
    try:
        yield dict(copy_built, port=port, proc=p)
    finally:
        WORK["q"] = ""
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


# ページの保存の部分（template.html の、コメントの形の確かめ・重ね方 mergeC・livePush〜liveComments）を node で動かし、本物のサーバーに当てる。
# タブは vm の別々の場所で動かす（タブごとに C・LIVE・消した印を持つ。ブラウザの2つのタブと同じ）
PAGE_TABS_JS = r"""
const fs=require('fs'),vm=require('vm');const [,,tpl,base,wid,scenario]=process.argv;const t=fs.readFileSync(tpl,'utf8');
const cut=(a,b)=>t.slice(t.indexOf(a),t.indexOf(b));
const CODE=cut('  const ID_RE=','  function load(){')+cut('  const wrote=','  const uid=')+cut('  function livePush(){','  function liveLib(){');
const DOC_ID=process.env.DOC_ID;
function tab(name,C){const ctx={log:[],renders:0,console,setTimeout,clearTimeout,JSON,Set,Map,Object,Array,Math,Promise,Number,String,encodeURIComponent,
    fetch:(u,o={})=>{ctx.log.push((o.method||'GET')+' '+u.split('?')[0]);return fetch(base+u,Object.assign({},o,{headers:Object.assign({},o.headers,{Origin:base})}))}};
  vm.createContext(ctx);
  vm.runInContext("const LIVE={on:true,v:'',cv:null},DQ='doc="+DOC_ID+"&work="+wid+"',ANS_MAXN=0,toast=()=>{},saveLocal=()=>{},liveNote=()=>{};"
    +"let DEL=new Set(),C="+JSON.stringify(C)+";const liveRender=()=>{renders++};"
    +"const exportData=()=>Object.assign({format:'paper-comments',version:1,doc:'"+DOC_ID+"',title:'t',exported:new Date().toISOString(),comments:C},DEL.size?{deleted:[...DEL]}:{});"
    +CODE+";globalThis.T={get C(){return C},set C(v){C=v},LIVE,DEL,liveSend,liveComments,livePush};",ctx);
  return ctx}
const settle=async(...tabs)=>{for(let i=0;i<40;i++){await new Promise(r=>setTimeout(r,150));if(tabs.every(x=>!x.T.LIVE.pushing&&!x.T.LIVE.dirty))return}};
const ids=x=>x.T.C.map(c=>c.id+':'+c.n).sort();
const blk=process.env.BLK,mk=(id,n,txt)=>({id,n,block:blk,kind:'block',comment:txt,created:new Date().toISOString()});
(async()=>{const out={};
  if(scenario==='broken'){                       // 1. live.json が読めないあいだに、2つのタブがそれぞれ書く → 直したあと、両方残る
    const lp=process.env.LP,good=fs.readFileSync(lp);
    const A=tab('A',[]),B=tab('B',[]);await A.T.liveComments();await B.T.liveComments();fs.writeFileSync(lp,good.slice(0,good.length>>1));
    A.T.C.push(mk('ca',3,'A が書いた'));B.T.C.push(mk('cb',3,'B が書いた'));
    for(const x of [A,B]){x.T.LIVE.dirty=true;await x.T.liveSend()}
    out.during={A:A.log.slice(),B:B.log.slice(),resync:[A.T.LIVE.resync,B.T.LIVE.resync],same:fs.readFileSync(lp).length===good.length>>1};
    fs.writeFileSync(lp,good);
    for(const x of [A,B]){x.T.LIVE.dirty=true;await x.T.liveSend()}
    await settle(A,B);await A.T.liveComments();await settle(A,B);
    out.A=ids(A);out.B=ids(B);out.renders=[A.renders,B.renders]}
  if(scenario==='race'){                         // 2. 壊れていないときに、同じ版から2つのタブが続けて保存する → 後のほうは 409 で、重ねて送り直す
    const A=tab('A',[]),B=tab('B',[]);await A.T.liveComments();await B.T.liveComments();
    A.T.C.push(mk('ca',3,'A'));B.T.C.push(mk('cb',3,'B'));
    A.T.LIVE.dirty=true;await A.T.liveSend();B.T.LIVE.dirty=true;await B.T.liveSend();await settle(A,B);
    out.B=ids(B);out.Blog=B.log;
    // 消した印：A が消したコメントを、まだ持っている B が送っても戻らない
    await A.T.liveComments();A.T.DEL.add('ca');A.T.C=A.T.C.filter(c=>c.id!=='ca');A.T.LIVE.dirty=true;await A.T.liveSend();
    B.T.C.push(mk('cb2',9,'B の2つ目'));B.T.LIVE.dirty=true;await B.T.liveSend();await settle(A,B);
    out.B2=ids(B);await A.T.liveComments();out.A2=ids(A)}
  console.log(JSON.stringify(out));process.exit(0)})();
"""


def run_tabs(server, scenario, tmp_path):
    js = tmp_path / "tabs.js"
    js.write_text(PAGE_TABS_JS, encoding="utf-8")
    sys.path.insert(0, str(SCRIPTS))
    import livelib
    r = subprocess.run(["node", str(js), str(ASSETS / "template.html"), "http://127.0.0.1:%d" % server["port"],
                        livelib.work_id(server["work"]), scenario], capture_output=True, timeout=120,
                       env=dict(os.environ, DOC_ID=SHORT, BLK=first_p(server["work"]),
                                LP=str(server["work"] / "comments" / "live.json")))
    out = json.loads(r.stdout.decode("utf-8") or "null")
    assert out, r.stderr.decode("utf-8", "replace")
    return out


def saved_ids(work):
    return sorted("%s:%s" % (c["id"], c["n"]) for c in json.loads((work / "comments" / "live.json").read_text(encoding="utf-8"))["comments"])


@pytest.mark.skipif(not shutil.which("node"), reason="node がない")
def test_two_tabs_written_while_live_json_was_unreadable_both_stay(server, tmp_path):
    """live.json が読めないあいだに、2つのタブがそれぞれコメントを書く。読めないあいだは保存（503）せず、読みに行くだけ。
    直したら、どちらのタブの分も live.json に残り、両方のタブに出る。同じ番号（#3）は、あとから重ねた側を付け直す。
    前は、ページが「書き出しの時刻より新しいコメントだけ残す」で決めていて、先に保存したタブの時刻より前に書いた、もう片方の分が消えた"""
    work = server["work"]
    write_json(work / "comments" / "live.json", export([{"id": "c1", "n": 1, "block": first_p(work), "kind": "block", "comment": "前から"},
                                                        {"id": "c2", "n": 2, "block": first_p(work), "kind": "block", "comment": "前から"}]))
    out = run_tabs(server, "broken", tmp_path)
    d = out["during"]
    assert d["A"][-1] == "POST /live/comments" and d["B"][-1] == "POST /live/comments" and d["same"] and all(d["resync"])
    assert saved_ids(work) == ["c1:1", "c2:2", "ca:3", "cb:4"] or saved_ids(work) == ["c1:1", "c2:2", "ca:4", "cb:3"]
    assert out["A"] == out["B"] == saved_ids(work)
    assert min(out["renders"]) >= 1          # 重ねた分は、そのタブの画面にも出す


@pytest.mark.skipif(not shutil.which("node"), reason="node がない")
def test_two_tabs_saving_from_the_same_version_do_not_overwrite(server, tmp_path):
    """壊れていないとき：2つのタブが同じ版から続けて保存する。後のほうはサーバーが 409 で断り（上書きしない）、ページは読みこんで
    重ねてから送り直す。消したコメントは消した印で、まだそれを持っている別のタブが送っても戻らない"""
    work = server["work"]
    write_json(work / "comments" / "live.json", export([{"id": "c1", "n": 1, "block": first_p(work), "kind": "block", "comment": "前から"},
                                                        {"id": "c2", "n": 2, "block": first_p(work), "kind": "block", "comment": "前から"}]))
    out = run_tabs(server, "race", tmp_path)
    assert out["Blog"][:4] == ["GET /live/comments", "POST /live/comments", "GET /live/comments", "POST /live/comments"]   # 読む・409・読む・送る
    assert out["B"] == ["c1:1", "c2:2", "ca:3", "cb:4"]
    assert out["B2"] == out["A2"] == saved_ids(work) == ["c1:1", "c2:2", "cb2:9", "cb:4"]
    assert json.loads((work / "comments" / "live.json").read_text(encoding="utf-8"))["deleted"] == ["ca"]


def test_save_with_old_version_is_refused(server):
    """保存に添えた版（base）が、いまの live.json の版と違えば 409 で、書かない（別のタブが先に保存した）。合っていれば保存する"""
    port, work = server["port"], server["work"]
    p = first_p(work)
    cv0 = get(port, "/live/comments")["cv"]
    r = post(port, export([{"id": "c1", "n": 1, "block": p, "kind": "block", "comment": "A"}]), query="?base=" + cv0)
    raw = (work / "comments" / "live.json").read_bytes()
    with pytest.raises(urllib.error.HTTPError) as e:
        post(port, export([{"id": "c2", "n": 1, "block": p, "kind": "block", "comment": "B"}]), query="?base=" + cv0)
    assert e.value.code == 409 and (work / "comments" / "live.json").read_bytes() == raw
    assert post(port, export([{"id": "c2", "n": 2, "block": p, "kind": "block", "comment": "B"}]), query="?base=" + r["cv"])["ok"] == 1


def test_page_of_another_work_folder_is_refused(server):
    """同じ論文の、別の作業フォルダ（別の言語・写し）のページ：状態は live 0・other 1、コメントの読み書きは 421 で、書かない。
    印の無い求め（前の版の HTML のページ）は、出している HTML に印があれば断る"""
    port, work = server["port"], server["work"]
    p = first_p(work)
    other = "work=0123456789"
    st = get(port, "/live/state?doc=%s&%s" % (SHORT, other))
    assert st["live"] == 0 and st["other"] == 1
    for call in (lambda: get(port, "/live/comments?" + other),
                 lambda: post(port, export([{"id": "x", "n": 1, "block": p, "kind": "block", "comment": "混ざる"}]), query="?" + other)):
        with pytest.raises(urllib.error.HTTPError) as e:
            call()
        assert e.value.code == 421
    q, WORK["q"] = WORK["q"], ""
    try:
        with pytest.raises(urllib.error.HTTPError) as e:
            post(port, export([{"id": "x", "n": 1, "block": p, "kind": "block", "comment": "混ざる"}]))
        assert e.value.code == 421
    finally:
        WORK["q"] = q
    assert not (work / "comments" / "live.json").exists()
    assert get(port, "/live/state?doc=%s" % SHORT)["live"] == 1


def test_live_wait_stops_on_unreadable(copy_built):
    """待ち受けは、読めない live.json を「コメントなし」として待ち続けない（読み直しても駄目なら 3 で終わる）"""
    work = copy_built["work"]
    (work / "comments").mkdir(exist_ok=True)
    (work / "comments" / "live.json").write_text('{"format": "paper-comments"', encoding="utf-8")
    r = run("live_wait.py", work, "--no-server", "--timeout", "60", check=False, timeout=90)
    assert r.returncode == 3 and "読めないファイルがあります" in r.out, r.out + r.err


def test_port_and_storage_key_per_language(copy_built, tmp_path):
    """ポートとブラウザの保存の鍵は、論文の ID と依頼の言語から。日本語の依頼は ID のまま（前の版と同じポート）。
    同じ論文を英語で頼んだ作業フォルダは、別のポート・別の鍵になる（同じ番地・同じ鍵で、片方のコメントがもう片方に混ざらない）"""
    sys.path.insert(0, str(SCRIPTS))
    import zlib
    import livelib
    ja = copy_built["work"]
    en = tmp_path / "en" / "_paper_work"
    shutil.copytree(ja, en)
    (en / "live_id").unlink()           # 英語で頼み直した作業フォルダ（写した物でない）は、自分の印を作る
    st = json.loads((en / "settings.json").read_text(encoding="utf-8"))
    write_json(en / "settings.json", dict(st, request="en"))
    assert livelib.page_key(ja) == SHORT and livelib.page_key(en) == SHORT + ".en"
    # ポートは作業フォルダの印から（ファイルで開いたページも同じ計算で、このページのサーバーを探す）
    assert livelib.default_port(ja) == 8700 + int(livelib.work_id(ja)[:8], 16) % 200 == livelib.default_port(ja)
    assert 8700 <= livelib.default_port(en) < 8900 and livelib.default_port(en) != livelib.default_port(ja)
    t = (ASSETS / "template.html").read_text(encoding="utf-8")
    assert "8700+parseInt(DOC.work.slice(0,8),16)%200" in t and livelib.PORT0 == 8700 and livelib.PORTS == 200
    assert livelib.work_id(ja) != livelib.work_id(en)
    run("build_html.py", en, en.parent / ("%s_text.html" % SHORT))
    doc = json.loads(re.search(r"const DOC=(\{.*?\});", (en.parent / ("%s_text.html" % SHORT)).read_text(encoding="utf-8")).group(1))
    assert doc["key"] == SHORT + ".en" and doc["work"] == livelib.work_id(en)
    assert livelib.todo_keys([{"id": "a", "n": 1, "replies": [{"id": "r", "n": 1}]}], {"#1": "x"}) == ["#1-1"]


def test_work_id_is_a_stored_random_mark_not_the_place(tmp_path):
    """作業フォルダの印は、作業フォルダの live_id から読む乱数で、場所の文字列から計算しない（HTML は公開されうる。場所には
    ユーザー名や所属が入る）。はじめて要るときに1回だけ作り、あとは同じ値。丸ごと写せば同じ印。make=False は作らない"""
    import hashlib
    sys.path.insert(0, str(SCRIPTS))
    import livelib
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    assert livelib.work_id(a, make=False) is None and not (a / "live_id").exists()
    v = livelib.work_id(a)
    assert re.fullmatch(r"[0-9a-f]{16}", v) and (a / "live_id").read_text(encoding="ascii").strip() == v
    assert livelib.work_id(a) == v
    place = str(a.resolve())
    for s in (place, place.lower(), a.resolve().as_posix(), a.resolve().as_posix().lower()):
        h = hashlib.md5(s.encode("utf-8")).hexdigest()
        assert v[:10] != h[:10] and v != h[:16]
    shutil.copytree(a, b)
    assert livelib.work_id(b) == v                  # 写した作業フォルダは、同じ印（一緒に写した HTML がそのまま使える）
    (a / "live_id").write_text("0123456789abcdef\n", encoding="ascii")
    assert livelib.work_id(a) == "0123456789abcdef"  # 場所は同じでも、ファイルの値が印
    (a / "live_id").unlink()
    assert livelib.work_id(a) not in (v, "0123456789abcdef")


def test_server_picks_this_work_folders_html(copy_built):
    """出力フォルダに、同じ論文の別の作業フォルダ（英語で頼んだ物）の HTML が並んでいても、それを出さない（前は論文の ID だけで
    探し、新しいほうを出した）。作業フォルダと一緒に写した HTML（印は写す前の場所のまま）は出す"""
    sys.path.insert(0, str(SCRIPTS))
    import live_server
    import livelib
    ja = copy_built["work"]
    assert live_server.find_html(ja, SHORT) == copy_built["html"]       # 写した HTML（印は写す前の場所）
    en = ja.parent / "_paper_work_en"
    shutil.copytree(ja, en)
    (en / "live_id").unlink()
    st = json.loads((en / "settings.json").read_text(encoding="utf-8"))
    write_json(en / "settings.json", dict(st, request="en"))
    en_html = ja.parent / ("%s_text.html" % SHORT)
    run("build_html.py", en, en_html)
    os.utime(en_html, (time.time() + 60, time.time() + 60))
    assert live_server.find_html(en, SHORT) == en_html
    assert live_server.find_html(ja, SHORT) == copy_built["html"]
    run("build_html.py", ja, copy_built["html"])
    assert live_server.find_html(ja, SHORT) == copy_built["html"] and live_server.find_html(ja, SHORT, other=True) == en_html
    assert livelib.work_id(ja) in copy_built["html"].read_text(encoding="utf-8")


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


def test_every_delete_leaves_a_mark():
    """ページでコメントを消す所は、どれも消した印（DEL）を付ける。印が無いと、ライブの重ね（mergeC）で、
    まだそのコメントを持っている live.json や別のタブから戻ってくる（入力欄の「削除」には前は印が無かった）"""
    t = (ASSETS / "template.html").read_text(encoding="utf-8")
    spots = [m.start() for m in re.finditer(r"C=C\.filter\(|c\.replies=c\.replies\.filter\(", t)]
    assert len(spots) >= 3
    for i in spots:
        assert "DEL.add(" in t[t.rfind("\n", 0, t.rfind("\n", 0, i)):i], t[i - 200:i + 40]
    assert "cm-clear" not in t and ">全部消す<" not in t


def raw_get(port, path, headers=None, timeout=10):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_ping_answers_only_whether_it_is_this_page(server):
    """ファイルで開いたページの問い合わせ（/live/ping.png?work=印）：この作業フォルダの印なら小さな画像、違えば 404。
    コメントも作業フォルダの場所も返さない。ほかのサイトのページから（Origin つき）は今までどおり断る"""
    sys.path.insert(0, str(SCRIPTS))
    import livelib
    port, me = server["port"], livelib.work_id(server["work"])
    st, body = raw_get(port, "/live/ping.png?work=" + me)
    assert st == 200 and body[:8] == b"\x89PNG\r\n\x1a\n" and len(body) < 200
    assert raw_get(port, "/live/ping.png?work=0123456789abcdef")[0] == 404
    assert raw_get(port, "/live/ping.png")[0] == 404
    assert raw_get(port, "/live/ping.png?work=" + me, {"Origin": "https://example.com"})[0] == 403
    assert raw_get(port, "/live/comments?work=" + me, {"Origin": "null"})[0] == 403     # コメントの読み書きは、出どころ null も断る


def test_server_puts_comments_into_the_html_when_quiet(copy_built, monkeypatch):
    """ライブのサーバーは、コメントの保存がとだえたら（HTML_QUIET 秒）、HTML のコメントの欄（SEED）にコメントを入れる（まだ答えていない
    分も）。書くたびには入れない。止めるときは待たずに入れる。入れただけの書き換えは、ページに「作り直した」と知らせない"""
    sys.path.insert(0, str(SCRIPTS))
    import live_server as ls
    work, html = copy_built["work"], copy_built["html"]
    live = ls.Live(work, SHORT, html)
    t0 = live.html_t()
    p = first_p(work)
    seed = lambda: json.loads(re.search(r"^const SEED=(.*?);   /\*", html.read_text(encoding="utf-8"), re.M).group(1))
    s0 = seed()
    live.save_comments(export([{"id": "c1", "n": 1, "block": p, "kind": "block", "comment": "</script>まだ答えていない"}]))
    live.flush_page()
    assert seed() == s0                                    # まだ静かになっていない
    monkeypatch.setattr(ls, "HTML_QUIET", 0.0)
    live.flush_page()
    assert [c["comment"] for c in seed()] == ["</script>まだ答えていない"] and live.page_t == (0.0, 0.0)
    assert "<\\/script>" in html.read_text(encoding="utf-8")       # 文の中の </script> でページが崩れない
    assert live.html_t() == t0 and live.snapshot()["html"] == t0
    monkeypatch.setattr(ls, "HTML_QUIET", 999.0)
    live.save_comments(export([]))
    live.flush_page(force=True)
    assert seed() == []
    run("build_html.py", work, html)                       # 作り直しても、ライブのコメント（live.json）が入る
    live.save_comments(export([{"id": "c2", "n": 1, "block": p, "kind": "block", "comment": "作り直しでも入る"}]))
    run("build_html.py", work, html)
    assert [c["id"] for c in seed()] == ["c2"]


def test_answers_go_into_the_html_copy(copy_built, monkeypatch):
    """答えを取りこむと、HTML の写し（ANS・FIGS・ANST・FIGWH と動かせる図の <script>）にも入る：ライブのサーバーが動いていなければ
    answers_add.py がすぐ、動いていれば、サーバーがコメントと同じく少し間を置いて（止めるときも）。答えの記録（answers_log.json）は
    書かない（作り直しの区切り）。新しい答えは「今回の回答」（いちばん新しい時刻）になる。ファイルで開いたページ（読むだけ・
    Firefox・Safari のファイルで書ける形）で、作り直さなくても答えが出るように（前は作り直したときにしか入らなかった）"""
    sys.path.insert(0, str(SCRIPTS))
    import live_server as ls
    work, html = copy_built["work"], copy_built["html"]
    const = lambda name: json.loads(re.search(r"^const %s=(.*?);$" % name, html.read_text(encoding="utf-8"), re.M).group(1))
    log0 = (work / "answers_log.json").read_text(encoding="utf-8") if (work / "answers_log.json").exists() else None
    (work / "ans").mkdir(exist_ok=True)
    (work / "ans" / "swing.png").write_bytes(ls.PING_PNG)
    (work / "ans" / "swing.js").write_text("window.__swing_fig__=1;</script>", encoding="utf-8")
    write_json(work / "answers_add.json", {"#1": {"text": "すぐ入る答え。", "fig": "ans/swing.png", "js": "ans/swing.js", "alt": "振れの図"}})
    r = run("answers_add.py", work)
    assert "HTML に入れた" in r.out, r.out
    t = html.read_text(encoding="utf-8")
    assert const("ANS")["#1"]["text"] == "すぐ入る答え。" and const("FIGS")["ans/swing.png"].startswith("data:image/png;base64,")
    assert const("FIGWH")["ans/swing.png"] == [1, 1] and "window.__swing_fig__=1;<\\/script>" in t
    assert const("ANST")["#1"] == max(const("ANST").values())
    log1 = (work / "answers_log.json").read_text(encoding="utf-8") if (work / "answers_log.json").exists() else None
    assert log1 == log0
    assert ls.build_html.put_copy(html, work, SHORT) == (False, False)        # 同じなら書かない
    # ライブのサーバー：answers.json が変わったら、静かになってから入れる。入れただけの書き換えは「作り直した」と知らせない
    live = ls.Live(work, SHORT, html)
    t0 = live.html_t()
    a = json.loads((work / "answers.json").read_text(encoding="utf-8"))
    a["#2"] = "あとの答え。"
    write_json(work / "answers.json", a)
    live.answers_tick()
    live.flush_page()
    assert "#2" not in const("ANS")
    monkeypatch.setattr(ls, "HTML_QUIET", 0.0)
    live.flush_page()
    assert const("ANS")["#2"] == "あとの答え。" and live.html_t() == t0 and live.page_t == (0.0, 0.0)


def test_file_page_is_read_only_and_moves_to_live():
    """ファイルで開いたページ（ライブでない）は読むだけ：コメントは HTML の中（SEED）から出し、書こうとすると「ライブで開いて」の案内。
    書き出し・⋯（コピー・読み込み）は出さない。このページのサーバーが動いていれば移る。ライブのページは書き出しを出さない
    （作業フォルダに保存できないときだけ出す）"""
    t = (ASSETS / "template.html").read_text(encoding="utf-8")
    assert "const RO=!LIVE_OK" in t and "function load(){if(RO){C=cleanC(SEED" in t
    assert "function saveLocal(){if(RO)return;" in t and "function openPop(x,y,o){if(RO){roTell();return}" in t
    assert "function setMode(v){if(v&&RO){roTell();return}" in t and "function openBox(it,kind,target,val,rid){if(RO){roTell();return}" in t
    assert "if(RO&&['edit','redit','reply','save','del','rdel'].includes(a)){roTell();return}" in t
    assert "location.replace(url+location.hash)" in t and "コメントを書くには、AI に「ライブで開いて」と頼んでください" in t
    assert "body.ro #cm-export,body.ro #cm-more,body.ro #cm-extra" in t and "body.live:not(.save-bad) #cm-export" in t
    assert "xt.prepend(ex)" not in t
    assert "(RO?esc('まだコメントはありません。'+RO_MSG)" in t      # コメントの無い一覧も、書き方でなく「ライブで開いて」の案内
    table = json.loads((ASSETS / "ui_en.json").read_text(encoding="utf-8"))
    assert table["このページは読むだけです。コメントを書くには、AI に「ライブで開いて」と頼んでください。"].startswith("This page is read only")


def test_live_page_hides_export_and_keeps_copy_and_import_in_more():
    """ライブのページは「書き出し」を出さない（作業フォルダに保存できないときだけ出す）。コピー・読み込みは「⋯」の中。
    「保存先フォルダを登録」は無い"""
    t = (ASSETS / "template.html").read_text(encoding="utf-8")
    assert "body.live:not(.save-bad) #cm-export" in t and 'id="cm-more"' in t and 'id="cm-extra"' in t
    assert "保存先フォルダを登録" not in t and "showDirectoryPicker({id:'paper-dl',mode:'readwrite',startIn:'downloads'})" in t


def test_file_page_saves_into_the_window_folder(copy_built):
    """ファイルで書ける形：HTML は決まった名前の頭（DOC.dl）を持ち、最初の保存で案内を出してから、ダウンロードのフォルダでウィンドウを開き
    （startIn）、専用のフォルダ（paper-live-diagram-comments）にだけ <頭>.comments.json を書く。ダウンロードのフォルダそのもの・ほかは断る。
    スクリプトが書く <頭>.answers.json を数秒おきに読む。File System Access の無いブラウザは「書き出し」だけ（同じ名前）"""
    sys.path.insert(0, str(SCRIPTS))
    import livelib
    work, html = copy_built["work"], copy_built["html"]
    wid = livelib.work_id(work)
    base = livelib.make_dl_base(SHORT, wid)
    assert base == "paper-live-diagram-comments_%s_%s" % (SHORT, wid[:8]) and livelib.dl_base(html) == base
    t = (ASSETS / "template.html").read_text(encoding="utf-8")
    assert "function fsOk(d){return String(d&&d.name||'')===DL_SUB}" in t and "function dlName(){return DLB+'.comments.json'}" in t
    assert "getFileHandle(DLB+'.answers.json')" in t and "a.download=FILEMODE?dlName():" in t and "work:DOC.work||''" in t
    assert "毎回許可" not in t                         # 「毎回許可」を勧めない（ブラウザの選択は使い手に任せる）
    # 案内は、押す物の名前と順だけを短く（「窓」でなく、画面に出る「ウィンドウ」。sensei-slides と同じ文）
    assert "'「OK」を押すと、ダウンロードのフォルダがウィンドウで開きます。'" in t and "'「'+DL_SUB+'」を選んで、「フォルダーの選択」を押します。'" in t
    assert "見つからないときは、ウィンドウの「新しいフォルダー」で同じ名前のフォルダを作って選んでください。" in t
    page = re.sub(r"/\*.*?\*/", "", t, flags=re.S)
    assert not re.search(r"窓(?!口)", page)


def _page_merge_js():
    t = (ASSETS / "template.html").read_text(encoding="utf-8")
    return "const ANS_MAXN=Number(process.env.TOP0||0);\n" + "\n".join(
        re.search(p, t, re.S | re.M).group(0).strip() for p in
        (r"^  const wrote=.*?;$", r"^  function mergeRs\(.*?\n    return out\}", r"^  function mergeC\(.*?\n    return out\}"))


MERGE_CASES = [
    ([], [{"id": "a", "n": 1, "comment": "x", "created": "1"}], []),
    ([{"id": "a", "n": 1, "comment": "old", "created": "1"}], [{"id": "a", "n": 1, "comment": "new", "created": "1", "updated": "2"}], []),
    ([{"id": "a", "n": 1, "comment": "live", "created": "1", "updated": "3"}], [{"id": "a", "n": 1, "comment": "file", "created": "1", "updated": "2"}], []),
    ([{"id": "a", "n": 1, "comment": "x", "created": "1"}], [{"id": "b", "n": 1, "comment": "y", "created": "2"}, {"id": "c", "n": 5, "comment": "z", "created": "2"}], []),
    ([{"id": "a", "n": 1, "comment": "x", "created": "1"}, {"id": "b", "n": 2, "comment": "y", "created": "1"}], [{"id": "b", "n": 2, "comment": "y", "created": "1"}], ["b"]),
    ([{"id": "a", "n": 1, "comment": "x", "created": "1", "lost": True, "replies": [{"id": "r1", "n": 1, "comment": "p", "created": "1"}]}],
     [{"id": "a", "n": 1, "comment": "x", "created": "1", "replies": [{"id": "r1", "n": 1, "comment": "q", "created": "1", "updated": "2"},
                                                                      {"id": "r2", "n": 1, "comment": "s", "created": "2"}, {"id": "r3", "n": 3, "comment": "t", "created": "2"}]}], ["r3"]),
]


@pytest.mark.skipif(not shutil.which("node"), reason="node がない")
@pytest.mark.parametrize("top0", [0, 7])
def test_window_merge_is_the_same_as_the_page(top0):
    """窓口のコメントを正本へ重ねる livelib.merge_comments は、ページの mergeC（2つのタブの決まり。番号の下限は答えの欄の番号）と同じ答えになる"""
    sys.path.insert(0, str(SCRIPTS))
    import livelib
    prog = _page_merge_js() + "\nconst cases=JSON.parse(require('fs').readFileSync(0,'utf8'));" \
        "process.stdout.write(JSON.stringify(cases.map(([a,b,d])=>mergeC(a,b,new Set(d)))))"
    r = subprocess.run(["node", "-e", prog], input=json.dumps(MERGE_CASES), capture_output=True, text=True, encoding="utf-8",
                       timeout=60, env=dict(os.environ, TOP0=str(top0)))
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [livelib.merge_comments(a, b, set(d), top0) for a, b, d in MERGE_CASES]


def test_window_sync_merges_only_this_work_and_writes_answers(copy_built, tmp_path, monkeypatch):
    """正本＝作業フォルダ・窓口＝ダウンロードの専用フォルダ。窓口のコメントのうち、名前の形と中身の印（work）がこの作業フォルダのものだけを
    正本へ重ね（消した印は戻さない）、HTML の写し（SEED）も書き直し、<頭>.answers.json（答え・正本のコメント）を書く。ほかのファイルには触らない"""
    sys.path.insert(0, str(SCRIPTS))
    import live_server as ls
    import livelib
    dl = tmp_path / "dl"
    monkeypatch.setenv("LIVE_DOWNLOADS", str(dl))
    work, html = copy_built["work"], copy_built["html"]
    wid, p = livelib.work_id(work), first_p(work)
    livelib.set_page_mode(html, livelib.FILE_MODE)
    write_json(work / "comments" / "live.json", export([{"id": "c1", "n": 1, "block": p, "kind": "block", "comment": "正本", "created": "1"},
                                                        {"id": "c2", "n": 2, "block": p, "kind": "block", "comment": "消す", "created": "1"}]))
    write_json(work / "answers.json", {"#1": "答え1"})
    W = livelib.dl_folder()
    base = livelib.dl_base(html)
    (dl / "メモ_comments.json").write_text("{}", encoding="utf-8")
    mine = dict(export([{"id": "c1", "n": 1, "block": p, "kind": "block", "comment": "正本", "created": "1"},
                        {"id": "c3", "n": 3, "block": p, "kind": "block", "comment": "ファイルで書いた", "created": "2"}]), work=wid, deleted=["c2"])
    write_json(W / (base + ".comments.json"), mine)
    write_json(W / ("%s_x_%s.comments.json" % (livelib.DL_SUB, wid[:8])), dict(mine, work="1" * 16, comments=[]))
    msgs = ls.sync_window(work, SHORT, html)
    assert any("正本" in m for m in msgs)
    lv = json.loads((work / "comments" / "live.json").read_text(encoding="utf-8"))
    assert [c["comment"] for c in lv["comments"]] == ["正本", "ファイルで書いた"] and lv["deleted"] == ["c2"]
    seed = json.loads(re.search(r"^const SEED=(.*?);   /\*", html.read_text(encoding="utf-8"), re.M).group(1))
    assert [c["comment"] for c in seed] == ["正本", "ファイルで書いた"]
    ans = json.loads((W / (base + ".answers.json")).read_text(encoding="utf-8"))
    assert ans["work"] == wid and ans["answers"] == {"#1": "答え1"} and ans["deleted"] == ["c2"]
    assert (dl / "メモ_comments.json").read_text(encoding="utf-8") == "{}"
    assert ls.sync_window(work, SHORT, html) == []
    shutil.rmtree(W)
    assert ls.sync_window(work, SHORT, html) == [livelib.WINDOW_MISSING]


BROWSER_CHECK = """<script>(async()=>{const sleep=t=>new Promise(r=>setTimeout(r,t)),log={},P='#pop';
  const until=async(f,ms=8000)=>{const t0=Date.now();while(!f()&&Date.now()-t0<ms)await sleep(25);return f()};
  const isOpen=()=>document.querySelector('#pop').style.display==='block';
  const sel=k=>{if(!document.body.classList.contains('cm-on'))document.getElementById('cm-mode').click();
    const b=[...document.querySelectorAll('article .blk')].filter(x=>x.textContent.length>40)[k];const w=document.createTreeWalker(b,NodeFilter.SHOW_TEXT);
    let t;while((t=w.nextNode())&&(t.nodeValue.trim().length<10||t.parentNode.closest('mark')));
    const r=document.createRange();r.setStart(t,0);r.setEnd(t,8);getSelection().removeAllRanges();getSelection().addRange(r);
    b.dispatchEvent(new MouseEvent('mouseup',{bubbles:true,clientX:200,clientY:200}))};
  const tap=(x,y,dx,ms)=>new Promise(r=>{const o={bubbles:true,clientX:x,clientY:y,pointerId:1,isPrimary:true};document.body.dispatchEvent(new PointerEvent('pointerdown',o));
    setTimeout(()=>{document.body.dispatchEvent(new PointerEvent('pointerup',Object.assign({},o,{clientX:x+dx})));r()},ms)});
  %s
  const R=document.createElement('pre');R.id='T';R.textContent=JSON.stringify(log);document.body.appendChild(R)})()</script>"""


def run_page(html, body, size="1280,800"):
    """ページを本物のブラウザで開き、試しの JS（body）が書く <pre id="T"> の中身を返す。
    Playwright があれば実時間で開いて印を待つ（画面なしの virtual time では IndexedDB やファイルの書きこみが予算の中で進まず、
    印が出ないことがあった）。無ければ、画面なしの Edge・Chrome で開く"""
    html.write_text(html.read_text(encoding="utf-8").replace("</body>", BROWSER_CHECK % body + "</body>"), encoding="utf-8")
    w, h = (int(x) for x in size.split(","))
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sync_playwright = None
    if sync_playwright is not None:
        try:
            with sync_playwright() as p:
                b = p.chromium.launch()
                try:
                    pg = b.new_page(viewport={"width": w, "height": h})
                    pg.goto(html.as_uri())
                    pg.wait_for_selector("#T", state="attached", timeout=30000)
                    return json.loads(pg.inner_text("#T"))
                finally:
                    b.close()
        except Exception:   # noqa: BLE001（Chromium が入っていない・待ちが切れた：下の画面なしのブラウザで試す）
            pass
    sys.path.insert(0, str(SCRIPTS))
    import jsfig_check as jc
    exes = jc.find_browsers()
    if not exes:
        pytest.skip("Edge も Chrome も無い")
    import tempfile
    for exe in exes:   # Edge が何も返さない PC がある（起動してすぐ終わる）。次のブラウザで試す
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            r = subprocess.run([exe, "--headless=new", "--disable-gpu", "--window-size=" + size, "--no-first-run", "--user-data-dir=" + td,
                                "--virtual-time-budget=8000", "--dump-dom", html.as_uri()], capture_output=True, timeout=120)
        m = re.search(r'<pre id="T">(.*?)</pre>', r.stdout.decode("utf-8", "replace"))
        if m:
            break
    else:
        pytest.skip("ブラウザが結果を返さなかった")
    return json.loads(m.group(1).replace("&quot;", '"'))


def test_first_save_shows_the_guide_then_opens_the_picker_in_downloads(copy_built):
    """本物のブラウザ（画面なし）：案内は開いたときには出ず、最初にコメントを保存したときに出る。「OK」を押すと、ダウンロードの
    フォルダでウィンドウを開く（startIn: 'downloads'。ウィンドウは差し替え）。2回目の保存では出ない（黙って上書き）。
    待ちは時間でなく「そうなった印」で（案内が出た・ファイルが書けた。前は決まった時間で待ち、6回に1〜2回は書きこみの前に見ていた）"""
    sys.path.insert(0, str(SCRIPTS))
    import livelib
    html = copy_built["html"]
    livelib.set_page_mode(html, livelib.FILE_MODE)
    log = run_page(html, """const files={},picks=[];
  const dir={kind:'directory',name:'paper-live-diagram-comments',queryPermission:async()=>'granted',requestPermission:async()=>'granted',
    getFileHandle:async(n,o)=>{if(!(n in files)&&!(o&&o.create))throw new DOMException('x','NotFoundError');
      return{getFile:async()=>({lastModified:1,text:async()=>files[n]}),createWritable:async()=>{let b='';return{write:async s=>{b+=s},close:async()=>{files[n]=b}}}}}};
  window.showDirectoryPicker=async o=>{picks.push(o&&o.startIn);return dir};
  const shown=()=>!!document.querySelector('#fs-guide:not([hidden])');
  await sleep(300);log.on_open=shown();
  sel(0);await sleep(300);document.querySelector('#pop textarea').value='1件目';document.querySelector('#pop [data-a=save]').click();
  log.after_first_save=await until(shown);log.picks_before_ok=picks.length;
  document.querySelector('#fs-guide .ok').click();await until(()=>Object.keys(files).length>0);log.picks=picks;log.files=Object.keys(files);
  const first=files[Object.keys(files)[0]];
  sel(1);await sleep(300);document.querySelector('#pop textarea').value='2件目';document.querySelector('#pop [data-a=save]').click();
  await until(()=>files[Object.keys(files)[0]]!==first);log.after_second_save=shown();log.picks_after_second=picks.length;
  log.written=JSON.parse(files[Object.keys(files)[0]]||'{}').comments.map(c=>c.comment).filter(t=>/件目$/.test(t));""")
    assert log["on_open"] is False and log["after_first_save"] is True and log["picks_before_ok"] == 0
    assert log["picks"] == ["downloads"] and log["files"] == [livelib.dl_base(html) + ".comments.json"]
    assert log["after_second_save"] is False and log["picks_after_second"] == 1 and log["written"] == ["1件目", "2件目"]


def test_tap_outside_closes_the_comment_box_and_keeps_the_draft(copy_built):
    """コメントを書く小さなウィンドウの外を押してすぐ離したら閉じる。書きかけはこのブラウザに残り、同じ所をもう一度選ぶと戻る。空なら黙って閉じ、書きかけも消す。
    ドラッグ（選択を広げる）・長押しでは閉じない（スマホのタッチとパソコンのクリックを、同じ pointer の出来事で見る）"""
    sys.path.insert(0, str(SCRIPTS))
    import livelib
    html = copy_built["html"]
    livelib.set_page_mode(html, livelib.FILE_MODE)
    log = run_page(html, """await sleep(300);sel(0);await sleep(300);log.opened=isOpen();document.querySelector(P+' textarea').value='書きかけ';
  await sleep(100);await tap(5,5,80,50);await sleep(100);log.after_drag=isOpen();
  await tap(5,5,0,900);await sleep(100);log.after_long=isOpen();
  await tap(5,5,0,50);await sleep(100);log.after_tap=isOpen();
  sel(0);await sleep(300);log.restored=document.querySelector(P+' textarea').value;
  document.querySelector(P+' textarea').value='';await tap(5,5,0,50);await sleep(100);log.empty_closed=!isOpen();
  sel(0);await sleep(300);log.after_empty=document.querySelector(P+' textarea').value;""")
    assert log == {"opened": True, "after_drag": True, "after_long": True, "after_tap": False, "restored": "書きかけ",
                   "empty_closed": True, "after_empty": ""}


LIST_STEPS = """const lb=document.getElementById('cm-open'),lsOpen=()=>document.body.classList.contains('list-open');
  const at=()=>{const r=lb.getBoundingClientRect();return [r.left,r.top,r.width,r.height].map(Math.round)};
  const hit=p=>{const e=document.elementFromPoint(p[0]+p[2]/2,p[1]+p[3]/2);return e&&lb.contains(e)?e:null};
  await sleep(300);if(lsOpen()){lb.click();await sleep(400)}
  const p0=at();log.closed0=!lsOpen();(hit(p0)||lb).click();await sleep(400);
  log.opened=lsOpen();log.same_place=JSON.stringify(at())===JSON.stringify(p0);log.label=lb.innerText.trim();
  const h=hit(p0);log.on_top=!!h;if(h)h.click();await sleep(400);log.closed=!lsOpen();"""


def test_ai_questions_have_no_edit_button(copy_full):
    """AI の問い（事前のコメント）は読む人の文ではないので、選んでも「直す」を出さない（「消す」は出す）。読む人のコメントには両方"""
    sys.path.insert(0, str(SCRIPTS))
    import livelib
    html = copy_full["html"]
    livelib.set_page_mode(html, livelib.FILE_MODE)
    log = run_page(html, """await sleep(300);if(!document.body.classList.contains('list-open'))document.getElementById('cm-open').click();await sleep(300);
  const acts=()=>[...document.querySelectorAll('#list .it')].map(e=>(e.querySelector('.tag.ai')?'ai:':'me:')+[...e.querySelectorAll(':scope > .act button')].map(b=>b.textContent).join('/'));
  log.ai=acts();sel(0);await sleep(300);document.querySelector('#pop textarea').value='読む人';document.querySelector('#pop [data-a=save]').click();
  await until(()=>acts().some(x=>x.startsWith('me:')));log.both=acts();""")
    assert log["ai"] and all(x == "ai:消す" for x in log["ai"]), log
    assert "me:直す/消す" in log["both"], log


@pytest.mark.parametrize("size", ["375,800", "1280,800"])
def test_list_opens_and_closes_with_one_button_in_the_same_place(copy_built, size):
    """一覧を開くボタンと閉じるボタンは、同じ所の1つ（押すたびに開く⇄閉じる。開いているあいだは「一覧を閉じる」。
    ボタンは一覧から離れた右上にあるので、「閉じる」だけでは何を閉じるか分からなかった）。
    開いても閉じてもボタンは指・カーソルの下から動かず、一覧より上に出ている（スマホの幅・パソコンの幅の両方）"""
    html = copy_built["html"]
    log = run_page(html, LIST_STEPS, size)
    assert log == {"closed0": True, "opened": True, "same_place": True, "label": "一覧を閉じる", "on_top": True, "closed": True}


def test_live_page_says_when_the_ai_is_not_waiting(server):
    """答えていないコメントがあるのに AI が待っていない（待ち受けも答えの書きかけも無い）ときは、一覧の上に、チャットに送る一言
    「コメントに答えて」と「その一言をコピー」を出す（sensei-slides の原稿のページと同じ文・同じ動き）。AI が付けば消える"""
    pw = pytest.importorskip("playwright.sync_api")
    sys.path.insert(0, str(SCRIPTS))
    import livelib
    port, work = server["port"], server["work"]
    post(port, export([{"id": "c1", "n": 1, "block": first_p(work), "kind": "block", "comment": "要点は？"}]))
    url = "http://127.0.0.1:%d" % port
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        try:
            ctx = b.new_context(viewport={"width": 1280, "height": 800})
            ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=url)
            pg = ctx.new_page()
            pg.goto(url + "/")
            pg.wait_for_selector("#live-copy", timeout=20000)
            text = pg.inner_text("#live-st")
            assert "AI はいまコメントを待っていません" in text and "「コメントに答えて」" in text, text
            pg.click("#live-copy")
            pg.wait_for_function("document.getElementById('toast').textContent.startsWith('コピーしました')", timeout=5000)
            assert pg.evaluate("navigator.clipboard.readText()") == "コメントに答えて"
            livelib.write_working(work, ["#1"])          # AI が答えを書き始めた
            pg.wait_for_selector("#live-st", state="hidden", timeout=30000)
        finally:
            b.close()
    table = json.loads((ASSETS / "ui_en.json").read_text(encoding="utf-8"))
    assert table["const RESUME='コメントに答えて';"] == "const RESUME='Answer my comments';"


CARD_STEPS = """const card=()=>!document.getElementById('peek').hidden,lsOpen=()=>document.body.classList.contains('list-open'),pk=document.getElementById('peek');
  const chip=()=>document.querySelector('.chip[data-id="%(id)s"]');
  const tap2=(x,y)=>{const t=document.elementFromPoint(x,y)||document.body,o={bubbles:true,clientX:x,clientY:y,pointerId:1,isPrimary:true};
    t.dispatchEvent(new PointerEvent('pointerdown',o));t.dispatchEvent(new PointerEvent('pointerup',o))};
  await sleep(300);if(lsOpen()){document.getElementById('cm-open').click();await sleep(400)}
  document.getAnimations().forEach(a=>a.finish());await sleep(50);   /* 閉じる動き（一覧・本文のすべり）を終わらせる。画面なしのブラウザ（CI）では動きが進まず、一覧が本文の上に・本文が右にずれて残る */
  chip().scrollIntoView({block:'center'});await sleep(100);chip().click();await sleep(300);
  log.card=card();log.list_closed=!lsOpen();log.sheet=pk.classList.contains('sheet');
  const r=pk.getBoundingClientRect(),D=document.documentElement;log.fits=r.left>=0&&r.top>=0&&r.right<=D.clientWidth+1&&r.bottom<=innerHeight+1&&D.scrollWidth<=D.clientWidth;
  log.on_top=[[r.left+20,r.top+40],[(r.left+r.right)/2,(r.top+r.bottom)/2],[r.right-20,r.bottom-10]].every(([x,y])=>!!(document.elementFromPoint(x,y)||document.body).closest('#peek'));   /* ほかの物に隠れていない */
  log.where=[r.left,r.top,r.right,r.bottom,innerWidth,innerHeight,document.documentElement.clientWidth,document.documentElement.scrollWidth,scrollY,(document.elementFromPoint(r.left+20,r.top+40)||{}).className];
  log.parts=[pk.innerText.includes('答えの文です'),!!pk.querySelector('.ansbox math'),pk.querySelectorAll('.rp').length,pk.innerText.includes('まだ答えていません')];
  log.marked=chip().classList.contains('peek');
  tap2(r.left+20,r.top+40);await sleep(100);log.inside_kept=card();
  tap2(innerWidth-3,innerHeight/2);await sleep(100);log.outside_closed=!card();
  chip().click();await sleep(200);chip().click();await sleep(200);log.again_closed=!card();
  chip().click();await sleep(200);document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));await sleep(100);log.esc_closed=!card();
  const mk=document.querySelector('mark.cm');document.getElementById('cm-mode').click();const tw=document.createTreeWalker(mk,NodeFilter.SHOW_TEXT);let t;while((t=tw.nextNode())&&t.nodeValue.length<2);const g=document.createRange();g.setStart(t,0);g.setEnd(t,2);
  getSelection().removeAllRanges();getSelection().addRange(g);mk.dispatchEvent(new MouseEvent('mouseup',{bubbles:true}));mk.click();await sleep(300);
  log.select_writes=isOpen()&&!card();document.querySelector('#pop [data-a=close]').click();document.getElementById('cm-mode').click();await sleep(100);
  chip().click();await sleep(200);pk.querySelector('[data-a=pk-list]').click();await sleep(400);
  log.to_list=lsOpen()&&!card()&&!!document.querySelector('#list-items .it.sel[data-id="%(id)s"]');
  chip().click();await sleep(200);log.list_open_no_card=!card();"""


@pytest.mark.parametrize("size", ["375,800", "1280,800"])
def test_mark_shows_a_card_when_the_list_is_closed(copy_full, size):
    """一覧を閉じたまま本文の印・番号の札を押すと、一覧は開かずに、その場でコメントと AI の答えのカードが出る（スマホの幅は下から出て、はみ出さない）。
    中身は一覧と同じ（コメント・組んだ式・追加のコメント・答えが無ければ「まだ答えていません」）。開くと、そのコメントを選んで答えを「見た」にする。
    カードの中を押しても閉じず、外を押す・同じ印をもう一度・Esc で閉じる。コメントモードで印の上の文を選んだときは、新しいコメントを書く。
    「一覧で開く」で一覧のそのコメントへ。一覧が開いているあいだは、今までどおり一覧へ（カードは出ない）。sensei-slides の原稿のページと同じ動き"""
    sys.path.insert(0, str(SCRIPTS))
    import livelib
    work, html = copy_full["work"], copy_full["html"]
    pre = json.loads((work / "comments" / ("%s_ai_precomments.json" % SHORT)).read_text(encoding="utf-8"))["comments"]
    cid = pre[0]["id"]
    pre[0]["replies"] = [{"id": "r1", "n": 1, "comment": "もう少し", "created": "2026-12-07T10:00:00Z"}]
    write_json(work / "card.json", export(pre))
    write_json(work / "answers.json", {cid: "答えの文です。\n[式] a = \\frac{b}{c}"})
    run("build_html.py", work, html, "--comments", work / "card.json")
    livelib.set_page_mode(html, livelib.FILE_MODE)
    log = run_page(html, CARD_STEPS % {"id": cid}, size)
    where = log.pop("where")   # 落ちたときに見る：カードの位置（左・上・右・下）・画面の幅と高さ・中の幅・ページの幅・スクロール・カードの中を押した所の要素
    assert log == {"card": True, "list_closed": True, "sheet": size.startswith("375"), "fits": True, "on_top": True,
                   "parts": [True, True, 1, True], "marked": True, "inside_kept": True, "outside_closed": True,
                   "again_closed": True, "esc_closed": True, "select_writes": True, "to_list": True, "list_open_no_card": True}, (log, where)


def test_card_words_and_print():
    """カードの言葉は英語の表示にもある（ui_en.json）。印刷には出さない。カードの中の #12 は、一覧を開かずにそのコメントのカードへ"""
    page = (ASSETS / "template.html").read_text(encoding="utf-8")
    table = json.loads((ASSETS / "ui_en.json").read_text(encoding="utf-8"))
    assert "if(listOpen()||m.closest('#list')){select(m.dataset.id,true,m.dataset.rid||null);return}" in page
    assert "if(rf.closest('#peek')){peekGo(c,r?r.id:null);return}" in page
    assert re.search(r"@media print\{\s*[^}]*#peek[,{]", page)
    assert all(k in table for k in ("一覧で開く", "まだ答えていません", "閉じる（Esc）", "コメントと答え"))


# カードを出したあとに中身が伸びる（答えの図があとから読みこまれる・ライブで答えが入る）とき。sensei-slides の tests/test_live.py と同じ確かめ
GROW_STEPS = """const pk=document.getElementById('peek'),D=document.documentElement,mk=()=>document.querySelector('.chip[data-id="%(id)s"]');
  await sleep(300);if(document.body.classList.contains('list-open')){document.getElementById('cm-open').click();await sleep(400)}
  document.getAnimations().forEach(a=>a.finish());await sleep(50);
  mk().scrollIntoView({block:'center'});await sleep(100);const y=mk().getBoundingClientRect();
  mk().dispatchEvent(new MouseEvent('click',{bubbles:true,clientX:y.left+3,clientY:y.top+3}));await sleep(200);
  const h0=pk.offsetHeight,box=document.createElement('div');box.style.height='900px';pk.querySelector('.pk-b').appendChild(box);
  await sleep(300);dispatchEvent(new Event('resize'));await sleep(50);   /* 画面なしのブラウザでは ResizeObserver が来ないことがあるので、窓の大きさの知らせでも置き直させる */
  const r=pk.getBoundingClientRect();log.grew=pk.offsetHeight>=h0&&pk.querySelector('.pk-b').scrollHeight>900;
  log.fits=r.top>=0&&r.bottom<=innerHeight&&r.left>=0&&r.right<=D.clientWidth;log.where=[r.left,r.top,r.right,r.bottom,innerWidth,innerHeight,h0];"""

REPLY_STEPS = """const pk=document.getElementById('peek'),pop=document.getElementById('pop'),mk=()=>document.querySelector('.chip[data-id="%(id)s"]');
  const tap2=t=>{const b=t.getBoundingClientRect(),o={bubbles:true,clientX:b.left+5,clientY:b.top+5,pointerId:1,isPrimary:true};t.dispatchEvent(new PointerEvent('pointerdown',o));t.dispatchEvent(new PointerEvent('pointerup',o))};
  await sleep(300);if(document.body.classList.contains('list-open')){document.getElementById('cm-open').click();await sleep(400)}
  mk().click();await sleep(200);pk.querySelector('[data-a=pk-add]').click();await sleep(200);log.both=isOpen()&&!pk.hidden;
  const ta=pop.querySelector('textarea');tap2(ta);await sleep(100);log.kept=isOpen()&&!pk.hidden;
  ta.value='カードから';pop.querySelector('[data-a=save]').click();await sleep(200);
  log.added=!isOpen()&&!pk.hidden&&pk.querySelectorAll('.rp').length===2&&pk.innerText.includes('カードから')&&!document.body.classList.contains('list-open');
  document.getElementById('cm-mode').click();const w=document.createTreeWalker(pk.querySelector('.ansbox .at'),NodeFilter.SHOW_TEXT),g=document.createRange();let t;while((t=w.nextNode())&&!t.nodeValue.includes('答えの文'));
  g.setStart(t,0);g.setEnd(t,2);getSelection().removeAllRanges();getSelection().addRange(g);t.parentNode.dispatchEvent(new MouseEvent('mouseup',{bubbles:true}));await sleep(200);
  log.part=isOpen()&&!pk.hidden&&pop.querySelector('.q').textContent==='答え';"""


def card_page(copy_full):
    """#1 に答えと、答えのない追加のコメントを付けたページ（ファイルで書ける形）。戻り値：(HTML, コメントの id)"""
    sys.path.insert(0, str(SCRIPTS))
    import livelib
    work, html = copy_full["work"], copy_full["html"]
    pre = json.loads((work / "comments" / ("%s_ai_precomments.json" % SHORT)).read_text(encoding="utf-8"))["comments"]
    cid = pre[0]["id"]
    pre[0]["replies"] = [{"id": "r1", "n": 1, "comment": "もう少し", "created": "2026-12-07T10:00:00Z"}]
    write_json(work / "card.json", export(pre))
    write_json(work / "answers.json", {cid: "答えの文です。"})
    run("build_html.py", work, html, "--comments", work / "card.json")
    livelib.set_page_mode(html, livelib.FILE_MODE)
    return html, cid


@pytest.mark.parametrize("size", ["1280,800", "1000,480"])
def test_card_stays_in_the_window_when_its_content_grows(copy_full, size):
    """カードは、出したあとに中身が伸びても（図の読みこみ・ライブの答え）画面からはみ出さない。前は、伸びる前の高さで置いたまま下へ伸びた"""
    html, cid = card_page(copy_full)
    log = run_page(html, GROW_STEPS % {"id": cid}, size)
    where = log.pop("where")
    assert log == {"grew": True, "fits": True}, (log, where)
    assert "new ResizeObserver(()=>{if(PK.id" in (ASSETS / "template.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("size", ["375,800", "1280,800"])
def test_follow_up_can_be_written_from_the_card(copy_full, size):
    """一覧を開かずに、カードの「＋ コメントを足す」から追加のコメントを書ける。書くあいだも足したあとも、カードは出たまま。
    コメントモードでカードの答えの文を選ぶと、その部分への追加のコメントになる（一覧と同じ）"""
    html, cid = card_page(copy_full)
    assert run_page(html, REPLY_STEPS % {"id": cid}, size) == {"both": True, "kept": True, "added": True, "part": True}


# 読み込み直し。1回目：本文の途中まで送って読み込み直す。2回目：同じ段落が同じ高さにあるか
RELOAD_STEPS = """const bs=[...document.querySelectorAll('article .blk')],b=bs[Math.floor(bs.length*.6)],top=()=>b.getBoundingClientRect().top;
  if(!sessionStorage.getItem('ph')){await sleep(900);scrollBy({top:top()-120,behavior:'instant'});await sleep(100);sessionStorage.setItem('ph',top());location.reload();await sleep(1e7)}
  await sleep(900);log.off=Math.abs(top()-sessionStorage.getItem('ph'))<=2;log.moved=scrollY>300;log.where=[top(),+sessionStorage.getItem('ph'),scrollY];"""


@pytest.mark.parametrize("longer", [False, True])
def test_reload_starts_where_the_reader_was(copy_full, longer):
    """読み込み直すと、見ていた段落が同じ高さにある。作り直しで上が長くなっても、同じ段落から"""
    html, _ = card_page(copy_full)
    page = html.read_text(encoding="utf-8")
    css = "<style>article{padding-bottom:1500px}</style>"
    if longer:   # 2回目に開いたときだけ、本文の上が長い
        css += "<script>if(sessionStorage.getItem('ph'))document.documentElement.insertAdjacentHTML('beforeend','<style>article{padding-top:700px!important}</style>')</script>"
    html.write_text(page.replace("</head>", css + "</head>", 1), encoding="utf-8")
    log = run_page(html, RELOAD_STEPS)
    where = log.pop("where")
    assert log == {"off": True, "moved": True}, (log, where)


CLICK_STEPS = """const E=(t,k,x,y)=>t.dispatchEvent(new MouseEvent(k,{bubbles:true,cancelable:true,button:0,clientX:x,clientY:y})),wr=()=>isOpen();
  await sleep(300);document.getElementById('cm-mode').click();const t=document.querySelector('article figure.blk img');t.style.minHeight='200px';t.scrollIntoView({block:'center',behavior:'instant'});await sleep(100);
  const r=t.getBoundingClientRect(),x=r.left+r.width*.3,y=r.top+r.height*.3;
  E(t,'mousedown',x,y);E(t,'mousemove',x+2,y+2);E(t,'mouseup',x+2,y+2);E(t,'click',x+2,y+2);await sleep(200);
  log.click=wr()||!!document.querySelector('.cm-rect.tmp');
  E(t,'mousedown',x,y);E(t,'mousemove',x+60,y+40);E(t,'mouseup',x+60,y+40);E(t,'click',x+60,y+40);await sleep(200);log.drag=wr()&&!!document.querySelector('.cm-rect.tmp');"""


def test_click_alone_does_not_start_a_comment(copy_full):
    """コメントモードで図をクリックしただけでは、コメントを始めない（枠も残さない）。ドラッグで囲んだときだけ始まる"""
    html, _ = card_page(copy_full)
    assert run_page(html, CLICK_STEPS) == {"click": False, "drag": True}


# カードの大きさと、つかんで動かす（template.html の PEEK の「つかんで動かす」。sensei-slides の tests/test_live.py と同じ確かめ）
DRAG_STEPS = """const pk=document.getElementById('peek'),card=()=>!pk.hidden,B=()=>pk.getBoundingClientRect(),D=document.documentElement;
  const mk=()=>document.querySelector('.chip[data-id="%(id)s"]'),PD=(t,type,x,y)=>t.dispatchEvent(new PointerEvent(type,{bubbles:true,cancelable:true,clientX:x,clientY:y,pointerId:1,isPrimary:true,button:0}));
  const drag=async(x0,y0,x1,y1)=>{PD(pk.querySelector('.pk-k'),'pointerdown',x0,y0);PD(document,'pointermove',(x0+x1)/2,(y0+y1)/2);PD(document,'pointermove',x1,y1);PD(document,'pointerup',x1,y1);await sleep(100)};
  await sleep(300);if(document.body.classList.contains('list-open')){document.getElementById('cm-open').click();await sleep(400)}
  document.getAnimations().forEach(a=>a.finish());await sleep(50);   /* 一覧を閉じる動きを終わらせる（画面なしのブラウザでは進まない） */
  mk().scrollIntoView({block:'center',behavior:'instant'});await sleep(100);mk().click();await sleep(300);
  let r=B();const k=pk.querySelector('.pk-k').getBoundingClientRect(),x0=k.left+10,y0=k.top+k.height/2;
  const sr=document.querySelector('nav.side').getBoundingClientRect(),top=innerWidth<=860?sr.bottom:0,left=innerWidth>860?sr.right:0;
  log.size=r.width<=Math.min(600,innerWidth)+1&&r.height<=innerHeight*.67+1;
  log.where=[r.left,r.top,r.right,r.bottom,innerWidth,innerHeight,D.clientWidth,pk.className];
  if(pk.classList.contains('sheet')){await drag(x0,y0,x0,y0-200);const q=B();log.sheet_fixed=card()&&Math.abs(q.top-r.top)<1}
  else{log.wide=r.width>=560;
    await drag(x0,y0,x0+200,y0-60);let q=B();log.moved=card()&&Math.abs(q.left-(r.left+200))<2&&q.top<r.top;
    await drag(x0+190,y0-60,-2000,-2000);q=B();log.in_screen=card()&&q.left>=left&&q.top>=top&&q.right<=D.clientWidth+1&&q.bottom<=innerHeight+1;
    await drag(q.left+20,q.top+10,q.left+120,q.top+90);r=B();
    pk.querySelector('.ansbox a.rf').click();await sleep(300);q=B();log.ref_kept=card()&&Math.abs(q.left-r.left)<2&&Math.abs(q.top-r.top)<2;
    document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));await sleep(100);
    mk().click();await sleep(300);q=B();log.back_by_mark=card()&&[...mk().getClientRects()].some(m=>Math.abs(q.top-(m.bottom+8))<3||Math.abs(q.bottom-(m.top-8))<3)}"""


@pytest.mark.parametrize("size", ["375,800", "1280,800"])
def test_card_is_large_and_can_be_moved(copy_full, size):
    """カードは幅 600px・高さ画面の2/3まで（広い画面では 560px 以上の幅）。上の欄をつかんでドラッグすると、ウィンドウのように動き、
    画面の外・左の欄へは出ない。動かしているあいだは閉じない。カードの中の #番号で替わっても動かした位置のまま、別に印から開き直すと印のそばに出る。
    スマホの幅（下から出るシート）は動かない。sensei-slides の原稿のページと同じ動き"""
    sys.path.insert(0, str(SCRIPTS))
    import livelib
    work, html = copy_full["work"], copy_full["html"]
    pre = json.loads((work / "comments" / ("%s_ai_precomments.json" % SHORT)).read_text(encoding="utf-8"))["comments"]
    cid = pre[0]["id"]
    pre[0]["replies"] = [{"id": "r1", "n": 1, "comment": "もう少し", "created": "2026-12-07T10:00:00Z"}]
    write_json(work / "card.json", export(pre))
    write_json(work / "answers.json", {cid: "答えの文です。#%d-1 も見てください。\n[式] a = \\frac{b}{c}" % pre[0]["n"]})
    run("build_html.py", work, html, "--comments", work / "card.json")
    livelib.set_page_mode(html, livelib.FILE_MODE)
    log = run_page(html, DRAG_STEPS % {"id": cid}, size)
    where = log.pop("where")   # 落ちたときに見る：カードの位置（左・上・右・下）・画面の幅と高さ・中の幅・カードの class
    want = {"size": True, "sheet_fixed": True} if size.startswith("375") else \
        {"size": True, "wide": True, "moved": True, "in_screen": True, "ref_kept": True, "back_by_mark": True}
    assert log == want, (log, where)
