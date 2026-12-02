"""Out-of-process update orchestration. Only the helper mutates a stopped game."""
import contextlib
import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

from patch_game import game_not_running, installation_source, prepare, main as patch_main
from release_data import digest, verified_payloads
from update_security import FEED, download, fetch_component, unpack, verify_feed, verify_runtime

RUNTIME_PATHS = {'updater.exe': '.jvja/updater.exe', 'JVJA.asi': 'JVJA.asi',
                 'winmm.dll': 'winmm.dll', 'UAL-LICENSE.txt': '.jvja/UAL-LICENSE.txt'}
BASE_PATHS = ['volleyball.pck', 'volleyball.pck.ja-backup', 'volleyball-ja-receipt.json',
              '.jvja/state.json', *RUNTIME_PATHS.values()]
HIDDEN = 0x08000000 if os.name == 'nt' else 0


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.new')
    with temp.open('w', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)


def atomic_copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + '.new')
    shutil.copyfile(source, temp)
    os.replace(temp, target)


def state_for(game):
    path = game / '.jvja/state.json'
    return read_json(path) if path.is_file() else {}


def log(game, event, **fields):
    directory = game / '.jvja'
    directory.mkdir(exist_ok=True)
    path = directory / 'update.log'
    if path.exists() and path.stat().st_size > 1024 * 1024:
        os.replace(path, directory / 'update.previous.log')
    with path.open('a', encoding='utf-8') as stream:
        stream.write(json.dumps({'time': time.time(), 'event': event, **fields}, ensure_ascii=False) + '\n')


@contextlib.contextmanager
def locked(game):
    directory = game / '.jvja'
    directory.mkdir(exist_ok=True)
    # OS byte lock is released even if a process crashes. Do not delete lock files.
    with (directory / 'update.lock').open('a+b') as stream:
        if stream.tell() == 0:
            stream.write(b'0'); stream.flush()
        stream.seek(0)
        import msvcrt
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise ValueError('別の日本語化処理が動作中です。完了後に再試行してください。') from exc
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def safe_target(game, name):
    path = game / name
    if not path.resolve().is_relative_to(game.resolve()):
        raise ValueError('Managed path escapes game directory')
    # Refuse junctions/symlinks even if they resolve inside the installation.
    for parent in [path, *path.parents]:
        if parent == game.parent:
            break
        if parent.exists() and getattr(parent.lstat(), 'st_file_attributes', 0) & 0x400:
            raise ValueError('Reparse points are not supported in managed paths')
    return path


def recover(game):
    journal = game / '.jvja/transaction.json'
    if not journal.exists():
        return
    game_not_running()
    entries = read_json(journal)['entries']
    # Validate every snapshot before restoring any file; a damaged recovery copy
    # must leave the journal intact for diagnosis instead of partially restoring.
    for name, expected in entries.items():
        if name not in BASE_PATHS and not name.startswith(('volleyball.pck.ja-backup.previous-', 'volleyball-ja-receipt.json.previous-')):
            raise ValueError('Invalid recovery path')
        safe_target(game, name)
        if expected and digest(game / '.jvja/recovery' / name) != expected:
            raise ValueError('Recovery snapshot checksum mismatch')
    for name, expected in entries.items():
        target = safe_target(game, name)
        if expected:
            atomic_copy(game / '.jvja/recovery' / name, target)
        else:
            target.unlink(missing_ok=True)
    for pattern in ('volleyball.pck.ja-backup.previous-*', 'volleyball-ja-receipt.json.previous-*'):
        for path in game.glob(pattern):
            if path.name not in entries:
                path.unlink()
    (game / 'volleyball.pck.ja-tmp').unlink(missing_ok=True)
    journal.unlink()
    log(game, 'rolled-back')
    shutil.rmtree(game / '.jvja/recovery', ignore_errors=True)


@contextlib.contextmanager
def transaction(game):
    recover(game)
    directory = game / '.jvja/recovery'
    directory.mkdir(parents=True, exist_ok=True)
    names = list(BASE_PATHS)
    names += [p.name for pattern in ('volleyball.pck.ja-backup.previous-*', 'volleyball-ja-receipt.json.previous-*') for p in game.glob(pattern)]
    entries = {}
    for name in names:
        path = safe_target(game, name)
        entries[name] = digest(path) if path.is_file() else None
        if entries[name]:
            target = directory / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
    atomic_json(game / '.jvja/transaction.json', {'entries': entries})
    try:
        yield
    except BaseException:
        recover(game)
        raise
    else:
        (game / '.jvja/transaction.json').unlink()
    shutil.rmtree(directory, ignore_errors=True)


