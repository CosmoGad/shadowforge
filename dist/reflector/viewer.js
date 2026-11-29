import * as T from 'three';
import {OrbitControls} from '../hilal/vendor/OrbitControls.js';
import geometry from './geometry.js';
const get=id=>document.getElementById(id);
async function init(){
  const canvas=document.querySelector('canvas'), stage=canvas.parentElement;
  const renderer=new T.WebGLRenderer({canvas,antialias:true});
  renderer.setPixelRatio(Math.min(devicePixelRatio,2));
  const scene=new T.Scene(), camera=new T.PerspectiveCamera(32,1,.5,4000);
  const controls=new OrbitControls(camera,canvas);
  controls.minDistance=55; controls.maxDistance=2100;
  const parts=new Map();
  const styles={'wall-base':0x486058,'mirror-cap':0xae8b60,'crescent-insert':0x363632,'led-envelope':0xf0c66d,mirror:0xb7d9df};
  const decode=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0)).buffer;
  for(const [name,[v,f]] of Object.entries(geometry)){
    const g=new T.BufferGeometry();
    g.setAttribute('position', new T.BufferAttribute(new Float32Array(decode(v)),3));
    g.setIndex(new T.BufferAttribute(new Uint32Array(decode(f)),1));
    const mat=new T.MeshStandardMaterial({color:styles[name],roughness:.67,flatShading:true});
    const mesh=new T.Mesh(g,mat);parts.set(name,mesh);scene.add(mesh);
  }
  scene.add(new T.HemisphereLight(0xfffbeb,0xb6c5be,1.9));
  const key=new T.DirectionalLight(0xfff2da,2.4);key.position.set(-100,150,180);scene.add(key);
  const wall=new T.Mesh(new T.PlaneGeometry(680,680),new T.MeshBasicMaterial({side:T.DoubleSide}));
  wall.position.z=-.3;scene.add(wall);
  let mode='assembly', texVersion=0;
  const draw=()=>renderer.render(scene,camera);
  controls.addEventListener('change',draw);
  function reset(){
    const k=Math.max(1,1/camera.aspect);
    const configs={assembly:[[137,86,154],[0,0,24]],apart:[[216,95,130],[0,0,76]],wall:[[0,0,1260],[0,0,0]]};
    const [vector,center]=configs[mode];controls.target.set(...center);
    camera.position.set(...vector).multiplyScalar(k).add(controls.target);controls.update();draw();
  }
  const cache=new Map();
  async function texture(){
    const name=get('beam').value+'-'+get('diam').value+'.png',version=++texVersion;
    if(!cache.has(name))cache.set(name,new T.TextureLoader().loadAsync(name));
    const tex=await cache.get(name);if(version!==texVersion)return;
    tex.colorSpace=T.SRGBColorSpace;wall.material.map=tex;wall.material.needsUpdate=true;draw();
  }
  function modeChange(value){
    mode=value;document.querySelectorAll('[data-mode]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.mode===mode)));
    const offsets={'wall-base':0,'led-envelope':25,'crescent-insert':55,mirror:91,'mirror-cap':110};
    parts.forEach((mesh,name)=>{mesh.position.z=mode==='apart'?offsets[name]:0});
    wall.visible=mode==='wall'; get('opts').hidden=!wall.visible;
    scene.background=new T.Color(wall.visible?0x101312:0xe7e8df);reset();
  }
  function resize(){const w=stage.clientWidth,h=stage.clientHeight;
    renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();draw()}
  resize();new ResizeObserver(resize).observe(stage);
  document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>modeChange(b.dataset.mode));
  get('home').onclick=reset;get('diam').onchange=get('beam').onchange=texture;
  await texture();modeChange('assembly');get('status').hidden=true;
}
init().catch(e=>{get('status').textContent='3D недоступно. Расчётная тень и STL доступны ниже. '+e.message});
