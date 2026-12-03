import {contours, fixDiagonal, extrude} from '../../projector-mesh.mjs';
import {zipStore} from '../../core.mjs';

const el=id=>document.getElementById(id);
const canvas=document.createElement('canvas');
canvas.width=600; canvas.height=320;
const ctx=canvas.getContext('2d',{willReadFrequently:true});
const chapters=[], pitch=.25, centerY=134, face=58, thickness=.8;
let pages=[],license='',current;
function download(blob,name){
  const url=URL.createObjectURL(blob), a=document.createElement('a');
  a.href=url; a.download=name; a.click(); setTimeout(()=>URL.revokeObjectURL(url),30000);
}
async function fetchOK(name){
  const res=await fetch(name);
  if(!res.ok) throw Error('Не удалось загрузить '+name);
  return res;
}
function setVerse(){
  const s=+el('sura').value,v=+el('verse').value;
  const text=chapters[s][v];
  el('arabic').textContent=text;
  el('opening').hidden=!(v===1&&s!==1&&s!==9);
  const count=text.split(/\s+/u).length;
  for(const id of ['first','last'])el(id).max=count;
  el('first').value=1; el('last').value=count;
  el('source').href='https://tanzil.net/#'+s+':'+v;
  layout();
}
function setSura(){
  el('verse').replaceChildren(...chapters[+el('sura').value].slice(1).map((_,i)=>new Option(i+1,i+1)));
  setVerse();
}
function metrics(text){const m=ctx.measureText(text);return {w:m.actualBoundingBoxLeft+m.actualBoundingBoxRight,h:m.actualBoundingBoxAscent+m.actualBoundingBoxDescent,m};}
function layout(){
  const words=el('arabic').textContent.split(/\s+/u), a=el('first').valueAsNumber,b=el('last').valueAsNumber;
  if(!Number.isInteger(a)||!Number.isInteger(b)||a<1||a>b||b>words.length){el('save').disabled=true;el('note').textContent='Укажите диапазон слов внутри аята.';return;}
  ctx.font='98px Amiri';ctx.direction='rtl';ctx.textAlign='center';
  const lines=[];let line='';
  for(const word of words.slice(a-1,b)){
    const next=line?line+' '+word:word;
    if(line&&metrics(next).w>505){lines.push(line);line=word;}else line=next;
  }
  lines.push(line);
  pages=[];
  for(let i=0;i<lines.length;i+=2)pages.push(lines.slice(i,i+2).join('\n'));
  el('page').replaceChildren(...pages.map((_,i)=>new Option((i+1)+' из '+pages.length,i)));
  render();
}
function makePanel(text){
  ctx.clearRect(0,0,600,320);ctx.fillStyle='#000';ctx.strokeStyle='#000';
  const lines=text.split('\n'),slot=186/lines.length;
  ctx.font='98px Amiri';
  const measurements=lines.map(metrics);
  ctx.font=Math.floor(98*Math.min(1,...measurements.map(({w,h})=>Math.min(505/w,(slot-8)/h))))+'px Amiri';
  lines.forEach((line,i)=>{
    const {m}=metrics(line);
    ctx.fillText(line,300+(m.actualBoundingBoxLeft-m.actualBoundingBoxRight)/2,85+slot*(i+.5)+(m.actualBoundingBoxAscent-m.actualBoundingBoxDescent)/2);
  });
  // An ogee arch frames the text on the wall; its shape also registers loose marks on the template.
  ctx.lineWidth=7;ctx.lineJoin='round';ctx.beginPath();ctx.moveTo(20,291);ctx.lineTo(20,113);
  ctx.bezierCurveTo(20,64,204,82,300,17);ctx.bezierCurveTo(396,82,580,64,580,113);
  ctx.lineTo(580,291);ctx.closePath();ctx.stroke();
  const rgba=ctx.getImageData(0,0,600,320).data;
  const mask=Uint8Array.from({length:600*320},(_,i)=>Number(rgba[i*4+3]>=128));
  fixDiagonal(mask,600,320);
  const wall=contours(mask,600,320,pitch);
  function point([x,y],layer){
    const t=(face-layer*thickness)/(y+centerY);
    return [x*t,100*(1-t),layer*thickness];
  }
  const paths=wall.map(loop=>loop.map(p=>point(p,0)));
  const small=paths.some(loop=>{
    const xs=loop.map(p=>p[0]),ys=loop.map(p=>p[1]);
    return Math.min(Math.max(...xs)-Math.min(...xs),Math.max(...ys)-Math.min(...ys))<.8;
  });
  return {paths,small,triangles:extrude(wall,point)};
}
function preview({paths}){
  const c=el('wall').getContext('2d'), grad=c.createRadialGradient(410,410,40,410,380,530);
  grad.addColorStop(0,'#ffecb7');grad.addColorStop(1,'#a58155');c.fillStyle=grad;c.fillRect(0,0,820,470);
  // Project the mask back onto the wall from nine positions across a 1.4 mm emitter.
  for(const sx of [-.55,0,.55])for(const sy of [-.55,0,.55]){
    c.beginPath();
    for(const loop of paths){loop.forEach(([x,z],i)=>{
      const t=100/(100-z),px=410+4.8*(sx+(x-sx)*t),py=235-4.8*(sy+(face-sy)*t-centerY);
      if(i)c.lineTo(px,py);else c.moveTo(px,py);
    });c.closePath();}
    c.fillStyle='rgba(28,26,24,.24)';c.fill('evenodd');
  }
}
function render(){
  try{
    const text=pages[+el('page').value];current=makePanel(text);preview(current);el('excerpt').textContent=text;
    el('note').textContent=(pages.length>1?'В архив войдут все панели по порядку. ':'')+
      (current.small?'Есть элементы или просветы меньше 0,8 мм. Проверьте огласовки в предпросмотре слайсера.':'Сверьте тонкие штрихи и огласовки после нарезки.');
    el('save').disabled=false;
  }catch(e){el('note').textContent=e.message;el('save').disabled=true;}
}
function stl(triangles){
  const buffer=new ArrayBuffer(84+50*triangles.length),view=new DataView(buffer);
  view.setUint32(80,triangles.length,true);
  triangles.forEach((tri,i)=>tri.forEach((n,j)=>view.setFloat32(96+50*i+4*j,n,true)));
  return buffer;
}
function template(paths){
  const d=paths.map(loop=>'M'+loop.map(([x,z])=>(59.9+x).toFixed(3)+' '+(102.9-z).toFixed(3)).join('L')+'Z').join('');
  return '<svg xmlns="http://www.w3.org/2000/svg" width="119.8mm" height="97.8mm" viewBox="0 0 119.8 97.8"><rect x=".15" y=".15" width="119.5" height="97.5" fill="white" stroke="gray" stroke-width=".3"/><path fill-rule="evenodd" d="'+d+'"/><text x="60" y="95" text-anchor="middle" font-size="3">WALL / СТЕНА</text></svg>';
}
async function save(){
  el('save').disabled=true;el('editor').disabled=true;el('page').disabled=true;
  try{
    const ref=el('sura').value+'-'+el('verse').value,files=[];
    for(const [i,text] of pages.entries()){
      el('note').textContent='Готовлю панель '+(i+1)+' из '+pages.length+'…';
      await new Promise(resolve=>setTimeout(resolve,10));
      const panel=i===+el('page').value?current:makePanel(text),base=String(i+1).padStart(3,'0');
      files.push([base+'.stl',stl(panel.triangles)],[base+'-placement.svg',template(panel.paths)]);
    }
    files.push(['READ-ME.txt','Hilal USB · Сура и аят '+ref+'\n'+pages.join('\n')+
      '\n\nКаждый STL — отдельная надпись, чёрный непрозрачный пластик, толщина 0,8 мм. Печатать плашмя, без поддержек. Сохраняйте взаимное положение всех островков. Проверьте штрихи в слайсере. Распечатайте SVG строго 100%, рамка 119,8 × 97,8 мм. Снимите фигурную кассету. Приложите шаблон снаружи верхнего акрила так, чтобы через акрил изнутри метка СТЕНА читалась и находилась у заднего края. Переносите узор изнутри монтажной лентой, сверяя с шаблоном, плоскостью первого слоя к акрилу. Зафиксируйте совместимым клеем, удалите ленту и бумагу. Для следующей сменной панели используйте отдельную верхнюю стенку.\n\nhttps://tanzil.net/\n'+license]);
    download(zipStore(files),'Hilal-ayat-'+ref+'.zip');el('note').textContent='Архив подготовлен. Панелей: '+pages.length+'.';
  }catch(e){el('note').textContent='Ошибка экспорта. '+e.message;}finally{el('editor').disabled=false;el('save').disabled=false;el('page').disabled=false;}
}
async function init(){
  const [data,meta]=await Promise.all([fetchOK('quran.txt.gz'),fetchOK('metadata.xml'),document.fonts.load('98px Amiri','القرآن')]);
  const text=await new Response(data.body.pipeThrough(new DecompressionStream('gzip'))).text();
  license=text.slice(text.indexOf('# PLEASE'));
  for(const line of text.split(/\r?\n/)){
    const match=/^(\d+)\|(\d+)\|(.+)$/u.exec(line);if(!match)continue;
    const [,s,v,t]=match;(chapters[s]??=[])[v]=t;
  }
  const suras=[...new DOMParser().parseFromString(await meta.text(),'application/xml').querySelectorAll('suras > sura')];
  if(suras.length!==114||suras.some(s=>chapters[s.getAttribute('index')]?.filter(Boolean).length!==+s.getAttribute('ayas')))throw Error('Проверка полноты текста не прошла.');
  el('sura').replaceChildren(...suras.map(s=>new Option(s.getAttribute('index')+' · '+s.getAttribute('name')+' · '+s.getAttribute('tname'),s.getAttribute('index'))));
  el('sura').onchange=setSura;el('verse').onchange=setVerse;el('first').oninput=el('last').oninput=layout;el('page').onchange=render;el('save').onclick=save;
  el('editor').disabled=false;el('sura').value=94;setSura();el('verse').value=5;setVerse();
}
init().catch(e=>{el('note').textContent='Не удалось открыть библиотеку. '+e.message;});
