const $=id=>document.getElementById(id), icon=n=>icons[n]||'', btn=(t,f,cl='')=>'<button class="'+cl+'" onclick="'+f+'">'+t+'</button>'
document.querySelectorAll('[data-i]').forEach(i=>i.outerHTML=icon(i.dataset.i))
const docs={'train.py':`import gymnasium as gym
import mani_skill.envs
from runner import train

# XLeRobot · 桌面推动
env = gym.make(
    "XLePush-v1",
    num_envs=64,
    obs_mode="state",
    control_mode="pd_joint_delta_pos",
)

if __name__ == "__main__":
    train(
        env,
        algorithm="PPO",
        learning_rate=0.0003,
        total_steps=1_000_000,
        seed=3,
    )`,'push.py':'# 任务成功条件示意\nerror = norm(obj_xy - goal_xy)\nsuccess = error < 0.05','reach.py':'# 末端与目标距离\nerror = norm(tcp - goal)','ppo.yaml':'algorithm: PPO\nlearning_rate: 0.0003\nnum_envs: 64\nseed: 3','evaluate.py':'# 批量评测示意\nfor seed in range(20):\n    evaluate(model, seed)','README.md':'RoboEval / 前端演示\n所有数据均为示例。'}
const names=Object.keys(docs),views=['资源管理器','搜索','源代码管理','运行和调试','扩展','账户','设置'],filesFor=i=>btn(icon(i==3?'Settings':i==5?'FileText':'FileCode')+names[i],'openFile('+i+')',cur==i?'sel':'')
let cur=0,sideID=0,selected=0,running=true
function toggle(id){$(id).classList.toggle('hidden')}
function expand(){toggle('edit')}
function side(i){
 sideID=i;$('tree').classList.remove('hidden')
 let items=['Files','Search','GitBranch','Play','Blocks','CircleUser','Settings']
 $('rail').innerHTML=items.map((x,k)=>(k===5?'<span></span>':'')+'<button title="'+views[k]+'" class="'+(i==k?'on':'')+'" onclick="sideID=='+k+'?toggle(\'tree\'):side('+k+')">'+icon(x)+'</button>').join('')
 let folder=(title,ids)=>'<details open><summary>　'+title+'</summary>'+ids.map(filesFor).join('')+'</details>'
 $('tree').innerHTML='<h5>'+views[i]+'</h5>'+[
 '<details open><summary>XLEROBOT-PUSH</summary>'+folder('configs',[3])+folder('envs',[1,2])+folder('scripts',[0,4])+filesFor(5)+'</details><details><summary>实验记录</summary>'+btn('RUN 028','panel(0)')+btn('模型对比','panel(1)')+'</details>',
 '<textarea placeholder="搜索文件或代码" oninput="findText(this.value)"></textarea><div id="hits"></div>',
 '<summary>main · 示例版本记录</summary>'+btn('M　train.py','openFile(0)')+'<p>　◉　配置训练参数</p><p>　│　a5c018e</p><p>　◉　添加推动任务</p>',
 btn('训练监控','panel(0)')+btn('启动 / 停止示例','stopRun()')+btn('模型评测','panel(1)'),
 ['Python','GitLens','YAML','Jupyter'].map(x=>'<details><summary>'+x+'</summary>　已启用 · 原型展示</details>').join(''),
 '<summary>本地访客 · 未登录</summary>',
 btn('切换助手','toggle(\'ai\')')+btn('切换编辑器','expand()')+btn('显示终端','panel(3)')
 ][i]
}
function findText(q){$('hits').innerHTML=names.map((n,i)=>(n+docs[n]).includes(q)?filesFor(i):'').join('')}
function openFile(i){
 cur=i;$('edit').classList.remove('hidden');$('files').innerHTML=[i,...[0,1,3].filter(j=>j!=i)].slice(0,3).map(j=>btn(icon('FileCode')+names[j],'openFile('+j+')',j===i?'active':'')).join('')
 $('ctx').textContent=names[i];$('crumb').textContent='xlerobot-push   ›   '+['scripts','envs','envs','configs','scripts','.'][i]+'   ›   '+names[i]
 $('code').innerHTML=docs[names[i]].replaceAll('&','&amp;').replaceAll('<','&lt;').replace(/"[^"]*"|#.*|\b(import|as|from|if|for|in)\b|\b[\d_.]+\b/g,(x,k)=>k?'<b>'+x+'</b>':x.startsWith('"')?'<em>'+x+'</em>':'<u>'+x+'</u>')
 number();if(sideID===0)side(0)
}
function number(){$('nums').textContent=docs[names[cur]].split('\n').map((_,i)=>i+1).join('\n')}
$('code').oninput=()=>{docs[names[cur]]=$('code').innerText;number()}
$('search').onclick=()=>{$('title').textContent='快速打开';$('options').innerHTML=names.map((n,i)=>btn(n,'openFile('+i+');pick.close()')).join('');$('pick').showModal()}
function stopRun(){running=!running;$('run').textContent=running?'停止训练':'启动训练';panel(0)}
let plots=[]
function panel(i){
 selected=i;plots.forEach(p=>p.dispose());plots=[]
 const reach=$('task').selectedIndex,task=reach?'Reach':'Push',status=running?'运行中':'已停止'
 $('panels').innerHTML=['训练监控','策略评测','运行日志','终端','实验历史'].map((n,k)=>btn(n,'panel('+k+')',k==i?'active':'')).join('')+'<span></span><label>'+task+'　/　PPO　/　RUN 028　　</label><div class="mint">● '+status+'　</div>'
 const rows=[['模型','回合','成功率','平均累计奖励','目标误差','动作变化量'],['PPO · 400k',20,reach?'80%':'55%',41.5,'0.068 m',0.19],['PPO · 600k',20,reach?'95%':'70%',53.2,'0.045 m',0.22]]
 $('results').innerHTML=[
 '<div id="charts"><div>'+[['学习率','0.0003'],['并行环境','64'],['训练种子','03'],['检查点','600 k'],['训练步数','640 k / 1 M']].map(r=>'<div class="row"><label>'+r[0]+'</label>'+r[1]+'</div>').join('')+'<progress value="64" max="100"></progress></div>'+['平均回报','训练成功率'].map((x,k)=>'<div class="plot">'+x+'　<font color="'+(k?'#50e6c1':'#6abaff')+'">'+(k?(reach?'94%':'72%'):(reach?'92.8':'82.4'))+'</font><div class="chart" id="plot'+k+'"></div></div>').join('')+'</div>',
 '<table>'+rows.map(r=>'<tr>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</table><a style="color:aquamarine" download="demo.csv" href="data:text/csv;charset=utf-8,'+encodeURIComponent('\ufeff'+rows.map(r=>r.join(',')).join('\n'))+'">导出示例 CSV</a>',
 '<pre>14:12:07  创建 '+task+' 环境 × 64\n14:24:08  保存 600k.pt\n14:25:10  640000 steps · '+status+'</pre>',
 '<pre>PS D:\\RoboEval&gt; python train.py\n[demo] '+task+' · PPO · '+status+'\n仅展示终端输出，未执行命令。</pre>',
 btn('RUN 028　·　'+task+'　·　640 k　'+status,'panel(0)')+btn('RUN 027　·　模型评测　查看对比','panel(1)')
 ][i]
 if(i)return
 for(let k=0;k<2;k++){
 const c=echarts.init($('plot'+k)),color=k?'#50e6c1':'#6abaff';plots.push(c)
 const data=Array.from({length:81},(_,j)=>[8*j,j==80?(k?(reach?94:72):(reach?92.8:82.4)):Math.max(1,Math.min(99,(reach?96:k?78:89)*(1-Math.exp(-j/30))+Math.sin(j*2.77+k)*5+Math.sin(j*.38+k)*6+Math.cos(j*5.1)*4))])
 let axis={axisLine:{show:false},axisTick:{show:false},axisLabel:{color:'#95a8c1',fontSize:10},splitLine:{lineStyle:{color:'#27323f'}}}
 c.setOption({animation:false,grid:{top:9,left:39,bottom:24,right:18},tooltip:{trigger:'axis'},xAxis:{...axis,max:640,interval:160,axisLabel:{...axis.axisLabel,formatter:'{value}k'}},yAxis:{...axis,max:100,interval:25,axisLabel:{...axis.axisLabel,formatter:k?'{value}%':'{value}'}},series:[{type:'line',data,showSymbol:false,color,areaStyle:{color:new echarts.graphic.LinearGradient(0,0,0,1,[{offset:0,color:color+'44'},{offset:1,color:color+'00'}])}}]})
 }}
new ResizeObserver(()=>plots.forEach(p=>p.resize())).observe($('results'))
$('task').onchange=()=>{panel(selected);openFile($('task').selectedIndex?2:1);refreshTask()}
$('ask').onsubmit=e=>{e.preventDefault();let a=e.target.querySelector('textarea');if(!a.value.trim())return;for(let t of [a.value,'预设回复：请在策略评测中核对两组模型的初始场景与终止条件。']){let p=document.createElement('p');p.textContent=t;$('chat').append(p)}a.value='';$('chat').scrollTop=99999}
openFile(0);panel(0);if(innerWidth<980){toggle('ai');toggle('tree')}
