const el = id => document.getElementById(id);
const number = (value, digits = 1) => value.toLocaleString('ru-RU', {maximumFractionDigits:digits});
const wall = el('wall');
const wallContext = wall.getContext('2d');
const mapCache = new Map();
const powerSettings = new Map();
let data, entry, codes, scene, wallImage, selectedKey, frame, geometryError;

function status(message) {
  el('status').textContent = message;
  el('status').hidden = !message;
}

function profile() {
  return data.profiles.find(p => p.id === el('led').value);
}

// A single exposure curve is used for all modelled powers and emitters.
// With fixed wall reflectance the display luminance is a function of lux.
function displayValue(lux) {
  const total = lux + 0.3;
  const linear = total / (total + 24);
  return Math.round(255 * (1.055 * linear ** (1 / 2.4) - 0.055));
}

function drawWall() {
  frame = 0;
  if (!codes) return;
  const watts = Number(el('power').value), lumens = profile().lmPerW * watts;
  const limit = (entry.scale ?? data.encodingMax) * lumens;
  // RGB is a two-byte scalar transport. Interpreting the PNG as a photo
  // would introduce a false gamma and change both the wall shape and lux.
  const lut = new Uint8Array(65536);
  for (let i = 0; i < lut.length; i++) lut[i] = displayValue(limit * (i / 65535) ** 2);
  const pixels = wallImage.data;
  for (let i = 0, k = 0; i < codes.length; i++, k += 4) {
    const v = lut[codes[i]];
    pixels[k] = v; pixels[k+1] = Math.round(v*.975); pixels[k+2] = Math.round(v*.925); pixels[k+3] = 255;
  }
  wallContext.putImageData(wallImage,0,0);
  el('watts').textContent = number(watts,3) + ' Вт';
  el('flux').textContent = number(lumens) + ' лм';
  el('caught').textContent = number(lumens * entry.lmFraction,2) + ' лм';
  el('peak').textContent = number(lumens * entry.peak,2) + ' лк';
  el('coverage-row').hidden = !Number.isFinite(entry.targetCoverage);
  if (!el('coverage-row').hidden) el('coverage').textContent = number(entry.targetCoverage*100,1) + ' %';
  scene?.refresh();
}

function scheduleDraw() {
  if (!frame) frame = requestAnimationFrame(drawWall);
}

async function loadCodes(file) {
  const response = await fetch(file);
  if (!response.ok) throw new Error('HTTP ' + response.status);
  const blob = await response.blob();
  let bitmap = null, url;
  if ('createImageBitmap' in window) {
    try { bitmap = await createImageBitmap(blob,{colorSpaceConversion:'none',premultiplyAlpha:'none'}); }
    catch { /* Older mobile decoders may omit the options overload. */ }
  }
  if (!bitmap) {
    url = URL.createObjectURL(blob);
    bitmap = new Image();bitmap.src=url;
    try {await bitmap.decode();} catch (e) {URL.revokeObjectURL(url);throw e;}
  }
  const reader = document.createElement('canvas');
  reader.width = bitmap.width; reader.height = bitmap.height;
  const ctx = reader.getContext('2d', {willReadFrequently:true});
  try {
    if (reader.width !== data.n || reader.height !== data.n) throw new Error('Размер карты отличается от расчётного');
    ctx.drawImage(bitmap,0,0);
  } finally {
    bitmap.close?.();if (url) URL.revokeObjectURL(url);
  }
  const raw = ctx.getImageData(0,0,data.n,data.n).data, result = new Uint16Array(data.n*data.n);
  for (let i=0; i<result.length; i++) result[i] = (raw[4*i] << 8) | raw[4*i+1];
  return result;
}