def check_owned_runtime(game, state):
    for name, relative in RUNTIME_PATHS.items():
        path = safe_target(game, relative)
        if path.exists() and (name not in state.get('runtime_files', {}) or digest(path) != state['runtime_files'][name]):
            raise ValueError(f'既存のファイルを上書きできません: {path.name}')


def cache_package(game, package):
    verified_payloads(package)
    ident = digest(package / 'manifest.json')
    target = game / '.jvja/cache' / ident
    if not target.exists():
        shutil.copytree(package, target)
    return target.relative_to(game).as_posix()


def configure_runtime(game, runtime, package, metadata, sequence=0):
    state = state_for(game)
    check_owned_runtime(game, state)
    files = {name: digest(runtime / name) for name in RUNTIME_PATHS}
    for name, relative in RUNTIME_PATHS.items():
        atomic_copy(runtime / name, safe_target(game, relative))
    state.update(enabled=True, versions=metadata, sequence=max(sequence, state.get('sequence', 0)), runtime_files=files,
                 package=cache_package(game, package), patch_manifest=digest(package / 'manifest.json'))
    atomic_json(game / '.jvja/state.json', state)


def disable_runtime(game):
    state = state_for(game)
    check_owned_runtime(game, state)
    for relative in RUNTIME_PATHS.values():
        safe_target(game, relative).unlink(missing_ok=True)
    state['enabled'] = False
    state['runtime_files'] = {}
    atomic_json(game / '.jvja/state.json', state)


def manual_action(game, package, action, auto=False, runtime=None):
    game = game.resolve()
    with locked(game):
        game_not_running()
        with transaction(game):
            if auto and (runtime is None or not runtime.is_dir()):
                raise ValueError('自動更新用ファイルがありません。最新の配布EXEを使用してください。')
            # Check conflicts before spending time rebuilding the PCK.
            check_owned_runtime(game, state_for(game))
            if action != '--disable-auto-update':
                patch_main(['--game-dir', str(game), '--package', str(package), action, '--compatible'])
            if auto and action == '--install':
                configure_runtime(game, runtime, package, read_json(runtime / 'versions.json'))
            else:
                disable_runtime(game)
    log(game, 'manual-action', action=action, auto=auto)
    if not (auto and action == '--install'):
        for name in ('cache', 'staging', 'helpers'):
            shutil.rmtree(game / '.jvja' / name, ignore_errors=True)


def select_patch(game, feed):
    exe_hash = digest(game / 'volleyball.exe')
    live_hash = digest(game / 'volleyball.pck')
    receipt = game / 'volleyball-ja-receipt.json'
    if receipt.is_file():
        state = read_json(receipt)
        if live_hash == state.get('patched_sha256') and exe_hash == state.get('exe_sha256'):
            backup = game / 'volleyball.pck.ja-backup'
            if digest(backup) != state['original_sha256']:
                raise ValueError('導入済みパッチのバックアップが破損しています。')
            live_hash = state['original_sha256']
    return next((p for p in feed['patches'] if p['exe_sha256'] == exe_hash and p['pck_sha256'] == live_hash), None)


def installed_compatible(game):
    try:
        receipt = read_json(game / 'volleyball-ja-receipt.json')
        return (digest(game / 'volleyball.exe') == receipt['exe_sha256']
                and digest(game / 'volleyball.pck') == receipt['patched_sha256']
                and digest(game / 'volleyball.pck.ja-backup') == receipt['original_sha256'])
    except (OSError, ValueError, KeyError):
        return False


def notify(message):
    if os.name == 'nt':
        ctypes.windll.user32.MessageBoxW(None, message, 'Just Volleyball 日本語化', 0x40)


