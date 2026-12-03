"""Hilal USB with flat acrylic sides and four printable optical panels."""
from pathlib import Path
import base64
import json
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from shapely import affinity, get_parts, set_precision
from shapely.geometry import LineString, Point, Polygon, box as rectangle, shape
from shapely.ops import unary_union
import trimesh as tm
import manifold3d as mf

from build import ROOT, OUT as ROUND, box, cut, cylinder, path, shifted, union, write_module

OUT = ROOT / 'outputs/hilal-usb-square'
WEB = ROOT / 'dist/tube-usb-square'
S, R, THICK, SCALE = 100., 52., 2., 1.5
TRACK_X = (-60., 60.)
TRACK_BOTTOM = -59.6
FACE = 116.2


def rounded_outline(half):
    inner = half-3
    return rectangle(-inner, -inner, inner, inner).buffer(3, quad_segs=16)


def rounded_plate(z0, z1, half=65):
    outline = rounded_outline(half)
    return shifted(tm.creation.extrude_polygon(outline, z1-z0, engine='earcut'), [0, 0, z0])


def band(inner, outer, z0, z1):
    return cut(box((outer*2,outer*2,z1-z0),(0,0,(z0+z1)/2)),
               [box((inner*2,inner*2,z1-z0+2),(0,0,(z0+z1)/2))])


def load(name):
    return tm.load_mesh(ROUND/'assembly'/(name+'.stl'))


def track(x, profile, y0, y1):
    cross_section = Polygon([(x+u,z) for u,z in profile])
    mesh = tm.creation.extrude_polygon(cross_section, y1-y0, engine='earcut')
    mesh.apply_transform(tm.transformations.rotation_matrix(np.pi/2, [1,0,0]))
    return shifted(mesh, [0,y1,0])


def tile_lines():
    pitch = 36
    centers = (-pitch, 0, pitch)
    angle = np.arange(16)*np.pi/8
    radius = np.tile([14.5,8.25],8)
    star = np.column_stack((np.cos(angle)*radius,np.sin(angle)*radius))
    grooves = []
    for x in centers:
        for y in centers:
            pts = star+[x,y]
            grooves.append(LineString(np.vstack((pts,pts[0]))).buffer(.56,join_style=2))
    # Diamond links connect facing tips of adjacent stars.
    for axis in (0,1):
        for across in centers:
            for along in (-18,18):
                points = np.array([[along-3.55,across],[along,across+3.95],
                                   [along+3.55,across],[along,across-3.95]])
                if axis == 1:
                    points = points[:,::-1]
                grooves.append(LineString(np.vstack((points,points[0]))).buffer(.56,join_style=2))
    for x in (-18,18):
        for y in (-18,18):
            points = [(x-4.9,y),(x,y+4.9),(x+4.9,y),(x,y-4.9),(x-4.9,y)]
            grooves.append(LineString(points).buffer(.56,join_style=2))
    grooves.extend([rounded_outline(60.8).boundary.buffer(.55),rounded_outline(56.7).boundary.buffer(.46)])
    return unary_union(grooves)


def gold_shapes():
    angle = np.arange(16)*np.pi/8
    radius = np.tile([14.5,8.25],8)
    points = np.column_stack((np.cos(angle)*radius,np.sin(angle)*radius))
    forms = {
        'gold-frame': rounded_outline(60.8).boundary.buffer(.85),
        'gold-star': LineString(np.vstack((points,points[0]))).buffer(.72,join_style=2)}
    for x in (-18,18):
        for y in (-18,18):
            forms[f'gold-diamond-{x}-{y}'] = Polygon(
                [(x-4.3,y),(x,y+4.3),(x+4.3,y),(x,y-4.3)])
    return forms


def gold_parts():
    return {name: shifted(tm.creation.extrude_polygon(form,1.1,engine='earcut'),
                           [0,0,FACE-.75]) for name,form in gold_shapes().items()}


