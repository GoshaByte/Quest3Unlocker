# Quest 3S (`panther`) critical unlock engine

Adds **Meta Quest 3S (`panther`)** support for Horizon OS builds
**`4183210031400610`** (kernel `5.10.252-ge3ce31dc3774`) and
**`4183210034000610`** (kernel `5.10.252-g7372e2d97607`), both display
`UP1A.231005.007.A1` / Android 14, without patching or flashing `boot`,
`vbmeta`, `system`, `xbl`, `abl`, `tz`, or `hyp`.

## Supported builds

| Build | Kernel | boot sha256 | system sha256 | vbmeta (64K) | vbmeta_system (64K) |
| --- | --- | --- | --- | --- | --- |
| `4183210031400610` | `5.10.252-ge3ce31dc3774` | `ac0c3bf2…a493f3` | `ad027ef2…7b0b02b6` | `a0b1c047…e9bf34a` | `2e814c1f…59ebd` |
| `4183210034000610` | `5.10.252-g7372e2d97607` | `3dd31c34…ac4edd` | `1058dace…f5dc3e` | `81028f1e…b50753` | `36fcc9ba…824a49` |

Both builds share byte-identical `keymaster` (380,928 B OTA image, padded to the
524,288 B partition = `tw/bootchain_5314/keymaster_b.img`) and `tz` (3,702,784 B
OTA image, padded to 4,194,304 B = `tw/bootchain_5314/tz_b.img`) partitions; the
`vbmeta` / `vbmeta_system` OTA images (8,192 / 4,096 B) are zero-padded to their
65,536-byte GPT partitions for the registry hashes, matching the digits verified on
the 3140 OTA. `4183210034000610` data is derived from the OTA linked in issue #39
(`q3s_4183210034000610.zip`). Full hashes: `assets/q3_builds.json`.

## Why panther needs different handling

Upstream QuestUnlocker (`eureka`/`hollywood`) flashes patched `boot` and
`vbmeta` after the RPMB write. On `panther` build `4183210031400610`, ABL's
`EnforceBootCountLimit` (`0x443d0`) checks the `unlocked-reboot-count` field
at RPMB `OVR0 +0x9f8`: if it is `1`, ABL auto-relocks and wipes userdata on
the first reboot after unlock. A signed Meta unlock script (record `0x0B`)
sets that field to `0` ("Unlimited"). Our engine sets the same field directly
via the existing keymaster64 ROP, so **no boot/vbmeta/system modification is
required** and the device boots orange with `fastboot getvar unlocked: yes`
and `Device critical unlocked: true`.

## Changes relative to upstream

- **New `engines/panther/src/` engine:**
  - `panther_bypass_unlock.py`: auto-detects the connected authorized adb
    device (or `--serial` / `ANDROID_SERIAL`), verifies `ro.product.device ==
    panther`, `ro.build.version.incremental` in `SUPPORTED_BUILDS`
    (`4183210031400610`, `4183210034000610`), locked/green state, and the active
    slot's (`_a` or `_b`) stock `boot`/`vbmeta`/`system` hashes loaded from
    `assets/q3_builds.json` for that build (expected-hash keys follow the detected
    slot suffix; v2.7.2). Starts
    `cc_passthrough`, forwards TCP 39527, runs `do_stage0`, then
    `perform_bypass_unlock`.
  - `panther_relock.py`: restores the locked state and `unlocked-reboot-count
    = 1` (verify stock partitions first; a factory wipe is normally needed
    afterwards because `/data` FBE keys are bound to the unlocked state).
  - `rop_unlock.py`:
    - Generic OVR0 preflight: validates magic `OVR0`, record size `0xA28`,
      and the exact allowed nonzero-byte subset in sector 0; requires
      bit0/bit1 clear (locked) or set (critical unlocked) and count `1`/`0`.
      No hardcoded serial, no hardcoded flags literal.
    - **Bit-preserving writes:** `flags_pre | 0x01`, then `flags_pre | 0x03`
      for unlock, and `flags_pre & ~0x03` for relock. This preserves bit3
      (`Verity mode`, seen as locked baseline `0x601c` on some units) and any
      other policy bits instead of clobbering them. Verified baselines:
      `0x6014 -> 0x6015 -> 0x6017` and `0x601c -> 0x601d -> 0x601f`.
    - Writes `unlocked-reboot-count (+0x9f8)` via BTMK sector 4 (`a0 =
      4 * 0x200 = 0x800`; `SUB_WRITE_BTMK` takes a **byte offset**, not a
      sector index), with read-only ROP + independent EL1 RPMB dump
      cross-check and automatic revert on verification failure.
  - `tw/`: keymaster64 ROP chain builder and stage-0 symbols (reused from the
    upstream keymaster64 ROP technique, ported to panther's `keymaster_a` /
    `tz_a`, which are code-identical to eureka 5314).

