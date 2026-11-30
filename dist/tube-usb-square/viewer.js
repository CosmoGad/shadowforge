import * as T from 'three';
import {OrbitControls} from '../hilal/vendor/OrbitControls.js';

const status = document.querySelector('#status');
const fallback = document.querySelector('#fallback');
const cable = document.querySelector('#wires');
const picker = document.querySelector('#pattern');
const spread = document.querySelector('#spread');
let current, applyPattern;

async function init() {
  const response = await fetch('./inserts.json');
  if (!response.ok) throw new Error('Список вставок недоступен');
  const catalog = await response.json();
  picker.replaceChildren(...catalog.map(item => new Option(item.title,item.id)));
  function update() {
    current = catalog.find(item => item.id===picker.value);
    fallback.src = current.prefix+(cable.checked?'shadow.jpg':'without-wires.jpg');
    fallback.alt = 'Расчётная тень · '+current.title;
    document.querySelector('#insert-file').href = current.id+'-insert.zip';
    document.querySelector('#dimensions').textContent = current.width+' × '+current.height+' см';
    applyPattern?.();
  }
  picker.addEventListener('change',update);
  cable.addEventListener('change',update);
  picker.disabled = false;
  update();
  await showModel(catalog);
}

async function showModel(catalog) {
  const {default: geometry} = await import('./geometry.js');
  const canvas = document.querySelector('#model');
  const stage = canvas.parentElement;
  const scene = new T.Scene();
  const renderer = new T.WebGLRenderer({canvas, antialias:true});
  renderer.setPixelRatio(Math.min(devicePixelRatio,2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFShadowMap;
  const camera = new T.PerspectiveCamera(34,1,1,4500);
  const orbit = new OrbitControls(camera,canvas);
  orbit.minDistance = 95;
  orbit.maxDistance = 3150;
  scene.add(new T.HemisphereLight(0xfff8e8,0xb4beb5,1.55));
  const light = new T.DirectionalLight(0xffeedc,2.1);
  light.position.set(-180,205,182);
  light.target.position.set(0,0,75);
  light.castShadow = true;
  light.shadow.mapSize.set(2048,2048);
  Object.assign(light.shadow.camera,{left:-115,right:115,top:115,bottom:-115,near:1,far:480});
  light.shadow.bias = -.00008;
  light.shadow.normalBias = .075;
  scene.add(light,light.target);
  const loader = new T.TextureLoader();
  const variants = new Map();
  await Promise.all(catalog.map(async item => {
    const [arrays, ...textures] = await Promise.all([
      item.prefix ? import('./'+item.prefix+'mesh.js').then(m=>m.default) : geometry['optical-insert'],
      ...['without-wires','shadow'].map(async name => {
        const tex = await loader.loadAsync('./'+item.prefix+name+'.jpg');
        tex.colorSpace = T.SRGBColorSpace;
        return tex;
      })
    ]);
    variants.set(item.id,{mesh:makeGeometry(arrays),textures});
  }));
  const wallMaterial = new T.MeshBasicMaterial({map:variants.get(current.id).textures[Number(cable.checked)],toneMapped:false});
  const wall = new T.Mesh(new T.PlaneGeometry(880,880),wallMaterial);
  wall.position.set(0,130,-.05);
  scene.add(wall);
  const colors = {'wall-base':0x32342e,'led-deck':0x42463d,'front-square':0x383b32,'square-cover':0xe8dec7,
    'optical-insert':0x232720,'cable':0x2a2b26,'board':0x567655,
    'led-board':0xcda870,'plate':0xadb5b3,'wire-0':0xb76352,'wire-1':0x453b2e,
    'usb-0':0xb76352,'usb-1':0x453b2e,'resistor':0x96765d};
  const wires = new Set(['cable','wire-0','wire-1','usb-0','usb-1']);
  const closedOnly = new Set(['square-cover','optical-insert']);
  function makeGeometry([vertices,faces]) {
    const decode = encoded => Uint8Array.from(atob(encoded), code => code.charCodeAt(0)).buffer;
    const shape = new T.BufferGeometry();
    shape.setAttribute('position',new T.BufferAttribute(new Float32Array(decode(vertices)),3));
    shape.setIndex(new T.BufferAttribute(new Uint32Array(decode(faces)),1));
    shape.computeVertexNormals();
    return shape;
  }
  const parts = new Map();
  for (const [name,arrays] of Object.entries(geometry)) {
    const shape = name==='optical-insert' ? variants.get('hilal').mesh : makeGeometry(arrays);
    const clear = name==='acrylic';
    const gold = name.startsWith('gold-');
    const material = new T.MeshStandardMaterial({color:gold?0xc9a34f:colors[name]??0xc4c1b1,
      metalness:gold?.48:0,flatShading:true,roughness:gold?.3:clear?.32:.65,
      transparent:clear,opacity:clear?.13:1,depthWrite:!clear});
    // Each acrylic pane is one indexed box in the CAD export.
    for (let i=0;i<(clear?4:1);i++) {
      const piece=clear?shape.clone():shape;
      if (clear) piece.setDrawRange(i*36,36);
      const part=new T.Mesh(piece,material);
      part.castShadow=part.receiveShadow=!clear;
      parts.set(clear?'acrylic-'+i:name,part);
      scene.add(part);
    }
  }

  const draw = () => renderer.render(scene,camera);
  let view = 'wall';
  const shots = {
    wall:[[0,130,0],[0,0,1420]],
    assembly:[[0,-12,61],[146,95,324]],
    explode:[[0,-14,208],[605,218,268]],
    cover:[[0,0,116],[-48,37,258]],
    route:[[0,-40,62],[165,-145,260]]
  };
  const offsets = {
    'service-panel':[0,0,-38], 'optical-insert':[0,0,136], 'front-square':[0,0,191],
    'led-deck':[0,0,248], 'plate':[0,0,232], 'led-board':[0,0,212],
    'square-cover':[0,20,295], 'board':[0,0,17], 'board-links':[0,0,17],
    'resistor':[0,0,29], 'resistor-leads':[0,0,29],
    'acrylic-0':[0,-35,40], 'acrylic-1':[0,35,40],
    'acrylic-2':[-35,0,40], 'acrylic-3':[35,0,40]
  };
  function showParts() {
    const selected=variants.get(current.id);
    parts.get('optical-insert').geometry=selected.mesh;
    const fraction=view==='explode'?Number(spread.value)/100:0;
    document.querySelector('#spread-bar').hidden=view!=='explode';
    document.querySelector('#amount').value=spread.value+'%';
    for (const [name,part] of parts) {
      const gold=name.startsWith('gold-');
      const offset=gold?[0,20,326]:offsets[name]??[0,0,0];
      part.position.set(...offset).multiplyScalar(fraction);
      part.visible=(cable.checked||!wires.has(name)) &&
        !(fraction>0&&wires.has(name)&&name!=='cable') &&
        (view!=='route'||(!closedOnly.has(name)&&!gold&&!name.startsWith('acrylic-')));
    }
    if (view==='wall' && current.centerY!==wall.position.y) {
      const shift=current.centerY-wall.position.y;
      orbit.target.y+=shift;
      camera.position.y+=shift;
      orbit.update();
    }
    wall.position.y=current.centerY;
    wallMaterial.map=selected.textures[Number(cable.checked)];
    wall.visible = view==='wall';
    scene.background = new T.Color(wall.visible?0x292a25:0xe9e8de);
    draw();
  }
  function select(next) {
    view = next;
    const [target,offset] = shots[view];
    if (view==='wall') target[1]=current.centerY;
    orbit.target.set(...target);
    camera.position.set(...offset).multiplyScalar(framing(camera.aspect)).add(orbit.target);
    orbit.update();
    for (const b of document.querySelectorAll('[data-view]')) {
      b.setAttribute('aria-pressed',String(b.dataset.view===view));
    }
    showParts();
  }
  function framing(aspect) { return Math.max(1,(view==='explode'?1.60:1)/aspect); }
  function resize() {
    const oldScale=framing(camera.aspect);
    renderer.setSize(stage.clientWidth,stage.clientHeight,false);
    camera.aspect = stage.clientWidth/stage.clientHeight;
    camera.position.sub(orbit.target).multiplyScalar(framing(camera.aspect)/oldScale).add(orbit.target);
    camera.updateProjectionMatrix();
    draw();
  }
  canvas.hidden = false;
  fallback.hidden = true;
  resize();
  select('assembly');
  new ResizeObserver(resize).observe(stage);
  orbit.addEventListener('change',draw);
  for (const b of document.querySelectorAll('[data-view]')) {
    b.disabled = false;
    b.addEventListener('click',() => select(b.dataset.view));
  }
  applyPattern=showParts;
  spread.addEventListener('input',showParts);
  status.hidden = true;
}

init().catch(error => {
  status.textContent = '3D недоступно. Показана расчётная тень.';
  document.querySelector('#hint').hidden = true;
  console.warn(error);
});
