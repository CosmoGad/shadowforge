"""Hilal USB: wall-side cable entry and a removable, unpowered front ornament."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import base64
import json
import shutil
import sys
import numpy as np
import trimesh as tm

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'work'))
from packed_geometry import write_module
sys.path.insert(0, str(ROOT/'work/hilal-v2'))
from front import box, cylinder, ring, cut, union, COVER_XY, PEG_XY, METAL_XY

ORIGINAL=ROOT/'dist/hilal'
WEB=ROOT/'dist/tube-usb'
OUT=ROOT/'outputs/hilal-tube-usb-rear'
REF=ROOT/'outputs/hilal-v2-print'
HOLES=[(-17,-6),(17,6)]

def load(name):
    return tm.load_mesh(ORIGINAL/'assembly'/(name+'.stl'))

def tube(a,b,r):
    a,b=np.array(a),np.array(b)
    m=tm.creation.cylinder(r,np.linalg.norm(b-a),sections=16)
    m.apply_transform(tm.geometry.align_vectors([0,0,1],b-a))
    m.apply_translation((a+b)/2)
    return m

def path(points,r):
    return tm.util.concatenate([tube(a,b,r) for a,b in zip(points,points[1:])])

def shifted(m,xyz):
    m=m.copy();m.apply_translation(xyz);return m

def choose_direction():
    # Compare bearings on the primary-ray reference map, weighting bright
    # exposed wall more heavily. A radial pair sits at the same azimuth.
    meta=json.loads((REF/'final.json').read_text());n=meta['n'];mm=meta['span']/n
    irr=np.fromfile(REF/'final-irradiance.f32',np.float32).reshape(n,n)
    r=np.arange(77,325,.5)
    scores=[]
    for deg in range(360):
        a=np.deg2rad(deg);x=r*np.cos(a);y=r*np.sin(a)
        i=np.floor((x-meta['cx'])/mm+n/2).astype(int)
        j=np.floor((meta['cy']-y)/mm+n/2).astype(int)
        inside=(i>=0)&(i<n)&(j>=0)&(j<n)
        # Only compare angles across equally observed portions of the wall.
        if inside.all(): scores.append((np.average(irr[j,i],weights=r),deg))
    return min(scores)[1]

def main():
    for folder in [OUT/'print',OUT/'assembly',WEB]:folder.mkdir(exist_ok=True,parents=True)
    a=np.deg2rad(choose_direction());unit=np.array([np.cos(a),np.sin(a)])
    tangent=np.array([-unit[1],unit[0]])
    def pos(radius,z,offset=0):
        return [*(radius*unit+offset*tangent),z]
    rear=union([load('rear-mount'),*[cylinder(3.2,4.8,8,x,0) for x in [-27,27]]])
    # Cable lies in a rear-open channel, then rises into the housing. Two slots
    # accept a cable tie and its recessed return across the wall side.
    rear=cut(rear,[box((47,24,20),(0,0,5)),box((62,28.4,8),(0,0,-.75)),
        *[cylinder(.81,2.9,8.2,x,0) for x in [-27,27]],
        box((4.25,38,7.1),(14,-51,1.55)),box((4.25,10,12),(14,-35,4)),
        *[box((1.8,3,7),(x,-26,3)) for x in (10.9,17.1)],
        box((8,3,3.4),(14,-26,.4))])
    panel=box((61.5,27.9,2.2),(0,0,2.1))
    panel=union([panel,*[cylinder(3.3,3.15,7.5,x,y) for x,y in HOLES]])
    panel=cut(panel,[*[cylinder(1.12,0,4,x,0) for x in [-27,27]],
                     *[cylinder(2.05,0,2.45,x,0) for x in [-27,27]],
                     *[cylinder(.81,3.5,8,x,y) for x,y in HOLES]])
    # Shallow carrier holds the LED plate independently of the removable face.
    front=union([cylinder(65,103,105),ring(65,62.4,103,112.8),ring(57.7,56,101,103.1),
        ring(63,60.3,101,103.1),*[cylinder(4.5,104.8,107,x,y) for x,y in METAL_XY],
        *[cylinder(3.8,104.8,112.8,x,y) for x,y in COVER_XY],
        *[cylinder(3,109.5,112.8,x,y) for x,y in PEG_XY]])
    front=cut(front,[box((32.6,32.6,4),(0,0,103)),cylinder(3.25,102,106,0,-48),
        *[cylinder(.8,104.8,108,x,y) for x,y in METAL_XY],
        *[cylinder(.8,109.2,114,x,y) for x,y in COVER_XY],
        *[cylinder(1.3,109.8,114,x,y) for x,y in PEG_XY]])
    # A pair of half-round reliefs in the locating lips lets the wires pass
    # while the acrylic tube remains intact. No wire passes through the foot ring.
    for off in (-.43,.43):
        x,y,_=pos(57.7,3,off);x0,y0,_=pos(44,3,off)
        rear=cut(rear,[cylinder(.63,1,11,x,y),cylinder(.63,1,10,x0,y0),
              tube(pos(44,3,off),pos(57.7,3,off),.65)])
        front=cut(front,[cylinder(.63,99.9,106,x,y)])
    trench=box((15,2.6,4.8),(50.85,0,1.2))
    trench.apply_transform(tm.transformations.rotation_matrix(a,[0,0,1]))
    rear=cut(rear,[trench])
    cap=shifted(load('front-cover-ivory'),[0,0,-20])
    rim=shifted(load('front-brass-rim'),[0,0,-20])
    parts={'rear-mount-usb':rear,'service-panel':panel,'front-body-usb':front,
           'front-cover-ivory':cap,'front-brass-rim':rim,'optical-insert':load('optical-insert')}
    plate=cut(load('bought-prepared-aluminium-spreader'),[cylinder(1.35,102,106,x,0) for x in [-12.4,12.4]])
    board=cut(box((42,20,1.6),(0,0,8.3)),[cylinder(1.15,7,10,x,y) for x,y in HOLES]+
              [cylinder(.55,7,10,x,0) for x in (-15.24,15.24)])
    cable=path([(14,-123,2.9),(14,-39,2.9),(14,-32,6.8),(14,-21,6.8)],1.7)
    hw={'pmma':load('optical-sleeve'),'led-board':load('bought-LED-MCPCB-envelope'),
        'plate':plate,'board':board,'resistor':tube((-9.75,0,17.7),(9.75,0,17.7),2.6),'cable':cable}
    for i,s in enumerate([-1,1]):
        off=s*.43;x=s*12.4
        # Fan the return leads out on the room side of the optical carrier.
        points=[(s*12.7,0,8.9),(s*12.7,0,12+2.4*i),pos(38,12+2.4*i,off),pos(44,8,off),
                pos(44,3,off),pos(57.7,3,off),pos(57.7,9.8,off),pos(57.69-.55*i,14.8),
                pos(57.69-.55*i,96),pos(57.7,100.2,off),pos(57.7,107.9+2*i,off),
                (x,3*s,108+2*i),(x,0,108+2*i),(x,0,100.65),(s*8,0,100.65)]
        hw['wire-'+str(i)]=path(points,.22)
        hw['usb-'+str(i)]=path([(14-.55*s,-21,6.8),(14-.55*s,-18,10),
                                (12.70 if i==0 else 10.16,-5.08,10),(12.70 if i==0 else 10.16,-5.08,8.5)],.45)
    hw['resistor-leads']=tm.util.concatenate([path([(s*9.75,0,17.7),(s*15.24,0,17.7),(s*15.24,0,7.1)],.4) for s in [-1,1]])
    hw['board-links']=tm.util.concatenate([path([(x1,y1,7.3),(x2,y2,7.3)],.28)
        for x1,y1,x2,y2 in [(12.7,-5.08,15.24,0),(-15.24,0,-12.7,0),(10.16,-5.08,12.7,0)]])
    checks={}
    def check(name,a,b,tol=.002):
        volume=abs(tm.boolean.intersection([a,b],engine='manifold').volume)
        assert volume<tol,(name,volume)
        checks[name]=round(volume,6)
    for n,m in parts.items():
        dest=OUT/'print'/(n+'.stl')
        if n in ['front-cover-ivory','front-brass-rim','optical-insert']:
            shutil.copy2(ORIGINAL/'print'/dest.name,dest)
        else:
            shell=shifted(m,(0,0,-m.bounds[0,2]))
            # Re-weld at STL precision before discarding coplanar CSG slivers.
            shell=tm.load(tm.util.wrap_as_stream(shell.export(file_type='stl')),file_type='stl')
            components=sorted(shell.split(only_watertight=False),key=lambda k:abs(k.volume),reverse=True)
            assert all(abs(k.volume)<1e-6 for k in components[1:])
            components[0].export(dest)
        reloaded=tm.load_mesh(dest)
        assert reloaded.is_volume and reloaded.body_count==1 and abs(reloaded.bounds[0,2])<1e-4,n
    for key,body in [('rear',rear),('front',front)]:
        for n,m in [('tube',hw['pmma']),('insert',parts['optical-insert']),('lid',cap),('panel',panel),('board',board),('plate',plate)]:
            check(key+'-'+n,body,m)
        for i in range(2):
            # Each open-ended electrical path is displayed as adjacent cylinders.
            for j,piece in enumerate(hw['wire-'+str(i)].split(only_watertight=False)):
                check(f'{key}-wire{i}-{j}',body,piece)
    for idx,piece in enumerate(cable.split(only_watertight=False)):
        for label,m in [('rear',rear),('pmma',hw['pmma']),('insert',parts['optical-insert'])]:
            check(f'cable-{idx}-{label}',piece,m)
    for pair in [('wire-0','wire-1'),('usb-0','usb-1')]:
        for i,m in enumerate(hw[pair[0]].split()):
            for j,n in enumerate(hw[pair[1]].split()):
                if np.all(m.bounds[1]>=n.bounds[0]) and np.all(n.bounds[1]>=m.bounds[0]):
                    check(f'{pair[0]}-{i}-{pair[1]}-{j}',m,n)
    check('service-key',rear,cylinder(1.7,0,17,0,-48))
    geo={}
    for name,m in {**parts,**hw}.items():
        m.export(OUT/'assembly'/(name+'.stl'))
        geo[name]=[base64.b64encode(arr.tobytes()).decode('ascii') for arr in
                   (m.vertices.astype('<f4'),m.faces.astype('<u4'))]
    write_module(WEB/'geometry.js', geo)
    opaque=[f'assembly/{name}.stl' for name in geo if name!='pmma']
    (OUT/'trace-input.json').write_text(json.dumps({'files':opaque}))
    (OUT/'check.json').write_text(json.dumps(dict(angle=int(round(np.rad2deg(a))),checks=checks),indent=2))
    for n in ['front-body-usb','rear-mount-usb']:
        shutil.copy2(OUT/'print'/(n+'.stl'),WEB)
    with ZipFile(WEB/'hilal-tube-usb.zip','w',ZIP_DEFLATED) as kit:
        for n in parts:
            kit.write(OUT/'print'/(n+'.stl'),'print/'+n+'.stl')
        for n in ['assembly.txt','drill.svg']:kit.write(WEB/n,n)
    print('Direction, checked interfaces:',round(np.rad2deg(a)),len(checks))
if __name__=='__main__':main()
