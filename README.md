# QuestUnlocker (GoshaByte/Quest3Unlocker)

[![Repository](https://img.shields.io/badge/GitHub-GoshaByte%2FQuest3Unlocker-blue)](https://github.com/GoshaByte/Quest3Unlocker)

Add nox.games on Discord for any Inquiries.

This repository (`GoshaByte/Quest3Unlocker`) now hosts **QuestUnlocker v2.3.0** - one Windows executable (or Linux source mode) that **auto-detects** a connected Meta headset and runs the matching bootloader unlock flow. The previous Quest 3-only 1.0.2 source is preserved in git history and as `sources/Quest3Unlocker-source.zip`.

| Headset | Codename | Supported firmware | Engine | What it does |
| --- | --- | --- | --- | --- |
| **Meta Quest 2** | `hollywood` | build **`52371960023100150`** (`UP1A.231005.007.A1`, kernel `4.19.325-cip132-st16-g78e749c3966f`), **128GB + 256GB** models — **or** build **`52242990024200150`** (`UP1A.231005.007.A1`, kernel `4.19.325-cip128-st12-g49638c7a8637`) **when an existing root shell (`su` uid 0) is available** (root bootstrap uses `/proc/kallsyms`, skips the uinput temp-root stage, and loads the build-matched `k3rw` module) | Quest 2 engine | Keymaster64 TA `0x10B` DER chain + single authenticated `0x203` write **critically unlocks** (sets unlock + critical bits: byte8 `0x1C -> 0x1F` 128GB, `0x14 -> 0x17` 256GB; already normally-unlocked `0x1D`/`0x15` upgraded to critical without wipe). Flashes active-slot `vbmeta`/`vbmeta_system`/`vbmeta_vendor` with **`flags=3`** (AVB verification + dm-verity disabled; stock OTA images, byte 123 changed), clears the `misc` BCB, and on first-time unlock wipes `metadata`/`userdata`/`vision` (factory reset; old locked-state keys cannot decrypt while unlocked). **`boot`/`system` untouched.** `--fix-recovery` repairs a stuck recovery boot (`--wipe-data` to also factory-reset); `--restore` reflashes stock vbmeta and returns to your own locked baseline. |
| **Meta Quest 3** | `eureka` | **27 builds** from **`52433670017700520`** to **`53145330044500520`** (all display `UP1A.231005.007.A1`, Android 14; identical keymaster/TZ LOAD code) | Quest 3 engine | Tiramisu temp root (`53145330037100520`) or **Cranberry** CVE-2026-98276 runtime root on Windows (`53145330044500520`; by Jamman101213) or existing root -> keymaster64 ROP unlock `0x1c -> 0x1d -> 0x1f` -> 4-block `/system` patch -> flash patched `boot` + `vbmeta` (disable verity/verification); per-build vbmeta/syspatch data bundled, runtime boot-image patching for builds without a bundled boot image; first-time unlock wipes `metadata`/`userdata`/`vision`. |

Any other model, codename or firmware (Quest Pro, Quest 3S, wrong build, modded boot/vbmeta for the Quest 2 flow, etc.) is **rejected before anything is changed**.

> [!CAUTION]
> - This exploit is **ONLY** support on Quest 3 and Quest 2, all other headsets are unsupported.
> - **Quest 3 first-time unlock ERASES ALL USER DATA AND APPS** (`metadata`, `userdata`, `vision` are wiped for the locked -> unlocked transition so Android can create fresh unlocked keys). Back up first. Already-unlocked Quest 3 headsets are not wiped.
> - **Quest 2 unlock IS UNRELIABLE, run it on your Quest 2 at your own risk.**
> - **Quest 2 first-time unlock ERASES ALL USER DATA AND APPS** (`metadata`, `userdata`, `vision` are wiped in fastboot after the RPMB unlock, same as Quest 3): the stock TEE binds existing `/data` keys to the locked green state, so old data cannot be decrypted while unlocked and the headset would otherwise loop into recovery ("Can't load Android system. Your data may be corrupt"). Already-unlocked headsets are not wiped (running the tool on a normally-unlocked Quest 2 upgrades it to critical unlock). `boot`/`system` are untouched.
> - **Critical unlock is applied** (`Device critical unlocked: true`, RPMB byte8 bit 1) on both first-time unlock and the regular->critical upgrade. **Never flash unsigned/modified `xbl*`, `abl*`, `imagefv*`, `tz*`, `hyp*`, `devcfg*`, `keymaster*` or other bootloader/firmware partitions** - Qualcomm Secure Boot still enforces signatures and a bad critical image hard-bricks the headset. Secure Boot stays enabled. Never use `fastboot flashing unlock*`/`lock*`; use `--restore`.
> - **Quest 2 stuck in recovery after an older unlock?** Run `QuestUnlocker.exe --fix-recovery` first (flashes the vbmeta `flags=3` fix + clears `misc`, no wipe). If it still returns to recovery, run `QuestUnlocker.exe --fix-recovery --wipe-data` (factory reset) or choose **Factory data reset** in recovery - old locked-state data is already undecryptable. After it boots, run `QuestUnlocker.exe` again to upgrade regular unlock to critical unlock without wiping.
> - **Do not unplug USB** while the tool is running.
> - **Never relock** a Quest 3 after using this tool. For Quest 2 use only `--restore` with your own baseline manifest (it reflashes the stock vbmeta images before writing `0x1C`; custom `boot` still refuses).
> - **Never flash `xbl*`, `abl*`, `imagefv*`, `tz*` or `hyp*`** - hard-brick risk. This tool never touches them.
> - Only run on a headset you own.

## Requirements

- **Host**: Windows 10/11 x64 (self-contained `QuestUnlocker.exe`; no Python, ADB or NDK install needed) **or Linux via source** for both Quest 2 and Quest 3. On Linux install the Python deps (`requirements-build.txt`, or at least `cryptography` + `pyelftools` for Quest 2 and `unicorn` + `lief` + `lz4` for Quest 3), system `adb` + `fastboot` on `PATH` (or `Q2_ADB` / `Q2_FASTBOOT` overrides), and USB udev rules (`--setup` installs them). The Quest 2 engine uses the system `adb`/`fastboot` on Linux; the bundled Windows `.exe` copies are ignored.
- **Headset**: Developer Mode + USB Debugging enabled, booted to the home screen, unlocked, and the *Allow USB debugging?* prompt accepted.
- USB data cable; one headset connected at a time (or pass `--serial`). The Quest 2 flow turns Wi-Fi OFF, so wireless ADB disconnects — use USB, not `adb connect`.
- Internet not required; Quest 2 flow turns the headset's Wi-Fi OFF for the session.

## Usage

Double-click `QuestUnlocker.exe` (or run from a terminal). It waits for the headset, prints the detected model/build, asks for confirmation (`YES`), runs the matching engine, and verifies the result.

```bash
# Linux source mode (both Quest 2 and Quest 3; run from the repo root)
python3 -m pip install -r requirements-build.txt   # or: pip install cryptography pyelftools unicorn lief lz4
python3 build.py --stage-only
python3 build/unified/main.py --setup               # optional: udev rules + host deps
python3 build/unified/main.py --check               # offline self-test
python3 build/unified/main.py --status              # read-only device/firmware report
python3 build/unified/main.py                       # auto-detect Quest 2 or Quest 3 and unlock
```

```powershell
QuestUnlocker.exe                      # auto-detect Quest 2 or Quest 3 and unlock (Quest 2: unlock + critical unlock + boot fix/wipe; already-unlocked regular Quest 2 -> critical upgrade)
QuestUnlocker.exe --status             # read-only device/firmware/state report (adb or fastboot)
QuestUnlocker.exe --fix-recovery        # Quest 2 ONLY: repair recovery loop (vbmeta flags=3 + clear misc; no wipe)
QuestUnlocker.exe --fix-recovery --wipe-data  # Quest 2 ONLY: same + factory reset (erase metadata/userdata/vision)
QuestUnlocker.exe --restore "C:\...\phase1\manifest_....json"   # Quest 2 ONLY: reflash stock vbmeta + restore locked baseline
QuestUnlocker.exe --check              # offline self-test of both engines (no headset needed)
```

| Option | Description |
| --- | --- |
| `--status` | Read-only report. Works in adb mode for both headsets, and in fastboot mode (prints `getvar unlocked`, `current-slot`, `oem device-info`). |
| `--fix-recovery` | **Quest 2 only.** Repair an unlocked Quest 2 stuck in Android recovery ("Can't load Android system. Your data may be corrupt") / boot loop. Works with the headset in recovery mode (adb state `recovery`) or already in fastboot: flashes active-slot `vbmeta`/`vbmeta_system`/`vbmeta_vendor` with `flags=3` (stock OTA images, byte 123 changed), erases `misc` BCB, boots Android via `fastboot continue`, verifies. No wipe by default. Refuses Quest 3 and unidentified devices. |
| `--wipe-data` | **Quest 2 only, with `--fix-recovery`.** Also erase `metadata`, `userdata`, `vision` (factory reset) after the boot fix. **Erases all user data and apps**; needed when the headset still returns to recovery because its old locked-state userdata cannot be decrypted while unlocked. |
| `--restore MANIFEST` | **Quest 2 only.** Restore RPMB `OVR0` `byte8` to YOUR OWN factory baseline (`0x1C` 128GB or `0x14` 256GB; clears both unlock + critical bits) from your Phase 1 baseline manifest; first reflashes the three active-slot stock vbmeta images (`flags=0`) while still unlocked, then verifies stock boot/vbmeta hashes and refuses if `boot` is modified; writes the baseline, reboots via fastboot and verifies locked/green Android with `Device critical unlocked: false`. No data wipe. |
| `--check` | Offline self-test: Quest 3 engine (assets, hash pins, ROP builders) + Quest 2 engine (assets, stock hashes, vbmeta flags=3 image generation, PTBL BTMK lookup LBA 12/780, Keymaster/k3rw pins, guards, 0x203 single-write window, OVR0 diff gates, mocked unlock/fix-recovery/restore flows) + auto-detection classification. |
| `--yes` | Skip the confirmation prompt. |
| `--no-pause` | Do not wait for Enter before closing (for scripts). |
| `--serial ID` | Target a specific adb/fastboot serial when multiple devices are attached. |
| `--wait N` | Seconds to wait for an authorized adb/fastboot device (default 90). |
| `--resume-fastboot` | Quest 3 only: resume flashing `boot`/`vbmeta` from bootloader fastboot after an interrupted run. |
| `--wipe` | Quest 3 only, with `--resume-fastboot`: wipe `metadata`/`userdata`/`vision` (required after an unfinished first-time unlock). |
| `--build ID` | Quest 3 only, with `--resume-fastboot`: explicit build id (any of the 27 registered builds, e.g. `52433670017700520` .. `53145330044500520`) when no saved state exists. |
| `--data-dir DIR` | Override data dir for unified logs and Quest 2 backups/manifests (see below). |
| `--setup`, `--from-source` | Linux only: install Quest 3 host deps / build from source. On Windows these are not needed. |
| `--version` | Print version. |

### Where logs and backups go

- **Unified log**: `%LOCALAPPDATA%\QuestUnlocker\logs\questunlocker-<date>-<time>.log` on Windows; `$XDG_DATA_HOME/QuestUnlocker/logs/` (default `~/.local/share/QuestUnlocker/logs/`) on Linux (also receives all engine stdout/stderr).
- **Quest 3 data**: `%LOCALAPPDATA%\Quest3Unlocker\` (`logs\`, `work\`, `work\pending_flash.json`). Unchanged from Quest3Unlocker 1.0.2.
- **Quest 2 data**: `%LOCALAPPDATA%\Quest2Unlocker\` on Windows; `$XDG_DATA_HOME/Quest2Unlocker/` (default `~/.local/share/Quest2Unlocker/`) on Linux
  - `logs\quest2unlocker-*.log`
  - `runs\<serial>_<date>-<time>_unlock\` with `phase1\manifest_*.json` + 3 `.bin` baseline backups, `phase2a\...`, `stock_check_unlock.json`, `fastboot\fastboot_device_info.txt`, `fastboot\vbmeta_flash.json`, `fastboot\vbmeta_images\*_flags3.img`, `fastboot\misc_erase.json`, `postboot.json`, `summary.json`
  - `runs\<serial>_<date>-<time>_fixrecovery\` with the same fastboot logs + `userdata_erase.json` (when `--wipe-data`) + `summary.json`
  - `state\module_cred_addrs.json`

**Quest 2 users: keep the `phase1\manifest_*.json` and its `.bin` files** - `--restore` needs them.

## How auto-detection works

`QuestUnlocker` queries the connected device over adb and classifies it from Android properties (`ro.product.model`, `ro.product.device`, `ro.boot.hardware`, cmdline `androidboot.hardware`, build):

- `hollywood` / Quest 2 -> **Quest 2 engine** (which then applies its full gate: one of the supported build/kernel pairs — `52371960023100150` / `4.19.325-cip132-st16-g78e749c3966f` (bundled temp-root chain) or `52242990024200150` / `4.19.325-cip128-st12-g49638c7a8637` (requires existing root; loads its own `k3rw_52242990024200150.ko`) — display `UP1A.231005.007.A1`, SELinux Enforcing, decrypted storage, battery >= 15%, consistent lock state; `tainted_mask` is informational only). If SELinux is Permissive on a rooted 52242990024200150 headset the engine sets it to Enforcing for the session via `su` before re-checking the gate.
- `eureka` / Quest 3 -> **Quest 3 engine** (which then applies its own preflight: model, codename, display, accepted build, slot, OTA/snapshot/GPT checks, `/system` SHA-256, boot/vbmeta integrity).
- Anything else -> error listing detected values, exit code 2, nothing changed.

If no adb device is present, the tool checks fastboot devices: `--status` prints fastboot info; an interrupted Quest 3 flash with saved state (or `--resume-fastboot`) resumes the Quest 3 fastboot flash; a Quest 2 in fastboot is told to boot to Android (or use `--fix-recovery` if it is stuck in recovery). With `--fix-recovery`, a device in adb `recovery` state is accepted directly (the tool runs `adb reboot bootloader`, verifies it is a Quest 2 in fastboot, then repairs it).

## Quest 2 engine details (Keymaster TA -> RPMB `OVR0`)

1. **Gate** (above) + Wi-Fi forced OFF and asserted.
2. **Temporary root + stock partition check + stealth LKM**: stages `k3_root_success` (uinput race -> root daemon TCP 4455, up to 6 attempts); through the root daemon hashes active-slot `boot` (83,886,080 B), `vbmeta`, `vbmeta_system`, `vbmeta_vendor` (4,096 B each) and requires each to match the pinned SHA-256 from the build `52371960023100150` OTA payload (every OTA op hash verified; bundled `keymaster.img` is byte-identical to the OTA's `keymaster` partition). Any mismatch aborts before any RPMB write. Then loads the hidden `k3rw.ko` `op=100` LKM for the exact kernel, restores SELinux `Enforcing`, disarms the 21 s guard, verifies `tainted_mask=0`.
3. **Phase 1 (read-only baseline)**: mode=1 `QSEECom_send_cmd` only; `0x10B` importKey DER corruption -> TA R/W; temporarily patches 5 GOT qwords in TA RAM (`qsee_is_sw_fuse_blown` PLT + 4 shared-buffer stubs -> `mov w0, wzr; ret`) to bypass the per-boot SW-fuse-1 gate so native `0x202`/`0x203` work after normal Android boot; `0x202` reads `OVR0`, cross-checked byte-exact against independent UFS `SG_IO`; saves 3 byte-identical backups + manifest of **your own** baseline (no reference baseline bundled).
4. **Phase 2A (single write)**: checks preconditions/GOT patch; derives `byte8 | 0x03` (`0x1C -> 0x1F` 128GB, `0x14 -> 0x17` 256GB; upgrade `0x1D/0x15 -> 0x1F/0x17` sets only the critical bit), stages exact 4096 bytes at handle ION `hbase+0x7000` with HLOS readback, issues **exactly one** authenticated `0x203` write inside `armed_write_window`; verifies 5x `0x202` + `SG_IO` + write counter `+1`; restores all 5 GOT slots in `finally`. No retry of a failed write. The independent SG_IO reader resolves BTMK from the RPMB PTBL (LBA 12 or 780; rejects ambiguous layouts) and accepts both `0x1C` and `0x14` factory bases.
5. **Verify + unlocked-boot fix + wipe**: `adb reboot bootloader` -> `unlocked: yes`, `Device unlocked: true`, `Device critical unlocked: true` (and `Secure boot: true`, `Retail device: true` unchanged). Flashes `vbmeta_<slot>`, `vbmeta_system_<slot>`, `vbmeta_vendor_<slot>` with the bundled exact stock OTA images patched to `flags=3` (only byte 123: `0x00 -> 0x03`; verification + dm-verity disabled), erases `misc` (stale recovery BCB), and erases `metadata`, `userdata`, `vision` (if present; factory reset) so Android can create fresh encryption keys in the unlocked state -> `fastboot continue` -> Android boots. Because the wipe resets settings, post-boot verification accepts adb `device` (then checks `flash.locked=0`, `verifiedbootstate=orange`, `vbmeta.device_state` unlocked-or-empty, Enforcing, build/kernel unchanged), adb `unauthorized` (Android adbd up, debugging prompt pending), or no adb for 50 s while out of fastboot/recovery. Removes `/data/local/tmp` helpers when adb is available. **`boot`/`system` untouched.** Finish headset setup and re-enable Developer Mode + USB debugging after the wipe.

**Critical upgrade (already unlocked normally)**: if `ro.boot.flash.locked=0`/orange and fastboot `oem device-info` reports `Device critical unlocked: false`, the tool upgrades in-place: it boots back to Android, deploys temp root/LKM (verifying stock boot and stock-or-flags=3 vbmeta), runs Phase 2A with `--upgrade-critical` (fresh live baseline, ONE `0x203` write setting bit 1: `0x1D -> 0x1F` or `0x15 -> 0x17`; original locked baseline manifest stays usable for `--restore`), verifies `Device critical unlocked: true` in fastboot, re-applies vbmeta `flags=3` + `misc` clear, boots Android and verifies data/package list unchanged (NO wipe).

**Recovery repair (`--fix-recovery` / `--fix-recovery --wipe-data`)**: for an already-unlocked Quest 2 stuck in Android recovery with "Can't load Android system. Your data may be corrupt..." (stock `prompt_and_wipe_data` BCB). Accepts the headset in adb `recovery` state or fastboot, reboots to bootloader if needed, verifies `unlocked: yes` and identity (`hollywood` fastboot id or an existing Quest 2 run for that serial; never touches a Quest 3), flashes the three active-slot vbmeta images with `flags=3`, erases `misc`, `fastboot continue`. Without `--wipe-data` it waits for Android and verifies data intact (`ce_available=true`, package manager responds). With `--wipe-data` it also erases `metadata`/`userdata`/`vision` (factory reset); this is required when the headset still lands in recovery after the flags=3 fix, because its old locked-state userdata keys cannot decrypt while unlocked. After a wipe, adb is normally unauthorized/off until setup + USB debugging are enabled again; the tool reports that state as success.

**Restore (`--restore MANIFEST`)**: validates manifest hashes and that `OVR0` serial `0x990` matches the connected headset. Because the unlock flow flashes vbmeta `flags=3`, restore first reboots to bootloader **while still unlocked**, reflashes the three active-slot stock vbmeta images (`flags=0`), boots Android again, then acquires temp root, re-hashes `boot`/`vbmeta*` and refuses unless they match the stock OTA flags=0 hashes (custom `boot` would fail locked verified boot; nothing is written in that case), writes the baseline byte8 (`0x1C` or `0x14`, clearing both unlock + critical bits) with one `0x203`, reboots bootloader, checks `Device unlocked: false`/`Device critical unlocked: false`, `fastboot continue`, and verifies `flash.locked=1`, `verifiedbootstate=green`, `vbmeta.device_state=locked`, Enforcing, decrypted storage, unchanged package list. Restore does not wipe data, but because first-time unlock factory-resets the headset, you must complete setup and re-enable Developer Mode + USB debugging before running `--restore`.

The Quest 2 independent `SG_IO` RPMB reader (`work/rpmb_sg/devinfo_sg.py`) reads the region-0 partition table (entries at byte `0x50`, 16 B each) and locates the `BTMK` start LBA dynamically (accepts the known layouts at 512-byte LBA **12** and **780**; rejects ambiguous/multiple valid OVR0 blocks), so units with either RPMB layout unlock and cross-check correctly. Keymaster `0x202`/`0x203` always target `stor_id=0` sector 0, which maps to the start of BTMK regardless of its physical LBA.

Pinned Quest 2 stock hashes (build `52371960023100150` OTA):

| Partition | Size hashed | SHA-256 |
| --- | --- | --- |
| `boot` | 83,886,080 B | `7e67458b85e9d5cb1c6446f47da4bd12e611824c203377e328637c5713d3e04f` |
| `vbmeta` | 4,096 B (flags 0, rollback 1791417600) | `75f8230699d2136274694f59987d09248f45976c6280c5ba93e11ee75cb040f7` |
| `vbmeta_system` | 4,096 B | `c15af59f061b7f97d57aa675b42ae505fb0c31fa994f3a31031c7cf890ab45ab` |
| `vbmeta_vendor` | 4,096 B | `ef60bc7dfb42603cdb7963b4d2718ae1cda203fd59906736256dfb899c2a16ac` |

## Quest 3 engine details (v1.0.2 + 27-build support + Cranberry root)

1. Preflight: model `Quest 3`, codename `eureka`, display `UP1A.231005.007.A1`, build in the 27-build registry `src/assets/q3_builds.json` (52433670017700520 .. 53145330044500520), active slot, OTA/Virtual A/B snapshot state, GPT slot attrs, stock `/system` SHA-256, boot/vbmeta integrity.
2. Root: bundled **Tiramisu** temp root on `53145330037100520`; bundled **Cranberry** (CVE-2026-98276, runtime-only, Windows) on `53145330044500520`; otherwise reuse existing root (`uid=0`/`su`). Cranberry credit: **Jamman101213** (Cranberry-Quest-3-Root).
3. Bootloader + critical unlock: `cc_passthrough` + keymaster64 ROP sets RPMB `OVR0` `0x1c -> 0x1d -> 0x1f`, double-checked with EL1 `rpmb_dump`, auto-revert on mismatch.
4. `/system` boot fix: patches 4 verified 4 KB blocks (FBE keyring stub in `/system/bin/init` + `build.prop` debug/permissive flags) with full-partition SHA-256 checks before/after.
5. Fastboot: `rb_bl` reboot, verifies `unlocked: yes`/`current-slot`, erases `misc`, flashes `vbmeta_<slot>` (verity+verification disabled), `vbmeta_system_<slot>`, patched `boot_<slot>` (bundled xz-compressed patched image, decompressed + SHA-256 verified for the original two builds; for the other registered builds the current `boot_<slot>` is read through root, verified/patched on the host with the same init/prop.default/cmdline changes, and cached before flashing); on first-time locked->unlocked transition wipes `metadata`, `userdata`, `vision`.
6. Verifies final boot state (root, slot, build, unlocked/orange, SELinux Permissive, `enforcing=0`, mounts, package availability) and cleans up. Supports interrupted-flash resume via `--resume-fastboot`.

See the Quest 3 engine README inside `sources/Quest3Unlocker-source.zip` for full Quest 3 details (Linux setup, troubleshooting, credits).

## Repository layout

```
GoshaByte/Quest3Unlocker/
  README.md
  THIRD_PARTY_NOTICES.md
  requirements-build.txt
  build.py                       extracts both engine zips, applies integration patches, runs PyInstaller
  sources/
    Quest3Unlocker-source.zip    Quest3Unlocker v1.0.2 (commit 46e87d6) + 27-build support and Cranberry root integration
    Quest2Unlocker-source.zip    Quest2Unlocker source snapshot (engine + assets)
  src/
    main.py                      unified CLI: auto-detect, confirm, dispatch to Q3/Q2 engine, status, restore
    common.py                    shared logger/tee, subprocess helper, adb/fastboot device probe + classifier
    selftest.py                  unified offline self-test (both engines + detection)
    assets/meta.ico              icon
  dist/QuestUnlocker.exe         built single-file executable (gitignored)
```

The two engines are kept as separate source zips (matching their upstream repos):

- **Quest 3**: `sources/Quest3Unlocker-source.zip` is based on `GoshaByte/Quest3Unlocker` v1.0.2 (`46e87d6`, built from the `meewene` fork's hardening + Linux support) with 27-build support (per-build OTA vbmeta/syspatch data + runtime boot patching) and Cranberry root integration for build `53145330044500520` by **Jamman101213**. Its original unpacked tree remains browsable in this repository's git history (tag `1.0.2`).
- **Quest 2**: `sources/Quest2Unlocker-source.zip` contains the complete Quest2Unlocker source (keymaster chain modules, prebuilt ARM64 helpers, stock hashes, selftest).

`build.py` extracts both zips into `build/unified/{quest3,quest2}`, renames the Q3/Q2 `main.py`/`selftest.py` modules to avoid collisions (`q3_cli.py`, `q3_selftest.py`, `q2_selftest.py`), patches `resource_root()` in both cores to use `Q3_RES`/`Q2_RES` env dirs (and `_MEIPASS/quest3|quest2` when frozen), copies the unified wrapper, and builds `dist/QuestUnlocker.exe` with PyInstaller (onefile, console). Engine `.py` files are bundled as data and imported at runtime; all stdlib modules they use are collected explicitly.

### Building from source

```powershell
python -m pip install -r requirements-build.txt
python build.py                    # stages build/unified/ and builds dist\QuestUnlocker.exe
dist\QuestUnlocker.exe --check     # offline self-test

# source-mode check without building the exe:
python build.py --stage-only
python build\unified\main.py --check
```

## Verification status

- `QuestUnlocker.exe --check` passes in the built exe (and in source staging): unified engine trees, auto-detection classification (Quest 2/Quest 3 accepted, unknown/Quest Pro refused), bundled adb/fastboot smoke test, Quest 3 host-deps/asset audit, **Quest 3 engine self-test (6 groups)**, **Quest 2 engine self-test (11 groups: 55 asset hashes, stock partition + vbmeta flags=3 image pins, PTBL BTMK lookup (LBA 12/780/ambiguous), Keymaster command table/k3rw pins, ROP guards, OVR0 diff gates + 128GB/256GB + critical-upgrade targets, 0x203 single-write window, gate accept/refuse matrix, mocked unlock/critical-upgrade/fix-recovery(+wipe)/restore orchestration + Quest 3 refusal, stock/flags3 upgrade partition verification + fastboot critical-state checks)**.
- Quest 3 engine: upstream 1.0.2 code plus Cranberry root integration for build `53145330044500520` (Windows) and 27-build support (OTA comparison showed identical keymaster/TZ code across those builds, while boot/vbmeta/system are build-specific; per-build vbmeta + syspatch data bundled and host-side runtime boot patching added). Cranberry is runtime-only and was verified upstream on `53145330044500520`; the extra 25 builds' runtime boot-patch/syspatch data is verified offline/static in this build. `q3boot` was verified against the stock boot images from all 27 builds' OTAs (stock SHA-256, 5-byte ramdisk patch, `inspect_boot_image` markers), and the 27 builds' 4-block `/system` deltas match each build's OTA stock system hash.
- Quest 2 build `52242990024200150` support: `--check` validates its stock hashes, vbmeta flags=3 images and build-matched `k3rw` module; on a connected rooted build `52242990024200150` headset (Linux, existing root, kernel `4.19.325-cip128-st12-g49638c7a8637`) the full read-only Phase 1 chain (Keymaster `0x10B` DER bootstrap -> GOT patch -> native `0x202` OVR0 read + SG_IO cross-check, byte-exact, zero RPMB writes, GOT restored) was run successfully; Phase 2A write/fastboot/wipe remains offline/mock-verified only for this build.
- Quest 2 engine chain was live-proven separately (read-only Phase 1 baseline + Phase 2A unlock write on a retail Quest 2 build `52371960023100150`); the vbmeta `flags=3` boot fix follows the live-proven Quest 2 recipe, and the 256GB (`0x14 -> 0x17`) + critical-unlock (`| 0x03`) support comes from PR #17 by **URFAVF3MBOY**. Field testing showed old locked-state userdata cannot be decrypted after a first-time unlock, so first-time unlock factory-resets `metadata`/`userdata`/`vision` like Quest 3 and `--fix-recovery --wipe-data` handles headsets unlocked by older versions. The wipe-based, 256GB and critical-upgrade paths are offline/mock verified only in this build. No Quest 2 or Quest 3 is attached while building this combined wrapper, so run one supervised unlock per headset model before wide public announcement.

## Credits
hi lol - land

- **GoshaByte** - original Quest3Unlocker project, exploit integration, ROP chains, tooling.
- **meewene** - Quest3Unlocker 1.0.2 hardening, build-id keyed assets, Linux support, boot/recovery fixes (source mirrored in `sources/Quest3Unlocker-source.zip`).
- **Land64** - contributor, original Quest2Unlocker project.
- **URFAVF3MBOY** - PR #17: 256GB Quest 2 support (factory byte8 `0x14` -> `0x17`), critical unlock (unlock + critical bits in one RPMB write), critical-upgrade path, and dynamic PTBL/byte8 handling. Thank you!
- **Jamman101213** - [Cranberry-Quest-3-Root](https://github.com/Jamman101213/Cranberry-Quest-3-Root): CVE-2026-98276 runtime-only root + HorizonX Magisk payload for Quest 3 build `53145330044500520` (and Quest 3S port), bundled under the Quest 3 engine's `assets/cranberry/`. Thank you!
- Upstream third-party projects listed in `THIRD_PARTY_NOTICES.md`.
