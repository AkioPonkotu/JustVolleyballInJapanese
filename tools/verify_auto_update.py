"""Native DLL smoke test in a disposable game copy, using the real packaged worker."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

from auto_update import manual_action, state_for
from release_data import PATCH_DATA, digest
from steam_game import APP_ID

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--game-dir', type=Path, required=True)
    p.add_argument('--runtime', type=Path, required=True)
    p.add_argument('--output', type=Path, default=ROOT / 'evidence/auto-update-native.json')
    a = p.parse_args()
    game = ROOT / 'work/auto-update-native'
    game.mkdir(parents=True, exist_ok=True)
    for name in ('volleyball.exe', 'steam_api64.dll'):
        shutil.copyfile(a.game_dir / name, game / name)
    original = a.game_dir / 'volleyball.pck.ja-backup'
    shutil.copyfile(original if original.is_file() else a.game_dir / 'volleyball.pck', game / 'volleyball.pck')
    # Isolated copy must not be redirected by Steam to the installed directory.
    (game / 'steam_appid.txt').write_text(APP_ID)
    manual_action(game, PATCH_DATA, '--install', True, a.runtime.resolve())
    command = [str(game / 'volleyball.exe'), '--headless', '--rendering-method', 'gl_compatibility',
               '--audio-driver', 'Dummy', '--quit-after', '120']
    start = time.monotonic()
    result = subprocess.run(command, cwd=game, capture_output=True, timeout=90)
    log = (result.stdout + result.stderr).decode('utf-8', errors='replace')
    (game / 'runtime.log').write_text(log, encoding='utf-8')
    update_log = (game / '.jvja/update.log').read_text(encoding='utf-8')
    evidence = {'exit_code': result.returncode, 'elapsed_seconds': time.monotonic() - start,
                'dll_invoked_updater': 'launch-check' in update_log,
                'game_errors': log.count('ERROR:'), 'versions': state_for(game)['versions'],
                'loader_sha256': digest(game / 'winmm.dll'), 'update_log': [json.loads(x) for x in update_log.splitlines()]}
    a.output.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(evidence, ensure_ascii=False, indent=2))
    if result.returncode or not evidence['dll_invoked_updater']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