def square_cover():
    # The broad end of each rear key keeps the face captive in the track.
    key=[(-2.65,110),(-1.22,112.85),(1.22,112.85),(2.65,110)]
    cover=union([rounded_plate(112.8,FACE,64.8),
                 *[track(x,key,TRACK_BOTTOM+.25,60) for x in TRACK_X]])
    detail=tile_lines()
    engraving=[shifted(tm.creation.extrude_polygon(p,1.2,engine='earcut'),[0,0,FACE-.72])
               for p in get_parts(detail)]
    pockets=[shifted(tm.creation.extrude_polygon(form.buffer(.16,join_style=2),1.5,engine='earcut'),
                     [0,0,FACE-.85]) for form in gold_shapes().values()]
    return cut(cover,[*engraving,*pockets])


def face_panel(target, index, clean=False):
    local = affinity.rotate(target, -90*index, origin=(0,0))
    visible = local.intersection(Polygon([(R, -R), (1200,-1200), (1200,1200), (R,R)]))
    def unproject(xy):
        normal, along = np.asarray(xy).T
        if clean:
            # Compensate the 2 mm parallel acrylic slab in the reverse projection.
            distance=np.hypot(along,S)
            air=normal-2
            slope=distance/air
            for _ in range(5):
                denom=np.sqrt(1.49**2+(1.49**2-1)*slope*slope)
                slope-=(air*slope+2*slope/denom-distance)/(air+2*1.49**2/denom**3)
            factor=np.where(normal>60,normal*slope/distance,1)
            return np.column_stack((R*along/normal*factor,S-S*R/normal*factor))
        return np.column_stack((R*along/normal, S-S*R/normal))

    polygons = [Polygon(unproject(p.exterior.coords), [unproject(h.coords) for h in p.interiors])
                for p in get_parts(visible) if p.geom_type == 'Polygon']
    flat = unary_union([rectangle(-R, 3, R, 17), *polygons]).intersection(rectangle(-R, 3, R, 99))
    flat = flat.simplify(.035, preserve_topology=True).buffer(0)
    if clean:
        flat=set_precision(flat.buffer(.065,quad_segs=4),.02).buffer(.07).buffer(-.07)
        flat=flat.intersection(rectangle(-R-.035,3,R+.035,99)).simplify(.025)
        flat=flat.buffer(.012,join_style=2).intersection(rectangle(-R-.035,3,R+.035,99))
        loops=[np.asarray(r.coords)[:-1] for p in get_parts(flat)
               for r in (p.exterior,*p.interiors)]
        solid=mf.CrossSection(loops,mf.FillRule.EvenOdd).extrude(THICK).to_mesh()
        flat_mesh=tm.Trimesh(solid.vert_properties[:,:3],solid.tri_verts)
    else:
        flat_mesh = tm.util.concatenate([tm.creation.extrude_polygon(p, THICK, engine='earcut')
                                         for p in get_parts(flat)])
    return map_face_mesh(flat_mesh,index)


def map_face_mesh(flat_mesh,index):
    """Map local (along, height, normal) coordinates onto one lamp side."""
    local = flat_mesh.vertices
    scale = 1+local[:,2]/R
    angle=np.radians(index*90)
    normal=np.array([np.cos(angle),np.sin(angle)])
    along=np.array([-normal[1],normal[0]])
    projected = (R+local[:,2,None])*normal + (scale*local[:,0])[:,None]*along
    depth=S+(local[:,1]-S)*scale
    mesh=tm.Trimesh(vertices=np.column_stack((projected,depth)), faces=flat_mesh.faces)
    mesh.fix_normals()
    return cut(mesh,[box((120,120,10),(0,0,-2.2))])


def key_positions(index):
    # Asymmetric pairs key every side, preventing front/back or left/right swaps.
    return ((-34,34),(-31,34),(-34,31),(-31,31))[index]


def panel_keys(index):
    # Two printable 45-degree T-keys sit behind the already opaque lower band.
    # In the flat print the decorated outer face is on the bed and the keys grow upward.
    section=Polygon([(-1.7,.16),(1.7,.16),(1.7,-1.0),(2.45,-1.8),
                     (2.45,-2.25),(-2.45,-2.25),(-2.45,-1.8),(-1.7,-1.0)])
    keys=[]
    for along in key_positions(index):
        key=tm.creation.extrude_polygon(section,6,engine='earcut')
        key.vertices=key.vertices[:,[0,2,1]]
        key.apply_translation((along,9.5,0))
        keys.append(map_face_mesh(key,index))
    return keys


