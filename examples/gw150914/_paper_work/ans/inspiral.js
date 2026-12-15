/* #4 公転が縮むと、重力波の周波数と振幅が上がる（動かせる図）：▶ で時間が進み、左の2つのブラックホールが近づくほど、右の波は細かく大きくなる。つまみ：時間 */
(function(){
  const N=900, TE=0.98, F0=5.5, m1=36, m2=29, MT=m1+m2;
  const ts=PF.lin(0,TE,N);
  const r=ts.map(t=>Math.pow(1-t,0.25));
  const ph=ts.map(t=>2*Math.PI*F0*(1-Math.pow(1-t,0.625))/0.625);
  const wx0=3.35, wW=3.95, wy=2.05;
  const xs=ts.map(t=>wx0+t/TE*wW), ys=ts.map((t,i)=>wy+0.36*Math.cos(ph[i])/r[i]);
  const cx=1.55, cy=2.05, R=1.15;
  PF.reg('inspiral',{
    w:7.6, h:3.9,
    params:[{id:'t', label:'時間', min:0, max:1, step:0.001, value:0.95, show:false}],
    play:{id:'t', sec:9},
    check:[{t:0.3},{t:1}],
    draw(g,p){const C=g.COL,L=g.LW;
      const k=Math.min(N-1,Math.round(p.t*(N-1)));
      const a=ph[k]/2, s=R*r[k], d1=s*m2/MT, d2=s*m1/MT;
      g.circle(cx,cy,d1,{col:C.gray,lw:L.thin,dash:g.DASH}); g.circle(cx,cy,d2,{col:C.gray,lw:L.thin,dash:g.DASH});
      g.dot(cx+d1*Math.cos(a),cy+d1*Math.sin(a),0.16,C.ink);
      g.dot(cx-d2*Math.cos(a),cy-d2*Math.sin(a),0.14,C.ink);
      g.label(cx,0.45,'公転（上から見る）',{fs:14,col:C.text});
      g.seg(wx0,wy,wx0+wW,wy,{col:C.light,lw:L.thin});
      g.plot(xs.slice(0,k+1),ys.slice(0,k+1),{col:C.blue,lw:L.shape});
      g.dot(xs[k],ys[k],0.06,C.blue);
      g.label(wx0+wW/2,3.65,'届く重力波',{fs:14,col:C.text});
      const fr=Math.pow(1-ts[k],-0.375);
      g.label(wx0+wW/2,0.45,'周波数：はじめの '+fr.toFixed(1)+' 倍',{fs:14,col:C.blue});
    }});
})();
