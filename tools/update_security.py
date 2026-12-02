"""Signed update protocol. Trust is anchored in the embedded Ed25519 public key."""
import base64
import hashlib
import io
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import time
import urllib.request
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from update_trust import PUBLIC_KEY

REPOSITORY = 'AkioPonkotu/JustVolleyballInJapanese'
FEED = f'https://github.com/{REPOSITORY}/releases/latest/download/update.json'
MAX_ARCHIVE = 96 * 1024 * 1024


def download(url, limit, expected_size=None):
    if not url.startswith(f'https://github.com/{REPOSITORY}/releases/'):
        raise ValueError('Update URL is outside the release repository')
    request = urllib.request.Request(url, headers={'User-Agent': 'JustVolleyballJA-Updater/1'})
    with urllib.request.urlopen(request, timeout=12) as response:
        if not response.url.startswith('https://'):
            raise ValueError('Insecure download redirect')
        data = response.read(limit + 1)
    if len(data) > limit or (expected_size is not None and len(data) != expected_size):
        raise ValueError('Update download size mismatch')
    return data


def verify_feed(raw, minimum=0, public_key=PUBLIC_KEY, now=None):
    envelope = json.loads(raw)
    payload = base64.b64decode(envelope['payload'], validate=True)
    signature = base64.b64decode(envelope['signature'], validate=True)
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key)).verify(signature, payload)
    feed = json.loads(payload)
    if feed['schema'] != 1 or type(feed['sequence']) is not int or feed['sequence'] < minimum:
        raise ValueError('Unsupported or replayed update manifest')
    if feed['versions'].get('apply_protocol') != 1:
        raise ValueError('Unsupported update apply protocol')
    current = time.time() if now is None else now
    if feed['expires'] <= current or feed['issued'] > current + 300:
        raise ValueError('Expired or future update manifest')
    if set(feed['runtime']['files']) != {'updater.exe', 'JVJA.asi', 'winmm.dll', 'UAL-LICENSE.txt'}:
        raise ValueError('Invalid runtime file set')
    for component in [feed['runtime'], *feed['patches']]:
        if type(component['size']) is not int or not 0 < component['size'] <= MAX_ARCHIVE:
            raise ValueError('Invalid component size')
        if len(bytes.fromhex(component['sha256'])) != 32:
            raise ValueError('Invalid component digest')
    return feed


def fetch_component(component, fetch=download):
    data = fetch(component['url'], MAX_ARCHIVE, component['size'])
    if hashlib.sha256(data).hexdigest() != component['sha256']:
        raise ValueError('Update archive checksum mismatch')
    return data


def unpack(data, destination):
    """Reject traversal, aliases, symlinks and decompression bombs before writing."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        seen = set()
        total = 0
        for item in archive.infolist():
            name = item.filename
            path = PurePosixPath(name)
            total += item.file_size
            if (not name or item.orig_filename != name or '\\' in item.orig_filename or ':' in name or path.is_absolute()
                    or PureWindowsPath(name).is_reserved()
                    or any(part in ('..', '.') or part.rstrip(' .') != part for part in name.rstrip('/').split('/'))
                    or name.lower() in seen or (item.external_attr >> 16) & 0o170000 == 0o120000
                    or total > 160 * 1024 * 1024 or len(seen) > 2048):
                raise ValueError('Unsafe update archive')
            seen.add(name.lower())
        destination.mkdir(parents=True, exist_ok=True)
        for item in archive.infolist():
            target = destination / item.filename
            if not target.resolve().is_relative_to(destination.resolve()):
                raise ValueError('Archive escapes destination')
            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(item))


def verify_runtime(directory, component):
    actual = {p.relative_to(directory).as_posix() for p in directory.rglob('*') if p.is_file()}
    if actual != set(component['files']):
        raise ValueError('Runtime contents mismatch')
    for name, expected in component['files'].items():
        if hashlib.sha256((directory / name).read_bytes()).hexdigest() != expected:
            raise ValueError('Runtime file checksum mismatch')
