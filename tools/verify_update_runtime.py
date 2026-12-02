"""Check winter content and gift UI against the generated PCK, using isolated saves."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess

from catalog import ROOT, save
from pck import Pack, sha256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--patched-pck', type=Path, required=True)
    parser.add_argument('--game-dir', type=Path, default=Path('F:/SteamLibrary/steamapps/common/just volleyball'))
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/update-runtime-validation.json')
    parser.add_argument('--with-display', action='store_true', help='Exercise real Label3D rendering in a window')
    parser.add_argument('--screenshot', type=Path, help='Save the rendered callouts (requires --with-display)')
    args = parser.parse_args()
    if args.screenshot and not args.with_display:
        parser.error('--screenshot requires --with-display')
    folder = ROOT / 'work/validation/update-runtime'
    folder.mkdir(parents=True, exist_ok=True)
    exe = (args.game_dir / 'volleyball.exe').read_bytes()
    data = args.patched_pck.read_bytes()
    pack = Pack(data, exe[81005808:81005840])
    del pack.entries['project.binary']
    settings = (ROOT / 'work/recovered/project.godot').read_text(encoding='utf-8')
    settings = re.sub(r'run/main_scene=.*', 'run/main_scene="res://jvja/update_probe.tscn"\nconfig/use_custom_user_dir=true\nconfig/custom_user_dir="JVJA_Update_Validation"', settings, count=1)
    scene = '[gd_scene load_steps=2 format=3]\n[ext_resource type="Script" path="res://jvja/update_probe.gd" id="1"]\n[node name="UpdateProbe" type="Control"]\nlayout_mode = 3\nanchors_preset = 15\nanchor_right = 1.0\nanchor_bottom = 1.0\nscript = ExtResource("1")\n'
    pack.write_patched(folder / 'volleyball.pck', {
        'project.godot': settings.encode(),
        'jvja/update_probe.gd': (ROOT / 'tests/update_runtime_probe.gd').read_bytes(),
        'jvja/update_probe.tscn': scene.encode(),
    })
    for name in ('volleyball.exe', 'steam_api64.dll'):
        shutil.copyfile(args.game_dir / name, folder / name)
    command = [str(folder / 'volleyball.exe'), '--rendering-method', 'gl_compatibility', '--audio-driver', 'Dummy']
    command += ['--windowed', '--resolution', '1280x720'] if args.with_display else ['--headless']
    if args.screenshot:
        args.screenshot.parent.mkdir(parents=True, exist_ok=True)
        command += ['--', '--callout-screenshot=' + str(args.screenshot.resolve())]
    process = subprocess.run(command, capture_output=True, cwd=folder, timeout=60)
    log = (process.stdout + process.stderr).decode('utf-8', errors='replace')
    (folder / 'runtime.log').write_text(log, encoding='utf-8')
    rows = [json.loads(line.removeprefix('UPDATE_RUNTIME_JSON ')) for line in log.splitlines() if line.startswith('UPDATE_RUNTIME_JSON ')]
    if not rows:
        raise RuntimeError(f'Probe did not finish (exit {process.returncode}); inspect ' + str(folder / 'runtime.log'))
    result = rows[-1] | {'source_pck_sha256': sha256(data), 'exit_code': process.returncode, 'runtime_errors': log.count('ERROR:'), 'display_mode': 'windowed' if args.with_display else 'headless'}
    save(args.output, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if process.returncode or result['runtime_errors'] or not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
