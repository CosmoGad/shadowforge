import {pathToFileURL} from 'node:url';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {decodeConceptStl} from '../../outputs/shadowforge/dist/concept-cache.mjs';
import {buildBVH,occluded} from '../../outputs/shadowforge/dist/projector-mesh.mjs';

// Independent primary-path geometric optics for a purchased clear PMMA sleeve.
// STL files are already in assembly coordinates: printToAssembly is deliberately
// ignored. Transparent sleeve meshes are NOT put into the opaque visibility BVH.
const PMMA={innerRadius:58,outerRadius:60,zMin:5,zMax:103,ior:1.49};
const EPS=1e-8,add=(a,b,t)=>[a[0]+t*b[0],a[1]+t*b[1],a[2]+t*b[2]],dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
function normalize(a){const r=Math.hypot(...a);return a.map(v=>v/r);}
function cylinderDistance(p,d,r){const a=d[0]**2+d[1]**2;if(a<1e-18)return Infinity;const b=p[0]*d[0]+p[1]*d[1],c=p[0]**2+p[1]**2-r*r,disc=b*b-a*c;if(disc<0)return Infinity;const s=Math.sqrt(disc),t1=(-b-s)/a,t2=(-b+s)/a;return t1>EPS?t1:t2>EPS?t2:Infinity;}
function snell(I,N,n1,n2){const ci=-dot(I,N),eta=n1/n2,k=1-eta*eta*(1-ci*ci);if(ci<0||k<0)return null;const ct=Math.sqrt(Math.max(0,k)),T=I.map((v,i)=>eta*v+(eta*ci-ct)*N[i]);const rs=((n1*ci-n2*ct)/(n1*ci+n2*ct))**2,rp=((n1*ct-n2*ci)/(n1*ct+n2*ci))**2;return{direction:normalize(T),transmission:1-(rs+rp)/2};}

/** q is the intersection of the launch direction with z=0 before refraction. */
export function forwardPmma(source,qx,qy,paths=false){
 const direction=normalize([qx-source[0],qy-source[1],-source[2]]),tWall=-source[2]/direction[2],tEnter=cylinderDistance(source,direction,PMMA.innerRadius);
 if(!Number.isFinite(tEnter)||tEnter>=tWall)return{wall:[qx,qy,0],launch:direction,transmission:1,segments:paths?[[source,[qx,qy,0]]]:null,kind:'air'};
 const entry=add(source,direction,tEnter);
 if(entry[2]<PMMA.zMin-EPS||entry[2]>PMMA.zMax+EPS)return{wall:[qx,qy,0],launch:direction,transmission:1,segments:paths?[[source,[qx,qy,0]]]:null,kind:'air'};
 const inNormal=[-entry[0]/PMMA.innerRadius,-entry[1]/PMMA.innerRadius,0],inside=snell(direction,inNormal,1,PMMA.ior);if(!inside)return null;
 const dtOuter=cylinderDistance(entry,inside.direction,PMMA.outerRadius),exitOuter=add(entry,inside.direction,dtOuter);
 let exit=exitOuter,exitNormal;
 // Exact finite-cylinder end-face intersection. This only affects the small
 // near-axis annular rim; the R>=76 artwork rays exit through the outer wall.
 if(exitOuter[2]<PMMA.zMin){const t=(PMMA.zMin-entry[2])/inside.direction[2];if(!(t>EPS&&t<dtOuter))return null;exit=add(entry,inside.direction,t);exitNormal=[0,0,1];}
 else if(exitOuter[2]>PMMA.zMax){const t=(PMMA.zMax-entry[2])/inside.direction[2];if(!(t>EPS&&t<dtOuter))return null;exit=add(entry,inside.direction,t);exitNormal=[0,0,-1];}
 else exitNormal=[-exit[0]/PMMA.outerRadius,-exit[1]/PMMA.outerRadius,0];
 const outside=snell(inside.direction,exitNormal,PMMA.ior,1);if(!outside||outside.direction[2]>=-EPS)return null;
 const finalDistance=-exit[2]/outside.direction[2];if(finalDistance<=0)return null;const wall=add(exit,outside.direction,finalDistance);wall[2]=0;
 return{wall,launch:direction,transmission:inside.transmission*outside.transmission,segments:paths?[[source,entry],[entry,exit],[exit,wall]]:null,kind:'pmma'};
}
function derivative(source,qx,qy,f,h=.02){const fx=forwardPmma(source,qx+h,qy),fy=forwardPmma(source,qx,qy+h);if(!fx||!fy)return null;const j00=(fx.wall[0]-f.wall[0])/h,j10=(fx.wall[1]-f.wall[1])/h,j01=(fy.wall[0]-f.wall[0])/h,j11=(fy.wall[1]-f.wall[1])/h,det=j00*j11-j01*j10;return{j00,j10,j01,j11,det};}

