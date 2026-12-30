(()=>{
const root=document.querySelector('.rd'),base=root.dataset.base,calm=matchMedia('(prefers-reduced-motion: reduce)').matches;
const G={borscht:{tint:'#340b0f'},chicken:{tint:'#33210a'},pasta:{tint:'#2e2810'},salad:{tint:'#132a12'},compote:{tint:'#2b0a1c'}};
function viewer(cv){
 const x=cv.getContext('2d');cv.width=1600;cv.height=900;
 let k,a=0,el=28,v=0,drag=null,seen=false,t=0,dirty=true;
 new IntersectionObserver(e=>{seen=e[0].isIntersecting;dirty=true}).observe(cv);
 cv.onpointerdown=e=>{drag=[e.clientX,e.clientY];v=0;cv.setPointerCapture(e.pointerId)};
 cv.onpointermove=e=>{if(!drag)return;v=(e.clientX-drag[0])*.6;a+=v;el=Math.max(8,Math.min(75,el+(e.clientY-drag[1])*.3));drag=[e.clientX,e.clientY];dirty=true};
 cv.onpointerup=cv.onpointercancel=()=>drag=null;
 cv.onkeydown=e=>{const s={ArrowLeft:-15,ArrowRight:15}[e.key];if(s){a+=s;dirty=true}};
 (function tick(n){const dt=Math.min(50,n-t||16);t=n;if(!drag){v*=.93;a+=v+(calm?0:dt*.03)}
  if(k&&seen&&!cv.closest('.rd-full:not(.open)')&&(dirty||drag||!calm||Math.abs(v)>.05)){Dish3D(k,a,el,x);dirty=false}requestAnimationFrame(tick)})(0);
 addEventListener('dishtex',()=>dirty=true);
 return key=>{k=key;a=0;el=28;v=0;dirty=true}}
const cards=[...root.querySelectorAll('.rd-card')];
cards.forEach(c=>viewer(c.querySelector('canvas'))(c.dataset.key));
const full=root.querySelector('.rd-full'),show=viewer(full.querySelector('canvas'));let cur=0,opener;
function fill(i){cur=(i+cards.length)%cards.length;const c=cards[cur];show(c.dataset.key);full.style.setProperty('--tint',G[c.dataset.key].tint);
 full.querySelector('.rd-chips').replaceChildren(...c.querySelector('.rd-ing').textContent.replace(/\.\s*$/,'').split(',').map(t=>Object.assign(document.createElement('li'),{textContent:t.trim()})));full.scrollTop=0;
 for(const s of['h3','.rd-desc','.rd-price'])full.querySelector('[data-f="'+s+'"]').textContent=c.querySelector(s).textContent;qty()}
function qty(){const n=+cards[cur].querySelector('input').value;full.querySelector('.rd-add').textContent=n?`Добавить ещё (в заказе ${n})`:'Добавить в заказ'}
function open(i,el){opener=el;const r=el.getBoundingClientRect();full.style.setProperty('--from',`inset(${r.top}px ${innerWidth-r.right}px ${innerHeight-r.bottom}px ${r.left}px round 14px)`);fill(i);full.offsetWidth;full.classList.add('open');full.inert=false;document.body.style.overflow='hidden';full.querySelector('.rd-x').focus({preventScroll:true})}
function close(){full.classList.remove('open');full.inert=true;document.body.style.overflow='';opener&&opener.focus({preventScroll:true})}
full.inert=true;
full.querySelector('.rd-x').onclick=close;
full.querySelector('.rd-prev').onclick=()=>fill(cur-1);full.querySelector('.rd-next').onclick=()=>fill(cur+1);
full.querySelector('.rd-add').onclick=()=>{cards[cur].querySelector('.qty-plus').click();qty()};
addEventListener('keydown',e=>e.key==='Escape'&&full.classList.contains('open')&&close());
cards.forEach((c,i)=>c.querySelector('.rd-open').onclick=e=>open(i,c.querySelector('canvas')));
// 3D-карусель
const stage=root.querySelector('.rd-stage'),ring=root.querySelector('.rd-ring'),hero=root.querySelector('.rd-hero'),n=cards.length;
if(!n)return;
let W,R,a=0,v=0,down=null,moved=0,hover=false;const step=360/n;
const faces=cards.map((c,i)=>{const b=document.createElement('button');b.type='button';b.className='rd-face';b.innerHTML=`<img alt="" src="${base+c.dataset.key}-cover.jpg"><span></span>`;b.lastChild.textContent=c.querySelector('h3').textContent;b.onclick=()=>moved<8&&open(i,b);ring.append(b);return b});
function size(){W=Math.min(360,innerWidth*.62);R=Math.max(W*.8,W/2/Math.tan(Math.PI/Math.max(n,3))+30);ring.style.setProperty('--w',W+'px');faces.forEach((f,i)=>f.style.transform=`rotateY(${i*step}deg) translateZ(${R}px)`)}
size();addEventListener('resize',size);
stage.onpointerdown=e=>{down=e.clientX;moved=0;v=0};
addEventListener('pointermove',e=>{if(down===null)return;const dx=e.clientX-down;down=e.clientX;moved+=Math.abs(dx);v=dx*.25;a+=v});
addEventListener('pointerup',()=>down=null);addEventListener('pointercancel',()=>down=null);
stage.onmouseenter=()=>hover=true;stage.onmouseleave=()=>hover=false;
let last=-1;(function spin(){if(down===null){a+=v+(hover||calm?0:.12);v*=.93}ring.style.transform=`translateZ(${-R}px) rotateY(${a}deg)`;
 const f=((Math.round(-a/step)%n)+n)%n;faces.forEach((el,i)=>el.style.opacity=i===f?1:.55);
 if(f!==last){last=f;hero.style.setProperty('--tint',G[cards[f].dataset.key].tint)}requestAnimationFrame(spin)})();
})();
