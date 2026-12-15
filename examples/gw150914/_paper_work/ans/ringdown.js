/* #12 できたブラックホールのゆがみが、決まった周波数で揺れながら収まる（動かせる図）：▶ で、左の形のゆがみが揺れながら丸に戻り、右の h が減衰振動を描く。最終の質量を大きくすると、ゆっくり・長く揺れる。つまみ：時間・最終の質量 */
(function(){
  const cx=1.45, cy=1.95, R=0.85;
  const ox=3.35, oy=1.95, W=3.95, A=1.1, TW=0.025;      // 右の記録：25 ms
  const N=500, ts=PF.lin(0,1,N), th=PF.lin(0,2*Math.PI,90);
  PF.reg('ringdown',{
    w:7.6, h:3.9,
    params:[{id:'t', label:'時間', min:0, max:1, step:0.002, value:0.1, show:false},
            {id:'M', label:'最終の質量', min:40, max:120, step:1, value:62, digits:0}],
    play:{id:'t', sec:9},
    check:[{t:0.03},{t:0.5},{t:1,M:120},{t:1,M:40}],
    draw(g,p){const C=g.COL,L=g.LW;
      const f=250*62/p.M, tau=0.004*p.M/62;
      const h=u=>Math.exp(-u*TW/tau)*Math.cos(2*Math.PI*f*u*TW);
      const e=0.28*h(p.t);
      // 左：地平線の形
      g.circle(cx,cy,R,{col:C.gray,lw:L.thin,dash:g.DASH});
      g.plot(th.map(a=>cx+R*(1+e)*Math.cos(a)), th.map(a=>cy+R*(1-e)*Math.sin(a)), {col:C.ink,lw:L.curve});
      g.label(cx,0.45,'できたブラックホール',{fs:14,col:C.text});
      // 右：h の記録
      g.seg(ox,oy,ox+W,oy,{col:C.light,lw:L.thin});
      const k=Math.round(p.t*(N-1)), xs=[], ys=[];
      for(let i=0;i<=k;i++){xs.push(ox+ts[i]*W); ys.push(oy+A*h(ts[i]))}
      g.plot(xs,ys,{col:C.blue,lw:L.curve});
      g.dot(ox+ts[k]*W, oy+A*h(ts[k]), 0.06, C.orange);
      g.plot(ts.map(u=>ox+u*W), ts.map(u=>oy+A*Math.exp(-u*TW/tau)), {col:C.gray,lw:L.thin,dash:g.DASH});
      g.label(ox+W/2,3.55,'届く重力波 h',{fs:14,col:C.text});
      g.label(ox+W,0.45,'時間（25 ms）→',{fs:14,ha:'right',col:C.text});
    }});
})();
