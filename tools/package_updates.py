"""Build independent loader/engine and translation archives; sign the update feed."""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile

from build_bootstrap import build
from release_data import PATCH_DATA, digest, verified_payloads, verify_snapshot
from update_signing import private_key
from update_security import REPOSITORY, verify_feed

ROOT = Path(__file__).resolve().parents[1]
UAL_URL = 'https://github.com/ThirteenAG/Ultimate-ASI-Loader/releases/download/v10.1.0/Ultimate-ASI-Loader-NoPDB_x64.zip'
UAL_SHA256 = '56481f1141cf093095fe4a5d4099efbb6910d036ae13d130d9295b813d0d5900'


def build_runtime(output, zig=None):
    output.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(UAL_URL, headers={'User-Agent': 'JVJA-build'})
    data = urllib.request.urlopen(request, timeout=60).read()
    if hashlib.sha256(data).hexdigest() != UAL_SHA256:
        raise ValueError('Ultimate ASI Loader archive checksum mismatch')
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        (output / 'winmm.dll').write_bytes(archive.read('dinput8.dll'))
    # Pin the license to the same tag rather than following master.
    license_url = 'https://raw.githubusercontent.com/ThirteenAG/Ultimate-ASI-Loader/v10.1.0/license'
    (output / 'UAL-LICENSE.txt').write_bytes(urllib.request.urlopen(license_url, timeout=30).read())
    build(output, zig)
    workspace = ROOT / 'work/updater-build'
    workspace.mkdir(parents=True, exist_ok=True)
    # Carry dependency licenses inside the updater as well as the installer.
    from package_release import collect_licenses
    shutil.copyfile(PATCH_DATA / 'OFL.txt', workspace / 'OFL.txt')
    shutil.copyfile(PATCH_DATA / 'FONT-NOTICE.txt', workspace / 'FONT-NOTICE.txt')
    collect_licenses(workspace)
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile',
                    '--console', '--hide-console', 'hide-early', '--noupx', '--name', 'updater',
                    '--distpath', str(workspace / 'dist'), '--workpath', str(workspace / 'build'),
                    '--specpath', str(workspace), '--add-data', f'{workspace / "licenses"}:licenses',
                    str(ROOT / 'tools/updater_entry.py')], check=True, cwd=ROOT)
    shutil.copyfile(workspace / 'dist/updater.exe', output / 'updater.exe')
    shutil.copyfile(ROOT / 'packaging/update-versions.json', output / 'versions.json')


def archive_files(target, directory, names):
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(names):
            archive.write(directory / name, name)


def sign_release(output, runtime, tag, sequence=None):
    verify_snapshot()
    output.mkdir(parents=True, exist_ok=True)
    patch_names = ['manifest.json', 'OFL.txt', 'FONT-NOTICE.txt']
    patch_names += [p.relative_to(PATCH_DATA).as_posix() for p in verified_payloads(PATCH_DATA)]
    archive_files(output / 'translation.zip', PATCH_DATA, patch_names)
    runtime_names = ['updater.exe', 'JVJA.asi', 'winmm.dll', 'UAL-LICENSE.txt']
    archive_files(output / 'runtime.zip', runtime, runtime_names)
    versions = json.loads((runtime / 'versions.json').read_text(encoding='utf-8'))
    manifest = json.loads((PATCH_DATA / 'manifest.json').read_text(encoding='utf-8'))
    def component(name):
        path = output / name
        return {'url': f'https://github.com/{REPOSITORY}/releases/download/{tag}/{name}',
                'sha256': digest(path), 'size': path.stat().st_size}
    now = int(time.time())
    patch = component('translation.zip') | {'version': versions['translation'],
            'game_build_id': manifest['game_build_id'], 'exe_sha256': manifest['original_exe_sha256'],
            'pck_sha256': manifest['original_pck_sha256'], 'manifest_sha256': digest(PATCH_DATA / 'manifest.json')}
    feed = {'schema': 1, 'sequence': sequence if sequence is not None else now,
            'issued': now, 'expires': now + 180 * 86400, 'versions': versions,
            'runtime': component('runtime.zip') | {'files': {name: digest(runtime / name) for name in runtime_names}},
            'patches': [patch]}
    payload = json.dumps(feed, sort_keys=True, separators=(',', ':')).encode()
    raw = json.dumps({'payload': base64.b64encode(payload).decode(),
                      'signature': base64.b64encode(private_key().sign(payload)).decode()}, indent=2).encode()
    verify_feed(raw)
    (output / 'update.json').write_bytes(raw)
    return feed


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runtime', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--zig', type=Path)
    p.add_argument('--tag', required=True)
    p.add_argument('--skip-build', action='store_true')
    p.add_argument('--sequence', type=int)
    args = p.parse_args()
    if not args.skip_build:
        build_runtime(args.runtime.resolve(), args.zig.resolve() if args.zig else None)
    sign_release(args.output.resolve(), args.runtime.resolve(), args.tag, args.sequence)
