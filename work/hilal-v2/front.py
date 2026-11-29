"""Ivory front module. All dimensions mm, LED plane z=100, wall z=0.

build_front() returns ONLY printable name -> trimesh meshes, in assembly pose.
build_hardware() returns bought-component nominal geometry separately.
The battery holder / driver / button dimensions are layout envelopes to measure
before procurement, not manufacturer-approved product specifications.
"""
from pathlib import Path
import json, math
import numpy as np
import trimesh as tm
from shapely.geometry import Polygon, LineString
from shapely.ops import unary_union

R=65.; INNER=62.4; REAR=103.; FLOOR=105.; FACE_BACK=132.8; FACE_TOP=135.2
OPT_ANGLES=(); COVER_ANGLES=(60.,300.)
OPT_XY=[(58*math.cos(math.radians(a)),58*math.sin(math.radians(a))) for a in OPT_ANGLES]
COVER_XY=[(56*math.cos(math.radians(a)),56*math.sin(math.radians(a))) for a in COVER_ANGLES]
PEG_XY=[(60.,0.),(0.,60.),(-60.,0.),(0.,-60.)]
METAL_XY=[(-13.,-13.),(13.,13.)]

def box(size,center):
    m=tm.creation.box(extents=size);m.apply_translation(center);return m
def cylinder(r,z0,z1,x=0.,y=0.,n=128):
    m=tm.creation.cylinder(radius=r,height=z1-z0,sections=n);m.apply_translation((x,y,(z0+z1)/2));return m
def cyl_y(r,y0,y1,z=118.,x=0.,n=96):
    m=tm.creation.cylinder(radius=r,height=y1-y0,sections=n)
    m.apply_transform(tm.transformations.rotation_matrix(math.pi/2,(1,0,0)));m.apply_translation((x,(y0+y1)/2,z));return m
def union(ms):
    return tm.boolean.union(list(ms),engine='manifold',check_volume=True)
def cut(m,tools):
    return tm.boolean.difference([m,*tools],engine='manifold',check_volume=True)
def ring(ro,ri,z0,z1):
    return cut(cylinder(ro,z0,z1),[cylinder(ri,z0-1,z1+1)])
def shape_extrude(shape,z0,h):
    m=tm.creation.extrude_polygon(shape,height=h,engine='earcut');m.apply_translation((0,0,z0));return m
def rosette_shape():
    frames=[]
    for i in range(8):
        a=i*math.pi/4;c,s=math.cos(a),math.sin(a)
        # Eight pointed leaves, connected by a central eight-point star frame.
        local=[(22,0),(37,-9),(48,-9),(50,-4),(56,0),(50,4),(48,9),(37,9)]
        p=Polygon([(r*c-t*s,r*s+t*c) for r,t in local])
        frames.append(p.difference(p.buffer(-1.35,join_style=2)))
    star=Polygon([((34 if i%2==0 else 25)*math.cos(i*math.pi/8),
                   (34 if i%2==0 else 25)*math.sin(i*math.pi/8)) for i in range(16)])
    frames.append(star.difference(star.buffer(-1.35,join_style=2)))
    motif=unary_union(frames).buffer(0)
    if motif.geom_type!='Polygon':raise ValueError('Rosette must remain one joined polygon')
    return motif

