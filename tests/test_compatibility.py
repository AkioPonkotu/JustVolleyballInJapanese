"""Unknown builds keep updated resources while translating matching resources."""
import contextlib
import io
import struct
from unittest.mock import patch
import unittest

import bsdiff4

import test_auto_update
import test_patch
from pck import Pack, sha256
import auto_update as updater
from patch_game import main as patch_main, COMPATIBILITY_REQUIRED
from project_config import set_string


class CompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_patch.InstallTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.game, self.package = self.fixture.game, self.fixture.package
        self.key = bytes(range(32))
        self.live = self.game / 'volleyball.pck'
        self.replace_original({'optional.txt': b'old optional'})
        manifest = updater.read_json(self.package / 'manifest.json')
        manifest['original_pck_sha256'] = sha256(self.live.read_bytes())
        payload = bsdiff4.diff(b'old optional', '任意の翻訳'.encode())
        (self.package / 'optional.diff').write_bytes(payload)
        manifest['files'].append({'path': 'optional.txt', 'payload': 'optional.diff', 'mode': 'bsdiff',
                                  'payload_sha256': sha256(payload), 'source_sha256': sha256(b'old optional'),
                                  'result_sha256': sha256('任意の翻訳'.encode())})
        updater.atomic_json(self.package / 'manifest.json', manifest)

    def replace_original(self, replacements):
        temp = self.game / 'new.pck'
        Pack(self.live.read_bytes(), self.key).write_patched(temp, replacements)
        temp.replace(self.live)

    def install(self):
        with contextlib.redirect_stdout(io.StringIO()):
            patch_main(['--game-dir', str(self.game), '--package', str(self.package), '--install', '--compatible'])

    def receipt(self):
        return updater.read_json(self.game / 'volleyball-ja-receipt.json')

    def test_changed_optional_resource_is_preserved_and_new_build_restores(self):
        self.replace_original({'optional.txt': b'new English', 'new.txt': b'new content'})
        original = self.live.read_bytes()
        self.install()
        pack = Pack(self.live.read_bytes(), self.key)
        self.assertEqual(pack.read('text.txt'), '日本語'.encode())
        self.assertEqual(pack.read('optional.txt'), b'new English')
        self.assertEqual(pack.read('new.txt'), b'new content')
        self.assertEqual(self.receipt()['mode'], 'compatible')
        self.assertEqual(self.receipt()['skipped_files'], ['optional.txt'])
        self.install()
        self.assertEqual((self.game / 'volleyball.pck.ja-backup').read_bytes(), original)
        patch_main(['--game-dir', str(self.game), '--restore'])
        self.assertEqual(self.live.read_bytes(), original)

    def test_changed_initialization_rejects_before_writing(self):
        self.replace_original({'text.txt': b'changed initialization'})
        before = self.live.read_bytes()
        with self.assertRaisesRegex(ValueError, '初期化'):
            self.install()
        self.assertEqual(self.live.read_bytes(), before)
        self.assertFalse((self.game / 'volleyball.pck.ja-backup').exists())
        self.assertFalse((self.game / 'volleyball.pck.ja-tmp').exists())

    def test_corrupt_skipped_payload_is_still_rejected(self):
        self.replace_original({'optional.txt': b'new English'})
        (self.package / 'optional.diff').write_bytes(b'corrupt')
        with self.assertRaisesRegex(ValueError, 'Corrupt patch payload'):
            self.install()

    def test_unknown_exe_preserves_verified_original_on_reinstall(self):
        self.install()
        original = (self.game / 'volleyball.pck.ja-backup').read_bytes()
        exe = self.game / 'volleyball.exe'
        exe.write_bytes(exe.read_bytes() + b'new exe code')
        self.install()
        self.assertEqual(self.receipt()['mode'], 'compatible')
        self.assertEqual(self.receipt()['exe_sha256'], sha256(exe.read_bytes()))
        self.assertEqual((self.game / 'volleyball.pck.ja-backup').read_bytes(), original)
        self.assertTrue(updater.installed_compatible(self.game))

    def test_pck_update_archives_old_backup_and_receipt(self):
        self.install()
        old_receipt = self.receipt()
        self.live.write_bytes((self.game / 'volleyball.pck.ja-backup').read_bytes())
        self.replace_original({'optional.txt': b'updated game'})
        original = self.live.read_bytes()
        self.install()
        self.assertEqual((self.game / 'volleyball.pck.ja-backup').read_bytes(), original)
        archived = next(self.game.glob('volleyball.pck.ja-backup.previous-*'))
        self.assertEqual(sha256(archived.read_bytes()), old_receipt['original_sha256'])

    def test_missing_optional_resource_is_skipped(self):
        manifest = updater.read_json(self.package / 'manifest.json')
        manifest['files'][1]['path'] = 'removed.txt'
        updater.atomic_json(self.package / 'manifest.json', manifest)
        self.replace_original({'new.txt': b'new game'})
        self.install()
        self.assertEqual(self.receipt()['skipped_files'], ['removed.txt'])

    def test_legacy_manifest_requires_real_bootstrap_and_fonts(self):
        manifest = updater.read_json(self.package / 'manifest.json')
        del manifest['compatibility_required']
        updater.atomic_json(self.package / 'manifest.json', manifest)
        self.replace_original({'new.txt': b'new game'})
        with self.assertRaisesRegex(ValueError, '初期化'):
            self.install()

    def test_wrong_decryption_key_is_rejected(self):
        (self.game / 'volleyball.exe').write_bytes(b'x' * 32)
        with self.assertRaises(ValueError):
            self.install()
        self.assertFalse((self.game / 'volleyball.pck.ja-backup').exists())

    def test_added_resource_conflict_is_rejected(self):
        manifest = updater.read_json(self.package / 'manifest.json')
        manifest['files'].append({'path': 'foreign.txt', 'mode': 'add', 'payload': 'optional.diff',
                                  'payload_sha256': sha256((self.package / 'optional.diff').read_bytes())})
        updater.atomic_json(self.package / 'manifest.json', manifest)
        self.replace_original({'foreign.txt': b'new game resource'})
        with self.assertRaisesRegex(ValueError, 'already exists'):
            self.install()

    def bootstrap_package(self):
        config = set_string(b'ECFG' + struct.pack('<I', 0), 'application/config/name', 'fixture')
        self.replace_original({'project.binary': config, 'game/core/game_config.gdc': b'new game config'})
        manifest = updater.read_json(self.package / 'manifest.json')
        manifest['compatibility_required'] = COMPATIBILITY_REQUIRED
        for index, path in enumerate(COMPATIBILITY_REQUIRED):
            payload = b'asset'
            item = {'path': path, 'mode': 'add'}
            if path.endswith('game_config.gdc'):
                payload = bsdiff4.diff(b'old game config', b'old patched config')
                item.update(mode='bsdiff', source_sha256=sha256(b'old game config'))
            name = f'bootstrap-{index}.bin'
            (self.package / name).write_bytes(payload)
            item.update(payload=name, payload_sha256=sha256(payload),
                        result_sha256=sha256(b'old patched config' if item['mode'] == 'bsdiff' else payload))
            manifest['files'].append(item)
        updater.atomic_json(self.package / 'manifest.json', manifest)
        return config

    def test_changed_game_config_uses_independent_bootstrap_and_preserves_settings(self):
        config = self.bootstrap_package()
        self.replace_original({'optional.txt': b'new English'})
        original = self.live.read_bytes()
        self.install()
        pack = Pack(self.live.read_bytes(), self.key)
        self.assertEqual(pack.read('text.txt'), '日本語'.encode())
        self.assertEqual(pack.read('optional.txt'), b'new English')
        self.assertEqual(pack.read('game/core/game_config.gdc'), b'new game config')
        self.assertIn(b'autoload/JVJACompatibility', pack.read('project.binary'))
        self.assertIn(config[8:], pack.read('project.binary'))
        self.assertIn(b'bootstrap.gd', pack.read('jvja/compatibility_init.gd'))
        self.assertIn('game/core/game_config.gdc', self.receipt()['skipped_files'])
        self.install()
        patch_main(['--game-dir', str(self.game), '--restore'])
        self.assertEqual(self.live.read_bytes(), original)

    def test_independent_bootstrap_requires_all_verified_assets(self):
        self.bootstrap_package()
        manifest = updater.read_json(self.package / 'manifest.json')
        manifest['files'] = [item for item in manifest['files'] if item['path'] != 'jvja/messages.json']
        updater.atomic_json(self.package / 'manifest.json', manifest)
        with self.assertRaisesRegex(ValueError, '初期化'):
            self.install()

    def test_independent_bootstrap_conflicts_and_unknown_config_fail_before_write(self):
        self.bootstrap_package()
        for replacement in ({'project.binary': b'unknown format'},
                            {'jvja/compatibility_init.gd': b'foreign mod'}):
            with self.subTest(replacement=replacement):
                self.replace_original(replacement)
                before = self.live.read_bytes()
                with self.assertRaises(ValueError):
                    self.install()
                self.assertEqual(self.live.read_bytes(), before)
                self.assertFalse((self.game / 'volleyball.pck.ja-backup').exists())


class AutomaticCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_auto_update.UpdateTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.game = self.fixture.game

    def test_signed_fallback_applies_once_then_upgrades_to_full_support(self):
        t = self.fixture
        t.install()
        # Steam supplied a new PCK with an additional resource; EXE is unchanged.
        new = self.game / 'new.pck'
        Pack(t.fixture.original, bytes(range(32))).write_patched(new, {'new.txt': b'new English'})
        new.replace(self.game / 'volleyball.pck')
        original_hash = updater.digest(self.game / 'volleyball.pck')
        raw = t.signed(t.feed())
        stage = updater.stage_update(self.game, raw, t.fetch)
        self.assertTrue(updater.read_json(stage / 'plan.json')['compatible'])
        def run_engine(command, **kwargs):
            updater.patch_main(command[2:] + ['--install', '--compatible'])
        with patch('auto_update.subprocess.run', side_effect=run_engine):
            updater.apply_staged(self.game, stage)
        receipt = updater.read_json(self.game / 'volleyball-ja-receipt.json')
        self.assertEqual(receipt['mode'], 'compatible')
        self.assertEqual(receipt['original_sha256'], original_hash)
        self.assertIsNone(updater.stage_update(self.game, raw, lambda *args: self.fail('download loop')))
        # Publish a fully supported package for this actual original PCK.
        manifest = updater.read_json(t.package / 'manifest.json')
        manifest['original_pck_sha256'] = original_hash
        updater.atomic_json(t.package / 'manifest.json', manifest)
        feed = t.feed(); feed['sequence'] += 1
        stage = updater.stage_update(self.game, t.signed(feed), t.fetch)
        self.assertFalse(updater.read_json(stage / 'plan.json')['compatible'])
        with patch('auto_update.subprocess.run', side_effect=run_engine):
            updater.apply_staged(self.game, stage)
        self.assertEqual(updater.read_json(self.game / 'volleyball-ja-receipt.json')['mode'], 'full')
        self.assertEqual(updater.digest(self.game / 'volleyball.pck.ja-backup'), original_hash)

    def test_staged_game_change_is_rejected_before_mutation(self):
        t = self.fixture
        t.install()
        (self.game / 'volleyball.exe').write_bytes(bytes(range(32)) + b'new code')
        stage = updater.stage_update(self.game, t.signed(t.feed()), t.fetch)
        (self.game / 'volleyball.exe').write_bytes(bytes(range(32)) + b'another update')
        before = t.snapshot()
        with self.assertRaisesRegex(ValueError, 'Game changed'):
            updater.apply_staged(self.game, stage)
        self.assertEqual(t.snapshot(), before)

    def test_an_incompatible_candidate_does_not_hide_a_matching_one(self):
        t = self.fixture
        t.install()
        (self.game / 'volleyball.exe').write_bytes(bytes(range(32)) + b'new code')
        feed = t.feed()
        feed['patches'].insert(0, feed['patches'][0] | {'manifest_sha256': '0' * 64})
        stage = updater.stage_update(self.game, t.signed(feed), t.fetch)
        self.assertEqual(updater.read_json(stage / 'plan.json')['manifest_sha256'], feed['patches'][1]['manifest_sha256'])

    def test_compatibility_apply_failure_rolls_back_new_game_and_old_metadata(self):
        t = self.fixture
        t.install()
        new = self.game / 'new.pck'
        Pack(t.fixture.original, bytes(range(32))).write_patched(new, {'new.txt': b'new English'})
        new.replace(self.game / 'volleyball.pck')
        before = t.snapshot()
        stage = updater.stage_update(self.game, t.signed(t.feed()), t.fetch)
        def run_engine(command, **kwargs):
            updater.patch_main(command[2:] + ['--install', '--compatible'])
        with patch('auto_update.subprocess.run', side_effect=run_engine), \
                patch('auto_update.cache_package', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                updater.apply_staged(self.game, stage)
        self.assertEqual(t.snapshot(), before)
        self.assertFalse(list(self.game.glob('volleyball.pck.ja-backup.previous-*')))

    def test_incompatible_initialization_continues_launch_without_helper(self):
        t = self.fixture
        t.install()
        (self.game / 'volleyball.exe').write_bytes(b'changed encryption key')
        raw = t.signed(t.feed())
        before = t.snapshot()
        with patch('auto_update.download', return_value=raw), \
                patch('auto_update.fetch_component', side_effect=lambda component, fetch: t.archives[component['url']]), \
                patch('auto_update.notify') as notice, patch('auto_update.spawn_helper') as helper:
            self.assertEqual(updater.on_launch(self.game, 123, ''), 0)
            helper.assert_not_called()
            notice.assert_called_once()
        self.assertEqual(t.snapshot(), before)


if __name__ == '__main__':
    unittest.main()
