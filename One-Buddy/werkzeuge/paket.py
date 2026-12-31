"""Baut ein signiertes Update-Paket: python werkzeuge/paket.py GEHEIMER_SCHLUESSEL ZIELDATEI"""
import io
import json
import sys
import zipfile
from pathlib import Path

from cryptography.hazmat.primitives.serialization import load_pem_private_key

sys.path.insert(0, str(Path(__file__).parent.parent))
import starter  # noqa: E402


def build(key, home=starter.HOME, version=None, base=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("info.json", json.dumps({"version": version or starter.image_version(), "base": base or starter.base()}))
        for p in sorted((Path(home) / "app").rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                z.write(p, p.relative_to(home).as_posix())
    return starter.MARK + key.sign(starter.MARK + buf.getvalue()) + buf.getvalue()


if __name__ == "__main__":
    data = build(load_pem_private_key(Path(sys.argv[1]).read_bytes(), None))
    info = starter.open_package(data)[0]  # passt der Schlüssel zum Projekt?
    Path(sys.argv[2]).write_bytes(data)
    print(f"Paket {info['version']}: {len(data)} Byte")
