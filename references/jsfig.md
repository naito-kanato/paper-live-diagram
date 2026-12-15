# 動かせる図（JS）の書き方

答えに付ける、つまみつきの図。計算も描画もページの中の JavaScript がやるので、読む人がつまみで値を動かせる。1枚 1〜3 kB。

## ファイルと流れ

1. `W/ans/名前.js` を【ファイルを書く】で書く（1ファイル＝図1枚。`PF.reg('名前', …)` の名前はファイル名と同じ）
2. `python S/scripts/jsfig_check.py W 名前 …` で確かめる。画面なしの Edge か Chrome が描く
   - ✘ 文法の誤り・描くときの例外（どのファイルの何行目か）
   - ⚠ 小さすぎる文字（`figstyle.MIN_FONT` 未満）・図の外に出たラベル・数にならない座標（つまみを端から端まで動かして数える）
   - `W/ans/名前.png`：止まった図（つまみが最初の値のときの絵）。スクリプトが動かないときに HTML が出す
   - `W/ans/_js_名前.jpg`：確認用の一覧。**【画像を見る】で開いて、重なり・切れ・向きを見る**
3. `answers_add.json` に `{"text": "…", "fig": "ans/名前.png", "js": "ans/名前.js", "alt": "動かせる図。…"}` と書く。あとはふつうの図と同じ

## 形

```js
/* #44-1 ゆれが減っていく（動かせる図）：時間とともに振れ幅が小さくなる。減り方を大きくすると、早く止まる。つまみ：時間・減り方 */
(function(){
  const ox=0.7, oy=1.95, sx=0.62, A=1.25;                // 毎回変わらない値と配列は、draw の外で作る
  const tt=PF.lin(0,10,300);
  PF.reg('decay_anim',{
    w:7.6, h:3.9,                                        // 図の大きさ（インチ）。figstyle の blank(w,h) と同じ
    params:[{id:'t', label:'時間', min:0, max:10, step:0.01, value:2.6, show:false},
            {id:'k', label:'減り方', min:0.05, max:0.6, step:0.01, value:0.2, digits:2}],
    play:{id:'t', sec:9},                                // ▶ で動かすつまみ。bounce:true なら端で折り返す。なしなら頭に戻る
    check:[{k:0.6}],                                     // 確認用の一覧に足したい状態（なくてよい）
    draw(g,p){ const C=g.COL, L=g.LW;
      const y=v=>oy+A*Math.exp(-p.k*v)*Math.cos(2.4*v);
      g.seg(ox,oy,ox+10*sx,oy,{col:C.gray, lw:L.thin});
      g.plot(tt.map(v=>ox+v*sx), tt.map(v=>oy+A*Math.exp(-p.k*v)), {col:C.gray, lw:L.thin, dash:g.DASH});
      g.plot(tt.map(v=>ox+v*sx), tt.map(y), {col:C.blue, lw:L.curve});
      g.dot(ox+p.t*sx, y(p.t), 0.08, C.red);
      g.label(ox+10*sx+0.1, oy, '時間', {fs:14, ha:'left'});
      g.label(ox+0.35, oy+A+0.15, '振れ幅', {fs:14, ha:'left', col:C.gray});
    }});
})();
```

座標は matplotlib の図と同じ：単位はインチ、原点は左下、y は上向き。文字の大きさと線の太さは pt。`ans_figs.py` の図をほぼ1行ずつ移せる。

## つまみ（params）

| 項目 | 意味 |
|---|---|
| `id`・`label` | `draw` で `p.id` として読む名前と、つまみの横に出す名前（ふつうの文字。式の書き方は使えない） |
| `min`・`max`・`step`・`value` | 範囲・刻み・最初の値。最初の値は、止まった図になる。いちばん言いたい状態にする |
| `digits`・`unit`・`fmt` | 値の出し方。`fmt:v=>Math.round(v*100)+'%'` のように関数でも書ける。出る文字は短くする（`2.5 周期` くらいまで。長いと、幅のせまいコメント一覧で、答えの枠からはみ出す。`label` が長くても同じ。名前と値を合わせて全角 10 字くらいまで） |
| `show:false` | 値を出さない（時間や、単位に意味のない位置） |

