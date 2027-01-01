#!/usr/bin/env python3
"""Panther-only unlock with EnforceBootCountLimit bypass (no boot/vbmeta/system writes).

Writes the 0xA28-byte RPMB OVR0 state record (RPMB 0x1800) via the proven
keymaster64 ROP:
  +0x08  state bitfield: sets bit0 (unlocked) then bit1 (critical unlocked),
         preserving all other bits (e.g. 0x6014 -> 0x6015 -> 0x6017,
         or 0x601c -> 0x601d -> 0x601f on verity-enabled units)
  +0x9f8 unlocked-reboot-count: 1 -> 0 (Unlimited; BTMK sector 4 offset 0x1f8)

Read-only preflight verifies stock boot/vbmeta/system hashes (from q3_builds.json
for build 4183210031400610) and OVR0 pre-state. Works with any panther unit on
this build; auto-detects the connected adb device (or --serial / ANDROID_SERIAL).
On any write verification failure, the ROP attempts to revert the OVR0 sectors.
"""
import argparse
import json
import os
import shlex
import struct
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rop_unlock

PORT = 39527
TMP = '/tmp/opencode/panther_partitions'
BUILD = '4183210031400610'
SUPPORTED_BUILDS = ('4183210031400610', '4183210034000610')


def load_expected(slot='_a', build=BUILD):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'q3_builds.json')
    with open(path) as f:
        entry = json.load(f)['builds'][build]
    return {
        'boot' + slot: entry['boot_stock_sha256'],
        'vbmeta' + slot: entry['vbmeta_ota_sha256'],
        'system' + slot: entry['system_stock_sha256'],
    }


def adb(serial, *args):
    cmd = ['adb']
    if serial:
        cmd += ['-s', serial]
    return subprocess.check_output(cmd + list(args), text=True).strip()


SU_CANDIDATES = ('su', '/system/bin/su', '/system/xbin/su', '/data/local/tmp/su', '/debug_ramdisk/su')
_SU_CACHE = {}


def _adb_sh(serial, args, stdin_text=None, timeout=60):
    """Run adb shell args, returning (rc, stdout, stderr); never raises on exit code."""
    cmd = ['adb']
    if serial:
        cmd += ['-s', serial]
    cmd += ['shell'] + list(args)
    try:
        r = subprocess.run(cmd, input=stdin_text, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           text=True, timeout=timeout)
        return r.returncode, (r.stdout or ''), (r.stderr or '')
    except Exception as e:
        return -1, '', repr(e)


def detect_su(serial):
    """Find how this root provider exposes uid=0 (su -c, interactive su, su -c sh, su 0, root adbd)."""
    key = serial or ''
    if key in _SU_CACHE:
        return _SU_CACHE[key]
    info = None
    rc, out, err = _adb_sh(serial, ['id'])
    if 'uid=0' in out:
        info = {'style': 'shell', 'cand': None}
    if info is None:
        for cand in SU_CANDIDATES:
            for style, args, stdin in (
                ('cand_c', ['%s -c id' % cand], None),
                ('cand_sh', ['%s -c /system/bin/sh' % cand], 'id\nexit\n'),
                ('cand_interactive', [cand], 'id\nexit\n'),
                ('cand_user0', ['%s 0 id' % cand], None),
            ):
                rc, out, err = _adb_sh(serial, args, stdin_text=stdin, timeout=15)
                if 'uid=0' in out:
                    info = {'style': style, 'cand': cand}
                    break
            if info is not None:
                break
    _SU_CACHE[key] = info
    return info


def root_sh(serial, cmd, timeout=60):
    """Run a shell command as root via the detected su style; returns (rc, stdout, stderr)."""
    info = detect_su(serial) or {'style': 'cand_c', 'cand': 'su'}
    style = info['style']
    cand = info.get('cand') or 'su'
    if style == 'shell':
        return _adb_sh(serial, [cmd], timeout=timeout)
    if style == 'cand_c':
        return _adb_sh(serial, ['%s -c %s' % (cand, shlex.quote(cmd))], timeout=timeout)
    if style == 'cand_user0':
        return _adb_sh(serial, ['%s 0 /system/bin/sh -c %s' % (cand, shlex.quote(cmd))], timeout=timeout)
    prefix = cand if style == 'cand_interactive' else '%s -c /system/bin/sh' % cand
    return _adb_sh(serial, [prefix], stdin_text=cmd.rstrip('\n') + '\nexit\n', timeout=timeout)


def detect_serial():
    env = os.environ.get('ANDROID_SERIAL')
    if env:
        return env
    out = subprocess.check_output(['adb', 'devices'], text=True)
    ready = []
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == 'device':
            ready.append(parts[0])
    if len(ready) == 1:
        return ready[0]
    if not ready:
        raise RuntimeError('No authorized adb device found. Pass --serial <serial>.')
    raise RuntimeError('Multiple authorized adb devices (%s). Pass --serial <serial>.'
                       % ', '.join(ready))


