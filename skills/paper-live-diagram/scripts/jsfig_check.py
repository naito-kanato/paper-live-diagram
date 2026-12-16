#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""動かせる図（作業フォルダ/ans/<名前>.js）を、画面なしのブラウザ（Edge か Chrome）で描かせて確かめる。

使い方:
    python jsfig_check.py 作業フォルダ 名前 [名前 …]     名前は ans/<名前>.js の <名前>
    python jsfig_check.py 作業フォルダ                    ans/*.js を全部

すること:
    - 文法の誤り・描くときの例外を拾う（✘。どのファイルの何行目か）
    - つまみを端から端まで動かして描き、数にならない座標（NaN）・小さすぎる文字（figstyle.MIN_FONT 未満）・図の外に出たラベルを数える（⚠）
    - 止まった図 ans/<名前>.png を作る（つまみが最初の値のときの絵。スクリプトが動かないときに HTML が出す図）
    - 確認用の一覧 ans/_js_<名前>.jpg を作る（つまみを変えた数コマ。画像を開いて、重なり・切れ・向きを見る）
ブラウザが見つからないときは、その旨を出して終わる（HTML を作って、ブラウザで開いて見る）。
"""
import argparse
import base64
import html
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

LIB = Path(__file__).resolve().parent.parent / "assets" / "jsfig.js"
BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from figstyle import MIN_FONT  # noqa: E402   文字の下限は、模式図と同じ1つ

RUNNER = r"""
(function(){
  var out={figs:{},errs:window.__errs};
  function vals(def,over){var p={};def.params.forEach(function(q){p[q.id]=q.value!=null?q.value:q.min});for(var k in over)p[k]=over[k];return p}
  function shot(def,p,W,type){var c=document.createElement('canvas');c.width=W;c.height=Math.round(W*def.h/def.w);
    var g=PF.render(c.getContext('2d'),def,p,W);return {img:type?c.toDataURL(type,0.9):null,minfs:g.minfs,oob:g.oob,bad:g.bad}}
  window.__names.forEach(function(name){var r=out.figs[name]={ok:false,frames:[],err:null,minfs:99,oob:{},bad:0,knobs:[]};
    var def=PF._reg[name];if(!def){r.err='PF.reg(\''+name+'\', …) が見つからない（名前がファイル名と違うか、文法の誤りで読めていない）';return}
    r.knobs=def.params.map(function(q){return {id:q.id,label:q.label||q.id,min:q.min,max:q.max,value:q.value,play:!!(def.play&&def.play.id===q.id)}});
    r.w=def.w;r.h=def.h;
    function note(x){if(x.minfs<r.minfs)r.minfs=x.minfs;x.oob.forEach(function(s){r.oob[s]=1});r.bad+=x.bad}
    try{
      var st=shot(def,vals(def,{}),1440,'image/png');note(st);r.still=st.img;
      var pq=null;def.params.forEach(function(q){if(def.play&&def.play.id===q.id)pq=q});
      var list=[];
      if(pq)[0.08,0.36,0.64,0.92].forEach(function(f){var o={};o[pq.id]=pq.min+(pq.max-pq.min)*f;list.push(o)});else list.push({});
      def.params.forEach(function(q){if(q===pq)return;[q.min,q.max].forEach(function(v){var o={};o[q.id]=v;list.push(o)})});
      (def.check||[]).forEach(function(o){list.push(o)});     /* 図が指定した、見ておきたい状態（check:[{x:4.8}] など） */
      list.forEach(function(o){var p=vals(def,o),x=shot(def,p,600,'image/jpeg');note(x);
        r.frames.push({img:x.img,cap:def.params.map(function(q){return q.id+'='+(+p[q.id]).toFixed(2)}).join('  ')})});
      /* つまみを端から端まで（絵は残さない）：途中の値でだけ起きる誤りを拾う */
      def.params.forEach(function(q){for(var i=0;i<=24;i++){var o={};o[q.id]=q.min+(q.max-q.min)*i/24;note(shot(def,vals(def,o),300,null))}});
      r.ok=true}
    catch(e){r.err=String(e&&e.stack||e)}
    r.oob=Object.keys(r.oob)});
  document.getElementById('pfout').textContent=JSON.stringify(out)})();
