const nav=document.querySelector('nav'),sections=[...document.querySelectorAll('section')]
const groups=[
 ['工作空间',[[1,'概览'],[2,'项目与版本']]],
 ['实验',[[3,'工作台'],[4,'仿真'],[9,'运行记录'],[5,'评测对比']]],
 ['资源',[[6,'模型'],[10,'数据集'],[7,'设备'],[11,'扩展']]]
]
document.querySelector('header .micro').after(nav)
let noticeTimeout
function receipt(msg){
 const node=$('receipt')
 node.hidden=false;node.textContent='✓　'+msg
 clearTimeout(noticeTimeout);noticeTimeout=setTimeout(()=>node.hidden=true,2300)
}
function routes(i){
 document.body.classList.toggle('welcome',i===0)
 const active=groups.findIndex(g=>g[1].some(([id])=>id===i))
 nav.innerHTML=groups.map(([name,items],k)=>'<button '+(k===active?'aria-current="true" class="active"':'')+' onclick="go('+items[0][0]+')">'+name+'</button>').join('')
 const scope=active===1?'桌面操作实验　 /　 '+($('task').selectedIndex?'Reach':'Push'):active===2?'实验室共享资源':'LAB 01'
 $('trail').innerHTML=active<0?'':('<strong>'+scope+'</strong>'+groups[active][1].map(([id,title])=>'<button '+(i===id?'class="current" aria-current="page"':'')+' onclick="go('+id+')">'+title+'</button>').join(''))
 if(active===1&&!$('task').selectedIndex&&i===5)$('trail').querySelector('strong').textContent='桌面操作实验　 /　 Reach 样例'
 $('trail').hidden=active<0
}
const teal='var(--teal)'
const cover=$('cover'),ink=$('flight').children
const still=matchMedia('(prefers-reduced-motion: reduce)')
let frame
function trace(t=0){
 cancelAnimationFrame(frame)
 if(!cover.classList.contains('active'))return
 const c=cover.getBoundingClientRect(),img=$('insect').getBoundingClientRect()
 const dot=cover.querySelector('h1 span').getBoundingClientRect()
 const x=dot.right-c.left+4,y=dot.bottom-c.top-dot.height*.21
 const at=(u,v)=>[img.left-c.left+u*img.width,img.top-c.top+v*img.height]
 const [a,b]=at(.452,.388),[tip,end]=at(.73,.925)
 ink[0].setAttribute('d','M'+at(.25,.01)+' L'+a+','+b+' L'+tip+','+end+' l'+img.width*.048+','+img.height*.093)
 const pts=[]
 for(let i=0;i<=160;i++){
   const u=i/160,amp=Math.sin(Math.PI*u)**2
   pts.push([x+(a-x)*u,y+(b-y)*u+amp*10*Math.sin(u*5*Math.PI-t*.0014)])
 }
 ink[1].setAttribute('d','M'+pts.join(' L'))
 if(!still.matches&&!document.body.classList.contains('quiet'))frame=requestAnimationFrame(trace)
}
new ResizeObserver(()=>trace()).observe(cover)
$('insect').onload=()=>trace()
still.addEventListener('change',()=>trace())
let timer=null,playback=null,step=64,tab=0,state='已暂停',logs=['D-01　示例检查点 064k'],page=0
try{world.background=new THREE.Color(0xedf4f8)
 world.traverse(obj=>{
   if(obj.material?.color?.getHex()===accent)obj.material.color.setHex(0x8499ac)
 })
 cube.material.color.setHex(0x2466b1)
 ring.material.color.setHex(0x00bdd1)
 refreshTask()}catch{$('scene').innerHTML='<p>请开启 WebGL 查看三维示意。</p>'}
