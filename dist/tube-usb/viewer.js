import * as T from 'three';
import {OrbitControls} from '../hilal/vendor/OrbitControls.js';
import geometry from './geometry.js';
const status=document.querySelector('#status');
try {
  const canvas=document.querySelector('canvas'), host=canvas.parentElement;
  const renderer=new T.WebGLRenderer({canvas, antialias:true});
  renderer.setPixelRatio(Math.min(devicePixelRatio,2));
  const scene=new T.Scene(); scene.background=new T.Color(0xe7e8df);
  const camera=new T.PerspectiveCamera(34,1,1,2200);
  const orbit=new OrbitControls(camera,canvas);orbit.minDistance=65;orbit.maxDistance=750;
  scene.add(new T.HemisphereLight(0xfff8e8,0xb4beb5,2));
  const key=new T.DirectionalLight(0xffeedc,2.1);key.position.set(-110,160,220);scene.add(key);
  const parts=new Map(),colors={'front-body-usb':0xc5bfaa,'optical-insert':0x343633,'front-brass-rim':0xac864d,'board':0x577258,'led-board':0xcdad78,'emitter':0xf4dd8b,'resistor':0x997c64,'cable':0x333632,'gland':0x353b37,'plate':0x889495,'wire-0':0xb14c3e,'wire-1':0x373a38,'usb-0':0xb14c3e,'usb-1':0x373a38};
  const decode=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0)).buffer;
  for(const [name,[v,f]] of Object.entries(geometry)){
    const g=new T.BufferGeometry();g.setAttribute('position',new T.BufferAttribute(new Float32Array(decode(v)),3));g.setIndex(new T.BufferAttribute(new Uint32Array(decode(f)),1));
    const clear=name==='pmma',mat=new T.MeshStandardMaterial({color:colors[name]??0xc9c7b7,flatShading:true,transparent:clear,opacity:clear?.16:1,depthWrite:!clear});
    const mesh=new T.Mesh(g,mat);parts.set(name,mesh);scene.add(mesh);
  }
  const draw=()=>renderer.render(scene,camera);
  orbit.addEventListener('change',draw);
  function select(view){
    const k=Math.max(1,1/camera.aspect);
    const front=new Set(['front-cover-ivory','front-brass-rim','front-body-usb','plate','led-board','optical-insert','pmma','wire-0','wire-1']);
    for(const [name,mesh] of parts) {
      mesh.visible=view==='rear'?!front.has(name):view==='open'?!['front-cover-ivory','front-brass-rim'].includes(name):true;
    }
    const pose={rear:[[0,-22,6],[66,72,250]],open:[[0,0,82],[102,97,244]],closed:[[0,-16,52],[225,92,195]]}[view];
    orbit.target.set(...pose[0]);camera.position.set(...pose[1]).multiplyScalar(k).add(orbit.target);orbit.update();
    for(const b of document.querySelectorAll('[data-view]'))b.setAttribute('aria-pressed',String(b.dataset.view===view));draw();
  }
  function resize(){renderer.setSize(host.clientWidth,host.clientHeight,false);camera.aspect=host.clientWidth/host.clientHeight;camera.updateProjectionMatrix();draw()}
  new ResizeObserver(resize).observe(host);resize();select('closed');
  for(const b of document.querySelectorAll('[data-view]')) b.onclick=()=>select(b.dataset.view);
  status.hidden=true;
} catch(e){status.textContent='3D недоступно. Файлы для печати и инструкция доступны на странице. '+e.message}
