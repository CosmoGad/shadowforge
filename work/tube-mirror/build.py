"""Mechanical prototype for the USB mirror lamp. Assembly axes are millimetres, wall z=0."""
from pathlib import Path
import base64
import json
import shutil
import sys
from zipfile import ZipFile, ZIP_DEFLATED
import numpy as np
import trimesh as tm

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'work'))
from packed_geometry import write_module
sys.path.insert(0, str(ROOT / "work/hilal-v2"))
from front import box, cylinder, ring, cut, union, COVER_XY, PEG_XY

OLD = ROOT / "outputs/hilal-tube-usb-rear"
OUT = ROOT / "outputs/tube-mirror"
WEB = ROOT / "dist/tube-mirror"
RADIUS = 37.
S, V, VERTEX = 25., 100., 82.
MID = (S + V) / 2
A = VERTEX - MID
B2 = ((V - S) / 2) ** 2 - A ** 2
MIRROR_FIX = [(25 * np.cos(a), 25 * np.sin(a)) for a in np.deg2rad([90, 210, 330])]
PLATE_FIX = [(-13,-13),(13,13)]
BAFFLE_FIX = [(-13,13),(13,-13)]

def old(name):
    return tm.load_mesh(OLD / "assembly" / (name + ".stl"))

def route(points, radius):
    pieces = []
    for a, b in zip(np.array(points[:-1]), np.array(points[1:])):
        link = tm.creation.cylinder(radius, np.linalg.norm(b-a), sections=16)
        link.apply_transform(tm.geometry.align_vectors([0,0,1], b-a))
        link.apply_translation((a+b)/2)
        pieces.append(link)
    return tm.util.concatenate(pieces)

def solid(profile, segments=128):
    mesh = tm.creation.revolve(profile, sections=segments)
    if mesh.volume < 0:
        mesh.invert()
    return mesh

def mirror(flat=False, bands=24, sectors=128):
    r = np.linspace(0, RADIUS, bands+1)
    z = np.full_like(r, VERTEX) if flat else MID + A * np.sqrt(1 + r*r / B2)
    # The optically active cap faces -Z. The flat test carrier takes a 1 mm
    # first-surface mirror with its reflecting face at z=82; include the
    # bought disc separately in assembly, as it isn't printable plastic.
    face = z + (1 if flat else 0)
    carrier = solid([*zip(r,face),(RADIUS,103),(0,103),(0,face[0])], sectors)
    return cut(carrier, [cylinder(.82,97.5,104,x,y,32) for x,y in MIRROR_FIX])

def printable(mesh, name, flip=False):
    mesh = mesh.copy()
    if flip:
        mesh.apply_transform(tm.transformations.rotation_matrix(np.pi,[1,0,0]))
    mesh.apply_translation([0,0,-mesh.bounds[0,2]])
    # Discard only exact-zero-area islands from coplanar STL face welding.
    mesh = tm.load(tm.util.wrap_as_stream(mesh.export(file_type="stl")), file_type="stl")
    components = sorted(mesh.split(only_watertight=False), key=lambda m: abs(m.volume), reverse=True)
    assert all(abs(m.volume)<1.e-6 for m in components[1:]), name
    mesh = components[0]
    assert mesh.is_volume and abs(mesh.bounds[0,2])<1.e-4, name
    mesh.export(OUT / "print" / (name + ".stl"))

