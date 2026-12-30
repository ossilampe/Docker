"""Erzeugt einmalig den Schlüssel für Update-Pakete: python werkzeuge/schluessel.py ORDNER

Der geheime Schlüssel bleibt im ORDNER außerhalb des Projekts, der öffentliche kommt in update_schluessel.txt.
"""
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization as s
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

target = Path(sys.argv[1]) / "update-geheim.pem"
if target.exists():
    sys.exit(f"{target} gibt es schon. Ein neuer Schlüssel würde alle bisherigen Installationen aussperren.")
key = Ed25519PrivateKey.generate()
target.parent.mkdir(parents=True, exist_ok=True)
target.write_bytes(key.private_bytes(s.Encoding.PEM, s.PrivateFormat.PKCS8, s.NoEncryption()))
public = key.public_key().public_bytes(s.Encoding.Raw, s.PublicFormat.Raw).hex()
(Path(__file__).parent.parent / "update_schluessel.txt").write_text(public + "\n", encoding="ascii")
print("Fertig. Den geheimen Schlüssel sichern und niemals weitergeben:", target)