def split_panels(goal,clean=False):
    sockets=[box((1.28,7.3,3.8),(sign*52.27,19,14.1)) for sign in (-1,1)]
    wire_notch=box((4.8,7,5),(0,-53,2.5))
    panels=[]
    for index in range(4):
        panel=union([face_panel(goal,index,clean),*panel_keys(index)])
        panel=cut(panel,[wire_notch,*sockets])
        panels.append(panel)
    return panels


def insert_carrier():
    # A low internal cassette keeps the four flat-printed walls square. Its slide
    # channels are open at the top, so every wall drops in without glue or screws.
    outer=box((103.2,103.2,7.4),(0,0,12.9))
    inner=box((96.6,96.6,9.4),(0,0,12.9))
    carrier=cut(outer,[inner])
    section=Polygon([(-1.7,.16),(1.7,.16),(1.7,-1.0),(2.45,-1.8),
                     (2.45,-2.25),(-2.45,-2.25),(-2.45,-1.8),(-1.7,-1.0)])
    channel=section.buffer(.22,join_style=2)
    channels=[]
    for index in range(4):
        for along in key_positions(index):
            slot=tm.creation.extrude_polygon(channel,8.7,engine='earcut')
            slot.vertices=slot.vertices[:,[0,2,1]]
            slot.apply_translation((along,9.0,0))
            channels.append(map_face_mesh(slot,index))
    # The base snap fingers need a clear inward flex path behind their two pockets.
    releases=[box((4.3,9.0,8.8),(sign*50.3,19,12.7)) for sign in (-1,1)]
    wire_relief=box((7.0,4.2,8.0),(0,-50.0,13.0))
    carrier=cut(carrier,[*channels,*releases,wire_relief])
    pull_tabs=[box((4.0,14,5.0),(sign*49.6,0,13.2)) for sign in (-1,1)]
    bypass_ribs=[box((2.2,12,5.5),(sign*47.7,19,13.0)) for sign in (-1,1)]
    return union([carrier,*pull_tabs,*bypass_ribs])


def split_stencil(goal,clean=False):
    carrier=insert_carrier()
    panels=split_panels(goal,clean)
    return carrier,panels,tm.util.concatenate([carrier,*panels])


def plate_and_routing():
    keyholes=[]
    for x in (-37,37):
        keyholes.extend([
            cylinder(4.5,0,7,x,29),cylinder(4.5,0,3.4,x,39),
            box((9,10,3.4),(x,34,1.7)),
            box((4.5,10,7),(x,34,3.5)),cylinder(2.25,0,7,x,39)])
    rear=union([rounded_plate(1,5),band(54.5,61.6,4.95,8),
                *[cylinder(3.2,4.95,8,x,0) for x in (-27,27)]])
    rear=cut(rear,[band(57.65,60.35,5,9),
         band(51.75,54.25,2.8,5.02),
         box((47,24,10),(0,0,4.99)),box((62,28.4,8),(0,0,-.75)),
         *[cylinder(.81,2.9,8.2,x,0) for x in (-27,27)],
         *keyholes,
         box((4.25,50,7.1),(0,-47,1.55)),box((4.25,29,9),(0,-19,3)),
         *[box((1.8,3,7),(x,-19,3)) for x in (-3.1,3.1)],
         box((8,3,3.4),(0,-19,.4))])
    # The bottom lip holds the acrylic. These two small bores let the wires
    # turn inside the sleeve without crossing the acrylic or its glue seam.
    rear = cut(rear, [cylinder(.63,2.8,9,x,-56.6) for x in (-.62,.62)])
    # Keep the previous LED mounts and the room-side deck. Replace the upper
    # round skirt with a shallow square tray with rear-facing slide tracks.
    old_front=cut(load('front-body-usb'),[box((135,135,4),(0,0,101)),
                  cut(cylinder(66,105,109),[box((38,38,8),(0,0,107))]),
                  box((135,135,12),(0,0,113))])
    tray=cut(rounded_plate(104.9,112.55),[box((110,123.8,8.4),(0,0,108.7))])
    front=union([old_front,rounded_plate(103,105),tray,band(55.2,61.6,100,103.03)])
    slot=[(-3.08,109.75),(-1.36,113.1),(1.36,113.1),(3.08,109.75)]
    front=cut(front,[band(57.65,60.35,99.9,103),
                    box((32.6,32.6,4),(0,0,103)),
                    *[cylinder(.66,99,106,x,-56.6) for x in (-.62,.62)],
                    *[track(x,slot,TRACK_BOTTOM,66) for x in TRACK_X],
                    *[box((11,5,1.8),(x,y,108.7)) for x in (-21,0,21) for y in (-64,64)],
                    box((18,5,2.5),(0,-64.4,112.6))])
    return rear,front


