# QuestUnlocker (GoshaByte/Quest3Unlocker)

[![Repository](https://img.shields.io/badge/GitHub-GoshaByte%2FQuest3Unlocker-blue)](https://github.com/GoshaByte/Quest3Unlocker)

This repository (`GoshaByte/Quest3Unlocker`) now hosts **QuestUnlocker v2.0.1** - one Windows executable that **auto-detects** a connected Meta headset and runs the matching bootloader unlock flow. The previous Quest 3-only 1.0.2 source is preserved in git history and as `sources/Quest3Unlocker-source.zip`.

| Headset | Codename | Supported firmware | Engine | What it does |
| --- | --- | --- | --- | --- |
| **Meta Quest 2** | `hollywood` | build **`52371960023100150`** (`UP1A.231005.007.A1`, kernel `4.19.325-cip132-st16-g78e749c3966f`) | Quest 2 engine | Keymaster64 TA `0x10B` DER chain + single authenticated `0x203` write flips RPMB `OVR0` `byte8` `0x1C -> 0x1D`. **No flashing, no wipe.** `--restore` returns to your own locked baseline. |
| **Meta Quest 3** | `eureka` | builds **`53145330037100520`** (tested on hardware) / **`53145330044500520`** (assets verified offline; requires pre-existing root), display `UP1A.231005.007.A1` | Quest 3 engine (v1.0.2) | Tiramisu temporary root -> keymaster64 ROP unlock `0x1c -> 0x1f` -> 4-block `/system` patch -> flash patched `boot` + `vbmeta` (disable verity/verification) -> first-time unlock wipes `metadata`/`userdata`/`vision`. |

Any other model, codename or firmware (Quest Pro, Quest 3S, wrong build, modded boot/vbmeta for the Quest 2 flow, etc.) is **rejected before anything is changed**.

> [!CAUTION]
> - This exploit is **ONLY** support on Quest 3 and Quest 2, all other headsets are unsupported.
> - **Quest 3 first-time unlock ERASES ALL USER DATA AND APPS** (`metadata`, `userdata`, `vision` are wiped for the locked -> unlocked transition so Android can create fresh unlocked keys). Back up first. Already-unlocked Quest 3 headsets are not wiped.
> - **Quest 2 unlock IS UNRELIABLE, run it on your Quest 2 at your own risk.**
> - **Quest 2 unlock does NOT wipe and does NOT flash anything**; only the RPMB lock byte is flipped.
> - **Do not unplug USB** while the tool is running.
> - **Never relock** a Quest 3 after using this tool. For Quest 2 use only `--restore` with your own baseline manifest (and only while boot/vbmeta are stock).
> - **Never flash `xbl*`, `abl*`, `imagefv*`, `tz*` or `hyp*`** - hard-brick risk. This tool never touches them.
> - Only run on a headset you own.

## Requirements

- **Host**: Windows 10/11 x64 (self-contained `QuestUnlocker.exe`; no Python, ADB or NDK install needed). The Quest 3 engine also supports Linux via source (`quest3-unlocker.sh`-equivalent host setup via `--setup`).
- **Headset**: Developer Mode + USB Debugging enabled, booted to the home screen, unlocked, and the *Allow USB debugging?* prompt accepted.
- USB data cable; one headset connected at a time (or pass `--serial`).
- Internet not required; Quest 2 flow turns the headset's Wi-Fi OFF for the session.

## Usage

Double-click `QuestUnlocker.exe` (or run from a terminal). It waits for the headset, prints the detected model/build, asks for confirmation (`YES`), runs the matching engine, and verifies the result.

```powershell
QuestUnlocker.exe                      # auto-detect Quest 2 or Quest 3 and unlock
QuestUnlocker.exe --status             # read-only device/firmware/state report (adb or fastboot)
QuestUnlocker.exe --restore "C:\...\phase1\manifest_....json"   # Quest 2 ONLY: restore locked baseline
QuestUnlocker.exe --check              # offline self-test of both engines (no headset needed)
```

| Option | Description |
| --- | --- |
| `--status` | Read-only report. Works in adb mode for both headsets, and in fastboot mode (prints `getvar unlocked`, `current-slot`, `oem device-info`). |
| `--restore MANIFEST` | **Quest 2 only.** Restore RPMB `OVR0` `byte8 0x1D -> 0x1C` from YOUR OWN Phase 1 baseline manifest; verifies stock boot/vbmeta hashes first and refuses if modified; reboots via fastboot and verifies locked/green Android. |
| `--check` | Offline self-test: Quest 3 engine (assets, hash pins, ROP builders) + Quest 2 engine (assets, stock hashes, Keymaster/k3rw pins, guards, 0x203 single-write window, OVR0 diff gates, mocked unlock/restore flows) + auto-detection classification. |
| `--yes` | Skip the confirmation prompt. |
| `--no-pause` | Do not wait for Enter before closing (for scripts). |
| `--serial ID` | Target a specific adb/fastboot serial when multiple devices are attached. |
| `--wait N` | Seconds to wait for an authorized adb/fastboot device (default 90). |
| `--resume-fastboot` | Quest 3 only: resume flashing `boot`/`vbmeta` from bootloader fastboot after an interrupted run. |
| `--wipe` | Quest 3 only, with `--resume-fastboot`: wipe `metadata`/`userdata`/`vision` (required after an unfinished first-time unlock). |
| `--build ID` | Quest 3 only, with `--resume-fastboot`: explicit build id (`53145330037100520` or `53145330044500520`) when no saved state exists. |
| `--data-dir DIR` | Override data dir for unified logs and Quest 2 backups/manifests (see below). |
| `--setup`, `--from-source` | Linux only: install Quest 3 host deps / build from source. On Windows these are not needed. |
| `--version` | Print version. |

### Where logs and backups go

- **Unified log**: `%LOCALAPPDATA%\QuestUnlocker\logs\questunlocker-<date>-<time>.log` (also receives all engine stdout/stderr).
- **Quest 3 data**: `%LOCALAPPDATA%\Quest3Unlocker\` (`logs\`, `work\`, `work\pending_flash.json`). Unchanged from Quest3Unlocker 1.0.2.
- **Quest 2 data**: `%LOCALAPPDATA%\Quest2Unlocker\`
  - `logs\quest2unlocker-*.log`
  - `runs\<serial>_<date>-<time>_unlock\` with `phase1\manifest_*.json` + 3 `.bin` baseline backups, `phase2a\...`, `stock_check_unlock.json`, `fastboot\fastboot_device_info.txt`, `postboot.json`, `summary.json`
  - `state\module_cred_addrs.json`

**Quest 2 users: keep the `phase1\manifest_*.json` and its `.bin` files** - `--restore` needs them.

## How auto-detection works

`QuestUnlocker` queries the connected device over adb and classifies it from Android properties (`ro.product.model`, `ro.product.device`, `ro.boot.hardware`, cmdline `androidboot.hardware`, build):

- `hollywood` / Quest 2 -> **Quest 2 engine** (which then applies its full gate: exact build `52371960023100150`, display `UP1A.231005.007.A1`, kernel `4.19.325-cip132-st16-g78e749c3966f`, SELinux Enforcing, decrypted storage, battery >= 15%, consistent lock state; `tainted_mask` is informational only).
- `eureka` / Quest 3 -> **Quest 3 engine** (which then applies its own preflight: model, codename, display, accepted build, slot, OTA/snapshot/GPT checks, `/system` SHA-256, boot/vbmeta integrity).
- Anything else -> error listing detected values, exit code 2, nothing changed.

If no adb device is present, the tool checks fastboot devices: `--status` prints fastboot info; an interrupted Quest 3 flash with saved state (or `--resume-fastboot`) resumes the Quest 3 fastboot flash; a Quest 2 in fastboot is told to boot to Android.

## Quest 2 engine details (Keymaster TA -> RPMB `OVR0`)

1. **Gate** (above) + Wi-Fi forced OFF and asserted.
2. **Temporary root + stock partition check + stealth LKM**: stages `k3_root_success` (uinput race -> root daemon TCP 4455, up to 6 attempts); through the root daemon hashes active-slot `boot` (83,886,080 B), `vbmeta`, `vbmeta_system`, `vbmeta_vendor` (4,096 B each) and requires each to match the pinned SHA-256 from the build `52371960023100150` OTA payload (every OTA op hash verified; bundled `keymaster.img` is byte-identical to the OTA's `keymaster` partition). Any mismatch aborts before any RPMB write. Then loads the hidden `k3rw.ko` `op=100` LKM for the exact kernel, restores SELinux `Enforcing`, disarms the 21 s guard, verifies `tainted_mask=0`.
3. **Phase 1 (read-only baseline)**: mode=1 `QSEECom_send_cmd` only; `0x10B` importKey DER corruption -> TA R/W; temporarily patches 5 GOT qwords in TA RAM (`qsee_is_sw_fuse_blown` PLT + 4 shared-buffer stubs -> `mov w0, wzr; ret`) to bypass the per-boot SW-fuse-1 gate so native `0x202`/`0x203` work after normal Android boot; `0x202` reads `OVR0`, cross-checked byte-exact against independent UFS `SG_IO`; saves 3 byte-identical backups + manifest of **your own** baseline (no reference baseline bundled).
4. **Phase 2A (single write)**: checks preconditions/GOT patch; derives `byte8 | 1` (`0x1C -> 0x1D`), stages exact 4096 bytes at handle ION `hbase+0x7000` with HLOS readback, issues **exactly one** authenticated `0x203` write inside `armed_write_window`; verifies 5x `0x202` + `SG_IO` + write counter `+1`; restores all 5 GOT slots in `finally`. No retry of a failed write.
5. **Verify**: `adb reboot bootloader` -> `unlocked: yes`, `Device unlocked: true`, `Device critical unlocked: false` (and `Secure boot: true`, `Retail device: true` unchanged) -> `fastboot continue` (boots stock active-slot boot, no `misc` writes) -> Android boots -> checks `flash.locked=0`, `verifiedbootstate=orange`, `vbmeta.device_state` unlocked, Enforcing, `ce_available=true`, package list identical -> removes `/data/local/tmp` helpers.

**Restore (`--restore MANIFEST`)**: validates manifest hashes and that `OVR0` serial `0x990` matches the connected headset; acquires temp root; re-hashes `boot`/`vbmeta*` and refuses unless they match the stock OTA hashes (a locked `0x1C` boot with vbmeta `flags=3` or custom boot would fail verified boot and mark the slot unbootable - nothing is written in that case); writes `0x1D -> 0x1C` with one `0x203`; reboots bootloader; checks `Device unlocked: false`/`Device critical unlocked: false`; `fastboot continue`; verifies `flash.locked=1`, `verifiedbootstate=green`, `vbmeta.device_state=locked`, Enforcing, decrypted storage, unchanged package list.

Pinned Quest 2 stock hashes (build `52371960023100150` OTA):

| Partition | Size hashed | SHA-256 |
| --- | --- | --- |
| `boot` | 83,886,080 B | `7e67458b85e9d5cb1c6446f47da4bd12e611824c203377e328637c5713d3e04f` |
| `vbmeta` | 4,096 B (flags 0, rollback 1791417600) | `75f8230699d2136274694f59987d09248f45976c6280c5ba93e11ee75cb040f7` |
| `vbmeta_system` | 4,096 B | `c15af59f061b7f97d57aa675b42ae505fb0c31fa994f3a31031c7cf890ab45ab` |
| `vbmeta_vendor` | 4,096 B | `ef60bc7dfb42603cdb7963b4d2718ae1cda203fd59906736256dfb899c2a16ac` |

## Quest 3 engine details (v1.0.2)

1. Preflight: model `Quest 3`, codename `eureka`, display `UP1A.231005.007.A1`, build in `53145330037100520` / `53145330044500520`, active slot, OTA/Virtual A/B snapshot state, GPT slot attrs, stock `/system` SHA-256, boot/vbmeta integrity.
2. Temporary root: bundled Tiramisu (build `53145330037100520`) or reuse existing root (`uid=0`/`su`).
3. Bootloader + critical unlock: `cc_passthrough` + keymaster64 ROP sets RPMB `OVR0` `0x1c -> 0x1d -> 0x1f`, double-checked with EL1 `rpmb_dump`, auto-revert on mismatch.
4. `/system` boot fix: patches 4 verified 4 KB blocks (FBE keyring stub in `/system/bin/init` + `build.prop` debug/permissive flags) with full-partition SHA-256 checks before/after.
5. Fastboot: `rb_bl` reboot, verifies `unlocked: yes`/`current-slot`, erases `misc`, flashes `vbmeta_<slot>` (verity+verification disabled), `vbmeta_system_<slot>`, patched `boot_<slot>`; on first-time locked->unlocked transition wipes `metadata`, `userdata`, `vision`.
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
    Quest3Unlocker-source.zip    snapshot of GoshaByte/Quest3Unlocker v1.0.2 (commit 46e87d6)
    Quest2Unlocker-source.zip    Quest2Unlocker source snapshot (engine + assets)
  src/
    main.py                      unified CLI: auto-detect, confirm, dispatch to Q3/Q2 engine, status, restore
    common.py                    shared logger/tee, subprocess helper, adb/fastboot device probe + classifier
    selftest.py                  unified offline self-test (both engines + detection)
    assets/meta.ico              icon
  dist/QuestUnlocker.exe         built single-file executable (gitignored)
```

The two engines are kept as separate source zips (matching their upstream repos):

- **Quest 3**: `sources/Quest3Unlocker-source.zip` is an exact `git archive` of `GoshaByte/Quest3Unlocker` v1.0.2 (`46e87d6`, built from the `meewene` fork's hardening + Linux support). Its original unpacked tree also remains browsable in this repository's git history (tag `1.0.2`).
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

- `QuestUnlocker.exe --check` passes in the built exe (and in source staging): unified engine trees, auto-detection classification (Quest 2/Quest 3 accepted, unknown/Quest Pro refused), bundled adb/fastboot smoke test, Quest 3 host-deps/asset audit, **Quest 3 engine self-test (6 groups)**, **Quest 2 engine self-test (10 groups: 52 asset hashes, stock partition pins, Keymaster command table/k3rw pins, ROP guards, OVR0 diff gates, 0x203 single-write window, gate accept/refuse matrix, mocked unlock/restore orchestration, stock partition verification)**.
- Quest 3 engine is the upstream 1.0.2 code (live-tested on Quest 3 build `53145330037100520`; build `53145330044500520` assets verified offline, Temp-root requires pre-existing root).
- Quest 2 engine chain was live-proven separately (read-only Phase 1 baseline + Phase 2A unlock write on a retail Quest 2 build `52371960023100150`); its `--restore` path is offline/static verified only. No Quest 2 or Quest 3 was attached while building this combined wrapper, so run one supervised unlock per headset model before wide public announcement.

## Credits
hi lol - land

- **GoshaByte** - original Quest3Unlocker project, exploit integration, ROP chains, tooling.
- **meewene** - Quest3Unlocker 1.0.2 hardening, build-id keyed assets, Linux support, boot/recovery fixes (source mirrored in `sources/Quest3Unlocker-source.zip`).
- **Land64** - contributor, original Quest2Unlocker project.
- Upstream third-party projects listed in `THIRD_PARTY_NOTICES.md`.