def preflight(serial):
    def prop(key):
        return adb(serial, 'shell', 'getprop', key)
    assert prop('ro.product.device') == 'panther', 'not panther'
    build = prop('ro.build.version.incremental')
    if build not in SUPPORTED_BUILDS:
        raise RuntimeError('unsupported panther build %r (supported: %s)'
                           % (build, ', '.join(SUPPORTED_BUILDS)))
    slot = prop('ro.boot.slot_suffix')
    assert slot in ('_a', '_b'), 'unexpected slot %r' % slot
    assert prop('ro.boot.flash.locked') == '1', 'already unlocked?'
    assert prop('ro.boot.verifiedbootstate') == 'green', 'not green?'
    root = detect_su(serial)
    if root is None:
        raise RuntimeError('no usable root shell found (tried %s via "su -c", interactive su, '
                           '"su -c /system/bin/sh" and "su 0"); establish a root shell first'
                           % ', '.join(SU_CANDIDATES))
    print('[+] root shell: %s%s' % (root['style'], ' ' + root['cand'] if root.get('cand') else ''),
          flush=True)
    rc, rout, rerr = root_sh(serial, 'sha256sum /dev/block/by-name/boot%s /dev/block/by-name/vbmeta%s '
                             '/dev/block/mapper/system%s' % (slot, slot, slot))
    out = (rout or '') + ('\n' + rerr if (rerr or '').strip() else '')
    hashes = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        name = parts[1].split('/')[-1]
        hashes[name] = parts[0]
    expected = load_expected(slot, build)
    for part, want in expected.items():
        got = hashes.get(part)
        if got != want:
            raise RuntimeError('stock hash mismatch for %s: %s != %s (root style %s, rc=%s; raw output: %r)'
                               % (part, got, want, root['style'], rc, out[:600]))
    print('[+] preflight OK: panther %s slot %s locked/green, stock hashes intact'
          % (build, slot), flush=True)
    return build, slot


def dump_fn(serial):
    root_sh(serial, 'rm -f /data/local/tmp/rpmb_dump.bin; /data/local/tmp/rpmb_dump 8192 >/dev/null 2>&1')
    dst = os.path.join(TMP, 'rpmb_dump_bypass.bin')
    os.makedirs(TMP, exist_ok=True)
    subprocess.check_call(['adb', '-s', serial, 'pull', '/data/local/tmp/rpmb_dump.bin', dst],
                          stdout=subprocess.DEVNULL)
    return open(dst, 'rb').read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--serial', default=None, help='adb serial (default: auto-detect single device)')
    args = ap.parse_args()
    serial = args.serial or detect_serial()
    print('[*] target device: %s' % serial, flush=True)
    build, slot = preflight(serial)
    rop_unlock.init_tw('./tw')
    # Ensure cc_passthrough is running and TCP-forwarded.
    root_sh(serial, 'pkill -x cc_passthrough 2>/dev/null; sleep 0.3; setsid /data/local/tmp/cc_passthrough %d '
            '>/data/local/tmp/cc_pt_stdout.log 2>&1 < /dev/null &' % PORT)
    subprocess.check_call(['adb', '-s', serial, 'forward', 'tcp:%d' % PORT, 'tcp:%d' % PORT])
    tcp = None
    last_err = None
    for _attempt in range(10):
        time.sleep(1.0)
        try:
            tcp = rop_unlock.TcpIkm(port=PORT)
            break
        except Exception as _e:
            last_err = _e
    if tcp is None:
        rc, dout, derr = root_sh(serial, 'ls -l /data/local/tmp/cc_passthrough /data/local/tmp/rpmb_dump 2>&1; '
                                 'echo ---cc_pt_stdout---; tail -20 /data/local/tmp/cc_pt_stdout.log 2>/dev/null; '
                                 'echo ---ps---; ps -A | grep cc_passthrough')
        diag = ((dout or '') + ('\n' + derr if (derr or '').strip() else '')).strip()
        raise RuntimeError('cc_passthrough is not accepting connections on TCP %d (%s). It must exist and be '
                           'executable at /data/local/tmp/cc_passthrough (the wrapper auto-pushes the bundled '
                           'copy), and must survive the su session exit. Diagnostics:\n%s'
                           % (PORT, last_err, diag[:1500]))
    hit = rop_unlock.do_stage0(tcp)
    print('[+] stage-0', {k: hex(v) for k, v in hit.items()}, flush=True)
    res = rop_unlock.perform_bypass_unlock(tcp, hit, lambda: dump_fn(serial))
    print('[+] RESULT', res, flush=True)
    print('[+] Next: rb_bl bootloader; verify getvar unlocked=yes; erase metadata userdata vision misc; fastboot reboot', flush=True)


if __name__ == '__main__':
    main()
