# SPDX-License-Identifier: GPL-3.0-only
"""Compile the auditable shell helper with a local Android SDK and JDK."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def build(sdk, javac='javac', java='java'):
    sdk = Path(sdk)
    platforms = sorted((sdk / 'platforms').glob('android-*/android.jar'),
                       key=lambda path: int(path.parent.name.split('-')[-1]))
    compilers = sorted((sdk / 'build-tools').glob('*/lib/d8.jar'),
                       key=lambda path: tuple(int(part) for part in path.parents[1].name.split('.')))
    if not platforms or not compilers:
        raise ValueError('Android SDK platforms and build-tools with d8.jar are required')
    source = ROOT / 'tools/android/InputBridge.java'
    destination = ROOT / 'assets/gestures'
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='tt-tool-input-') as folder:
        temporary = Path(folder)
        classes = temporary / 'classes'
        classes.mkdir()
        subprocess.run([javac, '--release', '8', '-classpath', str(platforms[-1]),
                        '-d', str(classes), str(source)], check=True)
        compiled = sorted(str(path) for path in classes.rglob('*.class'))
        subprocess.run([java, '-cp', str(compilers[-1]), 'com.android.tools.r8.D8',
                        '--min-api', '23', '--lib', str(platforms[-1]),
                        '--output', str(temporary), *compiled], check=True)
        dex = (temporary / 'classes.dex').read_bytes()
    (destination / 'input-bridge.dex').write_bytes(dex)
    manifest = {
        'protocol': 1, 'min_sdk': 23, 'main_class': 'org.tttool.input.InputBridge',
        'sha256': sha256(dex).hexdigest(), 'source_sha256': sha256(source.read_bytes()).hexdigest(),
        'source': 'tools/android/InputBridge.java',
    }
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n', encoding='utf-8')
    print(f'Built {len(dex)} bytes; SHA-256 {manifest["sha256"]}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', default=os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT'))
    parser.add_argument('--javac', default=shutil.which('javac') or 'javac')
    parser.add_argument('--java', default=shutil.which('java') or 'java')
    args = parser.parse_args()
    if not args.sdk:
        parser.error('--sdk or ANDROID_HOME is required')
    build(args.sdk, args.javac, args.java)
