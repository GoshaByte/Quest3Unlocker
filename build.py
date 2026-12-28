#!/usr/bin/env python3
"""Build dist/Quest3Unlocker.exe as a single self-contained Windows executable.

Usage:
    python build.py

Requirements: Python 3.14 (64-bit) with pyinstaller, unicorn, lief installed.
Output: dist/Quest3Unlocker.exe
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'src')
DIST = os.path.join(HERE, 'dist')
BUILD = os.path.join(HERE, 'build')


def main():
    sep = ';' if os.name == 'nt' else ':'
    # Do not ship stale bytecode inside the tw data directory.
    for root, dirs, files in os.walk(SRC):
        for d in list(dirs):
            if d == '__pycache__':
                shutil.rmtree(os.path.join(root, d), ignore_errors=True)
                dirs.remove(d)

    cmd = [
        sys.executable, '-m', 'PyInstaller',
        '--noconfirm', '--clean',
        '--onefile', '--console',
        '--name', 'Quest3Unlocker',
        '--icon', os.path.join(SRC, 'assets', 'meta.ico'),
        '--distpath', DIST,
        '--workpath', BUILD,
        '--specpath', BUILD,
        '--paths', SRC,
        '--collect-all', 'unicorn',
        '--collect-all', 'lief',
        '--hidden-import', 'unicorn.arm64_const',
        '--exclude-module', 'tkinter',
        '--exclude-module', 'capstone',
        '--add-data', '%s%sassets' % (os.path.join(SRC, 'assets'), sep),
        '--add-data', '%s%stw' % (os.path.join(SRC, 'tw'), sep),
        os.path.join(SRC, 'main.py'),
    ]
    print('Running:', ' '.join(cmd), flush=True)
    subprocess.check_call(cmd)
    exe = os.path.join(DIST, 'Quest3Unlocker.exe')
    if not os.path.exists(exe):
        raise SystemExit('build failed: %s not found' % exe)
    print('\nBuilt %s (%d bytes)' % (exe, os.path.getsize(exe)), flush=True)


if __name__ == '__main__':
    main()
