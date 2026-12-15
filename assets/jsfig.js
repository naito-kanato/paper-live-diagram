/* 動かせる図（答えに付ける、つまみつきの図）の描画部品。build_html.py が、動かせる図のある HTML にだけ、1回入れる。
   図は 作業フォルダ/ans/<名前>.js に PF.reg('<名前>',{…}) で書く（書き方は references/jsfig.md）。
   座標は figstyle.py と同じ：単位はインチ、原点は左下、文字の大きさと線の太さは pt。matplotlib の図をそのまま移せる。 */
var PF=(function(){
'use strict';
var COL={text:'#545455',ink:'#222222',blue:'#215F99',lblue:'#4E95D9',red:'#C0504D',hot:'#FF0000',green:'#4EA72E',orange:'#E97132',purple:'#7A5CA8',
  gray:'#9A9A9A',pale:'#DCE9F7',warm:'#FBE1E1',lilac:'#E9E1F3',sand:'#E8C07D',light:'#F2F2F2'};
/* 画面の言葉（英語の表示のページは、template.html が words() で差しかえる） */
var WD={play:'動かす・止める',fail:'動かせる図が描けません',sep:'、'};
function words(o){for(var k in o)if(o[k])WD[k]=o[k]}
var LW={curve:2.5,shape:1.5,thin:1.0,arrow:2.0},DASH=[3,3],LONG=[9,5];
var SANS='"Meiryo","Yu Gothic","Hiragino Sans","Hiragino Kaku Gothic ProN","Noto Sans CJK JP",sans-serif';
var SERIF='"Times New Roman","Cambria",Times,serif';
/* ギリシャ小文字は、数式用の斜体の字形（U+1D6FC〜）で出す：ふつうの斜体だと ν が v に見える。その字形を持つフォントがないときは、ふつうの斜体 */
var MATHF='"Cambria Math","STIX Two Math","Noto Sans Math","Latin Modern Math",serif',mathOK=null;
function hasMath(ctx){if(mathOK!==null)return mathOK;var f=ctx.font;ctx.font='40px '+MATHF;var a=ctx.measureText('\uD835\uDF08').width,b=ctx.measureText('\uDBBF\uDFFD').width;ctx.font=f;mathOK=a>0&&Math.abs(a-b)>0.5;return mathOK}
function mathGreek(t){var o='';for(var i=0;i<t.length;i++){var c=t.charCodeAt(i);o+=(c>=0x3B1&&c<=0x3C9)?String.fromCodePoint(0x1D6FC+c-0x3B1):t[i]}return o}
var GREEK={varphi:'φ',phi:'φ',nu:'ν',hbar:'ħ',omega:'ω',Omega:'Ω',Delta:'Δ',delta:'δ',pi:'π',tau:'τ',theta:'θ',mu:'μ',alpha:'α',beta:'β',gamma:'γ',
  lambda:'λ',eta:'η',epsilon:'ε',rho:'ρ',sigma:'σ',kappa:'κ',xi:'ξ',psi:'ψ',chi:'χ',Phi:'Φ',Gamma:'Γ',Sigma:'Σ'};
var SYM={times:'×',cdot:'·',propto:'∝',approx:'≈',simeq:'≃',sim:'∼',le:'≤',ge:'≥',ll:'≪',gg:'≫',to:'→',infty:'∞',pm:'±',neq:'≠',partial:'∂',ell:'ℓ'};
var FUNC={sin:1,cos:1,tan:1,exp:1,ln:1,log:1,max:1,min:1};

/* ---- 文字：ふつうの文の中に $…$ で式を書ける（_ と ^ で添え字、\varphi などのギリシャ文字、\sin などの関数、\mathrm{…} で立体） ---- */
function runs(s){var out=[],parts=String(s).split('$');
  for(var i=0;i<parts.length;i++){if(i%2===0){if(parts[i])out.push({t:parts[i],it:0,sh:0})}else mathRuns(parts[i],out,0)}
  return out}
function mathRuns(m,out,sh){var i=0,buf='';
  function flush(){if(!buf)return;var re=/[A-Za-zα-ωϕ]+|[^A-Za-zα-ωϕ]+/g,x;
    while((x=re.exec(buf))){var t=x[0],it=/^[A-Za-zα-ωϕ]/.test(t);if(!it)t=t.replace(/\s+/g,'').replace(/-/g,'−').replace(/([=+−<>≈∝≤≥→×])/g,sh?'$1':' $1 ');if(t)out.push({t:t,it:it?1:0,sh:sh,fn:1})}
    buf=''}
  function group(){if(m[i]==='{'){var d=1,j=i+1;while(j<m.length&&d){if(m[j]==='{')d++;else if(m[j]==='}')d--;j++}var g=m.slice(i+1,j-1);i=j;return g}
    if(m[i]==='\\'){var x=/^\\[A-Za-z]+/.exec(m.slice(i));if(x){i+=x[0].length;return x[0]}}
    var c=m[i]||'';i++;return c}
  while(i<m.length){var c=m[i];
    if(c==='_'||c==='^'){flush();i++;mathRuns(group(),out,c==='_'?-1:1)}
    else if(c==='\\'){flush();var x=/^\\([A-Za-z]+)/.exec(m.slice(i));if(!x){i++;continue}var n=x[1];i+=x[0].length;
      if(n==='mathrm'||n==='text'){out.push({t:group(),it:0,sh:sh})}
      else if(GREEK[n])out.push({t:GREEK[n],it:/^[A-Z]/.test(n)?0:1,sh:sh,gk:/^[α-ω]$/.test(GREEK[n])?1:0});
      else if(SYM[n])out.push({t:sh?SYM[n]:' '+SYM[n]+' ',it:0,sh:sh});
      else if(FUNC[n])out.push({t:'\u2009'+n+'\u2009',it:0,sh:sh,fn:1});
      else if(n===','||n==='quad')out.push({t:' ',it:0,sh:sh});
      else out.push({t:n,it:0,sh:sh})}
    else if(c==='{'||c==='}'){flush();i++}
    else{buf+=c;i++}}
  flush()}

/* ---- 描く道具（draw(g,p) の g）。座標はインチ・左下が原点 ---- */
function G(ctx,def,W){var k=W/def.w,H=def.h,pt=k/72;
  var g={w:def.w,h:def.h,COL:COL,LW:LW,DASH:DASH,LONG:LONG,minfs:99,oob:[],bad:0};
  function X(x){return x*k}function Y(y){return (H-y)*k}
  function ok(v){if(isFinite(v))return true;g.bad++;return false}
  function pen(o){var lw=o.lw||LW.curve;ctx.strokeStyle=o.col||COL.ink;ctx.lineWidth=lw*pt;ctx.setLineDash(o.dash?o.dash.map(function(d){return d*lw*pt}):[]);
    ctx.lineCap=o.cap||(o.dash?'butt':'square');ctx.lineJoin='round'}
  /* 折れ線：xs と ys は同じ長さの配列 */
  g.plot=function(xs,ys,o){o=o||{};pen(o);ctx.beginPath();var on=false;
    for(var i=0;i<xs.length;i++){if(!isFinite(xs[i])||!isFinite(ys[i])){on=false;g.bad++;continue}if(on)ctx.lineTo(X(xs[i]),Y(ys[i]));else{ctx.moveTo(X(xs[i]),Y(ys[i]));on=true}}
    ctx.stroke();ctx.setLineDash([])};
  g.seg=function(x0,y0,x1,y1,o){g.plot([x0,x1],[y0,y1],o)};
  /* 矢印（先が塗りの三角）。both:true で両側 */
  g.arrow=function(x0,y0,x1,y1,o){o=o||{};if(!(ok(x0)&&ok(y0)&&ok(x1)&&ok(y1)))return;var col=o.col||COL.ink,lw=o.lw||LW.arrow,ms=o.ms||16,L=(0.4*ms+1.6*lw)*pt,Wd=(0.2*ms+0.8*lw)*pt;
    var ax=X(x0),ay=Y(y0),bx=X(x1),by=Y(y1),d=Math.hypot(bx-ax,by-ay);if(d<1e-6)return;var ux=(bx-ax)/d,uy=(by-ay)/d,hl=Math.min(L,o.both?d/2:d);
    function head(px,py,sx){ctx.beginPath();ctx.moveTo(px,py);ctx.lineTo(px-sx*ux*hl+uy*Wd,py-sx*uy*hl-ux*Wd);ctx.lineTo(px-sx*ux*hl-uy*Wd,py-sx*uy*hl+ux*Wd);ctx.closePath();ctx.fillStyle=col;ctx.fill()}
    pen({col:col,lw:lw,dash:o.dash,cap:'butt'});ctx.beginPath();ctx.moveTo(ax+(o.both?ux*hl*0.9:0),ay+(o.both?uy*hl*0.9:0));ctx.lineTo(bx-ux*hl*0.9,by-uy*hl*0.9);ctx.stroke();ctx.setLineDash([]);
    head(bx,by,1);if(o.both)head(ax,ay,-1)};
  /* 点（塗りの丸。r はインチ） */
  g.dot=function(x,y,r,col){if(!(ok(x)&&ok(y)))return;ctx.beginPath();ctx.arc(X(x),Y(y),(r||0.07)*k,0,2*Math.PI);ctx.fillStyle=col||COL.red;ctx.fill()};
  g.circle=function(x,y,r,o){o=o||{};if(!(ok(x)&&ok(y)))return;ctx.beginPath();ctx.arc(X(x),Y(y),r*k,0,2*Math.PI);if(o.fill){ctx.fillStyle=o.fill;ctx.fill()}
    if(o.col!==null&&(o.col||!o.fill)){pen({col:o.col||COL.ink,lw:o.lw||LW.shape,dash:o.dash});ctx.stroke();ctx.setLineDash([])}};
  /* 四角（x,y は左下）。fill＝塗り、col＝枠（なしなら null） */
  g.rect=function(x,y,w,h,o){o=o||{};if(!(ok(x)&&ok(y)&&ok(w)&&ok(h)))return;if(o.fill){ctx.fillStyle=o.fill;ctx.fillRect(X(x),Y(y+h),w*k,h*k)}
    if(o.col!==null&&(o.col||!o.fill)){pen({col:o.col||COL.ink,lw:o.lw||LW.shape,dash:o.dash,cap:'butt'});ctx.strokeRect(X(x),Y(y+h),w*k,h*k);ctx.setLineDash([])}};
  /* ラベル。fs は pt（下限は figstyle.py の MIN_FONT。jsfig_check.py が知らせる）。ha：left / center / right、va：top / center / bottom */
  g.label=function(x,y,s,o){o=o||{};if(!(ok(x)&&ok(y)))return;var fs=o.fs||15,px=fs*pt,R=runs(s),tw=0,i,r;if(fs<g.minfs)g.minfs=fs;
    var mg=hasMath(ctx);R.forEach(function(r){if(r.gk&&mg&&!r.mg){r.t=mathGreek(r.t);r.mg=1}});
    function font(r){var z=(r.sh?0.7:1)*px;ctx.font=r.mg?z+'px '+MATHF:(r.it?'italic ':'')+(o.bold&&!r.it?'bold ':'')+z+'px '+(r.it||r.fn?SERIF:SANS)}
    for(i=0;i<R.length;i++){r=R[i];font(r);r.wd=ctx.measureText(r.t).width+(r.it&&!r.sh?0.04*px:0);tw+=r.wd}
    var ha=o.ha||'center',va=o.va||'center',x0=X(x)-(ha==='center'?tw/2:ha==='right'?tw:0),yb=Y(y)+(va==='center'?0.36*px:va==='top'?0.82*px:-0.14*px);
    if(o.bg){ctx.fillStyle=o.bg;ctx.fillRect(x0-0.15*px,yb-0.95*px,tw+0.3*px,1.3*px)}
    if(x0<-1||x0+tw>W+1||yb-0.8*px<-1||yb+0.2*px>H*k+1)g.oob.push(String(s));
    ctx.fillStyle=o.col||COL.ink;ctx.textBaseline='alphabetic';ctx.textAlign='left';var cx=x0;
    for(i=0;i<R.length;i++){r=R[i];font(r);ctx.fillText(r.t,cx,yb+(r.sh<0?0.24*px:r.sh>0?-0.4*px:0));cx+=r.wd}};
  /* 軸（左下の角から、右と上へ）。xl・yl は軸の名前（'' で出さない） */
  g.axes=function(ox,oy,w,h,o){o=o||{};g.seg(ox,oy,ox,oy+h,{lw:LW.shape});g.seg(ox,oy,ox+w,oy,{lw:LW.shape});var fs=o.fs||16;
    if(o.yl!=='')g.label(ox,oy+h+0.2,o.yl||'$y$',{fs:fs});if(o.xl!=='')g.label(ox+w+0.2,oy,o.xl||'$x$',{fs:fs})};
  return g}

/* ---- 計算の小道具 ---- */
function lin(a,b,n){var o=new Array(n),i;for(i=0;i<n;i++)o[i]=a+(b-a)*i/(n-1);return o}
/* 第1種ベッセル関数 J_n(x)：(1/π)∫₀^π cos(nτ − x sinτ) dτ を台形で */
function besselJ(n,x){var N=240,s=0,i,t;for(i=0;i<=N;i++){t=Math.PI*i/N;s+=(i===0||i===N?0.5:1)*Math.cos(n*t-x*Math.sin(t))}return s/N}

/* ---- 図の登録・状態・描き直し ---- */
var REG={},ST={},INST=[],raf=0,last=0,io=null,ro=null;
var reduced=false;try{reduced=matchMedia('(prefers-reduced-motion: reduce)').matches}catch(e){}
/* 同じ名前を登録し直したとき（ライブで図を直したとき）は、前のつまみの状態を捨てる（つまみの組が変わっていても崩れないように） */
function reg(name,def){def.name=name;def.params=def.params||[];if(REG[name])Object.keys(ST).forEach(function(k){if(k.slice(-name.length-1)==='|'+name)delete ST[k]});REG[name]=def}
function has(name){return !!REG[name]}
function playQ(def){if(!def.play)return null;for(var i=0;i<def.params.length;i++)if(def.params[i].id===def.play.id)return def.params[i];return null}
function toU(def,v){var q=playQ(def);if(!q)return 0;var f=Math.max(0,Math.min(1,(v-q.min)/(q.max-q.min)));return def.play.bounce?Math.acos(1-2*f)/(2*Math.PI):f}
function fromU(def,u){var q=playQ(def),f=def.play.bounce?0.5*(1-Math.cos(2*Math.PI*u)):u;return q.min+(q.max-q.min)*f}
function state(def,key){var s=ST[key];if(s)return s;s=ST[key]={p:{},ver:0,playing:false,u:0};
  def.params.forEach(function(q){s.p[q.id]=q.value!=null?q.value:q.min});
  if(playQ(def)){s.u=toU(def,s.p[def.play.id]);s.playing=!reduced&&def.play.auto===true}   /* はじめは止めておく。▶ を押すと動く（auto:true は、ユーザーが頼んだ図だけ） */
  return s}
function render(ctx,def,p,W){var Hh=Math.round(W*def.h/def.w);ctx.setTransform(1,0,0,1,0,0);ctx.setLineDash([]);ctx.fillStyle='#fff';ctx.fillRect(0,0,W,Hh);var g=G(ctx,def,W);def.draw(g,p);return g}
function paint(i){var c=i.cv,def=i.def,cw=c.clientWidth;if(!cw)return false;var dpr=Math.min(3,window.devicePixelRatio||1),W=Math.round(cw*dpr),Hh=Math.round(W*def.h/def.w);
  if(c.width!==W||c.height!==Hh){c.width=W;c.height=Hh}
  try{render(c.getContext('2d'),def,i.st.p,W)}catch(e){i.st.playing=false;if(window.console)console.warn(WD.fail+': '+def.name,e)}
  return true}
function fmt(q,v){if(q.show===false)return '';if(q.fmt)return q.fmt(v);var d=q.digits!=null?q.digits:2;return v.toFixed(d)+(q.unit||'')}
function sync(i){var s=i.st;i.rows.forEach(function(r){var v=s.p[r.q.id];if(document.activeElement!==r.inp||s.playing)r.inp.value=v;r.out.textContent=fmt(r.q,v)});
  if(i.btn){i.btn.textContent=s.playing?'⏸':'▶';i.btn.setAttribute('aria-pressed',String(s.playing))}}
function need(){if(!raf)raf=requestAnimationFrame(tick)}
/* 変わった図だけ描き直す。つまみを動かしたときは、次のコマを待たずにその場で描く */
function redraw(){INST.forEach(function(i){if(!i.cv.isConnected||(i.ver===i.st.ver&&!i.dirty))return;if(paint(i)){i.ver=i.st.ver;i.dirty=false}sync(i)})}
function touch(st){INST.forEach(function(x){if(x.st===st)x.dirty=true});redraw()}
function tick(ts){raf=0;var dt=last?Math.min(0.1,(ts-last)/1000):0;last=ts;var live=false,seen={};
  INST=INST.filter(function(i){if(i.cv.isConnected)return true;if(io)io.unobserve(i.cv);if(ro)ro.unobserve(i.cv);return false});
  INST.forEach(function(i){var s=i.st;if(!s.playing||!i.vis||seen[i.key])return;seen[i.key]=1;live=true;
    s.u=(s.u+dt/(i.def.play.sec||8))%1;s.p[i.def.play.id]=fromU(i.def,s.u);s.ver++});
  redraw();if(live)need();else last=0}
function instOf(cv){for(var i=0;i<INST.length;i++)if(INST[i].cv===cv)return INST[i];return null}
/* 図を1つ作る：canvas と、つまみの列。失敗したら null（呼ぶ側は、止まった図のままにする） */
function build(name,key,alt,cls){var def=REG[name];if(!def)return null;var st=state(def,key);
  try{var t=document.createElement('canvas');t.width=240;t.height=Math.round(240*def.h/def.w);render(t.getContext('2d'),def,st.p,240)}
  catch(e){if(window.console)console.warn(WD.fail+': '+name,e);return null}
  var cv=document.createElement('canvas');cv.className=cls||'jsfig';cv.setAttribute('role','img');cv.setAttribute('aria-label',alt||'');cv.dataset.js=name;
  cv.style.aspectRatio=def.w+' / '+def.h;cv.width=720;cv.height=Math.round(720*def.h/def.w);
  var ctl=document.createElement('div');ctl.className='jsctl';var inst={cv:cv,ctl:ctl,def:def,st:st,key:key,ver:-1,dirty:true,vis:!window.IntersectionObserver,rows:[],btn:null};
  def.params.forEach(function(q){var row=document.createElement('label');row.className='jsrow';
    var isP=def.play&&def.play.id===q.id,b=document.createElement(isP?'button':'span');b.className=isP?'jsplay':'jsplay none';
    if(isP){b.type='button';b.title=WD.play;b.addEventListener('click',function(e){e.preventDefault();st.playing=!st.playing;if(st.playing)st.u=toU(def,st.p[q.id]);touch(st);need()});inst.btn=b}
    var nm=document.createElement('span');nm.className='jsl';nm.textContent=q.label||q.id;
    var inp=document.createElement('input');inp.type='range';inp.min=q.min;inp.max=q.max;inp.step=q.step||(q.max-q.min)/200;inp.value=st.p[q.id];inp.setAttribute('aria-label',q.label||q.id);
    var out=document.createElement('output');
    inp.addEventListener('input',function(){st.p[q.id]=+inp.value;if(isP){st.playing=false;st.u=toU(def,st.p[q.id])}st.ver++;touch(st)});
    row.appendChild(b);row.appendChild(nm);row.appendChild(inp);row.appendChild(out);ctl.appendChild(row);inst.rows.push({q:q,inp:inp,out:out})});
  INST.push(inst);
  if(window.IntersectionObserver){if(!io)io=new IntersectionObserver(function(es){es.forEach(function(e){var x=instOf(e.target);if(x){x.vis=e.isIntersecting;if(x.vis){x.dirty=true;redraw();need()}}})});io.observe(cv)}
  if(window.ResizeObserver){if(!ro)ro=new ResizeObserver(function(es){es.forEach(function(e){var x=instOf(e.target);if(x)x.dirty=true});redraw()});ro.observe(cv)}
  need();return inst}
/* 止まった図（img[data-js]）を、動かせる図に置きかえる。つまみは、図の箱（.shot）のすぐ下に置く */
function mount(img,key){var name=img.getAttribute('data-js'),inst=build(name,key,img.alt,img.className+' jsfig');if(!inst)return null;
  if(img.dataset.fig)inst.cv.dataset.fig=img.dataset.fig;inst.cv.title=img.title||'';var shot=img.parentElement;img.replaceWith(inst.cv);
  if(shot&&shot.classList.contains('shot'))shot.after(inst.ctl);else inst.cv.after(inst.ctl);
  paint(inst)&&(inst.ver=inst.st.ver,inst.dirty=false);sync(inst);return inst}
function pause(cv){var i=instOf(cv);if(i&&i.st.playing){i.st.playing=false;touch(i.st)}}
/* いまの絵を画像にする（範囲コメントの切り抜き用）。つまみの値も返す */
function snap(cv,maxW){var i=instOf(cv);if(!i)return null;var W=maxW||960,t=document.createElement('canvas');t.width=W;t.height=Math.round(W*i.def.h/i.def.w);
  try{render(t.getContext('2d'),i.def,i.st.p,W);var url=t.toDataURL('image/webp',0.85);if(url.indexOf('data:image/webp')!==0)url=t.toDataURL('image/jpeg',0.88);
    return {url:url,w:t.width,h:t.height,knobs:i.def.params.map(function(q){var v=i.st.p[q.id];return (q.label||q.id)+'='+(q.show===false?v.toFixed(3):fmt(q,v))}).join(WD.sep)}}
  catch(e){return null}}
return {reg:reg,has:has,build:build,mount:mount,pause:pause,snap:snap,render:render,words:words,lin:lin,besselJ:besselJ,COL:COL,LW:LW,DASH:DASH,LONG:LONG,_reg:REG,_runs:runs};
})();
