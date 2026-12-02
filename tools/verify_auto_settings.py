"""Verify production EXE enable/disable/uninstall, including unsupported game removal."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from auto_update import read_json, state_for, installed_compatible
from patch_game import game_not_running
from release_data import ROOT, digest, PATCH_DATA


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--exe', type=Path, required=True)
    p.add_argument('--game-dir', type=Path, required=True)
    a = p.parse_args()
    game_not_running()
    with tempfile.TemporaryDirectory(prefix='auto-settings-', dir=ROOT / 'work') as temp:
        game = Path(temp)
        shutil.copyfile(a.game_dir / 'volleyball.exe', game / 'volleyball.exe')
        original = a.game_dir / 'volleyball.pck.ja-backup'
        shutil.copyfile(original if original.exists() else a.game_dir / 'volleyball.pck', game / 'volleyball.pck')
        before_exe = (game / 'volleyball.exe').read_bytes()
        original_hash = digest(game / 'volleyball.pck')
        env = os.environ.copy()
        env['PATH'] = str(Path(os.environ['SystemRoot']) / 'System32')
        for key in list(env):
            if key.startswith(('PYTHON', 'UV_')):
                del env[key]
        def run(*flags):
            result = subprocess.run([str(a.exe.resolve()), '--game-dir', str(game), *flags],
                                    cwd=game, env=env, capture_output=True, timeout=120)
            assert result.returncode == 0, (result.stdout + result.stderr).decode(errors='replace')
        run('--install', '--auto-update')
        versions = state_for(game)['versions']
        assert state_for(game)['enabled'] and installed_compatible(game)
        patched_hash = digest(game / 'volleyball.pck')
        # Simulate a new, unsupported executable, without touching the real game.
        (game / 'volleyball.exe').write_bytes(before_exe + b'unsupported-test-build')
        run('--disable-auto-update')
        assert not state_for(game)['enabled']
        assert not any((game / name).exists() for name in ('winmm.dll', 'JVJA.asi', '.jvja/updater.exe', '.jvja/cache'))
        assert digest(game / 'volleyball.pck') == patched_hash
        assert digest(game / 'volleyball.pck.ja-backup') == original_hash
        assert (game / 'volleyball.exe').read_bytes() == before_exe + b'unsupported-test-build'
        (game / 'volleyball.exe').write_bytes(before_exe)
        run('--restore')
        assert digest(game / 'volleyball.pck') == original_hash
        assert not (game / 'volleyball.pck.ja-backup').exists()
        report = {'installer_sha256': digest(a.exe), 'versions': versions,
                  'no_python_or_uv_on_path': True, 'enable_auto_update': True,
                  'disable_after_unsupported_game_update': True,
                  'disabled_removed_tools_and_cache': True, 'disable_kept_game_and_translation': True,
                  'uninstall_restored_original': True}
        (ROOT / 'evidence/auto-update-settings.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
