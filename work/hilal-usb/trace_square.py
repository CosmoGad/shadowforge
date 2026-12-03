"""Trace direct light through four parallel PMMA walls onto the room wall."""
import json

from embreex.mesh_construction import TriangleMesh
from embreex.rtcore_scene import EmbreeScene
import numpy as np
from PIL import Image
from shapely import contains_xy
from shapely.geometry import shape
from scipy.stats import qmc
import trimesh

from square import OUT, S, WEB

SPAN, N, CY, IOR = 880, 680, 130, 1.49
PIXEL = SPAN / N


def optics(xy, source, normal):
    source_normal = normal @ source[:2]
    wall_normal = (xy*normal).sum(axis=1)
    tangent = np.column_stack((-normal[:,1], normal[:,0]))
    delta = np.column_stack(((tangent*(xy-source[:2])).sum(axis=1), np.full(len(xy),-S)))
    distance = np.linalg.norm(delta,axis=1)
    air = np.maximum(wall_normal-source_normal-2,1)
    slope = distance/air
    for _ in range(5):
        denom = np.sqrt(IOR**2+(IOR**2-1)*slope*slope)
        err = air*slope+2*slope/denom-distance
        slope -= err/(air+2*IOR**2/denom**3)
    denom = np.sqrt(IOR**2+(IOR**2-1)*slope*slope)
    lateral = delta*slope[:,None]/distance[:,None]
    direction = np.column_stack((normal+lateral[:,0,None]*tangent,lateral[:,1]))
    start = (58-source_normal)
    entry = source+direction*start[:,None]
    exit = entry+np.column_stack((normal+lateral[:,0,None]*tangent/denom[:,None],lateral[:,1]/denom))*2
    # Outside the acrylic length, the direct path travels below the lip.
    # The CAD-mounted base at this seam remains in the opaque scene.
    acrylic = (wall_normal>60)&(entry[:,2]>=5.1)&(exit[:,2]>=5.1)&(entry[:,2]<=102.9)
    ci = 1/np.sqrt(1+slope*slope)
    ct = 1/np.sqrt(1+(slope/denom)**2)
    rs=((ci-IOR*ct)/(ci+IOR*ct))**2
    rp=((IOR*ci-ct)/(IOR*ci+ct))**2
    transmission=np.where(acrylic,(1-(rs+rp)*.5)**2,1)
    q=source[:2]-S*direction[:,:2]/direction[:,2,None]
    q[~acrylic]=xy[~acrylic]
    return q,entry,exit,acrylic,transmission


def make_scene(files, scene):
    mesh=trimesh.util.concatenate([trimesh.load_mesh(path) for path in files])
    return TriangleMesh(scene,mesh.vertices.astype('f'),mesh.faces.astype('i'))


def clear(scene, start, end):
    vec=end-start
    length=np.linalg.norm(vec,axis=1)
    unit=vec/np.maximum(length,1e-9)[:,None]
    return scene.run((start+.003*unit).astype('f'),unit.astype('f'),
        dists=np.maximum(0,length-.006).astype('f'),query='OCCLUDED') < 0


def path_visibility(scene,start,entry,exit,end,glass):
    visible=clear(scene,start,np.where(glass[:,None],entry,end))
    i=np.flatnonzero(glass & visible)
    visible[i]&=clear(scene,entry[i],exit[i])&clear(scene,exit[i],end[i])
    return visible


def trace(variant):
    folder=OUT/'variants'/variant['id']
    center_y=variant['centerY']
    span=variant.get('span',880)
    pixel=span/N
    names=json.loads((OUT/'assembly.json').read_text())['files']
    files=[OUT/'assembly'/(name+'.stl') for name in names]
    files=[folder/'assembly.stl' if f.stem=='optical-insert' else f for f in files]
    wire_names={'cable','wire-0','wire-1','usb-0','usb-1'}
    opaque,wires=EmbreeScene(),EmbreeScene()
    a=make_scene([f for f in files if f.stem not in (wire_names | {'acrylic'})],opaque)
    b=make_scene([f for f in files if f.stem in wire_names],wires)
    x=(np.arange(N)+.5-N/2)*pixel
    xx,yy=np.meshgrid(x,center_y-x)
    xy=np.column_stack((xx.ravel(),yy.ravel()))
    wall=np.column_stack((xy,np.zeros(len(xy))))
    direct,without,total=np.zeros((3,len(xy)))
    samples=qmc.Sobol(4,scramble=True,seed=33).random_base2(4)
    for sx,sy,px,py in samples:
        source=np.array([(sx-.5)*np.sqrt(2),(sy-.5)*np.sqrt(2),S])
        offset=np.array([px-.5,py-.5])*pixel
        point=xy+offset
        delta=point-source[:2]
        normal=np.zeros_like(point)
        major=np.argmax(abs(delta),axis=1)
        normal[np.arange(len(xy)),major] = np.sign(delta[np.arange(len(xy)),major])
        q,entry,exit,glass,t=optics(point,source,normal)
        qi=np.flatnonzero(glass)
        # Differentiate inverse refraction for solid angle per unit wall area.
        eps=.025
        dx=(optics(point[qi]+[eps,0],source,normal[qi])[0]-q[qi])/eps
        dy=(optics(point[qi]+[0,eps],source,normal[qi])[0]-q[qi])/eps
        t[qi]*=abs(dx[:,0]*dy[:,1]-dy[:,0]*dx[:,1])
        weight=t*S**4/(S*S+((q-source[:2])**2).sum(axis=1))**2
        start=np.broadcast_to(source,wall.shape)
        end=wall+[offset[0],offset[1],0]
        lit=path_visibility(opaque,start,entry,exit,end,glass)
        connected=path_visibility(wires,start,entry,exit,end,glass)
        total+=weight
        without+=weight*lit
        direct+=weight*lit*connected

    tar=shape(json.loads((folder/'target.geojson').read_text()))
    intended=contains_xy(tar,xy[:,0],xy[:,1])
    outside=np.max(abs(xy),axis=1)>72
    region=outside if span>880 else outside & ((xy**2).sum(axis=1)<540**2)
    blocked=direct<.5*total
    union=region&(blocked|intended)
    shadow_cut=region&(~intended)&(direct<.5*without)&(without>.5*total)
    iou=float((region&blocked&intended).sum()/union.sum())
    metadata={'side_mm':130,'width_mm':tar.bounds[2]-tar.bounds[0],
              'height_mm':tar.bounds[3]-tar.bounds[1],'silhouette_iou':iou,
              'wire_shadow_cm2':float(shadow_cut.sum()*pixel**2/100),
              'span_mm':span,'center_y_mm':center_y,'resolution':N,'emitter_samples':len(samples)}
    (folder/'shadow-metrics.json').write_text(json.dumps(metadata,indent=2))
    if variant['id']=='hilal':
        (OUT/'shadow-metrics.json').write_text(json.dumps(metadata,indent=2))
    print(metadata)
    for name,e in [('shadow',direct),('without-wires',without)]:
        energy=(e/len(samples)).reshape(N,N)
        linear=(.025+energy*12)/(1+energy*12)
        value=np.clip(linear**.53*255,0,255).astype('uint8')
        rgb=np.stack((value,value*.97,value*.89),axis=2).astype('uint8')
        Image.fromarray(rgb).save(WEB/(variant['prefix']+name+'.jpg'),quality=92,optimize=True)


if __name__=='__main__':
    for variant in json.loads((WEB/'inserts.json').read_text(encoding='utf8')):
        trace(variant)
