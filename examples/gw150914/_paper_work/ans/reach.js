/* #14 感度を k 倍にすると、届く距離は k 倍（振幅で測る）、体積は k^3 倍（動かせる図）：感度を上げると青い円（振幅で測る）が k 倍に、灰色の点線の円（もしエネルギーで測るなら）は √k 倍にしか広がらない。つまみ：感度 */
(function(){
  const cx=2.0, cy=2.1, r0=0.3;
  PF.reg('reach',{
    w:7.6, h:3.9,
    params:[{id:'k', label:'感度', min:1, max:5, step:0.1, value:3, digits:1, unit:' 倍'}],
    check:[{k:1},{k:5}],
    draw(g,p){const C=g.COL,L=g.LW, k=p.k;
      g.circle(cx,cy,r0*k,{col:C.blue,lw:L.curve,fill:C.pale});
      g.circle(cx,cy,r0*Math.sqrt(k),{col:C.gray,lw:L.shape,dash:g.DASH});
      g.circle(cx,cy,r0,{col:C.ink,lw:L.thin});
      g.dot(cx,cy,0.05,C.ink);
      const tx=4.05;
      g.label(tx,3.0,'振幅で測る（実際）',{fs:14,ha:'left',col:C.blue});
      g.label(tx,2.55,'距離 '+k.toFixed(1)+' 倍・体積 '+Math.round(k*k*k)+' 倍',{fs:15,ha:'left',col:C.blue,bold:true});
      g.label(tx,1.6,'エネルギーで測るなら',{fs:14,ha:'left',col:C.gray});
      g.label(tx,1.15,'距離 '+Math.sqrt(k).toFixed(1)+' 倍・体積 '+Math.pow(k,1.5).toFixed(1)+' 倍',{fs:15,ha:'left',col:C.gray,bold:true});
      g.label(cx,0.25,'黒い円：もとの届く範囲',{fs:14,col:C.text});
    }});
})();
