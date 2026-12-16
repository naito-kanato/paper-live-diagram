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
    assert livelib.default_port(ja) == 8700 + zlib.crc32(SHORT.encode("utf-8")) % 200 == livelib.default_port(ja)
    assert 8700 <= livelib.default_port(en) < 8900 and livelib.default_port(en) != livelib.default_port(ja)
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