## Prerequisites (per-boot)

`panther` build `4183210031400610` requires a temporary root shell to run
`cc_passthrough` and `rpmb_dump` as root. Verified on-device with BUFFTER /
PryanikQuestROOT (`wq7x_kprobe` KASLR leak + `wq7x_run` CVE-2026-52910).
Push `/data/local/tmp/{cc_passthrough,rpmb_dump}` before each run (QuestUnlocker
v2.8.1+ pushes the bundled copies automatically before launching the engine); root
is per-boot and `/data/local/tmp` payloads persist across reboots.

## Verification on physical hardware

- `fastboot getvar unlocked: yes`, `Device unlocked: true`,
  `Device critical unlocked: true`, `Verity mode: false` (or `true` on
  `0x1c` baseline units), `ro.boot.flash.locked=0`,
  `ro.boot.verifiedbootstate=orange`.
- RPMB diff across the entire 2 MB dump: only byte `+0x08` (flags) and the
  4 bytes at `+0x9f8` (reboot count) changed; all other bytes identical.
- Stock `boot_a`, `vbmeta_a`, `system_a`, `abl`, `xbl`, `tz`, `hyp`, `devinfo`
  untouched. Reversibility confirmed via `panther_relock.py`.

## Root shell handling (v2.7.1)

Root providers expose `su` differently (Magisk-style `su -c`, interactive `su` on stdin,
`su -c /system/bin/sh`, AOSP-style `su 0`, a root adbd, or a `su` binary only at
`/system/bin/su`, `/system/xbin/su`, `/data/local/tmp/su` or `/debug_ramdisk/su`).
Both `panther_bypass_unlock.py` and `panther_relock.py` now detect the working style once
(`detect_su`) and run every root command through it (`root_sh`): the preflight stock-hash
check, the `rpmb_dump` capture and the `cc_passthrough` start. On a stock-hash mismatch
the error now includes the detected root style, exit code and raw output instead of only
`None != <hash>`, and `[+] root shell: <style> <candidate>` is logged after detection.

## Connection handling (v2.8.1)

After starting `cc_passthrough` the engine forwards TCP 39527 and retries the
`TcpIkm` hello for up to ~10 s. If it never answers, the error lists
`/data/local/tmp/cc_passthrough` + `rpmb_dump`, the tail of `cc_pt_stdout.log` and
`ps -A | grep cc_passthrough` instead of a bare `TCP EOF` traceback. The wrapper
(`QuestUnlocker`) also pushes the bundled `cc_passthrough`/`rpmb_dump` binaries to
`/data/local/tmp` before every Quest 3S unlock or `--panther-relock` run.

## Limitations / safety

- Build-locked to the builds registered in `assets/q3_builds.json`
  (`4183210031400610`, `4183210034000610`; keymaster64/TZ code identity is
  checked at runtime by `do_stage0`). Other panther builds are rejected before
  any write.
- No Meta RSA-PSS unlock token is forged; no efuse/XBL Secure Boot bypass.
- `enforcing` SELinux / root is not persistent; only the RPMB state is.
- Only run on a headset you own; first unlock wipes `/data` (FBE keys bound
  to locked state).
