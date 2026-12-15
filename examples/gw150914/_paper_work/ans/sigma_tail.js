/* #15 有意度（σ）と「雑音だけでこれ以上が出る確率」（動かせる図）：σ を動かすと、正規分布の裾の確率が縦の対数で下がっていく。つまみ：有意度 */
(function(){
  const ox=0.95, oy=0.7, W=3.7, H=2.9, XM=6, YM=9;
  function erfc(x){const z=Math.abs(x),t=1/(1+0.5*z);const r=t*Math.exp(-z*z-1.26551223+t*(1.00002368+t*(0.37409196+t*(0.09678418+t*(-0.18628806+t*(0.27886807+t*(-1.13520398+t*(1.48851587+t*(-0.82215223+t*0.17087277)))))))));return x>=0?r:2-r}
  const Q=s=>0.5*erfc(s/Math.SQRT2);
  const X=s=>ox+s/XM*W, Y=lp=>oy+H*(1+lp/YM);
  const ss=PF.lin(0,XM,200), cx=ss.map(X), cy=ss.map(s=>Y(Math.log10(Q(s))));
  const bx=5.15, by=1.25, bw=2.25, bh=1.6, B=s=>bx+(s+3.5)/10*bw, gx=PF.lin(-3.5,6.5,160);
  const gy=gx.map(v=>by+bh*Math.exp(-v*v/2));
  PF.reg('sigma_tail',{
    w:7.6, h:4.1,
    params:[{id:'s', label:'有意度', min:0.5, max:6, step:0.1, value:4.6, digits:1, unit:'σ'}],
    check:[{s:2},{s:3},{s:6}],
    draw(g,p){const C=g.COL,L=g.LW;
      g.axes(ox,oy,W,H,{xl:'',yl:''});
      g.label(ox+0.05,oy+H+0.25,'雑音だけで、これ以上が出る確率',{fs:14,ha:'left'});
      for(let s=0;s<=6;s+=2){g.seg(X(s),oy,X(s),oy-0.07,{lw:L.thin});g.label(X(s),oy-0.25,s+'σ',{fs:14})}
      [0,-3,-6,-9].forEach(e=>{g.seg(ox,Y(e),ox-0.07,Y(e),{lw:L.thin});g.label(ox-0.1,Y(e),e===0?'1':'$10^{'+e+'}$',{fs:14,ha:'right'})});
      g.plot(cx,cy,{col:C.ink,lw:L.shape});
      const q=Q(p.s), lp=Math.log10(q), px=X(p.s), py=Y(lp);
      g.seg(px,oy,px,py,{col:C.orange,lw:L.thin,dash:g.DASH}); g.seg(ox,py,px,py,{col:C.orange,lw:L.thin,dash:g.DASH});
      g.dot(px,py,0.07,C.orange);
      const e=Math.floor(lp), m=q/Math.pow(10,e);
      g.label(bx-0.2,3.45,'確率 ≈ '+m.toFixed(1)+' × $10^{'+e+'}$',{fs:16,col:C.orange,ha:'left',bold:true});
      g.label(bx-0.2,3.05,'≈ '+Math.round(1/q).toLocaleString('ja-JP')+' 回に 1 回',{fs:14,col:C.text,ha:'left'});
      // 正規分布の裾（右）
      g.seg(bx,by,bx+bw,by,{lw:L.thin});
      for(let i=0;i<gx.length;i++){if(gx[i]>=p.s) g.seg(B(gx[i]),by,B(gx[i]),gy[i],{col:C.orange,lw:1.6})}
      g.plot(gx.map(B),gy,{col:C.blue,lw:L.shape});
      g.seg(B(p.s),by,B(p.s),by+bh*0.55,{col:C.orange,lw:L.thin});
      g.label(B(0),by-0.25,'雑音のばらつき',{fs:14,col:C.blue});
    }});
})();
