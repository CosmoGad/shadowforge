"""Trace the two segments of specular rays through the exported prototype."""
import json
import numpy as np
from PIL import Image
from shapely import contains_xy
from shapely.geometry import shape
from trimesh.ray.ray_pyembree import RayMeshIntersector
from build import OUT, V1, tm, SOURCE_Z, MIRROR_Z, MIRROR_R, VIRTUAL_Z

parts=json.loads((OUT/'assembly.json').read_text())['printed']
bvh=RayMeshIntersector(tm.util.concatenate([tm.load_mesh(OUT/'assembly'/f'{k}.stl') for k in [*parts,'led-envelope']]))
def blocked(start,end):
    delta=end-start
    length=np.linalg.norm(delta,axis=1)
    ray=delta/length[:,None]
    # Skip the emitter surface at launch. Stop before each physical endpoint.
    origin=start+ray*.015
    loc,idx,_=bvh.intersects_location(origin,ray,multiple_hits=False)
    hit=np.zeros(len(ray),bool)
    hit[idx]=np.linalg.norm(loc-origin[idx],axis=1)<length[idx]-.03
    return hit

x,y=np.meshgrid(np.linspace(-340,340,511),np.linspace(340,-340,511))
wall=np.column_stack([x.ravel(),y.ravel(),np.zeros(x.size)])
r=np.hypot(x,y)
goal=contains_xy(shape(json.loads((V1/'target.geojson').read_text())),x,y)
roi=(r>80)&(r<305)
results=[]
for diameter in (1,3):
    total=np.zeros(x.size);ref=np.zeros(x.size);light=np.zeros(x.size); narrow=np.zeros(x.size)
    for i in range(13):
        u=diameter/2*np.sqrt((i+.5)/13)
        phi=i*np.pi*(3-np.sqrt(5))
        src=np.array([u*np.cos(phi),u*np.sin(phi),SOURCE_Z])
        virtual=src.copy();virtual[2]=VIRTUAL_Z
        mirror=virtual+(wall-virtual)*((VIRTUAL_Z-MIRROR_Z)/VIRTUAL_Z)
        inside=np.linalg.norm(mirror[:,:2],axis=1)<=MIRROR_R
        idx=np.flatnonzero(inside);m=mirror[idx]
        ok=~blocked(np.broadcast_to(src,m.shape),m)&~blocked(m,wall[idx])
        ref[idx]+=1;total[idx]+=ok
        # Lambertian source and wall incidence, single reflection, constant 0.85 reflectance.
        d2=np.sum((wall[idx]-virtual)**2,axis=1)
        weight=ok*.85*VIRTUAL_Z**2/d2**2
        light[idx]+=weight
        narrow[idx]+=weight*(VIRTUAL_Z/np.sqrt(d2))**(np.log(.5)/np.log(np.cos(np.pi/6))-1)
    vis=np.divide(total,ref,out=np.ones_like(ref),where=ref>0).reshape(x.shape)
    available=(ref.reshape(x.shape)>=12)&roi
    shade=vis<.5
    iou=np.count_nonzero(available&shade&goal)/np.count_nonzero(available&(shade|goal))
    irradiance=light.reshape(x.shape)/13
    results.append(dict(diameter=diameter,iou=round(iou,3),coverage=round(available.sum()/roi.sum(),3)))
    def save(im,name):
        Image.fromarray(np.uint8(255*np.clip(im,0,1))).save(OUT/name)
    save(np.where(ref.reshape(x.shape)>0,.12+.84*vis,.66),f'visibility-{diameter}.png')
    scale=np.percentile(irradiance[(r>80)&(irradiance>0)],90)
    save(.045+.93*(1-np.exp(-narrow.reshape(x.shape)/13/scale*2.3))**(1/2.2),f'narrow-{diameter}.png')
    save(.045+.93*(1-np.exp(-irradiance/scale*2.3))**(1/2.2),f'light-{diameter}.png')
print(results)
(OUT/'optics.json').write_text(json.dumps(results,indent=2))
