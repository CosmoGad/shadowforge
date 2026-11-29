"""Specular primary transport to a flat wall (all CAD coordinates in mm).
Backward shooting integrates a finite die. Forward-map Jacobian converts the
solid angle of each mirror patch at the LED to illuminance at the receiver.
"""
import json
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.stats import qmc
from shapely import contains_xy
from shapely.geometry import shape
import trimesh
from embreex.rtcore_scene import EmbreeScene
from embreex.mesh_construction import TriangleMesh

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / 'dist/tube-mirror'
ASSEMBLY = ROOT / 'outputs/tube-mirror/assembly'
S, V, Z, R = 25., 100., 82., 37.
MID = (S+V)/2
A = Z-MID
B2 = ((V-S)/2)**2-A*A
N, SPAN, CY = 448, 750., 30.
PROFILES = [
    dict(id='compact', name='Luminus SST-20 · 3500 K', size=1.414, angle=120, lmPerW=116, maxW=.95, defaultW=.7, source='https://download.luminus.com/datasheets/Luminus_SST-20-WxH_Datasheet.pdf', notes='Площадь 2 мм² представлена квадратом. Поток оценён по бину J4. Для прежней цепи USB с резистором рабочая точка около 0,7 Вт на LED.'),
    dict(id='narrow', name='Kingbright WP7113VW1C · 5 мм', size=1., angle=20, lmPerW=20.6, maxW=.066, defaultW=.066, source='https://www.kingbrightusa.com/images/catalog/SPEC/WP7113VW1C.pdf', notes='Белый LED с линзой. Эффективный диск Ø1 мм принят условно. Поток оценён по осевой силе света и углу. Для монтажа нужен свой держатель и ограничитель тока.'),
    dict(id='cob', name='Cree CXA1304 · 3500 K', size=6., angle=115, lmPerW=91.7, maxW=3.6, defaultW=.7, source='https://downloads.cree-led.com/files/ds/x/XLamp-CXA1304.pdf', notes='Светящаяся поверхность Ø6 мм. Вариант 9 В, бин A2. Для сборки нужны отдельный драйвер, держатель и проверенный теплоотвод.')
]
MIRRORS = [dict(id='curve',name='Выпуклое зеркало'),dict(id='flat',name='Плоское зеркало')]
RHO = .88

def norm(v):
    return np.sqrt((v*v).sum(axis=1))

def unit(v):
    return v / np.maximum(norm(v),1e-12)[:,None]

def dot(a,b):
    return (a*b).sum(axis=1)

def advance(p,d,t):
    return p+d*t[:,None]

def to_radius(p,d,r):
    h=dot(p[:,:2],d[:,:2])
    k=dot(d[:,:2],d[:,:2])
    disc=h*h-k*(dot(p[:,:2],p[:,:2])-r*r)
    return (-h+np.sqrt(np.maximum(0,disc)))/np.maximum(k,1e-16)

def snell(d,n,n1,n2):
    c=np.clip(-dot(d,n),0,1)
    k=1-(n1/n2)**2*(1-c*c)
    t=np.sqrt(np.maximum(0,k))
    rs=((n1*c-n2*t)/np.maximum(1e-15,n1*c+n2*t))**2
    rp=((n2*c-n1*t)/np.maximum(1e-15,n2*c+n1*t))**2
    return (n1/n2)*d+((n1/n2)*c-t)[:,None]*n, np.where(k>0,1-(rs+rp)/2,0)

def forward(x,y,source,curved,details=False):
    r2=x*x+y*y
    q=np.sqrt(1+r2/B2)
    z=MID+A*q if curved else np.full_like(x,Z)
    slope=A/(B2*q) if curved else np.zeros_like(x)
    m=np.column_stack([x,y,z])
    normal=unit(np.column_stack([-slope*x,-slope*y,np.ones_like(x)]))
    return propagate(m,normal,source,details)

def propagate(m,normal,source,details):
    z=m[:,2]
    incoming=unit(m-source)
    c=dot(incoming,normal)
    ray=incoming-2*c[:,None]*normal
    wall=advance(m,ray,-z/np.minimum(ray[:,2],-1e-8))
    entry=advance(m,ray,to_radius(m,ray,58.))
    through=(entry[:,2]>=5)&(entry[:,2]<=103)
    # Intersect finite annular lower face for rays entering below the side.
    # All mirror points are inside the bore, and rays travel outward and down.
    trans=np.ones_like(z)
    i=np.flatnonzero(through)
    firstEnd=wall.copy()
    lastStart=wall.copy()
    if len(i):
        e=entry[i]
        n=np.column_stack([-e[:,0]/58,-e[:,1]/58,np.zeros(len(i))])
        glass,t1=snell(ray[i],n,1,1.49)
        ex=advance(e,glass,to_radius(e,glass,60.))
        outer=np.column_stack([-ex[:,0]/60,-ex[:,1]/60,np.zeros(len(i))])
        bottom=ex[:,2]<5
        ex[bottom]=advance(e[bottom],glass[bottom],(5-e[bottom,2])/glass[bottom,2])
        outer[bottom]=[0,0,1]
        air,t2=snell(glass,outer,1.49,1)
        target=advance(ex,air,-ex[:,2]/np.minimum(air[:,2],-1e-8))
        wall[i]=target
        trans[i]=t1*t2*(air[:,2]<0)
        firstEnd[i]=e
        lastStart[i]=ex
    if details:
        return wall,m,firstEnd,lastStart,through,trans,c/normal[:,2],incoming[:,2]
    return wall[:,:2]