def build_front():
    # Rear annulus and case. Central opening admits the metal LED heat spreader.
    tray=union([cylinder(R,REAR,FLOOR),ring(R,INNER,REAR,FACE_BACK)])
    tray=cut(tray,[box((32.6,32.6,4),(0,0,104))])
    features=[]
    # Metal plate seats on these rear-facing pads; its 32x32 perimeter clears the opening.
    for x,y in METAL_XY:features.append(cylinder(4.5,105,107,x,y))
    for x,y in OPT_XY:features.append(cylinder(4.,105,FACE_BACK,x,y))
    for x,y in COVER_XY:features.append(cylinder(3.8,105,FACE_BACK,x,y))
    for x,y in PEG_XY:features.append(cylinder(3.,129.5,FACE_BACK,x,y))
    # Four feet locate the bought holder at z108 without loading the LED plate.
    for x in (-24.,24.):
        for y in (-34.,2.):features.append(cylinder(3.,105,108,x,y))
    # Ears for a bought flexible 5 mm battery-retention strap.
    for x in (-34.,34.):
        ear=box((4,8,11),(x,-16,110.5))
        ear=cut(ear,[box((6,5.6,2.0),(x,-16,113.2))]);features.append(ear)
    tray=union([tray,*features,ring(57.7,56.,101.,103.),ring(63.,60.3,101.,105.)])
    holes=[]
    for x,y in OPT_XY:
        holes.extend([cylinder(1.7,102,136,x,y),cylinder(3.2,131,134,x,y)])
    for x,y in COVER_XY:holes.append(cylinder(.8,129.2,134,x,y))
    for x,y in PEG_XY:holes.append(cylinder(1.3,129.8,134,x,y))
    for x,y in METAL_XY:holes.append(cylinder(.8,104.8,108,x,y))
    # Flat seat for a bought radial momentary button, then its barrel clearance.
    holes.extend([cyl_y(5.3,-69,-64),cyl_y(4.1,-69,-54),cylinder(3.25,102,106,0,-48)])
    tray=cut(tray,holes)

    cover=cylinder(64.8,FACE_BACK,FACE_TOP)
    cover=union([cover,*[cylinder(1.,130.3,FACE_BACK,x,y) for x,y in PEG_XY],
                 shape_extrude(rosette_shape(),FACE_TOP,1.0)])
    cover_holes=[]
    for x,y in OPT_XY:cover_holes.append(cylinder(3.2,131,137,x,y))
    for x,y in COVER_XY:cover_holes.extend([cylinder(1.1,131,137,x,y),cylinder(2.2,133.4,137,x,y)])
    cover=cut(cover,cover_holes)
    parts={'front-body':tray,'front-cover-ivory':cover,'front-brass-rim':ring(65,63,135.2,136.2)}
    return parts

def screw_z(x,y,underhead,length,shaft_r,head_r,head_h):
    return union([cylinder(shaft_r,underhead-length,underhead,x,y,48),
                  cylinder(head_r,underhead,underhead+head_h,x,y,48)])

def build_hardware():
    # These nominal component meshes are NOT printed STL parts.
    h={}
    plate=box((32,32,2),(0,0,104))
    h['bought-prepared-aluminium-spreader']=cut(plate,[cylinder(1.1,102,106,x,y,48) for x,y in METAL_XY])
    h['bought-LED-MCPCB-envelope']=cylinder(10.,101,103)
    holder=box((58,48,18),(0,-16,117))
    holder=cut(holder,[box((55,47,17),(0,-16,118.5))])
    h['bought-3AA-holder-nominal']=holder
    for i,y in enumerate((-32.,-16.,0.),1):
        m=tm.creation.cylinder(radius=7.25,height=50.5,sections=64)
        m.apply_transform(tm.transformations.rotation_matrix(math.pi/2,(0,1,0)));m.apply_translation((0,y,118.2));h[f'bought-AA-cell-{i}']=m
    h['bought-driver-envelope']=box((28,16,8),(0,34,112))
    h['bought-driver-insulating-pad-envelope']=box((26,14,3),(0,34,106.5))
    h['bought-radial-button-envelope']=union([cyl_y(4.,-64,-55),cyl_y(5.,-65,-64)])
    h['bought-button-actuator-envelope']=cyl_y(3.5,-65.5,-65)
    h['bought-button-nut-envelope']=cut(cyl_y(5.2,-61.9,-60.4,n=6),[cyl_y(4.1,-63,-59)])
    for i,(x,y) in enumerate(COVER_XY,1):h[f'bought-cover-M2x4-{i}']=screw_z(x,y,133.4,4,1,1.9,1.6)
    for i,(x,y) in enumerate(METAL_XY,1):h[f'bought-spreader-M2x4-{i}']=union([cylinder(1.,103,107,x,y,48),cylinder(1.9,101.5,103,x,y,48)])
    for i,(x,y) in enumerate(OPT_XY,1):h[f'bought-coupling-M3x35-{i}']=screw_z(x,y,131,35,1.5,3,2)
    # Flexible strap is an assembly envelope, not a stiffness/tension model.
    strap=LineString([(-31,113.2),(-38,113.2),(-38,127),(38,127),(38,113.2),(31,113.2)]).buffer(.3,cap_style=2,join_style=1)
    m=shape_extrude(strap,0,5);v=m.vertices.copy();m.vertices=np.column_stack((v[:,0],v[:,2]-18.5,v[:,1]));m.invert();h['bought-flexible-5mm-strap-envelope']=m
    return h

