const fs=require('fs'), {chromium}=require('../_work/migration-tools/node_modules/playwright-core');
(async()=>{
const b=await chromium.launch({channel:'msedge',headless:true});
try{
const p=await b.newPage();
await p.setContent('<style>@page{size:A4 landscape;margin:12mm} body{margin:0;font-family:Microsoft YaHei;color:#173957}section{break-after:page} section:last-child{break-after:auto}h2{border-bottom:2px solid #0b8393;padding-bottom:8px}svg{width:100%!important;max-width:none!important;height:590px!important}</style><main></main>');
await p.addScriptTag({path:__dirname+'/../_work/migration-tools/node_modules/mermaid/dist/mermaid.min.js'});
const dir=__dirname+'/architecture/';
const src=fs.readFileSync(dir+'atlas.md','utf8');
const result=await p.evaluate(async src=>{
mermaid.initialize({startOnLoad:false,theme:'base',themeVariables:{fontFamily:'Microsoft YaHei',primaryColor:'#e1f1ff',primaryTextColor:'#133655',lineColor:'#426680',primaryBorderColor:'#247aa0',clusterBkg:'#f4f9fc',secondaryColor:'#d7f7ee'},flowchart:{htmlLabels:false}});
let n=0;
for(let part of src.split('## ').slice(1)){
const title=part.split('\n')[0];const code=part.split('```')[1].slice(7);
const {svg}=await mermaid.render('graph'+(++n),code);
document.querySelector('main').insertAdjacentHTML('beforeend','<section><h2>ROBOEVAL　/　'+title+'</h2>'+svg+'</section>');
}
return n},src);
if(result!==20)throw Error('expected 20 figures');
const docs = ['../RoboEval-technical-direction.md','../RoboEval-software-design.md',
  ...fs.readdirSync(__dirname).filter(name=>name.endsWith('.md'))];
for(const doc of docs){
  const body=fs.readFileSync(__dirname+'/'+doc,'utf8');
  for(const block of body.split('```mermaid').slice(1)){
    await p.evaluate(code=>mermaid.parse(code).then(()=>true),block.split('```')[0]);
  }
}
console.log(result);
await p.pdf({path:dir+'atlas.pdf',preferCSSPageSize:true,printBackground:true});
}finally{await b.close()}
})()
