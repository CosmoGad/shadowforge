"""Cross-check inverse wall maps by forward integration over the mirror aperture."""
import json
import numpy as np
from scipy.stats import qmc
import trace as t

def main():
    s,geom,_=t.scene()
    records=json.loads((t.WEB/'maps.json').read_text(encoding='utf8'))['maps']
    u,v,f,g=qmc.Sobol(4,scramble=True,seed=358).random_base2(18).T
    r=t.R*np.sqrt(u)
    x,y=r*np.cos(2*np.pi*v),r*np.sin(2*np.pi*v)
    results={}
    for mir in t.MIRRORS:
        curved=mir['id']=='curve'
        wall,m,_,_,_,_,_,_=t.forward(x,y,np.array([0,0,t.S]),curved,True)
        virtual=t.V if curved else 2*t.Z-t.S
        d=t.unit(m-np.array([0,0,virtual]))
        # Check independent specular reflection against the analytic virtual focus.
        inc=t.unit(m-np.array([0,0,t.S]))
        slope=t.A/(t.B2*np.sqrt(1+r*r/t.B2)) if curved else r*0
        n=t.unit(np.c_[-slope*x,-slope*y,np.ones(len(r))])
        assert np.max(abs(d-(inc-2*t.dot(inc,n)[:,None]*n)))<1e-12
        for p in t.PROFILES:
            sx,sy=((f-.5)*p['size'],(g-.5)*p['size']) if p['id']=='compact' else (p['size']/2*np.sqrt(f)*np.cos(2*np.pi*g),p['size']/2*np.sqrt(f)*np.sin(2*np.pi*g))
            src=np.c_[sx,sy,np.full(len(f),t.S)]
            w,m,first,last,through,tr,c,led=t.forward(x,y,src,curved,True)
            exp=np.log(.5)/np.log(np.cos(np.radians(p['angle']/2)))
            flux=np.pi*t.R**2*(exp+1)/(2*np.pi)*led**exp*c/t.norm(m-src)**2*t.RHO*tr
            inside=(abs(w[:,0])<t.SPAN/2)&(abs(w[:,1]-t.CY)<t.SPAN/2)
            visible=t.clear(s,src,m)&t.clear(s,m,first)
            i=np.flatnonzero(visible & through)
            visible[i]&=t.clear(s,first[i],last[i])&t.clear(s,last[i],w[i])
            fraction=float(np.mean(flux*inside*visible))
            key=mir['id']+'-'+p['id']
            err=abs(records[key]['lmFraction']/fraction-1)
            results[key]=dict(forwardFraction=fraction,relativeDifference=round(err,5))
            print(key,results[key],flush=True)
            assert err<.035, (key,err)
    (t.ASSEMBLY.parent/'transport-checks.json').write_text(json.dumps(results,indent=2))
if __name__=='__main__':
    main()