async function selectMap() {
  const p = profile(), key = el('mirror').value + '-' + p.id;
  selectedKey = key; codes = null; scene?.setMirror(el('mirror').value);
  status('Загрузка расчёта…');
  el('pmax').textContent = number(p.maxW,3) + ' Вт';
  el('power').step = p.maxW < .1 ? .001 : .01;
  el('power').max = p.maxW;
  el('power').value = powerSettings.get(p.id) ?? p.defaultW ?? Math.min(.7,p.maxW);
  el('profile').textContent = 'Площадка ' + (typeof p.size === 'number' ? number(p.size,2)+' мм' : p.size) + ' · угол ' + p.angle + '° · ' + number(p.lmPerW) + ' лм/Вт по модели.';
  el('source-notes').textContent = p.notes ?? '';
  el('datasheet').hidden = !p.source;
  if (p.source) el('datasheet').href = p.source;
  try {
    const next = data.maps[key];
    if (!next) throw new Error('Нет расчёта для этой пары');
    if (!mapCache.has(key)) mapCache.set(key, loadCodes(next.file).catch(e => {mapCache.delete(key);throw e}));
    const pixels = await mapCache.get(key);
    if (selectedKey !== key) return;
    const sampling = next.rays
      ? number(next.rays,0) + ' лучей через треугольные грани зеркала из STL'
      : data.samples + ' выборок на пиксель по гладкой поверхности зеркала';
    el('trace-info').textContent = 'Сетка ' + data.n + ' × ' + data.n + ', ' + sampling + '. Принято зеркальное отражение ' + number(data.reflectance*100) + '%. Центр LED находится в 25 мм от стены, ближняя точка зеркала — в 82 мм.';
    codes = pixels; entry = next; drawWall(); status(geometryError || '');
  } catch (e) {
    if (selectedKey !== key) return;
    wallContext.clearRect(0,0,wall.width,wall.height);
    for (const id of ['flux','caught','peak','coverage']) el(id).textContent = '—';
    scene?.refresh();
    status('Не удалось загрузить карту. ' + e.message);
  }
}

