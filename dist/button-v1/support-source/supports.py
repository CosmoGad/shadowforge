"""Generate removable, same-material supports in the original print coordinates."""
from pathlib import Path
import json, hashlib, sys
import numpy as np
import trimesh as tm
import manifold3d

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT / 'outputs/hilal-button-v1'
DEST = OUT / 'supports'
DEST.mkdir(exist_ok=True)
PITCH = 0.8
GAP = 0.24
XY_GAP = 0.30
INTERFACE = 0.64

def block(x, y, low, high, width=PITCH+.04):
    mesh = tm.creation.box([width, width, high-low])
    mesh.apply_translation([x, y, (low+high)/2])
    return mesh

def union(meshes):
    return tm.boolean.union(meshes, engine='manifold')

reports = []
for path in sorted((OUT/'print').glob('*.stl')):
    model = tm.load(path, force='mesh')
    lower, upper = model.bounds
    xs = np.arange(np.floor(lower[0]/PITCH)*PITCH, upper[0]+PITCH, PITCH)
    ys = np.arange(np.floor(lower[1]/PITCH)*PITCH, upper[1]+PITCH, PITCH)
    xx, yy = np.meshgrid(xs, ys)
    origins = np.c_[xx.ravel(), yy.ravel(), np.full(xx.size, -1.)]
    locations, rays, faces = model.ray.intersects_location(
        origins, np.tile([0., 0., 1.], (len(origins), 1)), multiple_hits=True)
    order = np.lexsort((locations[:,2], rays))
    previous_top = {}
    pieces = []
    contacts = []
    for hit in order:
        ray = int(rays[hit])
        z = float(locations[hit,2])
        normal = model.face_normals[faces[hit],2]
        if normal > 0:
            previous_top[ray] = z
            continue
        # Down-facing surfaces steeper than 45 degrees from vertical.
        if normal >= -np.sqrt(.5) or z <= GAP:
            continue
        low = previous_top.get(ray, 0.)
        low = low + GAP if low else 0.
        high = z-GAP
        if high-low < .4:
            continue
        x, y = origins[ray,:2]
        ix, iy = ray % len(xs), ray // len(xs)
        contacts.append([float(x),float(y),z,low])
        # Continuous crossed ribs at 2.4 mm pitch and a dense top interface.
        if ix % 3 == 0 or iy % 3 == 0:
            pieces.append(block(x,y,low,high))
        else:
            # Every interface cell has a vertical load path, including narrow motifs.
            pieces.append(block(x,y,low,high,width=.48))
            pieces.append(block(x,y,max(low,high-INTERFACE),high))
        if low == 0:
            pieces.append(block(x,y,0,min(.4,high)))
    support = union(pieces)
    # Conservative clearance envelope, including corners and both vertical faces.
    # XY offsets clear vertical walls. Z offsets provide release above/below ledges.
    for dx,dy,dz in [(x,y,z) for x in [-XY_GAP,0,XY_GAP]
                     for y in [-XY_GAP,0,XY_GAP] for z in [-GAP,0,GAP]]:
        obstacle = model.copy()
        obstacle.apply_translation([dx,dy,dz])
        support = tm.boolean.difference([support,obstacle],engine='manifold')
    # Remove sub-micron Boolean slivers before the STL float32 round trip.
    solid = manifold3d.Manifold(manifold3d.Mesh(
        np.asarray(support.vertices,dtype=np.float32),
        np.asarray(support.faces,dtype=np.uint32))).simplify(.01)
    clean = solid.to_mesh()
    support = tm.Trimesh(clean.vert_properties[:,:3],clean.tri_verts,process=False)
    support.remove_unreferenced_vertices()
    assert support.is_watertight and support.volume > 0
    overlap = tm.boolean.intersection([support,model],engine='manifold')
    assert abs(overlap.volume) < 1e-5
    support.export(DEST/(path.stem+'-supports.stl'))
    assert tm.load(DEST/(path.stem+'-supports.stl')).is_watertight, path.stem
    report = dict(part=path.stem,modelSHA256=hashlib.sha256(path.read_bytes()).hexdigest(),
                  supportGramsPETG=support.volume*.00127,triangles=len(support.faces),
                  watertight=bool(support.is_watertight),overlapMM3=abs(overlap.volume),
                  sampledContactCount=len(contacts),contactPoints=contacts)
    reports.append(report)
    print(path.stem,round(report['supportGramsPETG'],2),'g',flush=True)

result=dict(layerHeightMM=.16,topBottomGapMM=GAP,xyClearanceMM=XY_GAP,
            gridMM=PITCH,ribPitchMM=PITCH*3,interfaceMM=INTERFACE,
            physicalPrintValidated=False,parts=reports)
(DEST/'support-report.json').write_text(json.dumps(result,indent=2))