function go(i){
 page=i;clearInterval(playback);$('play').textContent='▶ 同步播放'
 sections.forEach((s,k)=>s.classList.toggle('active',k===i));routes(i);$('receipt').hidden=true;playback=null
 const target={1:'stage',3:'viewport',4:'full',7:'device'}[i]
 if(target)$(target).append($('scene'));else document.body.append($('scene'))
 $('scene').hidden=!target
 $('simTask').textContent=$('task').value
 if(i===5)compare()
 window.scrollTo(0,0);trace()
}
function sync(){
 const reach=$('task').selectedIndex
 $('no').textContent=reach?'01 / 02　　REACH':'02 / 02　　PUSH'
 $('robot').textContent='XLeRobot'
 $('desc').textContent=reach?'目标到达实验':'物体推动实验'
 routes(page);try{refreshTask()}catch{}
}
function flip(){if(timer){go(3);return}$('task').selectedIndex=1-$('task').selectedIndex;sync()}
$('task').onchange=sync;sync()
function graph(lines,cursor){
 return '<svg viewBox="0 0 540 240" preserveAspectRatio="none"><g stroke="#dce6ed">'+Array.from({length:11},(_,i)=>'<path d="M'+(20+50*i)+' 12v206"/>').join('')+Array.from({length:6},(_,i)=>'<path d="M20 '+(18+i*40)+'h500"/>').join('')+'</g>'+lines.map((l,i)=>'<polyline points="'+l.join(' ')+'" fill="none" stroke="'+(i?'var(--ink)':teal)+'" stroke-width="2.5" stroke-dasharray="'+(i?'7 5':'none')+'"/>').join('')+cursor+'</svg>'
}
function panel(i){
 tab=i;document.querySelectorAll('.tabs button').forEach((b,k)=>b.classList.toggle('current',i===k))
 $('plot').textContent=i===1?logs.join('\n'):i===2?'policy_064k.pt　 ·　 样例'+(step===100?'　 /　policy_100k.pt':''):''
 if(!i)$('plot').innerHTML=graph([Array.from({length:step+1},(_,k)=>[20+5*k,200-163*(1-Math.exp(-k/24))+9*Math.sin(k*2.7)])],'<text x="20" y="238">0</text><text x="470" y="238">100k</text>')
}
function tick(){
 document.getElementById('metrics').dataset.live=String(!!timer||state==='已完成')
 $('metrics').innerHTML='<b>■ '+state+'</b>　 STEP '+step+'k / 100k　 REWARD '+(step*.65).toFixed(2)+'　 SUCCESS '+Math.round(step*.9)+'%　 CKPT 064k'
 $('progress').value=step;panel(tab)
 $('recent').innerHTML='<div class="line"><strong>D-01</strong>训练样例<b>'+state+'　'+step+'k</b><button onclick="go(3)">查看 ↗</button></div>'
 $('records').innerHTML=$('recent').innerHTML+'<p>以下为独立的 Reach 评测参考样例</p><button class="black" onclick="go(5)">D-02 / D-03　对比 →</button>'
}
$('start').onclick=()=>{
 if(timer){clearInterval(timer);timer=null;state=step===100?'已完成':'已停止'}
 else{if(!$('rate').reportValidity()||!$('seed').reportValidity())return
 step=0;state='运行中';timer=setInterval(()=>{step++;if(step===100)$('start').click();else tick()},200)}
 for(const id of ['task','rate','seed'])$(id).disabled=!!timer
 $('start').textContent=timer?'■ 停止训练':'▶ 模拟训练';logs.push(state+' / '+$('task').value+' / lr '+$('rate').value+' / seed '+$('seed').value);tick()
 receipt(state+' · '+$('task').value);$('start').classList.toggle('running',!!timer)
};tick()
function compare(){
 let n=+$('time').value
 const paths=[0,1].map(i=>Array.from({length:101},(_,k)=>[20+k*5,210-180*Math.exp(-k/(i?43:21))]))
 const xy=[0,1].map(i=>Array.from({length:101},(_,k)=>[30+4.5*k,90+Math.sin(k/32)*(i?92:-60)+i*k*.38]))
 const markers=sets=>sets.map((s,i)=>{
   const [x,y]=s[n]
   return i?'<rect x="'+(x-5)+'" y="'+(y-5)+'" width="10" height="10" fill="var(--ink)" stroke="white"/>'
     :'<circle cx="'+x+'" cy="'+y+'" r="6" fill="'+teal+'" stroke="white"/>'
 }).join('')
 $('distance').innerHTML=graph(paths,markers(paths)+'<path stroke="var(--muted)" stroke-dasharray="3 4" d="M'+(20+n*5)+' 10v208"/><text x="20" y="238">0 s</text><text x="490" y="238">4 s</text>')
 $('trajectory').innerHTML=graph(xy,markers(xy)+'<circle cx="480" cy="90" r="12" stroke="var(--teal)" fill="none"/>'+xy.map((s,i)=>[25,55,80].map(k=>'<path transform="translate('+s[k]+') rotate('+(Math.atan2(s[k+1][1]-s[k][1],4.5)*57.3)+')" d="M-6 -5L7 0L-6 5Z" fill="'+(i?'var(--ink)':teal)+'"/>').join('')).join(''))
 $('clock').textContent=(n*.04).toFixed(2)+' / 4.00 s'
 ;['a','b'].forEach((id,i)=>$(id).textContent=(i?'■ B　最终失败':'● A　最终成功')+'　 当前误差 '+(210-paths[i][n][1]).toFixed(1)+' mm')
}
$('time').oninput=compare
$('play').onclick=()=>{if(playback){clearInterval(playback);playback=null;$('play').textContent='▶ 同步播放';return}
 $('play').textContent='Ⅱ 暂停'
 playback=setInterval(()=>{$('time').value=(+$('time').value+1)%101;compare()},40)}
$('models').innerHTML=['A','B'].map((s,i)=>'<div class="line"><strong>Policy '+s+'</strong> PPO <span>Reach　/　v1.0</span><button onclick="originFor('+i+')">追溯来源 ↗</button></div>').join('')
function originFor(i){$('origin').innerHTML='<article>训练来源　 /　 D-0'+(i+2)+'　　成功率 '+(i?'60':'80')+'%　<button class="black" onclick="go(5)">对比评测 →</button></article>'}
originFor(0);go(0)
document.addEventListener('change',e=>{if(e.target.id!=='time')receipt('已更新当前演示配置')})
$('reset').addEventListener('click',()=>receipt('视角已复位'))
