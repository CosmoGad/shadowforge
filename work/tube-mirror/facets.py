"""Forward flux transport from the *triangulated STL* mirror of the kit.
Flux-preserving pixel tent resolves subpixel hits on the receiving grid.
Run trace.py first. Both optical surfaces use identical LED power calibration.
"""
import json
import numpy as np
from PIL import Image
from scipy.stats import qmc
import trace as t

def main():
    cad=t.trimesh.load_mesh(t.ASSEMBLY/'mirror-curved.stl')
    mirror=t.EmbreeScene()
    geom=t.TriangleMesh(mirror,cad.vertices.astype('f'),cad.faces.astype('i'))
    scene,opaque,_=t.scene()
    pixel=t.SPAN/t.N
    results={}
    for p in t.PROFILES:
        sampler=qmc.Sobol(4,scramble=True,seed=1979)
        density=np.zeros(t.N*t.N)
        exp=np.log(.5)/np.log(np.cos(np.radians(p['angle']/2)))
        for _ in range(64):
            u,v,f,g=sampler.random(131072).T
            r=t.R*np.sqrt(u)
            origins=np.c_[r*np.cos(2*np.pi*v),r*np.sin(2*np.pi*v),np.full(len(f),60.)]
            up=np.tile(np.array([[0,0,1]],'f'),(len(f),1))
            hit=mirror.run(origins.astype('f'),up,output=1)
            found=hit['primID']>=0
            m=origins[found]
            m[:,2]+=hit['tfar'][found]
            n=-t.unit(hit['Ng'][found].astype(float))
            f,g=f[found],g[found]
            sx,sy=((f-.5)*p['size'],(g-.5)*p['size']) if p['id']=='compact' else (p['size']/2*np.sqrt(f)*np.cos(2*np.pi*g),p['size']/2*np.sqrt(f)*np.sin(2*np.pi*g))
            src=np.c_[sx,sy,np.full(len(f),t.S)]
            wall,m,first,last,through,tr,c,led=t.propagate(m,n,src,True)
            flux=np.pi*t.R**2*(exp+1)/(2*np.pi)*led**exp*c/t.norm(m-src)**2*t.RHO*tr
            keep=(abs(wall[:,0])<t.SPAN/2)&(abs(wall[:,1]-t.CY)<t.SPAN/2)&(tr>0)
            keep&=t.clear(scene,src,m)&t.clear(scene,m,first)
            i=np.flatnonzero(keep & through)
            keep[i]&=t.clear(scene,first[i],last[i]) & t.clear(scene,last[i],wall[i])
            x=wall[keep,0]/pixel+t.N/2-.5
            y=(t.CY-wall[keep,1])/pixel+t.N/2-.5
            ix=np.floor(x).astype(int)
            iy=np.floor(y).astype(int)
            for dx in [0,1]:
                for dy in [0,1]:
                    xx,yy=ix+dx,iy+dy
                    inside=(xx>=0)&(xx<t.N)&(yy>=0)&(yy<t.N)
                    weight=flux[keep]*(1-abs(xx-x))*(1-abs(yy-y))
                    density+=np.bincount((yy[inside]*t.N+xx[inside]),weight[inside],minlength=t.N*t.N)
        density*=1e6/(sampler.num_generated*pixel**2)
        peak=float(density.max())
        codes=np.rint(65535*np.sqrt(density.reshape(t.N,t.N)/peak)).astype('uint16')
        key='facets-'+p['id']
        Image.fromarray(np.stack([codes>>8,codes&255,np.zeros_like(codes)],axis=2).astype('uint8')).save(t.WEB/(key+'.png'))
        results[key]=dict(file=key+'.png',scale=peak,peak=peak,lmFraction=float(density.sum()*pixel**2/1e6),rays=sampler.num_generated)
        print(key,results[key],flush=True)
    file=t.WEB/'maps.json'
    data=json.loads(file.read_text(encoding='utf8'))
    data['mirrors']=[t.MIRRORS[0],dict(id='facets',name='Выпуклое по граням STL'),t.MIRRORS[1]]
    data['maps'].update(results)
    file.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')

if __name__=='__main__':
    main()