"""


def find_browsers():
    """使えそうなブラウザを全部（実行の場所によっては、片方が何も返さないことがあるので、順に試す）"""
    out = [p for p in BROWSERS if Path(p).exists()]
    for n in ("msedge", "chrome", "google-chrome", "chromium", "chromium-browser"):
        w = shutil.which(n)
        if w and w not in out:
            out.append(w)
    return out


def main():
    ap = argparse.ArgumentParser(description="動かせる図（JS）を画面なしのブラウザで描いて確かめる")
    ap.add_argument("work")
    ap.add_argument("names", nargs="*")
    a = ap.parse_args()
    work = Path(a.work)
    ans = work / "ans"
    names = a.names or sorted(p.stem for p in ans.glob("*.js"))
    if not names:
        sys.exit("動かせる図がありません（%s に <名前>.js を置く）" % ans)
    miss = [n for n in names if not (ans / (n + ".js")).exists()]
    if miss:
        sys.exit("ファイルがありません: %s" % ", ".join(str(ans / (n + ".js")) for n in miss))
    exes = find_browsers()
    if not exes:
        sys.exit("Edge も Chrome も見つかりません。build_html.py で HTML を作り、ブラウザで開いて図を確かめる。")

    esc = lambda s: s.replace("</", "<\\/")
    parts = ['<!doctype html><html><head><meta charset="utf-8"></head><body><pre id="pfout"></pre><pre id="pferr"></pre>',
             "<script>window.__errs=[];window.__cur='部品（jsfig.js）';window.__line0=0;"
             "addEventListener('error',function(e){var x={at:window.__cur,msg:e.message,line:(e.lineno||0)-window.__line0};window.__errs.push(x);"
             "document.getElementById('pferr').textContent+=x.at+' の '+x.line+' 行目あたり：'+x.msg+'\\n'});</script>",
             "<script>\n" + esc(LIB.read_text(encoding="utf-8")) + "\n</script>"]
    for n in names:
        src = (ans / (n + ".js")).read_text(encoding="utf-8")
        head = "\n".join(parts)
        line0 = head.count("\n") + 3        # このあとの <script> 2つ分の行を足した、図のファイルの1行目の直前
        parts.append("<script>window.__cur=%s;window.__line0=%d;</script>" % (json.dumps(n + ".js"), line0))
        parts.append("<script>\n" + esc(src) + "\n</script>")
    parts.append("<script>window.__cur='確かめの実行';window.__line0=0;window.__names=%s;</script>" % json.dumps(names))
    parts.append("<script>" + RUNNER + "</script></body></html>")
    tmp = Path(tempfile.mkdtemp(prefix="jsfig_"))
    page = tmp / "check.html"
    page.write_text("\n".join(parts), encoding="utf-8")
    dom, m, exe = "", None, exes[0]
    for k, exe in enumerate(exes):
        try:
            r = subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars",
                                "--user-data-dir=" + str(tmp / ("prof%d" % k)), "--dump-dom", page.as_uri()],
                               capture_output=True, timeout=120)
            dom = r.stdout.decode("utf-8", "replace")
        except Exception:
            dom = ""
        m = re.search(r'<pre id="pfout">(.*?)</pre>', dom, re.S)
        if dom.strip():
            break
    if not m or not m.group(1).strip():
        e = re.search(r'<pre id="pferr">(.*?)</pre>', dom, re.S)
        shutil.rmtree(tmp, ignore_errors=True)
        sys.exit("✘ ブラウザから結果が返りませんでした（%s）。%s" % (
            Path(exe).name, html.unescape(e.group(1)).strip() if e and e.group(1).strip() else "ブラウザが動かなかったか、ページが読めなかった"))
    out = json.loads(html.unescape(m.group(1)))
    shutil.rmtree(tmp, ignore_errors=True)

    from PIL import Image, ImageDraw
    bad = 0
    for e in out.get("errs") or []:
        print("✘ %s の %s 行目あたり：%s" % (e.get("at"), e.get("line"), e.get("msg")))
        bad += 1
    for n in names:
        f = out["figs"].get(n) or {}
        size = (ans / (n + ".js")).stat().st_size
        if not f.get("ok"):
            print("✘ %s：%s" % (n, f.get("err") or "描けなかった"))
            bad += 1
            continue
        png = ans / (n + ".png")
        png.write_bytes(base64.b64decode(f["still"].split(",", 1)[1]))
        frames = [(Image.open(io.BytesIO(base64.b64decode(x["img"].split(",", 1)[1]))).convert("RGB"), x["cap"]) for x in f["frames"]]
        fw, fh = frames[0][0].size
        cols = 2 if len(frames) > 1 else 1
        rows = (len(frames) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * fw + (cols + 1) * 8, rows * (fh + 22) + 8), (120, 120, 120))
        d = ImageDraw.Draw(sheet)
        for i, (im, cap) in enumerate(frames):
            x, y = 8 + (i % cols) * (fw + 8), 8 + (i // cols) * (fh + 22)
            sheet.paste(im, (x, y))
            d.text((x + 4, y + fh + 4), cap, fill=(255, 255, 255))
        sp = ans / ("_js_%s.jpg" % n)
        sheet.save(sp, quality=88)
        knobs = "・".join("%s（%s%s）" % (k["label"], k["id"], "・動く" if k["play"] else "") for k in f["knobs"]) or "つまみなし"
        print("図: %s（JS %.1f kB・つまみ %s）→ 止まった図 %s・確認用 %s（%d コマ）" % (n, size / 1e3, knobs, png.name, sp.name, len(frames)))
        if f.get("minfs", 99) < MIN_FONT:
            print("  ⚠ %gpt 未満の文字がある（いちばん小さい文字 %gpt）" % (MIN_FONT, f["minfs"]))
        if f.get("oob"):
            print("  ⚠ 図の外に出たラベル: %s" % " ／ ".join(f["oob"][:6]))
        if f.get("bad"):
            print("  ⚠ 数にならない座標（NaN・無限大）が %d 回。式の範囲（平方根の中・0 で割る）を見る" % f["bad"])
    if bad:
        sys.exit(1)
    print("確認用の一覧を 画像を開いて、重なり・切れ・向きを見る（動きは HTML で見る）")


if __name__ == "__main__":
    main()
