const T=THREE,world=new T.Scene(),view=$('scene'),camera=new T.PerspectiveCamera(36,1,.05,100)
const renderer=new T.WebGLRenderer({antialias:true})
renderer.setPixelRatio(Math.min(devicePixelRatio,2));view.append(renderer.domElement)
world.background=new T.Color(0x192431)
world.add(new T.HemisphereLight(0xe6f2ff,0x91a6cf,1.65))
let key=new T.DirectionalLight(0xfff7ec,2.6);key.position.set(4,8,3);world.add(key)
let edge=new T.DirectionalLight(0x72baff,2);edge.position.set(-6,3,-3);world.add(edge)
function make(geo,color,x,y,z){
 let obj=new T.Mesh(geo,new T.MeshStandardMaterial({color,roughness:.39,metalness:.18}));obj.position.set(x,y,z);world.add(obj);return obj
}
const white=0xe0e9f3,black=0x263546,accent=0x18b9ae
const box=(x,y,z,w,h,d,c)=>make(new T.BoxGeometry(w,h,d),c,x,y,z)
function rod(a,b,r,c){
 let u=new T.Vector3(...a),v=new T.Vector3(...b),diff=v.clone().sub(u)
 let m=make(new T.CylinderGeometry(r,r,diff.length(),36),c,...u.lerp(v,.5).toArray())
 m.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),diff.normalize());return m
}
let grid=new T.GridHelper(60,120,0x50677d,0x304255);grid.position.y=-1.8;world.add(grid)
box(0,-.12,.6,5.6,.24,3.3,0x35495d)
box(0,-.25,.6,5.58,.05,3.28,0x101923)
for(let i of [-1,1])for(let j of [-1,1])box(i*2.55,-1,.6+j*1.45,.15,1.65,.15,black)
for(let i=-5;i<=5;i++)box(i*.5,.003,.6,.009,.006,3.3,0x54677a)
for(let i=-3;i<=3;i++)box(0,.003,.6+i*.5,5.6,.006,.009,0x54677a)
box(0,.12,-.76,3.7,.24,.54,black)
box(0,.19,-.48,3.55,.04,.02,accent)
for(let i of [-1,1]){
 let points=[[1.46*i,.28,-.75],[1.46*i,.88,-.75],[1.94*i,2.15,-.22],[1.04*i,1.68,.66],[.86*i,i<0?1.39:.97,1.06]]
 let last=points.at(-1)
 rod([1.46*i,.22,-.75],[1.46*i,.5,-.75],.35,white)
 for(let j=1;j<points.length;j++){
 let [x,y,z]=points[j];rod(points[j-1],points[j],j==4?.14:.185,white)
 rod([x,y,z-.22],[x,y,z+.22],.23,black);rod([x,y,z+.22],[x,y,z+.25],.174,white);rod([x,y,z+.25],[x,y,z+.265],.102,accent)
 }
 let [x,y,z]=last;box(x,y-.29,z,.46,.18,.3,black)
 for(let f of [-1,1]){box(x+.2*f,y-.5,z,.07,.33,.16,white);box(x+.16*f,y-.65,z,.13,.08,.16,black)}
}
box(0,1.2,-.8,.14,2.23,.14,black);box(0,2.28,-.78,.64,.26,.27,white)
rod([0,2.28,-.66],[0,2.28,-.59],.1,black)
let cube=box(.83,.196,1.05,.37,.37,.37,0xff9947)
let ring=make(new T.RingGeometry(.36,.401,64),0x52ffcf,-.35,.02,1.05);ring.rotation.x=-Math.PI/2
const draw=()=>renderer.render(world,camera)
function refreshTask(){cube.visible=!$('task').selectedIndex;ring.position.y=cube.visible?.02:.77;draw()}
let angle,height,radius
function update(){camera.position.set(Math.sin(angle)*radius,height,Math.cos(angle)*radius);camera.lookAt(0,.68,.24);draw()}
$('reset').onclick=()=>{angle=.48;height=5.05;radius=9.55;update()}
$('reset').click()
const el=renderer.domElement
el.onpointerdown=e=>el.setPointerCapture(e.pointerId)
el.onpointermove=e=>{if(el.hasPointerCapture(e.pointerId)){angle-=e.movementX*.01;height=Math.min(11,Math.max(.5,height+e.movementY*.03));update()}}
el.onwheel=e=>{e.preventDefault();radius=Math.max(4,Math.min(17,radius+e.deltaY*.006));update()}
new ResizeObserver(()=>{camera.aspect=view.clientWidth/view.clientHeight;camera.updateProjectionMatrix();renderer.setSize(view.clientWidth,view.clientHeight);draw()}).observe(view)