def exchange_frame(front):
    # The stepped seat carries the removable LED deck above the cartridge opening.
    aperture = union([box((110,110,35),(0,0,105)),box((114,114,20),(0,0,114))])
    frame = cut(front,[aperture])
    envelope = union([box((109.4,109.4,18),(0,0,103)),box((113.4,113.4,8.6),(0,0,108.3))])
    deck = tm.boolean.intersection([front,envelope],engine='manifold')
    deck = union([deck,*[box((4,4,7.6),(x,y,108.7))
                         for x in (-50,50) for y in (-50,50)]])
    deck=cut(deck,[box((6,7,15),(0,-57,107))])
    return frame,deck


def stencil(goal,clean=False):
    panels = [face_panel(goal,i,clean) for i in range(4)]
    grips=[track(0,[(sign*x,z) for x,z in [(52.4,10),(52.4,17),(47.8,17),(47.8,14.4)]],-7,7)
           for sign in (-1,1)]
    sockets=[box((1.28,7.3,3.8),(sign*52.27,19,14.1)) for sign in (-1,1)]
    return cut(union(panels+grips),[box((4.8,7,5),(0,-53,2.5)),*sockets])


def snap_fingers():
    # The two sloping faces deflect each cantilever inward on entry and withdrawal.
    profile=[(48.7,4.7),(51.65,4.7),(51.65,12.6),(52.62,13.8),
             (52.62,14.35),(51.6,15.65),(50.35,15.65),(50.35,6.6)]
    return [track(0,[(sign*x,z) for x,z in profile],15.7,22.3) for sign in (-1,1)]




def square_art(key, source):
    original=shape(json.loads(source.read_text()))
    def disk(x,y,r):
        return Point(x,y).buffer(r,quad_segs=48)
    if key=='crescent-star':
        moon=disk(-20,85,190).difference(disk(35,126,163))
        angles=np.pi/2+np.arange(10)*np.pi/5
        radii=np.tile([57,28],5)
        star=Polygon(np.column_stack((-107+radii*np.cos(angles),100+radii*np.sin(angles))))
        # Let the star grow from the inner lunar arc with a broad shared edge.
        return unary_union([moon,star,rectangle(-44,-62,44,43)])
    if key=='mosque':
        plinth=unary_union([rectangle(-185,-60,185,-32),rectangle(-161,-70,161,-55),
                            rectangle(-111,-80,111,-65)])
        return original.union(plinth)
    if key=='mihrab':
        def arch(x,bottom,half,spring,top):
            t=np.linspace(0,1,36)
            flank=np.column_stack((x+half*(1-t*t),spring+(top-spring)*(2*t-t*t)))
            return Polygon([(x-half,bottom),(x+half,bottom),*flank,
                            *[(2*x-a,b) for a,b in flank[-2::-1]]])
        portal=arch(0,-112,156,84,245).difference(arch(0,-94,140,79,224))
        pavilion=arch(0,-106,61,55,108)
        crescent=disk(0,121,18).difference(disk(8,128,16))
        forms=[portal,pavilion,crescent,rectangle(-156,-113,156,-96)]
        for side in (-1,1):
            x=side*101
            forms.append(rectangle(x-6,-99,x+6,-69))
            t=np.linspace(0,1,42)
            width=21*np.sin(np.pi*t)**.92*(1.48-.92*t)
            leaf=np.column_stack((x+width,-78+158*t))
            forms.append(Polygon([*leaf,*[(2*x-a,b) for a,b in leaf[-2:0:-1]]]))
        return unary_union(forms).difference(unary_union(
            [arch(x,-79,10,-28,-9) for x in (-37,0,37)]))
    return original