def stage_update(game, raw, fetch=download):
    state = state_for(game)
    feed = verify_feed(raw, state.get('sequence', 0))
    patch = select_patch(game, feed)
    compatible = patch is None
    stage = game / '.jvja/staging' / uuid.uuid4().hex
    stage.mkdir(parents=True)
    try:
        if compatible:
            # Only packages referenced by the current verified feed may be reused.
            # Try each signed candidate; an incompatible first entry must not hide
            # another package whose initialization resources still match.
            for candidate in feed['patches']:
                if installed_compatible(game) and state.get('patch_manifest') == candidate['manifest_sha256']:
                    patch = candidate
                    break
                package = stage / 'candidate'
                try:
                    data = fetch_component(candidate, fetch)
                    unpack(data, package)
                    if digest(package / 'manifest.json') != candidate['manifest_sha256']:
                        raise ValueError('Patch manifest mismatch')
                    verified_payloads(package)
                    source, _ = installation_source(game, package, compatible=True)
                    prepare(game, package, source, compatible=True)
                except ValueError:
                    shutil.rmtree(package, ignore_errors=True)
                    continue
                (stage / 'patch.zip').write_bytes(data)
                shutil.rmtree(package)
                patch = candidate
                break
            if patch is None:
                raise ValueError('このゲーム版の日本語化は対応待ちです。互換適用に必要な初期化ファイルが一致しないため、変更せずに起動します。')
        return finish_stage(game, raw, feed, patch, compatible, stage, state, fetch)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise


def finish_stage(game, raw, feed, patch, compatible, stage, state, fetch):
    runtime_changed = state.get('runtime_files') != feed['runtime']['files']
    patch_changed = state.get('patch_manifest') != patch['manifest_sha256'] or not installed_compatible(game)
    if not runtime_changed and not patch_changed:
        state['sequence'] = feed['sequence']
        atomic_json(game / '.jvja/state.json', state)
        shutil.rmtree(stage)
        return None
    (stage / 'update.json').write_bytes(raw)
    try:
        for name, component, changed in [('runtime', feed['runtime'], runtime_changed), ('patch', patch, patch_changed)]:
            if changed and not (stage / f'{name}.zip').exists():
                data = fetch_component(component, fetch)
                (stage / f'{name}.zip').write_bytes(data)
        atomic_json(stage / 'plan.json', {'runtime': runtime_changed, 'patch': patch_changed,
                    'compatible': compatible, 'manifest_sha256': patch['manifest_sha256'],
                    'exe_sha256': digest(game / 'volleyball.exe'), 'pck_sha256': digest(game / 'volleyball.pck')})
    except BaseException:
        shutil.rmtree(stage)
        raise
    return stage


def wait_parent(pid, timeout=240):
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(0x100000, False, pid)
    if not handle:
        return
    try:
        if kernel.WaitForSingleObject(handle, timeout * 1000) != 0:
            raise TimeoutError('ゲーム終了を待機できませんでした。')
    finally:
        kernel.CloseHandle(handle)


def apply_staged(game, stage):
    state = state_for(game)
    feed = verify_feed((stage / 'update.json').read_bytes(), state.get('sequence', 0))
    plan = read_json(stage / 'plan.json')
    if (digest(game / 'volleyball.exe') != plan['exe_sha256']
            or digest(game / 'volleyball.pck') != plan['pck_sha256']):
        raise ValueError('Game changed while waiting for exit')
    patch = select_patch(game, feed)
    if plan['compatible']:
        patch = next((p for p in feed['patches'] if p['manifest_sha256'] == plan['manifest_sha256']), None)
    if patch is None:
        raise ValueError('Game changed while waiting for exit')
    for name, component in [('runtime', feed['runtime']), ('patch', patch)]:
        if plan[name]:
            data = (stage / f'{name}.zip').read_bytes()
            if len(data) != component['size'] or hashlib.sha256(data).hexdigest() != component['sha256']:
                raise ValueError('Staged archive was changed')
            unpack(data, stage / name)
    runtime = stage / 'runtime' if plan['runtime'] else None
    package = stage / 'patch' if plan['patch'] else game / state['package']
    if digest(package / 'manifest.json') != patch['manifest_sha256']:
        raise ValueError('Patch manifest mismatch')
    verified_payloads(package)
    # Recheck per-resource compatibility after the game has stopped, before any
    # mutation, including when only the runtime is being updated.
    source, _ = installation_source(game, package, compatible=plan['compatible'])
    prepare(game, package, source, compatible=plan['compatible'])
    check_owned_runtime(game, state)
    if runtime:
        verify_runtime(runtime, feed['runtime'])
    with transaction(game):
        if plan['patch']:
            # The signed new engine owns the apply protocol, allowing method updates.
            engine = runtime / 'updater.exe' if runtime else game / '.jvja/updater.exe'
            subprocess.run([str(engine), '--apply-package', '--game-dir', str(game), '--package', str(package)],
                           check=True, timeout=120, creationflags=HIDDEN)
            if not installed_compatible(game):
                raise ValueError('New engine did not produce a valid installation receipt')
        if runtime:
            for name, relative in RUNTIME_PATHS.items():
                atomic_copy(runtime / name, safe_target(game, relative))
        state.update(enabled=True, sequence=feed['sequence'], versions=feed['versions'],
                     runtime_files=feed['runtime']['files'], package=cache_package(game, package),
                     patch_manifest=patch['manifest_sha256'])
        atomic_json(game / '.jvja/state.json', state)
    receipt = read_json(game / 'volleyball-ja-receipt.json')
    log(game, 'update-applied', versions=feed['versions'], mode=receipt.get('mode', 'full'),
        skipped_files=receipt.get('skipped_files', []))


