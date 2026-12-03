"""Verify fallback initialization against the installed 1.0.6 on an isolated copy."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from pck import Pack, sha256
from patch_game import main as patch_main
from project_config import set_string

ROOT = Path(__file__).resolve().parents[1]


def main():
    game = Path('F:/SteamLibrary/steamapps/common/just volleyball')
    state = json.loads((game / '.jvja/state.json').read_text(encoding='utf-8'))
    package = game / state['package']
    manifest = json.loads((package / 'manifest.json').read_text(encoding='utf-8'))
    before = {name: sha256((game / name).read_bytes()) for name in
              ['volleyball.exe', 'volleyball.pck', 'volleyball.pck.ja-backup']}
    workspace = ROOT / 'work/update-bootstrap-validation'
    workspace.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=workspace))
    for name in ['volleyball.exe', 'volleyball.pck', 'steam_api64.dll']:
        shutil.copyfile(game / name, folder / name)
    (folder / 'steam_appid.txt').write_text('5037200')
    patch_main(['--game-dir', str(folder), '--package', str(package), '--install', '--compatible'])
    receipt = json.loads((folder / 'volleyball-ja-receipt.json').read_text(encoding='utf-8'))
    key = (folder / 'volleyball.exe').read_bytes()[manifest['key_offset']:manifest['key_offset'] + 32]
    original = Pack((game / 'volleyball.pck').read_bytes(), key)
    patched = Pack((folder / 'volleyball.pck').read_bytes(), key)
    skipped = ['game/core/game_config.gdc', 'game/net/net.gdc', 'game/ui/menu.gdc']
    assert receipt['mode'] == 'compatible' and receipt['skipped_files'] == skipped
    assert all(patched.read(name) == original.read(name) for name in skipped + ['game/net/quick_play.gdc'])
    config = set_string(patched.read('project.binary'), 'application/run/main_scene', 'res://update_probe.tscn')
    scene = ('[gd_scene load_steps=2 format=3]\n'
             '[ext_resource type="Script" path="res://update_probe.gd" id="1"]\n'
             '[node name="UpdateProbe" type="Control"]\nscript = ExtResource("1")\n')
    output = folder / 'probe.pck'
    patched.write_patched(output, {'project.binary': config,
                                 'update_probe.tscn': scene.encode(),
                                 'update_probe.gd': (ROOT / 'tests/update_bootstrap_probe.gd').read_bytes()})
    output.replace(folder / 'volleyball.pck')
    # Keep startup writes, including autoload settings, in disposable user data.
    user_data = folder / 'probe-user-data'
    user_data.mkdir()
    env = dict(os.environ, APPDATA=str(user_data), LOCALAPPDATA=str(user_data))
    process = subprocess.run([str(folder / 'volleyball.exe'), '--headless', '--rendering-method',
                              'gl_compatibility', '--audio-driver', 'Dummy'], cwd=folder,
                             capture_output=True, timeout=90, env=env)
    log = (process.stdout + process.stderr).decode('utf-8', errors='replace')
    (folder / 'probe.log').write_text(log, encoding='utf-8')
    assert process.returncode == 0, log[-5000:]
    probe = json.loads((folder / 'update-bootstrap-probe.json').read_text(encoding='utf-8'))
    assert probe['passed'] and 'SCRIPT ERROR' not in log and 'ERROR:' not in log, log[-5000:]
    # Restore the actual installed patch before checking its idempotent reinstall
    # and restore (the instrumented probe PCK intentionally differs from receipt).
    (folder / 'volleyball.pck').unlink()
    shutil.copyfile(folder / 'volleyball.pck.ja-backup', folder / 'volleyball.pck')
    (folder / 'volleyball.pck.ja-backup').unlink()
    (folder / 'volleyball-ja-receipt.json').unlink()
    for _ in range(2):
        patch_main(['--game-dir', str(folder), '--package', str(package), '--install', '--compatible'])
    patch_main(['--game-dir', str(folder), '--restore'])
    assert sha256((folder / 'volleyball.pck').read_bytes()) == before['volleyball.pck']
    assert all(sha256((game / name).read_bytes()) == digest for name, digest in before.items())
    report = {'passed': True, 'game_build': '27107395', 'workspace': str(folder),
              'probe': probe, 'receipt': receipt, 'updated_scripts_preserved': True,
              'reinstall_and_restore_passed': True, 'installed_game_unchanged': True}
    (ROOT / 'evidence/update-bootstrap-validation.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=True))


if __name__ == '__main__':
    main()