async function createScene() {
  const [T,{OrbitControls},{default:original},{default:newParts}] = await Promise.all([
    import('three'), import('../hilal/vendor/OrbitControls.js'), import('../tube-usb/geometry.js'), import('./parts.js')
  ]);
  const canvas = el('orbit'), host = el('stage');
  const renderer = new T.WebGLRenderer({canvas,antialias:true});
  renderer.setPixelRatio(Math.min(devicePixelRatio,2));
  renderer.localClippingEnabled = true;
  const world = new T.Scene();
  world.background = new T.Color(0x302d29);
  const camera = new T.OrthographicCamera(-1,1,1,-1,.5,4000);
  const controls = new OrbitControls(camera,canvas);
  controls.minZoom = .65; controls.maxZoom = 10;
  // OrbitControls uses y as up; the rear of the wall is outside the study.
  controls.minAzimuthAngle = -1.42; controls.maxAzimuthAngle = 1.42;
  controls.minPolarAngle = .18; controls.maxPolarAngle = Math.PI-.18;
  const texture = new T.CanvasTexture(wall);
  texture.colorSpace = T.SRGBColorSpace;
  const receiver = new T.Mesh(new T.PlaneGeometry(data.span,data.span),
    new T.MeshBasicMaterial({map:texture,toneMapped:false}));
  receiver.position.set(data.cx,data.cy,-.02); world.add(receiver);
  // Soft studio lights illuminate the hardware for inspection. The receiving
  // plane is unlit in Three.js and uses the ray-traced irradiance texture.
  world.add(new T.HemisphereLight(0xfff6e5,0x777c75,1.65));
  const key = new T.DirectionalLight(0xffedcf,1.8); key.position.set(-100,190,240); world.add(key);
  const reused = ['optical-insert','pmma','service-panel','cable','board','board-links','usb-0','usb-1','front-cover-ivory','front-brass-rim'];
  const parts = new Map(), colors = {
    'optical-insert':0x34352f, pmma:0xd0e9e5,board:0x4c7559,'front-brass-rim':0xc49a5a,
    'led-board-rear':0xc9a56a,'plate-rear':0x8f9391,'emitter-rear':0xe9d180,'light-baffle':0x333733,
    'led-wires':0x5c5654,'usb-0':0xb34c3c,'usb-1':0x383c39,cable:0x3a3d3b,'resistor-rear':0xa08262
  };
  const decode = text => Uint8Array.from(atob(text),c=>c.charCodeAt(0)).buffer;
  for (const [name,[v,f]] of [...reused.map(name=>[name,original[name]]),...Object.entries(newParts)]) {
    const g = new T.BufferGeometry();
    g.setAttribute('position',new T.BufferAttribute(new Float32Array(decode(v)),3));
    g.setIndex(new T.BufferAttribute(new Uint32Array(decode(f)),1)); g.computeVertexNormals();
    const clear = name === 'pmma', mirror = name.startsWith('mirror-');
    const material = new T.MeshStandardMaterial({color:mirror?0xb7c1c1:(colors[name]??0xd2cbba),
      roughness:mirror?.24:.8, metalness:mirror?.30:.04, transparent:clear,opacity:clear?.13:1,depthWrite:!clear});
    const mesh = new T.Mesh(g,material); parts.set(name,mesh); world.add(mesh);
  }
  const clip = new T.Plane(new T.Vector3(-1,0,0),0);
  const cutaway = ['pmma','optical-insert','front-carrier','wall-carrier','light-baffle','mirror-flat','mirror-curved','front-cover-ivory','front-brass-rim'];
  let view = 'front', mirror = el('mirror').value;
  function draw() { renderer.render(world,camera); }
  function visibility() {
    for (const [name,mesh] of parts) {
      mesh.visible = name === 'mirror-curved' ? mirror !== 'flat' : name === 'mirror-flat' ? mirror === 'flat' : true;
      mesh.material.clippingPlanes = view === 'inside' && cutaway.includes(name) ? [clip] : null;
    }
  }
  function resize() {
    const w = host.clientWidth, h = host.clientHeight, half = (view==='inside'?106:data.span*.508);
    const aspect = w/h;
    camera.left = -half*Math.max(1,aspect);camera.right=-camera.left;
    camera.top = half*Math.max(1,1/aspect);camera.bottom=-camera.top;
    camera.updateProjectionMatrix();renderer.setSize(w,h,false);draw();
  }
  function select(mode) {
    view = mode;
    const inside = mode==='inside', angled = mode==='angle';
    controls.target.set(inside?0:data.cx,inside?0:data.cy,inside?54:0);
    camera.position.copy(controls.target).add(new T.Vector3(inside?720:angled?365:0,inside?85:angled?120:0,inside?275:830));
    camera.zoom=1;visibility();resize();controls.update();draw();
    document.querySelectorAll('[data-view]').forEach(btn=>btn.setAttribute('aria-pressed',String(btn.dataset.view===mode)));
  }
  controls.addEventListener('change',draw);
  new ResizeObserver(resize).observe(host);
  document.querySelectorAll('[data-view]').forEach(btn=>{btn.disabled=false;btn.onclick=()=>select(btn.dataset.view)});
  select('front');canvas.hidden=false;wall.hidden=true;
  el('interaction').textContent='Перетаскивайте для поворота · Колесо или щипок для масштаба';
  return {refresh(){texture.needsUpdate=true;draw()},setMirror(id){mirror=id;visibility();draw()}};
}

async function start() {
  const response = await fetch('./maps.json');
  if (!response.ok) throw new Error('Нет описания оптики');
  data = await response.json();
  for (const [select,items] of [['led',data.profiles],['mirror',data.mirrors]]) {
    for (const item of items) el(select).add(new Option(item.name,item.id));
    el(select).addEventListener('change',selectMap);
  }
  wall.width = wall.height = data.n;
  el('mirror').value = 'facets';
  wallImage = wallContext.createImageData(data.n,data.n);
  el('power').addEventListener('input',()=>{powerSettings.set(profile().id,Number(el('power').value));scheduleDraw()});
  el('extent').textContent='Стена ' + number(data.span/10) + ' × ' + number(data.span/10) + ' см';
  el('controls').disabled=false;
  await selectMap();
  try { scene = await createScene();scene.refresh(); }
  catch (e) {
    geometryError = 'Вращение 3D недоступно. Показана карта стены.';
    if (codes) status(geometryError);
    console.warn(geometryError,e);
  }
}

start().catch(e=>status('Не удалось открыть симуляцию. '+e.message));
