/* #13 1 Hz あたり 10^-23 の雑音も、帯域の幅だけ重なると √(幅) 倍になる（動かせる図）：帯域の幅を広げると、時間の記録の雑音が大きくなり、信号の山（10^-21）に近づく。つまみ：帯域の幅 */
(function(){
  const ox=0.95, oy=1.95, W=6.3, S=1.35;            // 縦は 10^-21 を S インチに
  const NP=500, KM=300, T=0.2;
  const tt=PF.lin(0,T,NP);
  let seed=7; const rnd=()=>{seed=(seed*16807)%2147483647; return seed/2147483647};
  const c=0.01*Math.SQRT2, cum=[new Float32Array(NP)];
  for(let k=0;k<KM;k++){const f=35+k, ph=2*Math.PI*rnd(), prev=cum[k], a=new Float32Array(NP);
    for(let i=0;i<NP;i++) a[i]=prev[i]+c*Math.cos(2*Math.PI*f*tt[i]+ph);
    cum.push(a)}
  const xs=Array.from(tt,t=>ox+t/T*W);
  PF.reg('noise_band',{
    w:7.6, h:3.9,
    params:[{id:'B', label:'帯域の幅', min:1, max:300, step:1, value:300, digits:0, unit:' Hz'}],
    check:[{B:1},{B:30},{B:100}],
    draw(g,p){const C=g.COL,L=g.LW;
      const B=Math.round(p.B), a=cum[B];
      g.seg(ox,oy,ox+W,oy,{col:C.light,lw:L.thin});
      g.seg(ox,oy+S,ox+W,oy+S,{col:C.orange,lw:L.thin,dash:g.DASH});
      g.seg(ox,oy-S,ox+W,oy-S,{col:C.orange,lw:L.thin,dash:g.DASH});
      g.label(ox+W,oy+S+0.2,'信号の山 $10^{-21}$',{fs:14,ha:'right',col:C.orange});
      g.plot(xs,Array.from(a,v=>oy+S*v),{col:C.ink,lw:L.thin});
      const r=0.1*Math.sqrt(B);
      g.label(ox,0.25,'雑音の大きさ ≈ '+r.toFixed(1)+' × $10^{-22}$',{fs:15,ha:'left',col:C.blue,bold:true});
      g.label(ox-0.1,oy+S,'+1',{fs:14,ha:'right',col:C.text});
      g.label(ox-0.1,oy-S,'−1',{fs:14,ha:'right',col:C.text});
      g.label(ox+W,0.25,'0.2 秒',{fs:14,ha:'right',col:C.text});
    }});
})();
