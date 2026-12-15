/* #8 チャープ質量と周波数の上がり方（動かせる図）：m1・m2 を動かすと ℳ が変わり、合体までの周波数の曲線が動く。ℳ が同じなら、曲線も同じ。つまみ：m1, m2 */
(function(){
  const ox=0.9, oy=0.75, W=5.8, H=2.75, FMAX=300;
  const taus=PF.lin(0.2,0.003,240);
  const X=tau=>ox+(0.2-tau)/0.2*W, Y=f=>oy+f/FMAX*H;
  const fOf=(tau,M)=>Math.pow(5/(256*tau),3/8)*Math.pow(4.925e-6*M,-5/8)/Math.PI;
  function curve(M){const xs=[],ys=[];for(const t of taus){const f=fOf(t,M);if(f>FMAX)break;xs.push(X(t));ys.push(Y(f))}return[xs,ys]}
  const ref=curve(30);
  PF.reg('chirp_mass',{
    w:7.6, h:4.2,
    params:[{id:'m1', label:'m1（太陽の何倍）', min:5, max:60, step:0.5, value:39, digits:1},
            {id:'m2', label:'m2（太陽の何倍）', min:5, max:60, step:0.5, value:31, digits:1}],
    check:[{m1:54,m2:23.5},{m1:10,m2:8},{m1:60,m2:60}],
    draw(g,p){const C=g.COL,L=g.LW;
      const M=Math.pow(p.m1*p.m2,0.6)/Math.pow(p.m1+p.m2,0.2);
      g.axes(ox,oy,W,H,{xl:'',yl:''});
      g.label(ox+0.05,oy+H+0.22,'周波数',{fs:15,ha:'left'});
      g.label(ox+W,oy-0.5,'合体までの時間',{fs:15,ha:'right'});
      [[0.2,'−0.2 s'],[0.1,'−0.1 s'],[0.003,'合体']].forEach(([t,s])=>{g.seg(X(t),oy,X(t),oy-0.07,{lw:L.thin});g.label(X(t),oy-0.25,s,{fs:14})});
      [100,200,300].forEach(f=>{g.seg(ox,Y(f),ox-0.07,Y(f),{lw:L.thin});g.label(ox-0.12,Y(f),f+' Hz',{fs:14,ha:'right'})});
      g.plot(ref[0],ref[1],{col:C.gray,lw:L.shape,dash:g.DASH});
      g.seg(ox+3.0,oy+H-0.15,ox+3.45,oy+H-0.15,{col:C.gray,lw:L.shape,dash:g.DASH}); g.label(ox+3.55,oy+H-0.15,'観測（ℳ ≈ 30）',{fs:14,col:C.text,ha:'left'});
      const c=curve(M); if(c[0].length>1) g.plot(c[0],c[1],{col:C.blue,lw:L.curve});
      g.label(ox+0.35,oy+H-0.15,'ℳ = '+M.toFixed(1),{fs:17,col:C.blue,ha:'left',bold:true});
      g.label(ox+0.35,oy+H-0.55,'m1 + m2 = '+(p.m1+p.m2).toFixed(1),{fs:14,col:C.text,ha:'left'});
    }});
})();
