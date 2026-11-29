from pathlib import Path
import base64,json,zipfile
import numpy as np
from build import OUT,tm,cut,cyl,box
from PIL import Image
root=Path(__file__).resolve().parents[2]
g={}
for f in (OUT/'assembly').glob('*.stl'):
    m=tm.load_mesh(f)
    g[f.stem]=[base64.b64encode(a.tobytes()).decode() for a in (m.vertices.astype('<f4'),m.faces.astype('<u4'))]
(OUT/'geometry.js').write_text('export default '+json.dumps(g,separators=(',',':')),encoding='utf-8')
coupon=cut(cyl(8,0,10),cyl(5.9,-1,11),box([1.2,9,12],[0,6,5]))
coupon.export(OUT/'fit-11.8.stl')
with zipfile.ZipFile(OUT/'hilal-reflector-test.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
    for f in [*(OUT/'print').glob('*.stl'),OUT/'fit-11.8.stl',OUT/'assembly-guide.txt']:
        z.write(f,f.relative_to(OUT))
