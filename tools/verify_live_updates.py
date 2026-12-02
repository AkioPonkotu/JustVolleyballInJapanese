"""Exercise real signed Releases downloads, engine/DLL exchange and restart in a copy."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from auto_update import manual_action, read_json, state_for, installed_compatible
from patch_game import game_not_running
from pck import Pack, sha256
from release_data import ROOT, PATCH_DATA, digest
from steam_game import APP_ID
from update_security import FEED, download, verify_feed


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--game-dir', type=Path, required=True)
    p.add_argument('--old-runtime', type=Path, required=True)
    a = p.parse_args()
    game_not_running()
    game = Path(tempfile.mkdtemp(prefix='live-update-game-', dir=ROOT / 'work'))
    for name in ('volleyball.exe', 'steam_api64.dll'):
        shutil.copyfile(a.game_dir / name, game / name)
    original = a.game_dir / 'volleyball.pck.ja-backup'
    shutil.copyfile(original if original.exists() else a.game_dir / 'volleyball.pck', game / 'volleyball.pck')
    (game / 'steam_appid.txt').write_text(APP_ID)
    baseline = ROOT / 'work/live-update-baseline'
    shutil.copytree(PATCH_DATA, baseline, dirs_exist_ok=True)
    manifest = read_json(baseline / 'manifest.json')
    item = next(x for x in manifest['files'] if x['path'] == 'jvja/messages.json')
    messages = read_json(baseline / item['payload'])
    source = next(key for key, value in messages[''].items() if value == 'プレイ')
    messages[''][source] = '更新前のプレイ'
    data = json.dumps(messages, ensure_ascii=False).encode()
    (baseline / item['payload']).write_bytes(data)
    item['payload_sha256'] = item['result_sha256'] = sha256(data)
    (baseline / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    manual_action(game, baseline, '--install', True, a.old_runtime.resolve())
    previous = state_for(game)
    feed = verify_feed(download(FEED, 1024 * 1024))
    assert previous['runtime_files'] != feed['runtime']['files'], 'A different runtime is required for the self-update test'
    assert previous['patch_manifest'] != feed['patches'][0]['manifest_sha256']
    command = [str(game / 'volleyball.exe'), '--headless', '--rendering-method', 'gl_compatibility',
               '--audio-driver', 'Dummy', '--quit-after', '120', '--log-file', str(game / 'game.log')]
    first = subprocess.run(command, cwd=game, capture_output=True, timeout=180)
    assert first.returncode == 0, first.stderr
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        lines = (game / '.jvja/update.log').read_text(encoding='utf-8').splitlines()
        events = [json.loads(line) for line in lines]
        if any(e['event'] == 'game-restarted' for e in events):
            break
        if any(e['event'] == 'helper-failed' for e in events):
            raise RuntimeError('Helper failed: ' + json.dumps(events[-3:]))
        time.sleep(1)
    else:
        raise TimeoutError('Automatic update/restart did not complete')
    # Wait for the restarted --quit-after game; the helper is deliberately separate
    # from the first process, which has already exited before any file was changed.
    while time.monotonic() < deadline:
        result = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq volleyball.exe', '/FO', 'CSV', '/NH'], capture_output=True)
        if b'volleyball.exe' not in result.stdout.lower():
            break
        time.sleep(1)
    else:
        raise TimeoutError('Restarted game did not finish')
    state = state_for(game)
    assert state['runtime_files'] == feed['runtime']['files']
    assert state['patch_manifest'] == feed['patches'][0]['manifest_sha256']
    assert installed_compatible(game)
    assert not (game / '.jvja/transaction.json').exists()
    exe = (game / 'volleyball.exe').read_bytes()
    pack = Pack((game / 'volleyball.pck').read_bytes(), exe[manifest['key_offset']:manifest['key_offset'] + 32])
    assert pack.read('jvja/messages.json') == (PATCH_DATA / item['payload']).read_bytes()
    second = subprocess.run(command, cwd=game, capture_output=True, timeout=90)
    assert second.returncode == 0
    events = [json.loads(line) for line in (game / '.jvja/update.log').read_text(encoding='utf-8').splitlines()]
    assert events[-1]['event'] == 'up-to-date', events[-1]
    assert len([e for e in events if e['event'] == 'restart-requested']) == 1
    # Disabling leaves translation in place and removes its launch machinery.
    manual_action(game, PATCH_DATA, '--install', False)
    assert installed_compatible(game) and not (game / 'winmm.dll').exists()
    third = subprocess.run(command, cwd=game, capture_output=True, timeout=60)
    assert third.returncode == 0
    manual_action(game, PATCH_DATA, '--restore')
    assert digest(game / 'volleyball.pck') == manifest['original_pck_sha256']
    report = {'release_sequence': feed['sequence'], 'versions': feed['versions'],
              'real_signed_download': True, 'translation_replaced': True,
              'engine_and_dll_replaced': True, 'restart_preserved_arguments': True,
              'subsequent_launch_no_update': True, 'disable_kept_translation': True,
              'uninstall_restored_original': True, 'events': events}
    output = ROOT / 'evidence/auto-update-live.json'
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