def spawn_helper(game, stage, parent, command):
    # A fresh copy survives replacement of the installed updater itself. PyInstaller
    # must unpack independently, rather than inheriting the parent's _MEIPASS.
    directory = game / '.jvja/helpers' / uuid.uuid4().hex
    directory.mkdir(parents=True)
    executable = directory / 'helper.exe'
    shutil.copyfile(sys.executable, executable)
    args = [str(executable), '--helper', '--game-dir', str(game), '--parent', str(parent), '--restart-command', command]
    if stage:
        args += ['--stage', str(stage)]
    env = os.environ.copy()
    env['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
    subprocess.Popen(args, cwd=game, env=env, creationflags=HIDDEN, close_fds=True)


def on_launch(game, parent, command):
    try:
        with locked(game):
            if (game / '.jvja/transaction.json').exists():
                spawn_helper(game, None, parent, command)
                return 42
            for name in ('staging', 'helpers'):
                shutil.rmtree(game / '.jvja' / name, ignore_errors=True)
            state = state_for(game)
            if not state.get('enabled'):
                return 0
            log(game, 'launch-check', parent=parent)
            raw = download(FEED, 1024 * 1024)
            stage = stage_update(game, raw)
            if stage:
                spawn_helper(game, stage, parent, command)
                log(game, 'restart-requested')
                return 42
            log(game, 'up-to-date')
    except Exception as exc:
        log(game, 'update-skipped', reason=str(exc), installed_compatible=installed_compatible(game))
        if not installed_compatible(game):
            notify('日本語化の更新を適用できませんでした。ゲーム版が未対応、または通信できない可能性があります。\n旧パッチの強制適用は行いません。\n' + str(exc))
    return 0


def helper(game, stage, parent, command):
    # Never restart if the original game is still alive or recovery is incomplete.
    wait_parent(parent)
    try:
        with locked(game):
            game_not_running()
            recover(game)
            if stage:
                apply_staged(game, stage)
    except Exception as exc:
        log(game, 'helper-failed', reason=str(exc))
        notify('日本語化の更新に失敗しました。適用を開始した場合は直前の状態へ復元しました。\n' + str(exc))
        if (game / '.jvja/transaction.json').exists():
            return
    else:
        log(game, 'helper-finished')
    # Restart once with the exact original command, directory and inherited Steam
    # environment. The DLL consumes this flag so later ordinary launches check again.
    if command:
        env = os.environ.copy()
        env['JVJA_SKIP_ONCE'] = '1'
        env['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
        subprocess.Popen(command, executable=str(game / 'volleyball.exe'), cwd=game, env=env)
        log(game, 'game-restarted')


def cli(argv=None):
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument('--on-launch', action='store_true')
    group.add_argument('--helper', action='store_true')
    group.add_argument('--apply-package', action='store_true')
    p.add_argument('--game-dir', type=Path, required=True)
    p.add_argument('--parent', type=int)
    p.add_argument('--restart-command', default='')
    p.add_argument('--stage', type=Path)
    p.add_argument('--package', type=Path)
    a = p.parse_args(argv)
    game = a.game_dir.resolve()
    if a.apply_package:
        patch_main(['--game-dir', str(game), '--package', str(a.package), '--install', '--compatible'])
        return 0
    if not a.parent or a.parent <= 0:
        raise ValueError('A parent process is required')
    if a.helper:
        helper(game, a.stage, a.parent, a.restart_command)
        return 0
    return on_launch(game, a.parent, a.restart_command)
