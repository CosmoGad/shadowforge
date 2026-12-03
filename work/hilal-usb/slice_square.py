"""Slice the delivered STL archive using a supplied PrusaSlicer CLI executable."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from square import OUT, WEB


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('slicer', type=Path)
    exe = parser.parse_args().slicer.resolve()
    archive = WEB / 'hilal-usb-square.zip'
    with TemporaryDirectory() as temp, ZipFile(archive) as kit:
        folder = Path(temp)
        parts = [name for name in kit.namelist() if name.endswith('.stl')]
        for name in parts:
            kit.extract(name, folder)

        def slice_part(name):
            stl = folder / name
            gcode = stl.with_suffix('.gcode')
            flat_insert = stl.stem == 'insert-carrier' or '-panel-' in stl.stem or stl.stem.startswith('rail-')
            supported = not (flat_insert or stl.stem.startswith('gold-') or
                             stl.stem in {'service-panel','square-cover','quick-decor'})
            flags = ['--support-material','--support-material-auto','--support-material-threshold','45',
                     '--support-material-contact-distance','0.2','--brim-width','3'] if supported else []
            subprocess.run([str(exe),'--threads','2','--export-gcode','--nozzle-diameter','0.4',
                 '--layer-height','0.2','--first-layer-height','0.2','--filament-diameter','1.75',
                 '--perimeter-generator','arachne',*flags,'--output',str(gcode),str(stl)],
                 capture_output=True,check=True)
            data = gcode.read_text(encoding='utf8',errors='replace')
            layers = data.count(';LAYER_CHANGE')
            if layers < 5 or ';TYPE:External perimeter' not in data:
                raise ValueError(f'Empty toolpath for {name}')
            return dict(file=name,sha256=hashlib.sha256(stl.read_bytes()).hexdigest(),
                        layers=layers,supportGenerated=';TYPE:Support material' in data)
        with ThreadPoolExecutor(max_workers=3) as pool:
            result = list(pool.map(slice_part,parts))
    (OUT/'slicing-check.json').write_text(json.dumps(result,indent=2))
    print(f'Sliced {len(result)} parts successfully.')


if __name__=='__main__':
    main()
