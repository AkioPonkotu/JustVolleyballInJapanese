"""Build the tiny x64 ASI with MSVC (CI) or a supplied Zig compiler."""
import argparse
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]

def build(output, zig=None):
    output.mkdir(parents=True, exist_ok=True)
    source = ROOT / 'native/bootstrap.c'
    target = output / 'JVJA.asi'
    if zig:
        command = [str(zig), 'cc', '-target', 'x86_64-windows-gnu', '-shared', '-O2',
                   '-o', str(target), str(source), '-luser32']
    else:
        command = ['cl', '/nologo', '/LD', '/MT', '/O2', '/W4', str(source),
                   '/link', '/OUT:' + str(target)]
    subprocess.run(command, check=True, cwd=output)
    return target

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--zig', type=Path)
    a = p.parse_args()
    build(a.output.resolve(), a.zig.resolve() if a.zig else None)
