/* #1 検出器が測るのは、腕の伸び縮みの割合 h（符号つきの振幅）（動かせる図）：▶ で波が通り、腕 x と腕 y が交互に伸び縮みし、右に h が正・負で記録される。距離を2倍にすると振幅は半分。つまみ：時間・距離 */
(function(){
  const cx=0.75, cy=0.75, L0=2.2, K=0.32;          // 腕の角・腕の長さ・伸び縮みの誇張
  const N=400, ts=PF.lin(0,1,N), CYC=3;
  const ox=3.85, oy=2.2, W=3.45, A=0.85;          // 右の記録
  const X=t=>ox+t*W;
  PF.reg('strain_arms',{
    w:7.6, h:3.9,
    params:[{id:'t', label:'時間', min:0, max:1, step:0.002, value:0.42, show:false},
            {id:'d', label:'距離', min:1, max:3, step:0.1, value:1, digits:1, unit:' 倍'}],
    play:{id:'t', sec:8},
    check:[{t:0.75},{t:1,d:2}],
    draw(g,p){const C=g.COL,Lw=g.LW;
      const h=t=>Math.sin(2*Math.PI*CYC*t)/p.d;
      const hk=h(p.t);
      const Lx=L0*(1+K*hk), Ly=L0*(1-K*hk);
      // 静止の長さ（点線）
      g.seg(cx+L0,cy-0.18,cx+L0,cy+0.18,{col:C.gray,lw:Lw.thin,dash:g.DASH});
      g.seg(cx-0.18,cy+L0,cx+0.18,cy+L0,{col:C.gray,lw:Lw.thin,dash:g.DASH});
      // 腕と鏡
      g.seg(cx,cy,cx+Lx,cy,{col:C.ink,lw:Lw.shape});
      g.seg(cx,cy,cx,cy+Ly,{col:C.ink,lw:Lw.shape});
      g.rect(cx+Lx-0.04,cy-0.2,0.08,0.4,{fill:C.blue,col:null});
      g.rect(cx-0.2,cy+Ly-0.04,0.4,0.08,{fill:C.blue,col:null});
      g.rect(cx-0.09,cy-0.09,0.18,0.18,{fill:C.gray,col:null});
      g.label(cx+L0/2+0.1,cy-0.38,'腕 x',{fs:14,col:C.text});
      g.label(cx-0.32,cy+L0/2,'腕 y',{fs:14,col:C.text,ha:'right'});
      g.label(cx+1.55,cy+1.85,hk>0.02?'x が伸び、y が縮む':(hk<-0.02?'x が縮み、y が伸びる':''),{fs:14,col:C.orange});
      // 右：h の記録
      g.seg(ox,oy,ox+W,oy,{col:C.gray,lw:Lw.thin});
      g.seg(ox,oy-A-0.15,ox,oy+A+0.15,{col:C.gray,lw:Lw.thin});
      g.label(ox-0.08,oy+A,'＋',{fs:14,ha:'right',col:C.text});
      g.label(ox-0.08,oy-A,'−',{fs:14,ha:'right',col:C.text});
      g.label(ox+W/2,oy+A+0.45,'記録される h（ひずみ）',{fs:14,col:C.text});
      g.label(ox+W,oy-A-0.4,'時間 →',{fs:14,ha:'right',col:C.text});
      const k=Math.round(p.t*(N-1)), xs=[], ys=[];
      for(let i=0;i<=k;i++){xs.push(X(ts[i]));ys.push(oy+A*h(ts[i]))}
      g.plot(xs,ys,{col:C.blue,lw:Lw.curve});
      g.dot(X(ts[k]),oy+A*hk,0.06,C.orange);
      g.seg(ox,oy+A/p.d,ox+W,oy+A/p.d,{col:C.blue,lw:Lw.thin,dash:g.DASH});
      g.seg(ox,oy+A/(p.d*p.d),ox+W,oy+A/(p.d*p.d),{col:C.red,lw:Lw.thin,dash:g.DASH});
      g.label(ox+W,0.35,'赤の点線：距離の2乗で減るなら',{fs:14,ha:'right',col:C.red});
    }});
})();
