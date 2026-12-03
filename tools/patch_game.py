"""Install or remove the Japanese patch with build or per-resource checks."""
import argparse
import json
import os
from pathlib import Path
import subprocess

import bsdiff4
from pck import Pack, sha256
from project_config import set_string


# Legacy signed packages predate explicit compatibility metadata.
COMPATIBILITY_REQUIRED = ['game/core/game_config.gdc', 'jvja/bootstrap.gd',
                          'jvja/messages.json', 'jvja/JVVolleyballJP-SemiBold.ttf',
                          'jvja/JVVolleyballJP-ExtraBold.ttf']


def independent_bootstrap(pack, replacements):
    """Run verified translation initialization after the game's own autoloads."""
    script = 'jvja/compatibility_init.gd'
    if script in pack.entries or 'project.binary' in replacements:
        raise ValueError('Translation initialization resource conflict')
    config = pack.read('project.binary')
    if b'autoload/JVJACompatibility' in config:
        raise ValueError('Translation autoload already exists')
    replacements['project.binary'] = set_string(
        config, 'autoload/JVJACompatibility', '*res://' + script)
    replacements[script] = (b'extends Node\n\nfunc _ready() -> void:\n'
                            b'\tload("res://jvja/bootstrap.gd").install()\n')


def game_not_running():
    if os.name == 'nt':
        result = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq volleyball.exe', '/FO', 'CSV', '/NH'],
                                capture_output=True, creationflags=0x08000000)
        if b'volleyball.exe' in result.stdout.lower():
            raise ValueError('Close Just Volleyball before installing or restoring the patch')


def prepare(game, package, original_path=None, compatible=False):
    manifest = json.loads((package / 'manifest.json').read_text(encoding='utf-8'))
    original = (original_path or game / 'volleyball.pck').read_bytes()
    exe = (game / 'volleyball.exe').read_bytes()
    exact = (sha256(original) == manifest['original_pck_sha256']
             and sha256(exe) == manifest['original_exe_sha256'])
    if not exact and not compatible:
        raise ValueError('Unsupported game build. No files were changed. Rebuild for the new version.')
    key = exe[manifest['key_offset']:manifest['key_offset'] + 32]
    pack = Pack(original, key)
    replacements = {}
    seen = set()
    for item in manifest['files']:
        if item['path'] in seen:
            raise ValueError('Duplicate patch resource')
        seen.add(item['path'])
        payload_path = (package / item['payload']).resolve()
        if not payload_path.is_relative_to(package.resolve()):
            raise ValueError('Payload path escapes package directory')
        payload = payload_path.read_bytes()
        if sha256(payload) != item['payload_sha256']:
            raise ValueError(f'Corrupt patch payload: {item["path"]}')
        if item['mode'] == 'bsdiff':
            if not exact and item['path'] not in pack.entries:
                continue
            source = pack.read(item['path'])
            if sha256(source) != item['source_sha256']:
                if not exact:
                    continue
                raise ValueError(f'Unexpected original resource: {item["path"]}')
            contents = bsdiff4.patch(source, payload)
        elif item['mode'] == 'add':
            if item['path'] in pack.entries:
                raise ValueError(f'Added resource already exists: {item["path"]}')
            contents = payload
        else:
            raise ValueError('Unsupported patch operation')
        if sha256(contents) != item['result_sha256']:
            raise ValueError(f'Patched resource checksum mismatch: {item["path"]}')
        replacements[item['path']] = contents
    if not exact:
        required = manifest.get('compatibility_required', COMPATIBILITY_REQUIRED)
        # Updated GameConfig must stay intact (version, settings migration, APIs).
        # Only replace its initialization role; all signed bootstrap assets remain
        # mandatory, and changed game scripts still follow per-resource checks.
        config = 'game/core/game_config.gdc'
        if config in required and config not in replacements:
            assets = set(COMPATIBILITY_REQUIRED) - {config}
            if assets.issubset(replacements):
                independent_bootstrap(pack, replacements)
                required = [path for path in required if path != config]
        if not required or any(path not in replacements for path in required):
            raise ValueError('翻訳の初期化に必要なファイルが変更されています。このゲーム版の日本語化は対応待ちです。')
    return manifest, pack, replacements


def installation_source(game, package, compatible=False):
    """Validate existing state before restoring or retiring any backup."""
    live = game / 'volleyball.pck'
    backup = game / 'volleyball.pck.ja-backup'
    receipt = game / 'volleyball-ja-receipt.json'
    if not backup.exists() and not receipt.exists():
        return live, False
    if not backup.is_file() or not receipt.is_file():
        raise ValueError('Patch backup or receipt is missing; cannot safely reapply')
    state = json.loads(receipt.read_text(encoding='utf-8'))
    if sha256(backup.read_bytes()) != state.get('original_sha256'):
        raise ValueError('Patch backup was changed; refusing to reapply')
    live_hash = sha256(live.read_bytes())
    exe_hash = sha256((game / 'volleyball.exe').read_bytes())
    if live_hash == state.get('patched_sha256') and exe_hash == state.get('exe_sha256'):
        return backup, False
    if compatible and live_hash == state.get('patched_sha256'):
        # EXE-only updates can reuse the verified original PCK, after prepare()
        # verifies that the new executable can still decrypt every used resource.
        return backup, False
    manifest = json.loads((package / 'manifest.json').read_text(encoding='utf-8'))
    if live_hash == manifest['original_pck_sha256'] and exe_hash == manifest['original_exe_sha256']:
        return live, True
    # Steam replaced the PCK: prepare() must verify resources before retiring
    # the previous build's backup. Existing added MOD resources remain conflicts.
    if compatible and live_hash != state.get('patched_sha256'):
        return live, True
    raise ValueError('Game was updated or changed; this patch does not support the current files')


