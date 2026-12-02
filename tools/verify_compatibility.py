"""Exercise frozen installer, signed updates, native restart and restore on game copies."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

from auto_update import atomic_json, read_json, stage_update, state_for
from pck import Pack
from release_data import PATCH_DATA, digest
from steam_game import APP_ID
from update_security import verify_feed

ROOT = Path(__file__).resolve().parents[1]
FLAGS = ['--headless', '--rendering-method', 'gl_compatibility', '--audio-driver', 'Dummy']


def run(command, directory, label):
    result = subprocess.run([str(x) for x in command], cwd=directory, capture_output=True, timeout=120)
    output = (result.stdout + result.stderr).decode('utf-8', errors='replace')
    (directory / f'{label}.log').write_text(output, encoding='utf-8')
    if result.returncode:
        raise RuntimeError(f'{label} failed ({result.returncode}): {output[-3000:]}')
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game-dir', type=Path, required=True)
    parser.add_argument('--release', type=Path, required=True, help='Local signed build containing installer and ZIPs')
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/compatibility-validation.json')
    args = parser.parse_args()
    game, release, runtime = args.game_dir.resolve(), args.release.resolve(), args.runtime.resolve()
    manifest = read_json(PATCH_DATA / 'manifest.json')
    # Only use an original matching the package; never mistake an installed patch
    # or an older game's backup for the current baseline.
    baseline = next((game / name for name in ('volleyball.pck', 'volleyball.pck.ja-backup')
                     if (game / name).is_file() and digest(game / name) == manifest['original_pck_sha256']), None)
    if baseline is None:
        raise ValueError('A verified original matching the patch is required')
    installed_before = {name: digest(game / name) for name in ('volleyball.exe', 'volleyball.pck', 'volleyball.pck.ja-backup')
                        if (game / name).is_file()}
    raw = (release / 'update.json').read_bytes()
    feed = verify_feed(raw)
    workspace = ROOT / 'work/compatibility-validation'
    workspace.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix='run-', dir=workspace))
    exe = (game / 'volleyball.exe').read_bytes()
    key = exe[manifest['key_offset']:manifest['key_offset'] + 32]
    pack = Pack(baseline.read_bytes(), key)
    del pack.entries['project.binary']
    settings = (ROOT / 'work/recovered/project.godot').read_text(encoding='utf-8')
    settings = re.sub(r'run/main_scene=.*', 'run/main_scene="res://compatibility_probe.tscn"\n'
                      'config/use_custom_user_dir=true\nconfig/custom_user_dir="JVJA_Compatibility_Validation"', settings, count=1)
    guide = json.loads(pack.read('game/ui/how_to_text.json'))
    guide['categories'][0]['name'] = 'New English guide (compatibility probe)'
    guide_bytes = json.dumps(guide, ensure_ascii=False).encode()
    scene = ('[gd_scene load_steps=2 format=3]\n'
             '[ext_resource type="Script" path="res://compatibility_probe.gd" id="1"]\n'
             '[node name="CompatibilityProbe" type="Control"]\nscript = ExtResource("1")\n')
    unknown = folder / 'unknown.pck'
    pack.write_patched(unknown, {'project.godot': settings.encode(),
                               'compatibility_probe.gd': (ROOT / 'tests/compatibility_probe.gd').read_bytes(),
                               'compatibility_probe.tscn': scene.encode(),
                               'game/ui/how_to_text.json': guide_bytes})
    unknown_hash = digest(unknown)

    def copy_game(name, original):
        target = folder / name
        target.mkdir()
        for file in ('volleyball.exe', 'steam_api64.dll'):
            shutil.copyfile(game / file, target / file)
        shutil.copyfile(original, target / 'volleyball.pck')
        (target / 'steam_appid.txt').write_text(APP_ID)
        return target

    def verify_patch(target):
        receipt = read_json(target / 'volleyball-ja-receipt.json')
        assert receipt['mode'] == 'compatible'
        assert receipt['skipped_files'] == ['game/ui/how_to_text.json']
        assert receipt['original_sha256'] == unknown_hash
        assert digest(target / 'volleyball.pck.ja-backup') == unknown_hash
        assert receipt['patched_sha256'] == digest(target / 'volleyball.pck')
        assert Pack((target / 'volleyball.pck').read_bytes(), key).read('game/ui/how_to_text.json') == guide_bytes
        return receipt

    installer = release / 'JustVolleyballJA.exe'
    manual = copy_game('manual', unknown)
    run([installer, '--install', '--game-dir', manual], manual, 'install')
    manual_receipt = verify_patch(manual)
    output = run([manual / 'volleyball.exe', *FLAGS], manual, 'probe')
    manual_probe = read_json(manual / 'compatibility-probe.json')
    assert manual_probe['passed'] and 'ERROR:' not in output
    run([installer, '--restore', '--game-dir', manual], manual, 'restore')
    assert digest(manual / 'volleyball.pck') == unknown_hash

    automatic = copy_game('automatic', baseline)
    run([installer, '--install', '--auto-update', '--game-dir', automatic], automatic, 'install')
    shutil.copyfile(unknown, automatic / 'volleyball.pck')
    # Change an owned runtime's digest to exercise actual DLL/EXE replacement too.
    installed_updater = automatic / '.jvja/updater.exe'
    with installed_updater.open('ab') as stream:
        stream.write(b'JVJA previous runtime test marker')
    state = state_for(automatic)
    state['runtime_files']['updater.exe'] = digest(installed_updater)
    atomic_json(automatic / '.jvja/state.json', state)

    def fetch(url, limit, expected_size):
        data = (release / url.rsplit('/', 1)[-1]).read_bytes()
        assert len(data) == expected_size and len(data) <= limit
        return data

    stage = stage_update(automatic, raw, fetch)
    assert read_json(stage / 'plan.json')['compatible']
    before_shutdown_hash = digest(automatic / 'volleyball.pck')
    assert before_shutdown_hash == unknown_hash
    command = subprocess.list2cmdline([str(automatic / 'volleyball.exe'), *FLAGS])
    # Impossible Windows PID: the helper exercises its real process-wait API,
    # then launches the actual new engine and restarts through UAL/ASI.
    run([runtime / 'updater.exe', '--helper', '--game-dir', automatic, '--stage', stage,
         '--parent', '2147483647', '--restart-command', command], automatic, 'helper')
    deadline = time.monotonic() + 30
    while not (automatic / 'compatibility-probe.json').exists() and time.monotonic() < deadline:
        time.sleep(.2)
    automatic_probe = read_json(automatic / 'compatibility-probe.json')
    assert automatic_probe['passed']
    automatic_receipt = verify_patch(automatic)
    assert all(digest(automatic / relative) == feed['runtime']['files'][name] for name, relative in {
        'updater.exe': '.jvja/updater.exe', 'JVJA.asi': 'JVJA.asi', 'winmm.dll': 'winmm.dll',
        'UAL-LICENSE.txt': '.jvja/UAL-LICENSE.txt'}.items())
    assert stage_update(automatic, raw, lambda *args: (_ for _ in ()).throw(AssertionError('download loop'))) is None
    events = [json.loads(line) for line in (automatic / '.jvja/update.log').read_text(encoding='utf-8').splitlines()]
    assert any(row['event'] == 'game-restarted' for row in events)
    assert any(row['event'] == 'update-applied' and row['mode'] == 'compatible' for row in events)
    assert not (automatic / '.jvja/transaction.json').exists()
    # Wait for the short probe to finish before asking the installer to restore.
    time.sleep(1)
    run([installer, '--restore', '--game-dir', automatic], automatic, 'restore')
    assert digest(automatic / 'volleyball.pck') == unknown_hash
    assert all(digest(game / name) == value for name, value in installed_before.items())
    report = {'passed': True, 'simulated_unknown_build': True, 'workspace': str(folder),
              'installer_sha256': digest(installer), 'runtime_versions': feed['versions'],
              'manual': {'probe': manual_probe, 'receipt': manual_receipt, 'restored': True},
              'automatic': {'probe': automatic_probe, 'receipt': automatic_receipt, 'events': events,
                            'preflight_did_not_change_pck': True, 'runtime_hashes_verified': True,
                            'repeat_update_skipped': True, 'restored': True},
              'installed_game_unchanged': True}
    atomic_json(args.output.resolve(), report)
    print(json.dumps({'passed': True, 'applied': len(manual_receipt['applied_files']),
                      'skipped': manual_receipt['skipped_files'], 'output': str(args.output)}, ensure_ascii=True))


if __name__ == '__main__':
    main()
