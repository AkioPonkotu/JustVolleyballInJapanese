"""Maintainer signing key: DPAPI protected locally, Actions secret in CI. Never print it."""
import base64
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

ROOT = Path(__file__).resolve().parents[1]
KEY_FILE = ROOT / '.local/update-signing.dpapi'


class Blob(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('data', ctypes.POINTER(ctypes.c_ubyte))]


def protect(data, decrypt=False):
    buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source, result = Blob(len(data), buffer), Blob()
    if decrypt:
        ok = ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result))
    else:
        ok = ctypes.windll.crypt32.CryptProtectData(ctypes.byref(source), 'JVJA release signing', None, None, None, 1, ctypes.byref(result))
    if not ok:
        raise ctypes.WinError()
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        ctypes.windll.kernel32.LocalFree(result.data)


def private_key():
    if os.environ.get('JVJA_SIGNING_KEY'):
        raw = base64.b64decode(os.environ['JVJA_SIGNING_KEY'], validate=True)
    else:
        raw = protect(KEY_FILE.read_bytes(), decrypt=True)
    return Ed25519PrivateKey.from_private_bytes(raw)


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--initialize', action='store_true')
    p.add_argument('--configure-github', action='store_true')
    args = p.parse_args()
    if args.initialize:
        if KEY_FILE.exists():
            raise ValueError('Signing key already exists')
        key = Ed25519PrivateKey.generate()
        KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
        KEY_FILE.write_bytes(protect(key.private_bytes_raw()))
        public = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
        (ROOT / 'tools/update_trust.py').write_text(
            '"""Release verification key. Private key is never distributed."""\nPUBLIC_KEY = ' + repr(public) + '\n', encoding='utf-8')
        print('Created DPAPI protected signing key and public verification key.')
    if args.configure_github:
        subprocess.run(['gh', 'secret', 'set', 'JVJA_SIGNING_KEY', '--repo',
                        'AkioPonkotu/JustVolleyballInJapanese'],
                       input=base64.b64encode(private_key().private_bytes_raw()), check=True)
        print('Configured Actions signing secret.')
