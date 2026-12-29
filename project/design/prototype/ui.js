(()=>{
const runs=[], log=[], data=[]
let timer,chart,page=0,tab=0
function tabs(selector,fn){
 const buttons=[...document.querySelectorAll(selector+' button')]
 buttons.forEach((b,i)=>b.onclick=()=>{buttons.forEach(x=>x.classList.toggle('on',b===x));fn(i,b.textContent)})
}
function portal(){
 $('cards').hidden=page!==0
 $('slot').textContent=timer?'执行槽使用中':'执行槽空闲'
 $('sub').textContent=['最近运行','全部运行','检查点','本机资源'][page]
 const rows=page===3?[['GPU','CUDA:0',$('slot').textContent,'单槽']]:runs.filter(r=>page!==2||r.state==='完成').map(r=>[r.id,r.task,page===2?'policy.pt':r.state,'种子 '+r.seed])
 $('history').innerHTML=rows.map(row=>'<div class="row">'+row.map(x=>'<div>'+x+'</div>').join('')+'</div>').join('')||'暂无记录。进入工作台模拟一次训练后，在此查看。'
 if(page!==0)$('history').insertAdjacentHTML('beforeend','<p><button id="back">打开工作台 →</button></p>')
 if($('back'))$('back').onclick=$('open').onclick
}
function output(){
 $('chart').hidden=tab!==0;$('detail').hidden=tab===0
 if(!tab&&chart){
 chart.resize()
 chart.setOption({animation:false,color:['#2458cf'],grid:{left:55,right:35,top:26,bottom:28},tooltip:{trigger:'axis'},xAxis:{type:'category',data:data.map((_,i)=>i+1)},yAxis:{type:'value'},series:[{type:'line',showSymbol:false,areaStyle:{opacity:.08},data}]})
 }
 $('detail').textContent=['',log.join('\n')||'等待提交','独立演示样例 · Reach · 每组 20 回合\n策略 A　成功 12/20　　策略 B　成功 16/20\n与上方模拟运行无关。',runs.filter(r=>r.state==='完成').map(r=>r.id+' / policy.pt（模拟条目）').join('\n')||'暂无已完成运行'][tab]
}
$('home').onclick=()=>{$('desk').hidden=true;$('portal').hidden=false;$('crumb').textContent='/　'+$('title').textContent;portal()}
$('open').onclick=()=>{
 $('portal').hidden=true;$('desk').hidden=false;$('crumb').textContent='/　桌面操作实验'
 chart??=echarts.init($('chart'));output()
}
tabs('nav',(i,t)=>{page=i;$('title').textContent=t;$('home').click()})
tabs('#tabs',i=>{tab=i;output()})
$('showCode').onclick=()=>{$('code').hidden=false;$('scene').hidden=true}
$('showScene').onclick=()=>{$('scene').hidden=false;$('code').hidden=true}
for(const [side,id] of [['left','tree'],['right','params']]){
 $(side).onclick=()=>{const b=$(id);b.hidden=!b.hidden;$('desk').style.setProperty('--'+side,b.hidden?'0px':'')}
}
for(const [id,side] of [['dx','left'],['dr','right'],['dy','bottom']]){
 const bar=$(id)
 bar.onpointerdown=e=>bar.setPointerCapture(e.pointerId)
 bar.onpointermove=e=>{
 if(!bar.hasPointerCapture(e.pointerId))return
 const vertical=id==='dy',width=$('desk').clientWidth
 const size=vertical?$('desk').getBoundingClientRect().bottom-e.clientY:id==='dx'?e.clientX:width-e.clientX
 if(!vertical)$(id==='dx'?'tree':'params').hidden=false
 $('desk').style.setProperty('--'+side,Math.max(160,Math.min(size,vertical?$('desk').clientHeight*.55:width*.31))+'px')
 }
}
function updateRun(state){
 const r=runs[0];r.state=state
 $('status').textContent=r.id+' · '+state
 log.push(r.id+'　'+state)
 for(const id of ['task','lr','seed','start'])$(id).disabled=!!timer
 $('stop').disabled=!timer;output();portal()
}
function finish(state){clearInterval(timer);timer=null;updateRun(state)}
$('start').onclick=()=>{
 if(timer||!$('lr').reportValidity()||!$('seed').reportValidity())return
 data.length=log.length=0
 runs.unshift({id:'D-'+(runs.length+1),seed:Number($('seed').value),task:$('task').value})
 $('spec').textContent='v1.0 · lr '+$('lr').value+' · seed '+$('seed').value
 timer=setInterval(()=>{
 const i=data.length+1
 data.push(Math.round(70*(1-Math.exp(-i/12))+5*Math.sin(i*2)))
 if(i===40)finish('完成');else updateRun('运行中 '+i+'/40')
 },300)
 updateRun('准备中')
}
$('stop').onclick=()=>finish('已停止')
new ResizeObserver(()=>{if(chart&&$('chart').clientWidth)chart.resize()}).observe($('chart'))
portal()
try{world.background=new THREE.Color(0xe9f0fa);$('task').onchange=refreshTask;refreshTask()}
catch{$('scene').textContent='当前浏览器无法显示 WebGL 示意场景，其他面板仍可使用。'}
})()
