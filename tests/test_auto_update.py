import base64
import copy
import io
import json
import shutil
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import auto_update as updater
from pck import Pack, sha256
from release_data import digest
from update_security import verify_feed, unpack
import test_patch


def zipped(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            info = zipfile.ZipInfo('placeholder')
            info.filename = name
            archive.writestr(info, data)
    return buffer.getvalue()


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_patch.InstallTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.game, self.package = self.fixture.game, self.fixture.package
        (self.package / 'payload').mkdir()
        (self.package / 'text.diff').rename(self.package / 'payload/text.diff')
        manifest = updater.read_json(self.package / 'manifest.json')
        manifest['files'][0]['payload'] = 'payload/text.diff'
        updater.atomic_json(self.package / 'manifest.json', manifest)
        self.runtime = self.fixture.root / 'runtime'
        self.runtime.mkdir()
        for name in updater.RUNTIME_PATHS:
            (self.runtime / name).write_bytes(('old-' + name).encode())
        updater.atomic_json(self.runtime / 'versions.json', {'engine': '1', 'translation': '1'})
        self.guard = patch('auto_update.game_not_running')
        self.guard.start(); self.addCleanup(self.guard.stop)
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes_raw().hex()
        guard = patch('auto_update.verify_feed', side_effect=lambda raw, minimum=0: verify_feed(raw, minimum, self.public))
        guard.start(); self.addCleanup(guard.stop)

    def install(self):
        updater.manual_action(self.game, self.package, '--install', True, self.runtime)

    def feed(self):
        manifest = updater.read_json(self.package / 'manifest.json')
        runtime_files = {name: ('new-' + name).encode() for name in updater.RUNTIME_PATHS}
        runtime_zip = zipped(runtime_files)
        patch_zip = zipped({p.relative_to(self.package).as_posix(): p.read_bytes() for p in self.package.rglob('*') if p.is_file()})
        self.archives = {'runtime': runtime_zip, 'patch': patch_zip}
        def component(name):
            data = self.archives[name]
            return {'url': name, 'size': len(data), 'sha256': sha256(data)}
        return {'schema': 1, 'sequence': 10, 'issued': int(time.time()) - 1, 'expires': int(time.time()) + 1000,
                'versions': {'engine': '2', 'translation': '2', 'apply_protocol': 1},
                'runtime': component('runtime') | {'files': {name: sha256(data) for name, data in runtime_files.items()}},
                'patches': [component('patch') | {'exe_sha256': manifest['original_exe_sha256'],
                    'pck_sha256': manifest['original_pck_sha256'], 'manifest_sha256': digest(self.package / 'manifest.json')}]}

    def signed(self, feed):
        raw = json.dumps(feed).encode()
        return json.dumps({'payload': base64.b64encode(raw).decode(),
                           'signature': base64.b64encode(self.key.sign(raw)).decode()}).encode()

    def fetch(self, url, limit, size):
        return self.archives[url]

    def snapshot(self):
        return {name: (self.game / name).read_bytes() if (self.game / name).is_file() else None for name in updater.BASE_PATHS}

    def test_signed_feed_rejects_tamper_wrong_key_expiry_and_replay(self):
        feed = self.feed()
        raw = self.signed(feed)
        self.assertEqual(verify_feed(raw, 10, self.public)['sequence'], 10)
        with self.assertRaises(InvalidSignature):
            verify_feed(raw, 0, Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex())
        with self.assertRaises(ValueError):
            verify_feed(raw, 11, self.public)
        with self.assertRaises(ValueError):
            verify_feed(raw, 0, self.public, now=feed['expires'])
        envelope = json.loads(raw)
        envelope['payload'] = base64.b64encode(b'{}').decode()
        with self.assertRaises(InvalidSignature):
            verify_feed(json.dumps(envelope), 0, self.public)

    def test_translation_and_engine_update_and_uninstall(self):
        self.install()
        # New translation against the same original build; only resource differs.
        import bsdiff4
        payload = bsdiff4.diff(b'English', '新しい翻訳'.encode())
        (self.package / 'payload/text.diff').write_bytes(payload)
        manifest = updater.read_json(self.package / 'manifest.json')
        manifest['files'][0].update(payload_sha256=sha256(payload), result_sha256=sha256('新しい翻訳'.encode()))
        updater.atomic_json(self.package / 'manifest.json', manifest)
        feed = self.feed()
        stage = updater.stage_update(self.game, self.signed(feed), self.fetch)
        engine_calls = []
        def run_engine(command, **kwargs):
            engine_calls.append(command)
            self.assertEqual(Path(command[0]), stage / 'runtime/updater.exe')
            updater.patch_main(command[2:] + ['--install'])
        with patch('auto_update.subprocess.run', side_effect=run_engine):
            updater.apply_staged(self.game, stage)
        self.assertEqual(len(engine_calls), 1)
        self.assertEqual(Pack((self.game / 'volleyball.pck').read_bytes(), bytes(range(32))).read('text.txt'), '新しい翻訳'.encode())
        self.assertEqual((self.game / '.jvja/updater.exe').read_bytes(), b'new-updater.exe')
        self.assertIsNone(updater.stage_update(self.game, self.signed(feed), self.fetch))
        updater.manual_action(self.game, self.package, '--restore')
        self.assertEqual((self.game / 'volleyball.pck').read_bytes(), self.fixture.original)
        for relative in updater.RUNTIME_PATHS.values():
            self.assertFalse((self.game / relative).exists())
        self.assertFalse(updater.state_for(self.game)['enabled'])

    def test_failure_after_runtime_swap_restores_all_previous_files(self):
        self.install()
        before = self.snapshot()
        feed = self.feed()
        stage = updater.stage_update(self.game, self.signed(feed), self.fetch)
        with patch('auto_update.cache_package', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                updater.apply_staged(self.game, stage)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.game / '.jvja/transaction.json').exists())

    def test_engine_failure_after_pck_change_rolls_back(self):
        self.install()
        state = updater.state_for(self.game); state['patch_manifest'] = 'old'
        updater.atomic_json(self.game / '.jvja/state.json', state)
        before = self.snapshot()
        stage = updater.stage_update(self.game, self.signed(self.feed()), self.fetch)
        def broken_engine(*args, **kwargs):
            (self.game / 'volleyball.pck').write_bytes(b'half written')
            raise OSError('engine crashed')
        with patch('auto_update.subprocess.run', side_effect=broken_engine):
            with self.assertRaises(OSError):
                updater.apply_staged(self.game, stage)
        self.assertEqual(self.snapshot(), before)

    def test_corrupt_download_and_unsupported_game_do_not_mutate(self):
        self.install()
        before = self.snapshot()
        raw = self.signed(self.feed())
        with self.assertRaisesRegex(ValueError, 'checksum'):
            updater.stage_update(self.game, raw, lambda *args: b'corrupt')
        self.assertEqual(self.snapshot(), before)
        (self.game / 'volleyball.exe').write_bytes(b'new game')
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, '対応待ち'):
            updater.stage_update(self.game, raw, self.fetch)
        self.assertEqual(self.snapshot(), before)

    def test_network_failure_keeps_compatible_installation(self):
        self.install()
        before = self.snapshot()
        with patch('auto_update.download', side_effect=TimeoutError('offline')), patch('auto_update.notify') as notice:
            self.assertEqual(updater.on_launch(self.game, 123, ''), 0)
            notice.assert_not_called()
        self.assertEqual(self.snapshot(), before)

    def test_disable_retains_translation_and_dll_conflict_is_preserved(self):
        (self.game / 'winmm.dll').write_bytes(b'other mod')
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, '上書き'):
            self.install()
        self.assertEqual(self.snapshot(), before)
        (self.game / 'winmm.dll').unlink()
        self.install()
        updater.manual_action(self.game, self.package, '--install', False)
        self.assertTrue(updater.installed_compatible(self.game))
        self.assertFalse((self.game / 'winmm.dll').exists())

    def test_two_updaters_cannot_acquire_same_lock(self):
        with updater.locked(self.game):
            with self.assertRaisesRegex(ValueError, '動作中'):
                with updater.locked(self.game):
                    self.fail('double lock acquired')

    def test_auto_update_can_be_removed_even_after_unsupported_game_update(self):
        self.install()
        (self.game / 'volleyball.exe').write_bytes(b'unsupported new game')
        before = {name: (self.game / name).read_bytes() for name in ('volleyball.exe', 'volleyball.pck', 'volleyball.pck.ja-backup')}
        updater.manual_action(self.game, self.package, '--disable-auto-update', auto=True, runtime=self.runtime)
        self.assertEqual({name: (self.game / name).read_bytes() for name in before}, before)
        self.assertFalse(updater.state_for(self.game)['enabled'])
        for path in updater.RUNTIME_PATHS.values():
            self.assertFalse((self.game / path).exists())
        self.assertFalse((self.game / '.jvja/cache').exists())

    def test_archive_rejects_traversal_backslash_and_duplicate_names(self):
        for files in ({'../escape': b'bad'}, {'C:/evil': b'bad'}, {'x\\evil': b'bad'}, {'a': b'a', 'A': b'b'}):
            with self.subTest(files=list(files)):
                with self.assertRaises(ValueError):
                    unpack(zipped(files), self.fixture.root / 'extract')

    def test_interrupted_transaction_recovers_on_next_attempt(self):
        self.install()
        before = self.snapshot()
        # Simulate abrupt termination leaving the already flushed journal behind.
        with updater.transaction(self.game):
            journal = (self.game / '.jvja/transaction.json').read_bytes()
            saved = self.fixture.root / 'interrupted-recovery'
            shutil.copytree(self.game / '.jvja/recovery', saved)
        shutil.copytree(saved, self.game / '.jvja/recovery')
        (self.game / 'volleyball.pck').write_bytes(b'interrupted')
        (self.game / '.jvja/transaction.json').write_bytes(journal)
        updater.recover(self.game)
        self.assertEqual(self.snapshot(), before)

    def test_damaged_recovery_snapshot_is_rejected_before_restoring_any_file(self):
        self.install()
        manager = updater.transaction(self.game)
        manager.__enter__()
        (self.game / '.jvja/recovery/volleyball.pck').write_bytes(b'corrupt recovery')
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, 'snapshot checksum'):
            updater.recover(self.game)
        self.assertEqual(self.snapshot(), before)
        self.assertTrue((self.game / '.jvja/transaction.json').exists())
        # Repair only the simulated damage so the test context can cleanly close.
        (self.game / '.jvja/recovery/volleyball.pck').write_bytes(before['volleyball.pck'])
        manager.__exit__(None, None, None)

    def test_helper_never_restarts_if_original_process_did_not_exit(self):
        with patch('auto_update.wait_parent', side_effect=TimeoutError('still running')), patch('auto_update.subprocess.Popen') as start:
            with self.assertRaises(TimeoutError):
                updater.helper(self.game, None, 123, 'volleyball.exe')
            start.assert_not_called()


if __name__ == '__main__':
    unittest.main()