def get_metadata():
    return {'units':'mm','source':[0,0,100],'frontModuleBoundsZ':[101,136.2],
      'housingDiameter':130,'housingOuterRadius':65,'bodyInnerRadius':62.4,
      'bodyWall':2.6,'coverZ':[132.8,135.2],'coverReliefTopZ':136.2,
      'coupling':{'type':'bonded-clear-PMMA-tube','tubeOuterRadius':60,'tubeInnerRadius':58,
        'tubeFrontEndZ':103,'tubeRearEndZ':5,'tubeLength':98,'purchasedTube':'Clear PMMA tube OD120 ID116 length98; supplied by optical assembly generator','innerLocatorRadii':[56,57.7],
        'outerLocatorRadii':[60.3,63],'locatorZ':[101,103],'radialBondGap':.3,
        'axialEngagement':2,'bond':'Product-specific PMMA-compatible adhesive; adhesive not selected or tested',
        'mechanicalRetentionTested':False,'removal':'Front housing permanently bonded to clear sleeve; front service cover remains separately removable'},
      'wallSafetyAccess':{'xy':[0,-48],'trayHoleDiameter':6.5,'trayHoleZ':[103,105],'operation':'Remove front cover and use a straight screwdriver through the rear tray to the base safety screw. Battery holder remains installed.'},
      'coverFasteners':{'xy':COVER_XY,'type':'2 x M2x4','clearanceDiameter':2.2,
        'pilotDiameter':1.6,'pilotZ':[129.2,132.8],'underHeadZ':133.4,
        'removal':'Remove two M2 cover screws, lift cover +Z >=3mm; four clearance pegs disengage. PMMA sleeve stays bonded to the body while the cover is removed.'},
      'coverAlignment':{'pegsXY':PEG_XY,'pegDiameter':2,'socketDiameter':2.6,'engagement':2.5},
      'batteryHolder':{'nominal':True,'size':[58,48,18],'centre':[0,-16,117],'seatZ':108,
        'retention':'Bought flexible 5mm strap through two printed ears; remove strap before changing cells',
        'measuredProductSelected':False},
      'driver':{'envelope':[28,16,8],'centre':[0,34,112],'mounting':'Insulating adhesive pad; match actual driver dimensions before printing','selected':False},
      'LED':{'MCPCBdiameter':20,'MCPCBz':[101,103],'emittingPlaneZ':100,
        'spreaderSize':[32,32,2],'spreaderZ':[103,105],'spreaderFasteners':METAL_XY,
        'attachment':'Thermally conductive electrical-insulating adhesive; centre LED using a jig before bonding. Cover does not locate the LED.',
        'spreader':'Prepared aluminium plate with two drilled clearance holes, not a printed part',
        'temperatureTested':False},
      'button':{'axis':[0,1,0],'centre':[0,-60,118],'clearanceDiameter':8.2,'flatSeatY':-64,
        'nominalBoughtEnvelope':True,'actuatorProtrusionMM':.5},
      'materials':{'front-body':'ivory PETG candidate','front-cover-ivory':'ivory','front-brass-rim':'brass-coloured polymer'},
      'physicalAssemblyTested':False,'strengthTested':False,'thermalTested':False,
      'electronicsImplemented':False,'bayonetImplemented':False,'printOrientation':{'front-body':'Rear side on bed; inspect bridges over strap slots and the central metal-plate opening','front-cover-ivory':'Front relief facing up; supports under the rear plate around four projecting pegs preserve the visible face','front-brass-rim':'Flat face on bed, no supports'},'note':'Screw service cover replaces the proposed bayonet for this prototype. Purchased envelopes need product-specific verification.'}

if __name__=='__main__':
    out=Path(__file__).resolve().parents[2]/'outputs/hilal-v2-print';out.mkdir(parents=True,exist_ok=True)
    parts=build_front();hardware=build_hardware();checks={}
    for name,m in parts.items():
        assert m.is_watertight and m.is_volume and m.volume>0,name
        assert len(m.split(only_watertight=False))==1,name
        m.export(out/(name+'.stl'));checks[name]={'closed':m.is_watertight,'volumeMM3':float(m.volume),'triangles':len(m.faces),'bounds':m.bounds.tolist()}
    for name,m in hardware.items():assert m.is_watertight and m.volume>0,name
    (out/'front-metadata.json').write_text(json.dumps(get_metadata(),ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'front-check.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
    print(json.dumps({'passed':True,'parts':checks,'hardware':list(hardware)},ensure_ascii=False))