/** Shoot a transmitted ray onto an exact wall point, including off-axis sources. */
export function solvePmma(source,wx,wy){
 const radius=Math.hypot(wx-source[0],wy-source[1]),k=source[2]/Math.max(1e-12,radius),D=Math.sqrt(PMMA.ior**2+(PMMA.ior**2-1)*k*k),delta=(PMMA.outerRadius-PMMA.innerRadius)*(1-1/D);
 let qx=wx-delta*(wx-source[0])/Math.max(radius,1e-12),qy=wy-delta*(wy-source[1])/Math.max(radius,1e-12),f,J,residual=Infinity,iterations=0;
 // For an entirely central air path the exact solution is the straight ray.
 const direct=forwardPmma(source,wx,wy);if(direct?.kind==='air')return{...forwardPmma(source,wx,wy,true),jacobian:1,residual:0,iterations:0,q:[wx,wy]};
 for(;iterations<6;iterations++){
  f=forwardPmma(source,qx,qy);if(!f)return null;
  const ex=f.wall[0]-wx,ey=f.wall[1]-wy;residual=Math.hypot(ex,ey);J=derivative(source,qx,qy,f);if(!J||Math.abs(J.det)<1e-8)return null;
  if(residual<1e-5)break;
  let sx=(J.j11*ex-J.j01*ey)/J.det,sy=(-J.j10*ex+J.j00*ey)/J.det,scale=Math.max(1,Math.hypot(sx,sy)/5);qx-=sx/scale;qy-=sy/scale;
 }
 f=forwardPmma(source,qx,qy,true);if(!f)return null;residual=Math.hypot(f.wall[0]-wx,f.wall[1]-wy);if(residual>1e-3)return null;J=derivative(source,qx,qy,f);if(!J||Math.abs(J.det)<1e-8)return null;
 return{...f,jacobian:Math.abs(J.det),residual,iterations,q:[qx,qy]};
}
function axisInverse(R,S=100){let lo=1e-6,hi=100;for(let i=0;i<80;i++){const k=(lo+hi)/2,D=Math.sqrt(PMMA.ior**2+(PMMA.ior**2-1)*k*k),out=S/k+2*(1-1/D);if(out>R)lo=k;else hi=k;}return(lo+hi)/2;}
function selfTest(){const report=[];for(const R of [75,100,150,250,295,310]){const k=axisInverse(R),q=100/k,ray=forwardPmma([0,0,100],q,0,true),sol=solvePmma([0,0,100],R,0);assert(ray&&sol);assert(Math.abs(ray.wall[0]-R)<1e-9);assert(Math.abs(ray.launch[0]/ray.launch[2]-((ray.segments.at(-1)[1][0]-ray.segments.at(-1)[0][0])/(ray.segments.at(-1)[1][2]-ray.segments.at(-1)[0][2])))<1e-9,'concentric on-axis output direction stays parallel');assert(sol.residual<1e-6);report.push({R,k,maskZ:100-52*k,transmission:sol.transmission,jacobian:sol.jacobian});}
 for(const sx of[-.9,0,.9])for(const sy of[-.9,0,.9])for(const p of[[75,0],[0,150],[-203,111],[100,295],[300,-220]]){const s=solvePmma([sx,sy,100.5],...p);assert(s&&s.residual<1e-3,'finite source wall solve');assert(s.transmission>.7&&s.transmission<=1);}
 assert.equal(solvePmma([0,0,100],0,0).jacobian,1);console.log(JSON.stringify({passed:true,centralAir:true,finiteSourceCases:45,axisCases:report},null,2));}