def archive_previous_backup(game):
    """Keep the old build separately when Steam has supplied a supported new PCK."""
    backup = game / 'volleyball.pck.ja-backup'
    receipt = game / 'volleyball-ja-receipt.json'
    state = json.loads(receipt.read_text(encoding='utf-8'))
    suffix = '.previous-' + sha256(backup.read_bytes())[:12]
    targets = [path.with_name(path.name + suffix) for path in (backup, receipt)]
    if any(path.exists() for path in targets):
        raise ValueError('An archived backup already exists; keep it safe before reapplying')
    os.replace(backup, targets[0])
    try:
        os.replace(receipt, targets[1])
    except BaseException:
        os.replace(targets[0], backup)
        raise
    print('Preserved the previous game backup and receipt as ' + suffix)


def restore_original(game, compatible_exe=False):
    live = game / 'volleyball.pck'
    backup = game / 'volleyball.pck.ja-backup'
    receipt = game / 'volleyball-ja-receipt.json'
    if not backup.is_file() or not receipt.is_file():
        raise ValueError('Patch backup or receipt is missing; cannot safely restore the original game')
    state = json.loads(receipt.read_text(encoding='utf-8'))
    if (sha256(live.read_bytes()) != state['patched_sha256']
            or sha256(backup.read_bytes()) != state['original_sha256']
            or (not compatible_exe and sha256((game / 'volleyball.exe').read_bytes()) != state['exe_sha256'])):
        raise ValueError('Game was updated or changed; refusing to restore an old build')
    os.replace(backup, live)
    receipt.unlink()
    print('Original PCK restored.')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game-dir', type=Path, required=True)
    parser.add_argument('--package', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--compatible', action='store_true',
                        help='Apply only matching resources on an otherwise unsupported build')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--output', type=Path, help='Generate a patched PCK without installing it')
    group.add_argument('--install', action='store_true')
    group.add_argument('--restore', action='store_true')
    args = parser.parse_args(argv)
    game = args.game_dir.resolve()
    live = game / 'volleyball.pck'
    backup = game / 'volleyball.pck.ja-backup'
    receipt = game / 'volleyball-ja-receipt.json'
    if args.restore:
        game_not_running()
        restore_original(game)
        return
    source, steam_updated = live, False
    if args.install:
        game_not_running()
        source, steam_updated = installation_source(game, args.package, args.compatible)
    manifest, pack, replacements = prepare(game, args.package, source, args.compatible)
    original_hash = sha256(source.read_bytes())
    exe_hash = sha256((game / 'volleyball.exe').read_bytes())
    partial = (original_hash != manifest['original_pck_sha256']
               or exe_hash != manifest['original_exe_sha256'])
    output = args.output.resolve() if args.output else game / 'volleyball.pck.ja-tmp'
    if output in {live, backup} or output.exists():
        raise ValueError('Output must be a new file, separate from the game and backup')
    output.parent.mkdir(parents=True, exist_ok=True)
    pack.write_patched(output, replacements)
    check = Pack(output.read_bytes(), pack.key)
    for path, expected in replacements.items():
        if check.read(path) != expected:
            raise ValueError(f'Written resource verification failed: {path}')
    if args.install:
        if steam_updated:
            archive_previous_backup(game)
        elif source == backup:
            restore_original(game, compatible_exe=args.compatible)
        state = {'original_sha256': original_hash, 'exe_sha256': exe_hash,
                 'patched_sha256': sha256(output.read_bytes()),
                 'mode': 'compatible' if partial else 'full',
                 'applied_files': sorted(replacements),
                 'skipped_files': [item['path'] for item in manifest['files'] if item['path'] not in replacements]}
        # A receipt is written first; a failed swap rolls back and removes it.
        receipt.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')
        try:
            os.replace(live, backup)
            try:
                os.replace(output, live)
            except BaseException:
                os.replace(backup, live)
                raise
        except BaseException:
            receipt.unlink(missing_ok=True)
            raise
        print('Japanese patch installed. Original PCK kept as volleyball.pck.ja-backup.')
        if partial:
            print(f'Compatibility mode: {len(replacements)} applied, {len(state["skipped_files"])} skipped.')
    else:
        print(f'Generated and verified: {output}')


if __name__ == '__main__':
    main()