def scene():
    ignore={'pmma','mirror-curved','mirror-flat','emitter-rear'}
    files=[p for p in sorted(ASSEMBLY.glob('*.stl')) if p.stem not in ignore]
    assert any(p.stem=='optical-insert' for p in files)
    mesh=trimesh.util.concatenate([trimesh.load_mesh(p) for p in files])
    s=EmbreeScene()
    geom=TriangleMesh(s,mesh.vertices.astype('f'),mesh.faces.astype('i'))
    return s,geom,[p.name for p in files]

def clear(s,p,q):
    delta=q-p
    length=norm(delta)
    d=delta/np.maximum(length,1e-12)[:,None]
    return s.run((p+.003*d).astype('f'),d.astype('f'),dists=np.maximum(length-.006,0).astype('f'),query='OCCLUDED')<0

def sample(s,wall,seed,source,curved,exponent,phase):
    # Subpixel stratification in wall space antialiases the true silhouette.
    goal=wall+phase
    xy=seed.copy()
    h=.005
    for step in range(4):
        u=forward(xy[:,0],xy[:,1],source,curved)
        dx=(forward(xy[:,0]+h,xy[:,1],source,curved)-u)/h
        dy=(forward(xy[:,0],xy[:,1]+h,source,curved)-u)/h
        det=dx[:,0]*dy[:,1]-dx[:,1]*dy[:,0]
        err=goal-u
        if step<3:
            denom=np.where(abs(det)>1e-6,det,1)
            xy[:,0]+=np.clip((err[:,0]*dy[:,1]-err[:,1]*dy[:,0])/denom,-2,2)
            xy[:,1]+=np.clip((err[:,1]*dx[:,0]-err[:,0]*dx[:,1])/denom,-2,2)
    end,m,first,last,through,tr,cosArea,cosLED=forward(xy[:,0],xy[:,1],source,curved,True)
    valid=(norm(err)<.08)&(norm(xy)<=R)&(det>0)&(tr>0)
    path=clear(s,np.broadcast_to(source,m.shape),m)&clear(s,m,first)
    i=np.flatnonzero(through & path)
    path[i]&=clear(s,first[i],last[i]) & clear(s,last[i],end[i])
    density=(exponent+1)/(2*np.pi)*cosLED**exponent
    lux=density*cosArea/np.maximum(norm(m-source)**2,1)*1e6*RHO*tr/np.maximum(abs(det),1e-12)
    ref=lux*valid
    return ref*path,ref

def main():
    WEB.mkdir(parents=True,exist_ok=True)
    s,geom,files=scene()
    pixel=SPAN/N
    g=(np.arange(N)+.5-N/2)*pixel
    xx,yy=np.meshgrid(g,CY-g)
    wall=np.column_stack([xx.ravel(),yy.ravel()])
    radius=norm(wall)
    goal=shape(json.loads((ROOT/'outputs/hilal-v2-print/target.geojson').read_text()))
    dark=contains_xy(goal,xx,yy).ravel()
    records={}
    for mirror in MIRRORS:
        curved=mirror['id']=='curve'
        rs=np.linspace(.0001,R+1.5,1500)
        w,_,_,_,_,trans,_,_=forward(rs,rs*0,[0,0,S],curved,True)
        # At the tube's bottom edge some rays undergo total internal reflection.
        # They have zero transmitted weight and no wall coordinate.
        valid=(trans>0)&(w[:,0]<SPAN*2)
        rs,axis=rs[valid],w[valid,0]
        # Rim/critical-angle branches are concealed by the rear foot. Use
        # monotone initialization; final per-ray residual rejects wrong roots.
        inField=radius<axis[-1]+45
        targets=wall[inField]
        seed=targets*(np.interp(radius[inField],np.maximum.accumulate(axis),rs)/np.maximum(radius[inField],1e-8))[:,None]
        for p in PROFILES:
            exp=np.log(.5)/np.log(np.cos(np.radians(p['angle']/2)))
            energy=np.zeros(N*N)
            bare=np.zeros(N*N)
            pts=qmc.Sobol(4,scramble=True,seed=739).random_base2(4)
            for u,v,j,k in pts:
                sx,sy=(np.array([u,v])-.5)*p['size'] if p['id']=='compact' else p['size']/2*np.sqrt(u)*np.array([np.cos(2*np.pi*v),np.sin(2*np.pi*v)])
                val,ref=sample(s,targets,seed,np.array([sx,sy,S]),curved,exp,(np.array([j,k])-.5)*pixel)
                energy[inField]+=val/len(pts)
                bare[inField]+=ref/len(pts)
            assert np.isfinite(energy).all() and energy.max()>0
            scale=float(energy.max())
            codes=np.rint(np.sqrt(energy.reshape(N,N)/scale)*65535).astype('uint16')
            name=mirror['id']+'-'+p['id']
            Image.fromarray(np.stack([codes>>8,codes&255,np.zeros_like(codes)],axis=2).astype('uint8')).save(WEB/(name+'.png'))
            roi=(radius>76)&(radius<310)&(bare>.00001)
            predicted=energy<.5*bare
            union=((dark|predicted)&roi).sum()
            records[name]=dict(file=name+'.png',scale=scale,peak=scale,lmFraction=float(energy.sum()*pixel**2/1e6),fieldRadius=round(float(np.interp(R,rs,axis))),iouIlluminated=round(float(((dark&predicted)&roi).sum()/max(1,union)),3),targetCoverage=round(float((dark&roi).sum()/np.maximum(1,(dark&(radius>76)&(radius<310)).sum())),3))
            print(name, records[name], flush=True)
    (WEB/'maps.json').write_text(json.dumps(dict(n=N,span=SPAN,cx=0,cy=CY,profiles=PROFILES,mirrors=MIRRORS,maps=records,samples=len(pts),reflectance=RHO,opaque=files),ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':
    main()