if(process.argv.includes('--self-test')){selfTest();}
else{
 const dir=(process.env.HILAL_OUT?pathToFileURL(process.env.HILAL_OUT.replaceAll('\\','/')+'/'):new URL('../../outputs/hilal-v2-print/',import.meta.url)),n=Number(process.argv[2]||300),requested=Number(process.argv[3]||9),stem=process.argv[4]||'pmma',q=Math.round(Math.sqrt(requested));
 if(!Number.isInteger(n)||n<16||n>1200||q*q!==requested||q<1||q>15||!/^[a-zA-Z0-9_-]+$/.test(stem))throw new Error('Usage: node trace-pmma.mjs n squareSampleCount stem [dx,dy,dz]');
 const input=fs.existsSync(new URL('assembly.json',dir))?'assembly.json':'trace-input.json',meta=JSON.parse(fs.readFileSync(new URL(input,dir))),fallback=fs.existsSync(new URL('trace-input.json',dir))?JSON.parse(fs.readFileSync(new URL('trace-input.json',dir))):{};
 const entries=Array.isArray(meta.files)?meta.files:[...(meta.parts||[]),...(meta.hardware||[])],files=[...new Set(entries.filter(e=>typeof e==='string'||e.role!=='optical-sleeve').map(e=>typeof e==='string'?e:e.file).filter(f=>f&&!/optical[-_]sleeve/i.test(f)))];if(!files.length)throw new Error('No opaque assembly STL files.');
 const inputSnapshot=[];let tris=[];for(const file of files){const path=new URL(file,dir),b=fs.readFileSync(path);inputSnapshot.push({file,sha256:createHash('sha256').update(b).digest('hex'),bytes:b.byteLength,mtime:fs.statSync(path).mtime.toISOString()});tris.push(...decodeConceptStl(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength)));}console.log('Opaque BVH',tris.length,'triangles;',files.length,'files; excluded sleeve');const bvh=buildBVH(tris);
 const shifted=process.argv[5]?process.argv[5].split(',').map(Number):(fallback.sourceOffset||[0,0,0]);if(shifted.length!==3||!shifted.every(Number.isFinite)||Math.max(...shifted.map(Math.abs))>3)throw new Error('Invalid source offset');
 const source=meta.source||[0,0,100],S=source[2],span=650,cx=0,cy=Number(process.env.HILAL_CY||90),visibility=new Float32Array(n*n),irradiance=new Float32Array(n*n),offsets=[];for(let y=0;y<q;y++)for(let x=0;x<q;x++)offsets.push([(x+.5)/q-.5,(y+.5)/q-.5]);
 const stats={rays:0,refracted:0,failedSolve:0,failedOutsideProductDisk:0,maxResidualMM:0,maxIterations:0,minJacobian:Infinity,maxJacobian:0,minTransmission:1,maxTransmission:0},started=Date.now();
 for(let j=0;j<n;j++){for(let i=0;i<n;i++){
  const X=cx+(i+.5-n/2)*span/n,Y=cy+(n/2-j-.5)*span/n;let lit=0,total=0;
  for(const d of offsets){const p=[source[0]+d[0]+shifted[0],source[1]+d[1]+shifted[1],S+shifted[2]],ray=solvePmma(p,X,Y);stats.rays++;
   if(!ray){stats.failedSolve++;stats.failedOutsideProductDisk+=+(Math.hypot(X,Y)>76);const rr=(X-p[0])**2+(Y-p[1])**2+p[2]**2;total+=p[2]**2/(rr*rr);continue;}
   stats.refracted+=+(ray.kind==='pmma');stats.maxResidualMM=Math.max(stats.maxResidualMM,ray.residual);stats.maxIterations=Math.max(stats.maxIterations,ray.iterations);stats.minJacobian=Math.min(stats.minJacobian,ray.jacobian);stats.maxJacobian=Math.max(stats.maxJacobian,ray.jacobian);stats.minTransmission=Math.min(stats.minTransmission,ray.transmission);stats.maxTransmission=Math.max(stats.maxTransmission,ray.transmission);
   const rr=(ray.q[0]-p[0])**2+(ray.q[1]-p[1])**2+p[2]**2,weight=p[2]**2/(rr*rr)*ray.transmission/ray.jacobian;total+=weight;let blocked=false;
   for(const[a,b]of ray.segments)if(occluded(bvh,a,[b[0]-a[0],b[1]-a[1],b[2]-a[2]])){blocked=true;break;}
   if(!blocked)lit+=weight;
  }
  visibility[j*n+i]=total>0?lit/total:0;irradiance[j*n+i]=lit/offsets.length*S*S;
 }if(j%50===0)console.log('row',j,'seconds',((Date.now()-started)/1000).toFixed(1));}
 const metadata={n,span,cx,cy,S,source:'1x1 mm square Lambertian emitter; midpoint samples',samples:offsets.length,sourceOffset:shifted,files,inputSnapshot,inputAssembly:input,assemblyCoordinates:true,printToAssemblyIgnored:true,refraction:{...PMMA,model:'Exact vector Snell intersections with finite concentric cylinders; Newton wall solve; launch-solid-angle to wall-area Jacobian; scalar unpolarized two-surface Fresnel transmission',paths:'Primary transmitted branch only; secondary Fresnel-reflected ghost paths and scattering are not included',sleeveSTLExcludedFromOpaqueBVH:true},visibility:'Opaque visibility normalized by the transmitted no-opaque PMMA reference per pixel; failed no-wall branches count dark',irradiance:'Relative Lambertian direct irradiance, normalized to the same unobstructed source at100mm on-axis; includes Fresnel and geometric Jacobian',stats,startedAt:new Date(started).toISOString(),seconds:(Date.now()-started)/1000,physicalValidation:false};
 fs.writeFileSync(new URL(stem+'-visibility.f32',dir),Buffer.from(visibility.buffer));fs.writeFileSync(new URL(stem+'-irradiance.f32',dir),Buffer.from(irradiance.buffer));fs.writeFileSync(new URL(stem+'.json',dir),JSON.stringify(metadata,null,2));console.log(JSON.stringify({done:stem,...stats,seconds:metadata.seconds}));
}