- 時間で動く図は、時間もつまみにする：`{id:'t', label:'時間', min:0, max:1, step:0.002, value:0.3, show:false}` と `play:{id:'t', sec:9}`
- `play` に書けるつまみは1つ。**どの図も、止まった状態から始まる**（時間で進む図も同じ）。▶ を押すと動き、⏸ かつまみを触ると止まる。読んでいる横で勝手に動くと、じゃまになる
- だから、つまみの最初の値（`value`）は、止まったままでもいちばん言いたいことが分かる状態にする。時間で進む図は、動きの途中のいちばん分かりやすい瞬間
- 開いたときから動かしたい図だけ `play:{…, auto:true}` と書く（読み手が頼んだときだけ）
- 元の止まった図をほかの答えも使っているときは、別の名前（`名前_knob` など）で作る。`jsfig_check.py` が同じ名前の PNG を書きかえるため
- ラベルの `bg` は色の文字列（`bg:'#fff'`）。`true` は効かない
- 動かす量のほかに、もう1つ「変えると何が起きるか」を試せるつまみを足すと、読む人が自分で確かめられる（強さ・速さ・ゆれの大きさ）。足すのは、端の値でも図が崩れないものだけ。多くて2〜3本

## 描く道具（g）

| 道具 | 使い方 |
|---|---|
| `g.plot(xs, ys, o)` | 折れ線。`xs`・`ys` は同じ長さの配列 |
| `g.seg(x0,y0,x1,y1, o)` | 線分 |
| `g.arrow(x0,y0,x1,y1, o)` | 矢印。`o.ms`（先の大きさ。既定 16）、`o.both:true` で両側 |
| `g.dot(x,y,r,col)` | 塗りの丸（r はインチ。0.07 くらい） |
| `g.circle(x,y,r, o)`・`g.rect(x,y,w,h, o)` | 円・四角（x,y は左下）。`o.fill` で塗り、枠なしは `col:null` |
| `g.label(x,y,'文', o)` | ラベル。`o.fs`（pt。既定 15。`figstyle.MIN_FONT` より小さくしない）、`o.ha`（left / center / right）、`o.va`、`o.bold`、`o.bg` |
| `g.axes(ox,oy,w,h, o)` | 左下の角から右と上へ伸びる軸。`o.xl`・`o.yl` が軸の名前（`''` で出さない） |

- `o` の共通：`col`（色）、`lw`（太さ pt）、`dash`（`g.DASH` か `g.LONG`）、`cap:'butt'`（太い棒の端を切る）
- 色は `g.COL`（ink, blue, lblue, red, green, orange, purple, gray, pale, warm, lilac, sand, light, text）、太さは `g.LW`（curve 2.5, shape 1.5, thin 1.0）。figstyle と同じ値
- ラベルの中の式は `$…$`：`'$x = A \\sin\\omega t$'`、`'$K_m$'`。使えるのは、`_`・`^` の添え字、ギリシャ文字（`\\varphi` `\\nu` `\\omega` など）、`\\sin` などの関数、`\\mathrm{…}`。JS の文字列なので `\` は2つ書く。分数・根号は書けない（`/` と文で書く）
- 計算：`PF.lin(a,b,n)`（等間隔の配列）、`PF.besselJ(n,x)`。ほかは `Math` で書く。交点などは2分法で求める

## 気をつけること

- `draw` は1秒に何十回も呼ばれる。重い計算（数百点の曲線を何本も、毎回の求根）は、つまみに依らない分を `draw` の外に出す
- つまみの端で、平方根の中が負・0 で割る・ラベルが図の外、にならないか。`jsfig_check.py` の ⚠ で分かる
- 途中の状態でだけ出る絵（「近づいたときだけ線が立つ」など）は、`check:[{x:4.8}]` で確認用の一覧に足して見る
- 質感は止まった図と同じ：平塗り・細い線・ラベルは名詞で図の中に。色や太さを自分で決めず、`g.COL`・`g.LW` を使う
- HTML では、図の箱の下につまみが並ぶ。図を押すと大きく開き、そこでも動かせる。コメントモードで図を囲むと、そのときの絵とつまみの値が書き出しに入る（`comments_read.py` が「そのときのつまみ」と切り抜きを出す）
