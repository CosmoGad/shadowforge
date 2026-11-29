"""Hilal reflection trial. All assembly coordinates in mm, wall at z=0."""
from pathlib import Path
import json, math, shutil, zipfile
import numpy as np
import trimesh as tm

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'dist/reflector'
V1=ROOT/'outputs/hilal-button-v1'
MIRROR_Z, SOURCE_Z, MIRROR_R = 46.,40.,35.
VIRTUAL_Z=2*MIRROR_Z-SOURCE_Z
PAD_RADIUS=50.6
PADS=[(PAD_RADIUS*math.cos(math.radians(a)),PAD_RADIUS*math.sin(math.radians(a))) for a in (103,123)]
def cyl(r,lo,hi,at=(0,0)):
    mesh=tm.creation.cylinder(r,hi-lo,sections=128)
    mesh.apply_translation([*at,(hi+lo)/2])
    return mesh

def box(size,center):
    mesh=tm.creation.box(size)
    mesh.apply_translation(center)
    return mesh

def union(*parts):
    return tm.boolean.union(list(parts),engine='manifold')

def cut(part,*tools):
    return tm.boolean.difference([part,*tools],engine='manifold')

def compress(mesh):
    mesh=mesh.copy()
    z=mesh.vertices[:,2].copy()
    # Retain the full axial thickness of the bayonet tabs and receiver.
    mesh.vertices[:,2]=np.interp(z,[0,23,30,45,100],[0,11.96,18.96,23.4,VIRTUAL_Z])
    return mesh

def build():
    OUT.mkdir(exist_ok=True)
    for folder in ['assembly','print']:
        (OUT/folder).mkdir(exist_ok=True)
    original=tm.load_mesh(ROOT/'outputs/hilal-button-v1-support-free/wall-base-support-free.stl')
    # Remove the mast, retaining the closed floor around the mounting keyholes.
    base=compress(cut(original,cyl(8,1.4,98)))
    floor=cyl(53.8,0,2.6)
    holes=[]
    for x in [-25,25]:
        holes += [cyl(3.6,-1,4,(x,16)),box([3.6,6,5],[x,19,1.5]),cyl(1.8,-1,4,(x,22))]
    floor=cut(floor,*holes)
    # A slip-fit split pocket grips the rear of a self-contained capsule.
    socket=cut(cyl(8,1.2,26),cyl(5.9,7.5,27),box([1.2,9,20],[0,6,19]))
    base=union(base,floor,socket)
    cart=compress(tm.load_mesh(V1/'assembly/crescent-bayonet-cartridge.stl'))
    cap=tm.creation.revolve(np.array([[0,47],[44.6,47],[45.5,47.9],[45.5,49.2],[44.5,50.2],[0,50.2]]),sections=192)
    # Support the lid on two existing high points of the crescent. This avoids
    # crossing an open arch with a post. The cap and insert unlock together.
    for xy in PADS:
        pad=cyl(3.5,42.87 if xy==PADS[0] else 42.32,47,xy)
        joined=tm.boolean.intersection([cart,pad],engine='manifold')
        assert joined.volume>.5,joined.volume
        cart=cut(union(cart,pad),cyl(.82,40.5,47.1,xy))
        ear=tm.convex.convex_hull(union(cyl(3.7,47,50.2,xy),cyl(3.7,47,50.2,tuple(v*.83 for v in xy))))
        cap=cut(union(cap,ear),cyl(1.13,46.5,51,xy))
    from shapely.geometry import Polygon
    def star(radius):
        return Polygon([(radius*(1 if k%2==0 else .67)*math.cos(k*math.pi/8),
                         radius*(1 if k%2==0 else .67)*math.sin(k*math.pi/8)) for k in range(16)])
    groove=tm.creation.extrude_polygon(star(23).difference(star(21.1)),1,engine='earcut')
    groove.apply_translation([0,0,49.65]);cap=cut(cap,groove)
    mirror=cyl(MIRROR_R,MIRROR_Z,47)
    led=union(cyl(5.5,7.5,34.5),cyl(2.3,34.45,SOURCE_Z))
    printed={'wall-base':base,'crescent-insert':cart,'mirror-cap':cap}
    hardware={'mirror':mirror,'led-envelope':led}
    for name,mesh in {**printed,**hardware}.items():
        assert mesh.is_volume and mesh.body_count==1,(name,mesh.is_volume,mesh.body_count)
        mesh.export(OUT/'assembly'/f'{name}.stl')
        if name in printed:
            m=mesh.copy()
            if name=='mirror-cap':
                m.apply_transform(tm.transformations.rotation_matrix(math.pi,[1,0,0]))
            m.apply_translation([0,0,-m.bounds[0,2]])
            m.export(OUT/'print'/f'{name}.stl')
    meshes={**printed,**hardware}
    for i,(n,a) in enumerate(meshes.items()):
        for n2,b in list(meshes.items())[i+1:]:
            volume=abs(tm.boolean.intersection([a,b],engine='manifold').volume)
            assert volume<.001,(n,n2,volume)
    for a in np.linspace(-20,0,21):
        copy=cart.copy();copy.apply_transform(tm.transformations.rotation_matrix(np.deg2rad(a),[0,0,1]))
        assert abs(tm.boolean.intersection([copy,base],engine='manifold').volume)<.001
    # Optical front surface is the first surface reached. Neutral cap backing.
    (OUT/'assembly.json').write_text(json.dumps(dict(parts=list(meshes),printed=list(printed),
        source=[0,0,SOURCE_Z],mirrorZ=MIRROR_Z,mirrorRadius=MIRROR_R,virtualZ=VIRTUAL_Z,
        physicalValidation=False),indent=2))
    print({k:round(m.volume/1000,1) for k,m in printed.items()})

if __name__=='__main__':
    build()
