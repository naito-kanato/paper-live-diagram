/* #18 宇宙膨張で波形が (1+z) 倍に引き伸ばされると、(1+z) 倍重い連星の波形と区別がつかない（動かせる図）：赤方偏移を上げると、下の届いた波（青）が横に伸び、(1+z) 倍重い連星の波（灰色の点線）とぴったり重なる。つまみ：赤方偏移 */
(function(){
  const xL=0.35, xR=7.25, S=6.6, N=700, M0=65, A=0.42;
  const yT=2.85, yB=1.15;
  const phase=(tau,M)=>2*Math.PI*14*Math.pow(tau/M*65,0.625);     // 合体までの時間 tau（0〜1）での位相。質量 M で時間の目盛りが変わる
  const amp=(tau,M)=>Math.pow(Math.max(tau/M*65,0.004),-0.25)*0.32;
  const taus=PF.lin(0.004,1,N);
  function wave(y0,stretch,M){const xs=[],ys=[];
    for(const tau of taus){const x=xR-tau*S*stretch; if(x<xL) continue; const tr=tau*stretch;
      xs.push(x); ys.push(y0+A*Math.min(1.6,amp(tr,M))*Math.cos(phase(tr,M)))}
    return [xs,ys]}
  // 上：発生源の場所での波（質量 65）
  const top=(()=>{const xs=[],ys=[];for(const tau of taus){xs.push(xR-tau*S);ys.push(yT+A*Math.min(1.6,amp(tau,M0))*Math.cos(phase(tau,M0)))}return[xs,ys]})();
  PF.reg('redshift_mass',{
    w:7.6, h:3.9,
    params:[{id:'z', label:'赤方偏移 z', min:0, max:1, step:0.01, value:0.3, digits:2}],
    check:[{z:0},{z:0.09},{z:1}],
    draw(g,p){const C=g.COL,L=g.LW, s=1+p.z;
      g.plot(top[0],top[1],{col:C.ink,lw:L.shape});
      g.label(xL,yT+0.75,'発生源の場所で（質量 65）',{fs:14,ha:'left',col:C.text});
      // 下：届いた波（時間が 1+z 倍に伸びる）と、z=0 で (1+z) 倍重い連星
      const ob=[[],[]];
      for(const tau of taus){const x=xR-tau*S; const tr=tau/s; ob[0].push(x); ob[1].push(yB+A*Math.min(1.6,amp(tr,M0))*Math.cos(phase(tr,M0)))}
      g.plot(ob[0],ob[1],{col:C.blue,lw:L.curve});
      const hv=[[],[]];
      for(const tau of taus){hv[0].push(xR-tau*S); hv[1].push(yB+A*Math.min(1.6,amp(tau,M0*s))*Math.cos(phase(tau,M0*s)))}
      g.plot(hv[0],hv[1],{col:C.gray,lw:L.shape,dash:g.DASH});
      g.label(xL,yB+0.8,'届いた波（青）・質量 '+(M0*s).toFixed(0)+' の連星（点線）',{fs:14,ha:'left',col:C.blue});
      g.label(xR,0.2,'合体',{fs:14,ha:'right',col:C.text});
    }});
})();