def targets():
    source = ROOT/'outputs/hilal-tube-inserts'
    yield 'hilal','Мечеть в полумесяце',ROOT/'outputs/hilal-v2-print/target.geojson'
    for variant in json.loads((source/'manifest.json').read_text(encoding='utf8')):
        yield variant['id'],variant['title'],source/variant['id']/'target.geojson'

    for key,title in [('haram','Аль-Харам'),('reflection','Отражение'),('fanous-night','Ночь фанусов'),
                      ('dome','Купол изнутри'),('lace-hilal','Кружевной хилал')]:
        yield key,title,Path(__file__).parent/'designs'/(key+'.geojson')


def main():
    for folder in (WEB, OUT/'assembly',OUT/'print'):
        folder.mkdir(parents=True,exist_ok=True)
    goal=shape(json.loads((ROOT/'outputs/hilal-v2-print/target.geojson').read_text()))
    goal=affinity.scale(goal,SCALE,SCALE,origin=(0,0))
    carrier,insert_panels,insert=split_stencil(goal)
    rear,front=plate_and_routing()
    front,deck=exchange_frame(front)
    buy={name:load(name) for name in ('led-board','plate','board','resistor','resistor-leads','board-links')}
    buy['acrylic']=tm.util.concatenate([box((119.8,2,97.8),(0,sign*59,54))
        for sign in (-1,1)]+[box((2,115.8,97.8),(sign*59,0,54)) for sign in (-1,1)])
    buy['cable']=path([(0,-270,2.9),(0,-31,2.9),(0,-23,5.1),(0,-13,6.8)],1.7)
    for i,sign in enumerate((-1,1)):
        x=sign*.62
        buy[f'usb-{i}']=path([(x,-13,6.8),(x*4,-10,9.8),(12.7-2.54*i,-5.08,9.8),
                              (12.7-2.54*i,-5.08,8.5)],.4)
        buy[f'wire-{i}']=path([(sign*12.7,0,8.85),(sign*12.7,-15,12+2*i),
            (x,-48,12+2*i),(x,-50,2.95),(x,-56.6,2.95),(x,-56.6,9),
            (0,-57.73+i*.48,13),(0,-57.73+i*.48,96),
            (x,-56.6,99),(x,-56.6,107.8+2*i),(sign*12.4,0,108+2*i),
            (sign*12.4,0,100.65),(sign*8,0,100.65)],.22)
    # Access to the under-panel wire turn is provided by a rear-open recess.
    rear=cut(rear,[box((6,12,3.2),(0,-53,2.6))])
    rigid_base=rear
    fingers=snap_fingers()
    rear=union([rear,*fingers])
    cover = square_cover()
    parts={'wall-base':rear,'front-square':front,'led-deck':deck,
           'service-panel':load('service-panel'),'square-cover':cover,**gold_parts()}
    for name,mesh in parts.items():
        if name.startswith('gold-'):
            assert abs(tm.boolean.intersection([cover,mesh],engine='manifold').volume)<.001,name
    for lift in (0,10,40,80,125):
        into_receiver = tm.boolean.intersection([front,shifted(cover,(0,lift,0))],engine='manifold')
        assert abs(into_receiver.volume)<.001, ('cover slide',lift,into_receiver.volume)
    assert tm.boolean.intersection([front,shifted(cover,(0,0,1))],engine='manifold').volume>1
    assert tm.boolean.intersection([front,shifted(cover,(0,-.6,0))],engine='manifold').volume>.01
    for rise in (0,1,3,10,45,100):
        assert abs(tm.boolean.intersection([front,shifted(deck,(0,0,rise))],engine='manifold').volume)<.001
    assert abs(tm.boolean.intersection([cover,deck],engine='manifold').volume)<.001
    insert_display={'insert-carrier':carrier,**{
        'insert-panel-'+side:panel for side,panel in
        zip(('front','right','back','left'),insert_panels)}}
    all_parts={**parts,**buy,**insert_display}
    applied={}
    for name,mesh in parts.items():
        mesh=mesh.copy()
        if name == 'service-panel':
            mesh=tm.load_mesh(ROUND/'print'/(name+'.stl'))
        if name == 'square-cover':
            mesh.apply_transform(tm.transformations.rotation_matrix(np.pi,[1,0,0]))
        mesh=shifted(mesh,(0,0,-mesh.bounds[0,2]))
        dest=OUT/'print'/(name+'.stl')
        mesh.export(dest)
        checked=tm.load_mesh(dest)
        assert checked.is_volume and checked.body_count == 1, (name,checked.body_count)
    carrier_print=shifted(carrier,(0,0,-carrier.bounds[0,2]))
    carrier_file=OUT/'print'/'insert-carrier.stl'
    carrier_print.export(carrier_file)
    checked=tm.load_mesh(carrier_file)
    assert checked.is_volume and checked.body_count == 1
    for name,mesh in all_parts.items():
        mesh.export(OUT/'assembly'/(name+'.stl'))
        applied[name] = [base64.b64encode(a.tobytes()).decode('ascii') for a in
                         (mesh.vertices.astype('<f4'),mesh.faces.astype('<u4'))]
    write_module(WEB/'geometry.js',applied)
    (OUT/'assembly.json').write_text(json.dumps({'files':list(all_parts)},indent=2))
    (OUT/'target.geojson').write_text(json.dumps(goal.__geo_interface__))
    catalog = []
    extra = []
    for key,title,source in targets():
        goal=square_art(key,source)
        if source.parent.name!='designs':
            goal=affinity.scale(goal,SCALE,SCALE,origin=(0,0))
        folder=OUT/'variants'/key
        folder.mkdir(parents=True,exist_ok=True)
        (folder/'target.geojson').write_text(json.dumps(goal.__geo_interface__))
        variant_carrier,panels,mask=split_stencil(goal,source.parent.name=='designs')
        assert variant_carrier.is_volume and variant_carrier.body_count==1,key
        normals=((1,0,0),(0,1,0),(-1,0,0),(0,-1,0))
        for panel,normal in zip(panels,normals):
            overlap=tm.boolean.intersection([variant_carrier,panel],engine='manifold',check_volume=False)
            assert abs(overlap.volume)<.001,(key,'carrier overlap',overlap.volume)
            held=tm.boolean.intersection(
                [variant_carrier,shifted(panel,tuple(.55*x for x in normal))],
                engine='manifold',check_volume=False)
            assert held.volume>.05,(key,'uncaptive panel')
            for rise in (1,3,7):
                moving=shifted(panel,(0,0,rise))
                overlap=tm.boolean.intersection(
                    [variant_carrier,moving],engine='manifold',check_volume=False)
                assert abs(overlap.volume)<.001,(key,'blocked insertion',rise,overlap.volume)
        mask.export(folder/'assembly.stl')
        panel_files=[]
        for side,panel in zip(('front','right','back','left'),panels):
            normal=np.array([[1,0,0],[0,1,0],[-1,0,0],[0,-1,0]])[len(panel_files)]
            rotation=tm.geometry.align_vectors(normal,[0,0,-1])
            printable=panel.copy()
            printable.apply_transform(rotation)
            printable=shifted(printable,(0,0,-printable.bounds[0,2]))
            path_stl=folder/f'{key}-panel-{side}.stl'
            printable.export(path_stl)
            loaded=tm.load_mesh(path_stl)
            assert loaded.is_volume and abs(loaded.bounds[0,2])<1e-5,(key,side,loaded.body_count)
            # The panel is delivered face-down and must stay a thin flat print.
            assert loaded.extents[2] < 5 and max(loaded.extents[:2]) > 80,(key,side,loaded.extents)
            panel_files.append(path_stl)
        assert abs(mask.bounds[:,:2]).max()<55
        for fixed in [rear,front,deck,buy['acrylic'],buy['wire-0'],buy['wire-1']]:
            overlap=tm.boolean.intersection([mask,fixed],engine='manifold',check_volume=False)
            assert abs(overlap.volume)<.002,(key,overlap.volume)
        # After unplugging and moving the LED deck, the cartridge pulls straight out.
        # Forward supply leads park on the rim; the rear lead crossing lies below the foot.
        for lift in (1,3,10,40,80,110):
            moving=shifted(mask,(0,0,lift))
            for fixed in (rigid_base,front,buy['acrylic']):
                assert abs(tm.boolean.intersection([moving,fixed],engine='manifold').volume)<.002,(key,lift)
        for sign,finger in zip((-1,1),fingers):
            at_ramp=shifted(mask,(0,0,4))
            assert tm.boolean.intersection([at_ramp,finger],engine='manifold').volume>.1,key
            # At the hook height the flexure needs less than 0.8 mm radial travel.
            assert abs(tm.boolean.intersection([at_ramp,shifted(finger,(-sign*.8,0,0))],engine='manifold').volume)<.002,key
        prefix='' if key=='hilal' else key+'-'
        if key!='hilal':
            extra.extend(panel_files)
        with ZipFile(WEB/(key+'-insert.zip'),'w',ZIP_DEFLATED) as one:
            one.write(carrier_file,'print/insert-carrier.stl')
            for panel_file in panel_files:
                one.write(panel_file,'print/'+panel_file.name)
        panel_arrays={side:[base64.b64encode(a.tobytes()).decode('ascii') for a in
                            (panel.vertices.astype('<f4'),panel.faces.astype('<u4'))]
                      for side,panel in zip(('front','right','back','left'),panels)}
        mesh_file=key+'-mesh.js'
        write_module(WEB/mesh_file,panel_arrays)
        x0,y0,x1,y1=goal.bounds
        catalog.append(dict(id=key,title=title,prefix=prefix,mesh=mesh_file,
            span=max(880,round(max(2*abs(x0),2*abs(x1),y1-y0)+100)),
            centerY=130 if key=='hilal' else round((y0+y1)/2),
            width=round((x1-x0)/10),height=round((y1-y0)/10)))
    (WEB/'inserts.json').write_text(json.dumps(catalog,ensure_ascii=False,indent=2),encoding='utf8')
    # Optional face-up print: change filament after the 1.2 mm ivory field.
    field=rounded_plate(0,1.2,63.4)
    grooves=[shifted(tm.creation.extrude_polygon(g,1,engine='earcut'),(0,0,.8))
             for g in get_parts(tile_lines())]
    highlights=[shifted(tm.creation.extrude_polygon(g,1.1,engine='earcut'),(0,0,.7))
                for g in gold_shapes().values()]
    applique=union([cut(field,grooves),*highlights])
    applique_file=OUT/'print'/'quick-decor.stl'
    applique.export(applique_file)
    checked=tm.load_mesh(applique_file)
    assert checked.is_volume and checked.body_count==1 and abs(checked.bounds[0,2])<1e-5
    coupon_files=[]
    coupon_jobs=[
        ('clip-base',rear,box((16,18,18),(50,19,8)),None),
        ('clip-insert',insert_panels[0],box((16,18,18),(50,19,8)),
         tm.geometry.align_vectors([1,0,0],[0,0,-1])),
        ('rail-carrier',carrier,box((12,14,12),(50,34,13)),None),
        ('rail-panel',insert_panels[0],box((12,14,12),(50,34,13)),
         tm.geometry.align_vectors([1,0,0],[0,0,-1]))]
    for name,part,coupon_box,rotation in coupon_jobs:
        sample=tm.boolean.intersection([part,coupon_box],engine='manifold')
        if rotation is not None:
            sample.apply_transform(rotation)
        sample=shifted(sample,-sample.bounds[0])
        dest=OUT/'print'/(name+'.stl')
        sample.export(dest)
        checked=tm.load_mesh(dest)
        assert checked.is_volume and checked.body_count==1
        coupon_files.append(dest)
    with ZipFile(WEB/'snap-test.zip','w',ZIP_DEFLATED) as test:
        for dest in coupon_files:
            test.write(dest,dest.name)
    with ZipFile(WEB/'hilal-usb-square.zip','w',ZIP_DEFLATED) as kit:
        for name in parts:
            if name == 'optical-insert':
                continue
            kit.write(OUT/'print'/(name+'.stl'),'print/'+name+'.stl')
        for dest in coupon_files:
            kit.write(dest,'fit-test/'+dest.name)
        kit.write(applique_file,'optional/quick-decor.stl')
        kit.write(WEB/'assembly.txt','assembly.txt')
        kit.write(ROOT/'dist/tube-usb/drill.svg','drill.svg')
    print('Built split flat-print cartridges for',len(catalog),'designs; silhouette bounds',goal.bounds)


if __name__ == '__main__':
    main()