def main():
    for folder in (OUT/"assembly", OUT/"print", WEB):
        folder.mkdir(parents=True,exist_ok=True)
    # Wrap-around deck pads outside the removable rear electronics plate.
    feet = [cylinder(2.8,4.4,20,x,y,64) for x,y in PLATE_FIX+BAFFLE_FIX]
    rear = union([old("rear-mount-usb"), *feet])
    rear = cut(rear,[*[cylinder(.82,13.5,21,x,y,32) for x,y in PLATE_FIX+BAFFLE_FIX],
                    ring(57.9,57.1,5.001,9.2)])
    front = union([cylinder(65,103,105),ring(65,62.4,104,112.8),
                   ring(57.1,55.5,101,103.1),ring(63,60.3,101,103.1),
                   *[cylinder(3.8,104.8,112.8,x,y) for x,y in COVER_XY],
                   *[cylinder(3.,109.5,112.8,x,y) for x,y in PEG_XY]])
    # Four cover dowel bosses are integrated in the outer skirt.
    front = cut(front,[*[cylinder(1.15,102.5,105.5,x,y,40) for x,y in MIRROR_FIX],
                       *[cylinder(.8,109.2,114,x,y) for x,y in COVER_XY],
                       *[cylinder(1.3,109.8,114,x,y) for x,y in PEG_XY]])
    plate = cut(box((32,32,2),(0,0,21)),[
                *[cylinder(1.12,19,23,x,y,48) for x,y in PLATE_FIX+BAFFLE_FIX],
                *[cylinder(1.35,19,23,s*12.4,0,48) for s in [-1,1]]])
    star = cylinder(10,22,24,0,0,64)
    baffle = solid([(11.05,22),(12.25,22),(17.2,47),(16.,47),(11.05,22)])
    # The shade clamps onto the aluminium spreader using two diagonal lugs.
    lugs = []
    for x,y in BAFFLE_FIX:
        foot = box((8.2,5.4,2.4),(15.,0,23.2))
        foot.apply_transform(tm.transformations.rotation_matrix(np.arctan2(y,x),[0,0,1]))
        lugs.append(foot)
    baffle = cut(union([baffle,*lugs]),[
                  *[cylinder(1.15,21.5,25.5,x,y,32) for x,y in BAFFLE_FIX],
                  *[box((5.5,3,3.5),(s*12.4,0,23.35)) for s in [-1,1]]])
    assembly = {"wall-carrier":rear,"front-carrier":front,"mirror-curved":mirror(),
                "mirror-flat":mirror(flat=True),"light-baffle":baffle,"plate-rear":plate,
                "led-board-rear":star,"emitter-rear":cylinder(0.8,24,25,0,0,48)}
    # Model fused flat disc and holder in the viewer. Print just the holder.
    flat_holder = assembly["mirror-flat"]
    assembly["mirror-flat"] = union([flat_holder,cylinder(RADIUS,82,83.01)])
    resistor = old("resistor")
    resistor.apply_translation([0,0,-3.4])
    assembly["resistor-rear"] = resistor
    assembly["resistor-leads-rear"] = tm.util.concatenate([
        route([(s*9.75,0,14.3),(s*15.24,0,14.3),(s*15.24,0,7.1)],.4) for s in [-1,1]])
    assembly["led-wires"] = tm.util.concatenate([
        route([(s*12.7,0,8.9),(s*12.4,3.,12.),(s*12.4,0,19.5),
               (s*12.4,0,24.45),(s*8.,0,24.45)],.26) for s in [-1,1]])
    prints = {n:assembly[n] for n in ("wall-carrier","front-carrier","mirror-curved","light-baffle")}
    prints["mirror-flat-holder"] = flat_holder
    for name, mesh in prints.items():
        printable(mesh,name,flip=name.startswith("mirror"))
    for name in ("service-panel","optical-insert","front-cover-ivory","front-brass-rim"):
        shutil.copy2(OLD/"print"/(name+".stl"),OUT/"print")
    data = {}
    for name, mesh in assembly.items():
        data[name] = [base64.b64encode(arr.tobytes()).decode("ascii") for arr in
                      (mesh.vertices.astype("<f4"),mesh.faces.astype("<u4"))]
    write_module(WEB/"parts.js", data)
    assembly.update({n:old(n) for n in ("service-panel","optical-insert","front-cover-ivory",
                    "front-brass-rim","pmma","board","board-links","cable","usb-0","usb-1")})
    for name, mesh in assembly.items():
        if name != "mirror-curved":
            mesh.export(OUT/"assembly"/(name+".stl"))
    assembly["mirror-curved"] = write_optical_surface()
    checks = []
    pairs = {"wall-carrier":["plate-rear","pmma","optical-insert","service-panel","board"],
             "front-carrier":["mirror-curved","mirror-flat","pmma","optical-insert","front-cover-ivory"],
             "light-baffle":["plate-rear","led-board-rear","optical-insert","resistor-rear"],
             "plate-rear":["resistor-rear","led-board-rear","optical-insert","service-panel"],
             "mirror-curved":["pmma","optical-insert","light-baffle"],"mirror-flat":["pmma","optical-insert"]}
    for name, others in pairs.items():
        for other in others:
            volume = abs(tm.boolean.intersection([assembly[name],assembly[other]],engine="manifold").volume)
            assert volume < .01,(name,other,volume)
            checks.append([name,other,round(volume,6)])
    (OUT/"checks.json").write_text(json.dumps(checks,indent=2))
    print(f"{len(checks)} interface checks passed; {len(assembly)} assembly meshes")
    write_kit()

def write_kit():
    notes = Path(__file__).with_name("assembly.txt")
    with ZipFile(WEB/"kit.zip","w",ZIP_DEFLATED,compresslevel=9) as kit:
        for f in sorted((OUT/"print").glob("*.stl")):
            kit.write(f,"print/"+f.name)
        kit.write(notes, "assembly.txt")

def write_optical_surface():
    # Angular error of each face affects a specular reflection twice.
    # A much finer manufacturing mesh is required than the viewer mesh.
    mesh = mirror(bands=192, sectors=512)
    assert mesh.is_volume
    mesh.export(OUT/"assembly"/"mirror-curved.stl")
    printable(mesh,"mirror-curved",flip=True)
    return mesh

if __name__ == "__main__":
    if sys.argv[1:] == ["--mirror-only"]:
        write_optical_surface()
        write_kit()
    else:
        main()
