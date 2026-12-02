"""Direct-launch and duplicate-process checks against the actual Steam installation."""
import json
from pathlib import Path
import subprocess
import time

from release_data import ROOT


def main():
    game = Path('F:/SteamLibrary/steamapps/common/just volleyball')
    command = [str(game / 'volleyball.exe'), '--headless', '--rendering-method', 'gl_compatibility',
               '--audio-driver', 'Dummy', '--quit-after', '240']
    with (ROOT / 'work/installed-direct.log').open('wb') as output:
        first = subprocess.Popen(command, cwd=game, stdout=output, stderr=output)
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            events = [json.loads(line) for line in (game / '.jvja/update.log').read_text(encoding='utf-8').splitlines()]
            if any(e['event'] == 'launch-check' and e.get('parent') == first.pid for e in events):
                break
            time.sleep(.5)
        else:
            raise TimeoutError('Installed game did not call the updater')
        start = time.monotonic()
        duplicate = subprocess.run(command, cwd=game, capture_output=True, timeout=15)
        duplicate_seconds = time.monotonic() - start
        first_kept_running = first.poll() is None
        result = first.wait(timeout=90)
    report = {'direct_exit_code': result, 'installed_dll_called_updater': True,
              'duplicate_exit_code': duplicate.returncode, 'duplicate_seconds': duplicate_seconds,
              'first_process_survived_duplicate': first_kept_running,
              'runtime_errors': (ROOT / 'work/installed-direct.log').read_text(encoding='utf-8', errors='replace').count('ERROR:')}
    (ROOT / 'evidence/auto-update-installed-startup.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))
    assert result == 0 and duplicate.returncode == 0 and first_kept_running and duplicate_seconds < 5
    assert report['runtime_errors'] == 0


if __name__ == '__main__':
    main()
