"""Encode indexed mesh tables in a self-contained ES module for the web viewer."""
import base64
import gzip
import json


def write_module(path, geometry):
    raw = json.dumps(geometry, separators=(",", ":")).encode("ascii")
    packed = base64.b64encode(gzip.compress(raw, mtime=0)).decode("ascii")
    path.write_text(
        "const bytes = Uint8Array.from(atob('" + packed + "'), c => c.charCodeAt(0));\n"
        "const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));\n"
        "export default await new Response(stream).json();\n", encoding="ascii")
