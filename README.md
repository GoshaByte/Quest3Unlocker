# QuestUnlocker (GoshaByte/Quest3Unlocker)

[![Repository](https://img.shields.io/badge/GitHub-GoshaByte%2FQuest3Unlocker-blue)](https://github.com/GoshaByte/Quest3Unlocker)

Add nox.games on Discord for any Inquiries.

This repository (`GoshaByte/Quest3Unlocker`) now hosts **QuestUnlocker v2.8.0** - one auto-detecting tool shipped as standalone executables for **Windows** (`QuestUnlocker.exe`) and **Linux x86_64** (`QuestUnlocker-linux-x86_64`), plus Linux/macOS source mode - that **auto-detects** a connected Meta Quest 2, Quest 3 or Quest 3S (panther) and runs the matching unlock flow. The previous Quest 3-only 1.0.2 source is preserved in git history and as `sources/Quest3Unlocker-source.zip`.

| Headset | Codename | Supported firmware | Engine | What it does |
| --- | --- | --- | --- | --- |
| **Meta Quest 2** | `hollywood` | builds **`52371960023100150`** (kernel `4.19.325-cip132-st16-g78e749c3966f`), **`52371960030000150`** (kernel `4.19.325-cip132-st16-g54e66a0d196d`), both `UP1A.231005.007.A1`, **64GB + 128GB + 256GB** models, **or** build **`52242990024200150`** (`UP1A.231005.007.A1`, kernel `4.19.325-cip128-st12-g49638c7a8637`) **when an existing root shell (`su` uid 0) is available** (root bootstrap uses `/proc/kallsyms`, skips the uinput temp-root stage, and loads its build-matched `k3rw_52242990024200150.ko`) | Quest 2 engine | Keymaster64 TA `0x10B` DER chain + single authenticated `0x203` write **critically unlocks** (sets unlock + critical bits: byte8 `0x1C -> 0x1F` 64GB/128GB, `0x14 -> 0x17` 256GB; already normally-unlocked `0x1D`/`0x15` upgraded to critical without wipe). Flashes active-slot `vbmeta`/`vbmeta_system`/`vbmeta_vendor` with **`flags=3`** (AVB verification + dm-verity disabled; stock OTA images, byte 123 changed), clears the `misc` BCB, and on first-time unlock wipes `metadata`/`userdata`/`vision` (factory reset; old locked-state keys cannot decrypt while unlocked). **`boot`/`system` untouched.** `--fix-recovery` repairs a stuck recovery boot (`--wipe-data` to also factory-reset); `--restore` reflashes stock vbmeta and returns to your own locked baseline. |
| **Meta Quest 3S** | `panther` | builds **`4183210031400610`** (kernel `5.10.252-ge3ce31dc3774`) and **`4183210034000610`** (kernel `5.10.252-g7372e2d97607`), both `UP1A.231005.007.A1`, Android 14 (identical keymaster/TZ code) | Quest 3S (panther) engine (`engines/panther/`) | Keymaster64 ROP (`SUB_READ_BTMK`/`SUB_WRITE_BTMK`) writes the RPMB `OVR0` `0xA28` state record: sets bit0 (unlocked) then bit1 (critical), preserving all other bits (`0x6014 -> 0x6015 -> 0x6017` or `0x601c -> 0x601d -> 0x601f`), and sets `unlocked-reboot-count` (`+0x9f8`) `1 -> 0` (Unlimited) so ABL's `EnforceBootCountLimit` does not auto-relock on first reboot. **No `boot`/`vbmeta`/`system` flashing** - stock partitions stay untouched. Verifies locked/green state and stock `boot`/`vbmeta`/`system` hashes first; every write is cross-checked by ROP readback + independent EL1 `rpmb_dump` with automatic revert on mismatch. Requires a per-boot root shell (`su`) and `/data/local/tmp/{cc_passthrough,rpmb_dump}`; first unlock wipes `/data`. `--panther-relock` restores locked flags + count=1. |
| **Meta Quest 3** | `eureka` | **29 builds**: the 27 builds from **`52433670017700520`** to **`53145330044500520`** plus **`52345320035400520`** and **`53145330047400520`** (all display `UP1A.231005.007.A1`, Android 14; verified keymaster/libqsee code identical) | Quest 3 engine | Tiramisu temp root (`53145330037100520`), **Cranberry** CVE-2026-98276 runtime root on Windows (`53145330044500520`; by Jamman101213), **preload/IonStack** temp root (`52345320035400520`), or existing root -> keymaster64 ROP unlock: blocked OVR0 byte `0x1c`/`0x14` -> `base|1` -> `base|3` (`0x1c -> 0x1d -> 0x1f`, or `0x14 -> 0x15 -> 0x17` on units whose locked baseline is `0x14`) -> 4-block `/system` patch -> flash patched `boot` + `vbmeta` (disable verity/verification); per-build vbmeta/syspatch data bundled, runtime boot-image patching for builds without a bundled boot image; first-time unlock wipes `metadata`/`userdata`/`vision`. |

**Meta Quest 3S (`panther`) builds `4183210031400610` and `4183210034000610`** are supported by the unified
wrapper (auto-detected as Quest 3S, adb mode only) and by the standalone
critical-unlock engine in [`engines/panther/`](engines/panther/README.md) that it
bundles unmodified. The engine writes only the RPMB `OVR0` state bits and
`unlocked-reboot-count` via the keymaster64 ROP, with **no `boot`/`vbmeta`/`system`
flashing**. It requires a per-boot root shell to run `cc_passthrough` + `rpmb_dump`
and auto-detects the adb device (or `--serial` / `ANDROID_SERIAL`).

Any other model, codename or firmware (Quest Pro, other Quest 3S builds, wrong
build, modded boot/vbmeta for the Quest 2 flow, etc.) is **rejected before
anything is changed**.

> [!CAUTION]
> - This exploit is **ONLY** supported on Quest 3, Quest 2, and Quest 3S (`panther` builds `4183210031400610` / `4183210034000610` via `engines/panther/`), all other headsets are unsupported.
> - **Quest 3 first-time unlock ERASES ALL USER DATA AND APPS** (`metadata`, `userdata`, `vision` are wiped for the locked -> unlocked transition so Android can create fresh unlocked keys). Back up first. Already-unlocked Quest 3 headsets are not wiped.
> - **Quest 2 unlock IS UNRELIABLE, run it on your Quest 2 at your own risk.**
> - **Quest 2 first-time unlock ERASES ALL USER DATA AND APPS** (`metadata`, `userdata`, `vision` are wiped in fastboot after the RPMB unlock, same as Quest 3): the stock TEE binds existing `/data` keys to the locked green state, so old data cannot be decrypted while unlocked and the headset would otherwise loop into recovery ("Can't load Android system. Your data may be corrupt"). Already-unlocked headsets are not wiped (running the tool on a normally-unlocked Quest 2 upgrades it to critical unlock). `boot`/`system` are untouched.
> - **Critical unlock is applied** (`Device critical unlocked: true`, RPMB byte8 bit 1) on both first-time unlock and the regular->critical upgrade. **Never flash unsigned/modified `xbl*`, `abl*`, `imagefv*`, `tz*`, `hyp*`, `devcfg*`, `keymaster*` or other bootloader/firmware partitions** - Qualcomm Secure Boot still enforces signatures and a bad critical image hard-bricks the headset. Secure Boot stays enabled. Never use `fastboot flashing unlock*`/`lock*`; use `--restore`.
> - **Quest 3S (panther)**: the engine only writes RPMB `OVR0` (state bits + `unlocked-reboot-count=0`); stock `boot`/`vbmeta`/`system` are never modified. It needs a per-boot root shell (`su`) with `/data/local/tmp/{cc_passthrough,rpmb_dump}`; first unlock wipes `/data` (FBE keys are bound to the locked state). `--panther-relock` clears the unlock bits and restores count=1 (a factory wipe is normally required afterwards).
> - **Quest 2 stuck in recovery after an older unlock?** Run `QuestUnlocker.exe --fix-recovery` first (flashes the vbmeta `flags=3` fix + clears `misc`, no wipe). If it still returns to recovery, run `QuestUnlocker.exe --fix-recovery --wipe-data` (factory reset) or choose **Factory data reset** in recovery - old locked-state data is already undecryptable. After it boots, run `QuestUnlocker.exe` again to upgrade regular unlock to critical unlock without wiping.
> - **Do not unplug USB** while the tool is running.
> - **Never relock** a Quest 3 after using this tool. For Quest 2 use only `--restore` with your own baseline manifest (it reflashes the stock vbmeta images before writing `0x1C`; custom `boot` still refuses).
> - **Never flash `xbl*`, `abl*`, `imagefv*`, `tz*` or `hyp*`** - hard-brick risk. This tool never touches them.
> - Only run on a headset you own.

## Requirements

- **Host**: Windows 10/11 x64 (self-contained `QuestUnlocker.exe`; no Python, ADB or NDK install needed) **or Linux x86_64** (self-contained `QuestUnlocker-linux-x86_64` from the Releases page; bundles Python + `unicorn`/`lief`/`lz4`/`cryptography`/`pyelftools`, needs `adb` + `fastboot` on `PATH` - or run `--setup` once, which downloads Google platform-tools into `~/.local/share/Quest3Unlocker/platform-tools` and installs the USB udev rules - and glibc >= 2.28). Linux/macOS can also run from source via `./questunlocker.sh` (or manually with Python 3.10+, `requirements-build.txt`, and host `adb`/`fastboot`). The Quest 2 engine uses the host `adb`/`fastboot` on Linux; the bundled Windows `.exe` copies are ignored.
- **Headset**: Developer Mode + USB Debugging enabled, booted to the home screen, unlocked, and the *Allow USB debugging?* prompt accepted.
- Build `53145330047400520` requires a pre-existing root shell, such as [exegol](https://github.com/callbacked/exegol).
- USB data cable; one headset connected at a time (or pass `--serial`). The Quest 2 flow turns Wi-Fi OFF, so wireless ADB disconnects - use USB, not `adb connect`.
- Internet not required; Quest 2 flow turns the headset's Wi-Fi OFF for the session.

## Usage

Double-click `QuestUnlocker.exe` on Windows (or run `./QuestUnlocker-linux-x86_64` on Linux). It waits for the headset, prints the detected model/build, asks for confirmation (`YES`), runs the matching engine, and verifies the result.

```bash
# Linux x86_64 prebuilt binary (download QuestUnlocker-linux-x86_64 from Releases)
chmod +x QuestUnlocker-linux-x86_64
./QuestUnlocker-linux-x86_64 --check               # offline self-test
./QuestUnlocker-linux-x86_64 --setup               # optional/recommended: platform-tools + USB udev rules (uses sudo)
./QuestUnlocker-linux-x86_64 --status              # read-only device/firmware report
./QuestUnlocker-linux-x86_64                       # auto-detect Quest 2, Quest 3 or Quest 3S and unlock

# Linux/macOS source mode (launcher creates .venv, installs deps, stages engines, runs the tool)
./questunlocker.sh --check
./questunlocker.sh --setup
./questunlocker.sh
# ... or manually with Python 3.10+ (run from the repo root):
python3 -m pip install -r requirements-build.txt   # or: pip install cryptography pyelftools unicorn lief lz4
python3 build.py --stage-only
python3 build/unified/main.py --setup               # optional: udev rules + host deps
python3 build/unified/main.py --check               # offline self-test
python3 build/unified/main.py --status              # read-only device/firmware report
python3 build/unified/main.py                       # auto-detect Quest 2, Quest 3 or Quest 3S and unlock
```

```powershell
QuestUnlocker.exe                      # auto-detect Quest 2, Quest 3 or Quest 3S (panther) and unlock (Quest 2: unlock + critical unlock + boot fix/wipe; already-unlocked regular Quest 2 -> critical upgrade)
QuestUnlocker.exe --status             # read-only device/firmware/state report (adb or fastboot)
QuestUnlocker.exe --fix-recovery        # Quest 2 ONLY: repair recovery loop (vbmeta flags=3 + clear misc; no wipe)
QuestUnlocker.exe --fix-recovery --wipe-data  # Quest 2 ONLY: same + factory reset (erase metadata/userdata/vision)
QuestUnlocker.exe --restore "C:\...\phase1\manifest_....json"   # Quest 2 ONLY: reflash stock vbmeta + restore locked baseline
QuestUnlocker.exe --panther-relock     # Quest 3S (panther) ONLY: clear RPMB OVR0 unlock bits + set unlocked-reboot-count=1
QuestUnlocker.exe --check              # offline self-test of all engines (no headset needed)
```

| Option | Description |
| --- | --- |
| `--status` | Read-only report. Works in adb mode for Quest 2 / Quest 3 / Quest 3S, and in fastboot mode (prints `getvar unlocked`, `current-slot`, `oem device-info`). |
| `--panther-relock` | **Quest 3S (panther) only.** Verifies unlocked/orange state + stock `boot`/`vbmeta`/`system` hashes, then via the keymaster64 ROP clears RPMB `OVR0` state bits 0/1 (all other bits preserved) and sets `unlocked-reboot-count` (`+0x9f8`) back to 1. No `boot`/`vbmeta`/`system` flashing; `/data` FBE keys are bound to the unlocked state, so a factory wipe (`metadata`/`userdata`/`vision`/`misc`) is normally required afterwards. |
| `--fix-recovery` | **Quest 2 only.** Repair an unlocked Quest 2 stuck in Android recovery ("Can't load Android system. Your data may be corrupt") / boot loop. Works with the headset in recovery mode (adb state `recovery`) or already in fastboot: flashes active-slot `vbmeta`/`vbmeta_system`/`vbmeta_vendor` with `flags=3` (stock OTA images, byte 123 changed), erases `misc` BCB, boots Android via `fastboot continue`, verifies. No wipe by default. Refuses Quest 3 and unidentified devices. |
| `--wipe-data` | **Quest 2 only, with `--fix-recovery`.** Also erase `metadata`, `userdata`, `vision` (factory reset) after the boot fix. **Erases all user data and apps**; needed when the headset still returns to recovery because its old locked-state userdata cannot be decrypted while unlocked. |
| `--restore MANIFEST` | **Quest 2 only.** Restore RPMB `OVR0` `byte8` to YOUR OWN factory baseline (`0x1C` 64GB/128GB or `0x14` 256GB; clears both unlock + critical bits) from your Phase 1 baseline manifest; first reflashes the three active-slot stock vbmeta images (`flags=0`) while still unlocked, then verifies stock boot/vbmeta hashes and refuses if `boot` is modified; writes the baseline, reboots via fastboot and verifies locked/green Android with `Device critical unlocked: false`. No data wipe. |
| `--check` | Offline self-test: Quest 3 engine (assets, hash pins, ROP builders) + Quest 2 engine (assets, stock hashes, vbmeta flags=3 image generation, PTBL BTMK lookup LBA 12/780, Keymaster/k3rw pins, guards, 0x203 single-write window, OVR0 diff gates, mocked unlock/fix-recovery/restore flows) + Quest 3S (panther) engine bundle (standalone modules import, tw/keymaster data, OVR0 pins, code bytes at `0x1acbc`, count offset `0x9f8`) + auto-detection classification (Quest 2 / Quest 3 / Quest 3S). |
| `--yes` | Skip the confirmation prompt. |
| `--no-pause` | Do not wait for Enter before closing (for scripts). |
| `--serial ID` | Target a specific adb/fastboot serial when multiple devices are attached. |
| `--wait N` | Seconds to wait for an authorized adb/fastboot device (default 90). |
| `--resume-fastboot` | Quest 3 only: resume flashing `boot`/`vbmeta` from bootloader fastboot after an interrupted run. |
| `--wipe` | Quest 3 only, with `--resume-fastboot`: wipe `metadata`/`userdata`/`vision` (required after an unfinished first-time unlock). |
| `--build ID` | Quest 3 only, with `--resume-fastboot`: explicit build id (any of the 29 registered builds, e.g. `52433670017700520` .. `53145330044500520`, or `52345320035400520`, or `53145330047400520`) when no saved state exists. |
| `--data-dir DIR` | Override data dir for unified logs and Quest 2 backups/manifests (see below). |
| `--setup`, `--from-source` | Linux only: install host deps (in the prebuilt Linux binary: downloads Google platform-tools `adb`/`fastboot` into `~/.local/share/Quest3Unlocker/platform-tools` and installs USB udev rules for Quest `2833` / fastboot `18d1`; in source mode also Python deps via a local venv). `--from-source` builds `android-tools` from source instead of using the prebuilt platform-tools. On Windows these are not needed. |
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

- `hollywood` / Quest 2 -> **Quest 2 engine** (which then applies its full gate: one of the supported build/kernel pairs - `52371960023100150` / `4.19.325-cip132-st16-g78e749c3966f` and `52371960030000150` / `4.19.325-cip132-st16-g54e66a0d196d` (bundled temp-root chain), or `52242990024200150` / `4.19.325-cip128-st12-g49638c7a8637` (requires existing root; loads its own `k3rw_52242990024200150.ko`) - display `UP1A.231005.007.A1`, SELinux Enforcing, decrypted storage, battery >= 15%, consistent lock state; `tainted_mask` is informational only). If SELinux is Permissive on a rooted headset the engine sets it to Enforcing for the session via `su` before re-checking the gate.
- `eureka` / Quest 3 -> **Quest 3 engine** (which then applies its own preflight: model, codename, display, accepted build, slot, OTA/snapshot/GPT checks, `/system` SHA-256, boot/vbmeta integrity).
- `panther` / Quest 3S -> **Quest 3S (panther) engine** (build-locked to `4183210031400610` / `4183210034000610`, adb mode only; the wrapper runs the contributed `engines/panther/` engine unmodified in a separate process - its module names collide with the Quest 3 engine - relays its log output and keeps its RPMB dumps in `<temp>/QuestUnlocker/panther_partitions`). Other Quest 3S builds and already-unlocked/ non-green units are refused before any write. `--panther-relock` runs the engine's relock script instead of unlock.
- Anything else -> error listing detected values, exit code 2, nothing changed.

If no adb device is present, the tool checks fastboot devices: `--status` prints fastboot info; an interrupted Quest 3 flash with saved state (or `--resume-fastboot`) resumes the Quest 3 fastboot flash; a Quest 2 in fastboot is told to boot to Android (or use `--fix-recovery` if it is stuck in recovery); a Quest 3S in fastboot is told to boot to Android (the panther engine works in adb mode with a per-boot root shell). With `--fix-recovery`, a device in adb `recovery` state is accepted directly (the tool runs `adb reboot bootloader`, verifies it is a Quest 2 in fastboot, then repairs it).

## Quest 2 engine details (Keymaster TA -> RPMB `OVR0`)

1. **Gate** (above) + Wi-Fi forced OFF and asserted.
2. **Temporary root + stock partition check + stealth LKM**: on a headset with an existing root shell (`su` uid 0) the engine uses **root mode** - resolves kernel symbols from `/proc/kallsyms` (`kptr_restrict=0`), loads the build-matched `k3rw.ko` via `lkm_loader`, restores SELinux `Enforcing` and skips the uinput temp-root exploit (build `52242990024200150` is root-mode only). Otherwise it stages `k3_root_success` (uinput race -> root daemon TCP 4455, up to 6 attempts). In both cases it hashes active-slot `boot` (83,886,080 B), `vbmeta`, `vbmeta_system`, `vbmeta_vendor` (4,096 B each) and requires each to match the pinned SHA-256 from that build's OTA payload (every OTA op hash verified; bundled `keymaster.img` is byte-identical to the OTA's `keymaster` partition). Any mismatch aborts before any RPMB write. Then verifies the hidden `k3rw.ko` `op=100` LKM for the exact kernel, SELinux `Enforcing`, and `tainted_mask=0`.
3. **Phase 1 (read-only baseline)**: mode=1 `QSEECom_send_cmd` only; `0x10B` importKey DER corruption -> TA R/W; temporarily patches 5 GOT qwords in TA RAM (`qsee_is_sw_fuse_blown` PLT + 4 shared-buffer stubs -> `mov w0, wzr; ret`) to bypass the per-boot SW-fuse-1 gate so native `0x202`/`0x203` work after normal Android boot; `0x202` reads `OVR0`, cross-checked byte-exact against independent UFS `SG_IO`; saves 3 byte-identical backups + manifest of **your own** baseline (no reference baseline bundled).
4. **Phase 2A (single write)**: checks preconditions/GOT patch; derives `byte8 | 0x03` (`0x1C -> 0x1F` 64GB/128GB, `0x14 -> 0x17` 256GB; upgrade `0x1D/0x15 -> 0x1F/0x17` sets only the critical bit), stages exact 4096 bytes at handle ION `hbase+0x7000` with HLOS readback, issues **exactly one** authenticated `0x203` write inside `armed_write_window`; verifies 5x `0x202` + `SG_IO` + write counter `+1`; restores all 5 GOT slots in `finally`. No retry of a failed write. The independent SG_IO reader resolves BTMK from the RPMB PTBL (LBA 12 or 780; rejects ambiguous layouts) and accepts both `0x1C` and `0x14` factory bases.
5. **Verify + unlocked-boot fix + wipe**: `adb reboot bootloader` -> `unlocked: yes`, `Device unlocked: true`, `Device critical unlocked: true` (and `Secure boot: true`, `Retail device: true` unchanged). Flashes `vbmeta_<slot>`, `vbmeta_system_<slot>`, `vbmeta_vendor_<slot>` with the bundled exact stock OTA images patched to `flags=3` (only byte 123: `0x00 -> 0x03`; verification + dm-verity disabled), erases `misc` (stale recovery BCB), and erases `metadata`, `userdata`, `vision` (if present; factory reset) so Android can create fresh encryption keys in the unlocked state -> `fastboot continue` -> Android boots. Because the wipe resets settings, post-boot verification accepts adb `device` (then checks `flash.locked=0`, `verifiedbootstate=orange`, `vbmeta.device_state` unlocked-or-empty, Enforcing, build/kernel unchanged), adb `unauthorized` (Android adbd up, debugging prompt pending), or no adb for 50 s while out of fastboot/recovery. Removes `/data/local/tmp` helpers when adb is available. **`boot`/`system` untouched.** Finish headset setup and re-enable Developer Mode + USB debugging after the wipe.

**Critical upgrade (already unlocked normally)**: if `ro.boot.flash.locked=0`/orange and fastboot `oem device-info` reports `Device critical unlocked: false`, the tool upgrades in-place: it boots back to Android, deploys temp root/LKM (verifying stock boot and stock-or-flags=3 vbmeta), runs Phase 2A with `--upgrade-critical` (fresh live baseline, ONE `0x203` write setting bit 1: `0x1D -> 0x1F` or `0x15 -> 0x17`; original locked baseline manifest stays usable for `--restore`), verifies `Device critical unlocked: true` in fastboot, re-applies vbmeta `flags=3` + `misc` clear, boots Android and verifies data/package list unchanged (NO wipe).

**Recovery repair (`--fix-recovery` / `--fix-recovery --wipe-data`)**: for an already-unlocked Quest 2 stuck in Android recovery with "Can't load Android system. Your data may be corrupt..." (stock `prompt_and_wipe_data` BCB). Accepts the headset in adb `recovery` state or fastboot, reboots to bootloader if needed, verifies `unlocked: yes` and identity (`hollywood` fastboot id or an existing Quest 2 run for that serial; never touches a Quest 3), flashes the three active-slot vbmeta images with `flags=3`, erases `misc`, `fastboot continue`. Without `--wipe-data` it waits for Android and verifies data intact (`ce_available=true`, package manager responds). With `--wipe-data` it also erases `metadata`/`userdata`/`vision` (factory reset); this is required when the headset still lands in recovery after the flags=3 fix, because its old locked-state userdata keys cannot decrypt while unlocked. After a wipe, adb is normally unauthorized/off until setup + USB debugging are enabled again; the tool reports that state as success.

**Restore (`--restore MANIFEST`)**: validates manifest hashes and that `OVR0` serial `0x990` matches the connected headset. Because the unlock flow flashes vbmeta `flags=3`, restore first reboots to bootloader **while still unlocked**, reflashes the three active-slot stock vbmeta images (`flags=0`), boots Android again, then acquires temp root, re-hashes `boot`/`vbmeta*` and refuses unless they match the stock OTA flags=0 hashes (custom `boot` would fail locked verified boot; nothing is written in that case), writes the baseline byte8 (`0x1C` or `0x14`, clearing both unlock + critical bits) with one `0x203`, reboots bootloader, checks `Device unlocked: false`/`Device critical unlocked: false`, `fastboot continue`, and verifies `flash.locked=1`, `verifiedbootstate=green`, `vbmeta.device_state=locked`, Enforcing, decrypted storage, unchanged package list. Restore does not wipe data, but because first-time unlock factory-resets the headset, you must complete setup and re-enable Developer Mode + USB debugging before running `--restore`.

The Quest 2 independent `SG_IO` RPMB reader (`work/rpmb_sg/devinfo_sg.py`) reads the region-0 partition table (entries at byte `0x50`, 16 B each) and locates the `BTMK` start LBA dynamically (accepts the known layouts at 512-byte LBA **12** and **780**; rejects ambiguous/multiple valid OVR0 blocks), so units with either RPMB layout unlock and cross-check correctly. Keymaster `0x202`/`0x203` always target `stor_id=0` sector 0, which maps to the start of BTMK regardless of its physical LBA.

Pinned Quest 2 stock hashes (build `52371960030000150` OTA; the `52371960023100150` and `52242990024200150` OTA hashes are bundled alongside as `assets/stock_hashes_52371960023100150.json` and `assets/stock_hashes_52242990024200150.json`):

| Partition | Size hashed | SHA-256 |
| --- | --- | --- |
| `boot` | 83,886,080 B | `60c086999f57936defaa6ce2448e3fc4587600fa578e3374f11c3569d1a22ed3` |
| `vbmeta` | 4,096 B (flags 0, rollback 1791504000) | `bfc0d3915ddb63476c0c6ef6f6e0dc502c1f3cef9b6e032509c07277e70073a7` |
| `vbmeta_system` | 4,096 B | `8fd8088157a514ddecdf54e0f770835c76ee51a7932da4de6509388b8bfa1414` |
| `vbmeta_vendor` | 4,096 B | `64de0a272c4f0ed2166738d7908728e6d579a37f683540af1f65b6654e68c107` |

## Quest 3 engine details (v1.0.2 + 29-build support + Cranberry/preload root)

1. Preflight: model `Quest 3`, codename `eureka`, display `UP1A.231005.007.A1`, build in the 29-build registry `src/assets/q3_builds.json` (the 27 builds 52433670017700520 .. 53145330044500520 plus 52345320035400520 and 53145330047400520), active slot, OTA/Virtual A/B snapshot state, GPT slot attrs, stock `/system` SHA-256, boot/vbmeta integrity.
2. Root: bundled **Tiramisu** temp root on `53145330037100520`; bundled **Cranberry** (CVE-2026-98276, runtime-only, Windows) on `53145330044500520`; bundled **preload/IonStack** temp root on `52345320035400520` (pushes `assets/preload/preload` + `ionstack.conf`, installs `/data/local/tmp/su`); otherwise reuse existing root (`uid=0`/`su`). Cranberry credit: **Jamman101213** (Cranberry-Quest-3-Root).
3. Bootloader + critical unlock: `cc_passthrough` + keymaster64 ROP sets RPMB `OVR0` to `base|1` then `base|3` (`0x1c -> 0x1d -> 0x1f` when locked byte `0x1c`; `0x14 -> 0x15 -> 0x17` on units shipping locked `0x14`; corrupt `0x16`/`0x1e` refused), double-checked with EL1 `rpmb_dump`, auto-revert on mismatch.
4. `/system` boot fix: patches 4 verified 4 KB blocks (FBE keyring stub in `/system/bin/init` + `build.prop` debug/permissive flags) with full-partition SHA-256 checks before/after.
5. Fastboot: `rb_bl` reboot, verifies `unlocked: yes`/`current-slot`, erases `misc`, flashes `vbmeta_<slot>` (verity+verification disabled), `vbmeta_system_<slot>`, patched `boot_<slot>` (bundled xz-compressed patched image, decompressed + SHA-256 verified for the original two builds; for the other registered builds the current `boot_<slot>` is read through root, verified/patched on the host with the same init/prop.default/cmdline changes, and cached before flashing); on first-time locked->unlocked transition wipes `metadata`, `userdata`, `vision`.
6. Verifies final boot state (root, slot, build, unlocked/orange, SELinux Permissive, `enforcing=0`, mounts, package availability) and cleans up. Supports interrupted-flash resume via `--resume-fastboot`.

See the Quest 3 engine README inside `sources/Quest3Unlocker-source.zip` for full Quest 3 details (Linux setup, troubleshooting, credits).

## Quest 3S (panther) engine details (builds `4183210031400610` / `4183210034000610`)

The Quest 3S engine lives in [`engines/panther/`](engines/panther/README.md) - contributed in PR #31 by **SaltyGarb** and bundled **unmodified** into the Windows exe and Linux binary (staged to `<bundle>/panther`).

1. **Why a separate engine**: upstream Quest 3 flashes patched `boot` + `vbmeta` + `/system`. On panther, ABL's `EnforceBootCountLimit` (`0x443d0`) checks `unlocked-reboot-count` at RPMB `OVR0 +0x9f8` and auto-relocks + wipes userdata on the first reboot if it stays `1`. The signed Meta unlock script (record `0x0B`) sets that field to `0` (Unlimited); the panther engine sets the same field directly via the keymaster64 ROP, so no partition flashing is required.
2. **Preflight** (`panther_bypass_unlock.py`): verifies `ro.product.device == panther`, build `4183210031400610` or `4183210034000610`, slot `_a`/`_b`, locked/green state, and stock SHA-256 of active-slot `boot`, `vbmeta` and `/dev/block/mapper/system` against the bundled panther `assets/q3_builds.json` entry for that build/slot.
3. **Stage-0 + OVR0 write** (`rop_unlock.py` + `tw/`): starts `/data/local/tmp/cc_passthrough 39527`, runs `do_stage0`, cross-checks ROP readback against an independent EL1 `rpmb_dump`, then writes in two verified phases: (a) flags `base|0x01` + `unlocked-reboot-count` `1 -> 0` (BTMK sector 4, byte offset `0x1f8`, `a0 = 0x800` byte offset), (b) flags `base|0x03` (critical). All other bits are preserved (`0x6014 -> 0x6015 -> 0x6017`, `0x601c -> 0x601d -> 0x601f`). Any verification failure triggers an automatic revert write.
4. **Relock** (`panther_relock.py`, wrapper `--panther-relock`): requires unlocked/orange + stock hashes, clears state bits 0/1 and sets count back to `1`.
5. **After the engine finishes** the wrapper prints the manual next steps: `adb reboot bootloader` -> `fastboot getvar unlocked` / `fastboot oem device-info`, `fastboot erase metadata/userdata/vision/misc`, `fastboot reboot` (first unlock factory-resets `/data` because FBE keys are bound to the locked state).
6. **Requires** a per-boot root shell (`su`) and `/data/local/tmp/{cc_passthrough,rpmb_dump}` (e.g. BUFFTER / PryanikQuestROOT `wq7x_kprobe` + `wq7x_run`); the wrapper does not obtain root for Quest 3S. The contributor verified unlock + relock on a physical Quest 3S (only bytes `+0x08` and `+0x9f8` of the 2 MB RPMB changed; stock `boot`/`vbmeta`/`system`/`abl`/`xbl`/`tz`/`hyp`/`devinfo` hashes unchanged).

## Repository layout

```
GoshaByte/Quest3Unlocker/
  README.md
  THIRD_PARTY_NOTICES.md
  requirements-build.txt
  build.py                       extracts both engine zips + copies engines/panther, applies integration patches, runs PyInstaller (Windows exe / Linux ELF)
  questunlocker.sh               Linux/macOS source-mode launcher (local .venv + deps + stage + run)
  engines/panther/               Meta Quest 3S (panther) engine (PR #31 by SaltyGarb): README + src/{panther_bypass_unlock.py, panther_relock.py, rop_unlock.py, assets/q3_builds.json, tw/}
  sources/
    Quest3Unlocker-source.zip    Quest3Unlocker v1.0.2 (commit 46e87d6) + 29-build support (incl. 52345320035400520 and 53145330047400520) and Cranberry/preload root integration
    Quest2Unlocker-source.zip    Quest2Unlocker source snapshot (engine + assets; 3 Quest 2 builds, root-mode bootstrap)
  src/
    main.py                      unified CLI: auto-detect, confirm, dispatch to Q3/Q2/Q3S engine, status, restore, panther relock
    common.py                    shared logger/tee, subprocess helper, adb/fastboot device probe + classifier (Quest 2/3/3S)
    selftest.py                  unified offline self-test (all engines + detection)
    assets/meta.ico              icon
  dist/QuestUnlocker.exe         built single-file Windows executable (gitignored)
  dist/QuestUnlocker-linux-x86_64  built single-file Linux ELF executable (gitignored)
```

The two engines are kept as separate source zips (matching their upstream repos):

- **Quest 3**: `sources/Quest3Unlocker-source.zip` is based on `GoshaByte/Quest3Unlocker` v1.0.2 (`46e87d6`, built from the `meewene` fork's hardening + Linux support) with 29-build support (per-build OTA vbmeta/syspatch data + runtime boot patching), Cranberry root integration for build `53145330044500520` by **Jamman101213**, and preload/IonStack root integration + OTA-derived syspatch/vbmeta data for build `52345320035400520`. It also carries the v2.4.0 fixes: `syspatch.json` block[2] return-branch/NUL fix for the 5243/5264-derived builds and locked OVR0 `0x14` baseline support (dynamic `base|1`/`base|3` targets). Its original unpacked tree remains browsable in this repository's git history (tag `1.0.2`).
- **Quest 2**: `sources/Quest2Unlocker-source.zip` contains the complete Quest2Unlocker source (keymaster chain modules, prebuilt ARM64 helpers, stock hashes, selftest) with multi-build profiles (`52371960023100150`, `52371960030000150`) and root-mode bootstrap + profile `52242990024200150` (`work/root_lkm.py`, root/kallsyms symbol resolution in the live-chain modules).

`build.py` extracts both zips into `build/unified/{quest3,quest2}`, copies `engines/panther/src` to `build/unified/panther`, renames the Q3/Q2 `main.py`/`selftest.py` modules to avoid collisions (`q3_cli.py`, `q3_selftest.py`, `q2_selftest.py`), patches `resource_root()` in both cores to use `Q3_RES`/`Q2_RES` env dirs (and `_MEIPASS/quest3|quest2` when frozen), copies the unified wrapper, and builds a PyInstaller onefile console binary: `dist/QuestUnlocker.exe` on Windows, `dist/QuestUnlocker-linux-<arch>` (e.g. `QuestUnlocker-linux-x86_64`) on Linux. Engine `.py` files are bundled as data and imported at runtime; all stdlib modules they use are collected explicitly. On Linux the release workflow builds and `--check`-verifies the ELF binary on `ubuntu-latest`.

### Building from source

```powershell
python -m pip install -r requirements-build.txt
python build.py                    # stages build/unified/ and builds dist\QuestUnlocker.exe
dist\QuestUnlocker.exe --check     # offline self-test

# source-mode check without building the exe:
python build.py --stage-only
python build\unified\main.py --check
```

```bash
# Linux (same steps; produces dist/QuestUnlocker-linux-x86_64)
python3 -m pip install -r requirements-build.txt
python3 build.py
./dist/QuestUnlocker-linux-* --check --no-pause
```

## Verification status

- **v2.8.0 - Quest 3S (panther) build `4183210034000610` support (issue #39)**: second panther build added from the OTA linked in the issue (`q3s_4183210034000610.zip`, `post-build=oculus/panther/panther:14/UP1A.231005.007.A1/4183210034000610`, Android 14). Stock hashes come from the OTA payload manifest: `boot` sha256 `3dd31c34…` (100,663,296 B), `system` sha256 `1058dace…` (952,639,488 B); `vbmeta` (8,192 B) and `vbmeta_system` (4,096 B) are zero-padded to the 65,536-byte GPT partitions - the same convention was verified against the already-supported `4183210031400610` OTA (padded hashes equal its registry `vbmeta_ota_sha256` / `vbmeta_system_ota_sha256`); `keymaster` and `tz` images are byte-identical in both 3S OTAs (and pad to the bundled `tw/bootchain_5314/keymaster_b.img` / `tz_b.img`), so the same keymaster64 ROP applies. `panther_bypass_unlock.py` / `panther_relock.py` now accept both builds (`SUPPORTED_BUILDS`), read the build from `ro.build.version.incremental`, look up expected hashes per build + detected slot, and the wrapper selftest checks both builds on slots `_a`/`_b`. Verified offline: payload parse + all partition hashes, keymaster/tz equality, padded-vbmeta match on 3140, engine `--check` in source mode, Windows exe and Linux binary. Reported by **Unixityyy** (#39).
- **v2.7.2 - Quest 3S (panther) slot-aware stock-hash preflight (issue #38 follow-up)**: with the v2.7.1 root-shell detection in place, the retry log showed `[+] root shell: cand_c su` working and the raw sha256 output revealing the real bug: the unit is on slot `_b`, but `load_expected()` in `panther_bypass_unlock.py` / `panther_relock.py` hardcoded `boot_a`/`vbmeta_a`/`system_a` keys while preflight hashed `boot_b`/`vbmeta_b`/`system_b` (hashes matched the registry exactly). `load_expected(slot)` now keys the expected hashes by the detected slot suffix, so both `_a` and `_b` units unlock/relock.
- **v2.7.1 - Quest 3S (panther) root-shell detection (issue #38)**: the bundled panther engine (`panther_bypass_unlock.py` / `panther_relock.py`) no longer assumes `su -c '<cmd>'` works on every root provider. `detect_su()` mirrors the Quest 2/Quest 3 detection (root adbd, `su -c`, interactive `su` on stdin, `su -c /system/bin/sh` on stdin, AOSP-style `su 0`; candidates `su`, `/system/bin/su`, `/system/xbin/su`, `/data/local/tmp/su`, `/debug_ramdisk/su`) and `root_sh()` reuses the working style for the preflight `sha256sum`, the `rpmb_dump` capture and the `cc_passthrough` start. Stock-hash mismatches now report the detected root style, exit code and raw output instead of just `None != <hash>`. `--check` asserts the helpers are present in the bundled engine.
- **v2.7.0 - Quest 3 build `53145330047400520`, OVR0 payload tolerance, Quest 2 root detection** (PR #34 by **callbacked**): build `53145330047400520` (kernel `5.10.252`, `UP1A.231005.007.A1`) is registered as the 29th Quest 3 build with its own 64 KiB `vbmeta`/`vbmeta_system` stock images (AVB0 flags 0, hashes cross-checked against `q3_builds.json`), 4-block `/system` syspatch delta (entry BL -> cave, `cave+0xfc` return B -> entry+4, cave `init_fbe_ses` + NUL verified) and runtime boot patching; it needs a pre-existing root shell (contributor used **exegol**, a Linux 5.10.252 io_uring UAF root). **OVR0 payload tolerance (issues #32/#19)**: several retail Quest 3 units carry extra non-zero bytes in the opaque OVR0 payload area (`0x4c..0x57`); `rop_unlock.ovr_sector_layout()` now tolerates and reports them instead of aborting, and preserves them verbatim (only byte 8 is written; write verification still requires every other byte of BTMK[0:0x2000] to be unchanged) - `--check` covers the exact reported layout. **Quest 2 root-mode detection (issue #37)**: `root_lkm.detect_su()` now mirrors the Quest 3 engine (root via `su -c`, interactive `su` on stdin, `su -c /system/bin/sh` on stdin, AOSP-style `su 0`, a root adbd, or a `su` binary at `/system/bin/su`, `/system/xbin/su`, `/data/local/tmp/su`, `/debug_ramdisk/su`) and reuses the working form for `setenforce 1`/kallsyms/`lkm_loader`; `set_enforcing` verifies `getenforce` is actually `Enforcing` before claiming success. **deploy_op100 error hint (issue #33)**: a failed stealth-LKM banner/Enforcing self-test now explains the automatic rollback and tells you to reboot if SELinux was left Permissive.
- `QuestUnlocker.exe --check` passes in the built exe (and in source staging): unified engine trees, auto-detection classification (Quest 2/Quest 3 accepted, unknown/Quest Pro refused; wrapper build lists cross-checked against the engine registries), bundled adb/fastboot smoke test, Quest 3 host-deps/asset audit, **Quest 3 engine self-test (6 groups: assets, syspatch 29 builds incl. entry->cave, cave+0xfc return branch and cave NUL checks, 29 vbmeta images, ROP builders, OVR0 flag plan/validation for `0x14` and `0x1c` baselines)**, **Quest 2 engine self-test (12 groups: 67 asset hashes, per-build profile assets for `52371960023100150`, `52371960030000150` and root-mode `52242990024200150`, stock partition + vbmeta flags=3 image pins, PTBL BTMK lookup (LBA 12/780/ambiguous), Keymaster command table/k3rw pins, ROP guards, OVR0 diff gates + 64GB/128GB/256GB + critical-upgrade targets, 0x203 single-write window, gate accept/refuse matrix for all 3 builds, mocked unlock/critical-upgrade/fix-recovery(+wipe)/restore orchestration + Quest 3 refusal, stock/flags3 upgrade partition verification + fastboot critical-state checks, read-only `fastboot_diagnostic` getvar/oem dump, root-mode `su`/kallsyms/`lkm_loader` bootstrap)**.
- **Quest 3S (panther) support (v2.6.0, PR #31 by SaltyGarb)**: `engines/panther/` is bundled unmodified into the Windows exe and Linux binary; the wrapper auto-detects `panther` as `quest3s` (checked before Quest 3 because "Quest 3S" contains "quest 3"), runs the panther engine in a separate clean process (its `rop_unlock`/`tw` module names collide with the Quest 3 engine), relays its output into the unified log, and redirects its RPMB dumps from the author's hardcoded `/tmp/opencode/...` to `<temp>/QuestUnlocker/panther_partitions` at runtime (engine source untouched). `--check` runs the bundled engine's selftest child (imports `rop_unlock`, `panther_bypass_unlock`, `panther_relock`, loads `tw/`, parses `keymaster_b.img` via lief and pins the `SUB_READ_BTMK` code bytes at `0x1acbc`, `COUNT_OFF=0x9f8`, `STATE_UNLOCK_BITS=0x03` and build `4183210031400610`). Contributor verification was on physical Quest 3S hardware; no Quest 3S was attached while building this wrapper release.
- **Linux port (v2.5.0)**: the release workflow now also runs a `linux` job on `ubuntu-latest` that installs Google platform-tools, runs the source-mode `--check`, builds `QuestUnlocker-linux-x86_64` with PyInstaller (onefile ELF) and verifies the built binary with `--check` before it is attached to the same GitHub Release as the Windows exe. Wrapper `find_tool()` on Linux checks `Q3_ADB`/`Q2_ADB`/`Q3_FASTBOOT`/`Q2_FASTBOOT` overrides, `PATH`, platform-tools installed by `--setup` under `$XDG_DATA_HOME/Quest{3,2}Unlocker/platform-tools` and common Android SDK paths, and the wrapper prepends the resolved `adb`/`fastboot` directories to `PATH` so the Quest 2 engine's `adb`/`fastboot` subprocesses use them too. `questunlocker.sh` provides one-command Linux/macOS source mode (venv + deps + stage + run). The prebuilt Linux binary needs a glibc >= 2.28 host (Ubuntu 20.04+, Debian 10+, Fedora 30+).
- Quest 3 engine: upstream 1.0.2 code plus Cranberry root integration for build `53145330044500520` (Windows), 27-build support, and build `52345320035400520` support (OTA `q3_52345320035400520.zip`: keymaster LOAD segments and the libqsee/command-manager segments used by the ROP chain are byte-identical to the 5314 build; boot/vbmeta/vbmeta_system/system are build-specific; per-build vbmeta + syspatch data bundled and host-side runtime boot patching added; preload/IonStack root assets from the build folder bundled for automatic root). Cranberry is runtime-only and was verified upstream on `53145330044500520`; the 52345320035400520 build's runtime boot-patch/syspatch data and preload root integration are verified offline/static in this build (no headset attached). `q3boot` was verified against the stock boot image from the 52345320035400520 OTA (stock SHA-256, 5-byte ramdisk patch, `inspect_boot_image` markers), and the build's reconstructed 4-block `/system` patch matches the pinned final system SHA-256 (`7fe900fe...`). v2.4.0 fixes: issue #27 (`syspatch.json` block[2] return branch at `cave+0xfc` now targets the `init` block entry - the old branch jumped past the `init_fbe_ses` string to the NUL terminator - for the 5243/5264-derived builds, and the stray NUL at `cave+0x11c` is removed; affected pinned final hashes cleared so they are recomputed; all 29 builds re-verified in `--check`) and issues #22/#28/#29 (OVR0 `0x14` locked baseline accepted and handled like Quest 2 256GB: `0x14/0x15/0x17` valid, targets derived as `base|1`/`base|3`; `0x16/0x1e` rejected).
- Quest 2 engine chain was live-proven separately (read-only Phase 1 baseline + Phase 2A unlock write on a retail Quest 2 build `52371960023100150`); the vbmeta `flags=3` boot fix follows the live-proven Quest 2 recipe, and the 256GB (`0x14 -> 0x17`) + critical-unlock (`| 0x03`) support comes from PR #17 by **URFAVF3MBOY**. Field testing showed old locked-state userdata cannot be decrypted after a first-time unlock, so first-time unlock factory-resets `metadata`/`userdata`/`vision` like Quest 3 and `--fix-recovery --wipe-data` handles headsets unlocked by older versions. The wipe-based, 256GB and critical-upgrade paths are offline/mock verified only in this build. Build `52242990024200150` support comes from PR #23: `--check` validates its stock hashes, vbmeta flags=3 images and build-matched `k3rw` module; on a connected rooted build `52242990024200150` headset (Linux, existing root, kernel `4.19.325-cip128-st12-g49638c7a8637`) the full read-only Phase 1 chain (Keymaster `0x10B` DER bootstrap -> GOT patch -> native `0x202` OVR0 read + SG_IO cross-check, byte-exact, zero RPMB writes, GOT restored) was run successfully; Phase 2A write/fastboot/wipe remains offline/mock-verified only for this build. Linux source mode for both engines, root-mode bootstrap (existing `su` + `/proc/kallsyms` symbols, no uinput temp-root) and platform-appropriate adb/fastboot handling come from PR #23 and PR #25. No Quest 2 or Quest 3 is attached while building this combined wrapper, so run one supervised unlock per headset model before wide public announcement.
- **64GB Quest 2 (build `52371960023100150`) field-verified**: read-only Phase 1 baseline capture on a retail launch-model 64GB unit confirmed `OVR0` byte8 `0x1C`, byte-identical to the 128GB baseline (OVR0 byte8 has no storage-capacity bit - see `q2core.py`). A full live run (Phase 1 + Phase 2A `0x203` critical-unlock write + fastboot verification + vbmeta `flags=3` boot fix + `--fix-recovery --wipe-data`) completed successfully end-to-end, reaching `Device unlocked: true` / `Device critical unlocked: true` and a fully booted, decrypted Android with `ro.boot.flash.locked=0` / `verifiedbootstate=orange`. `KNOWN_LOCKED_BYTE8`/docs updated to label `0x1C` as 64GB/128GB.
- **Fastboot false-positive (v2.4.1 note)**: some bootloaders answer fastboot's automatic dynamic-partition "super" metadata probe (sent before every `flash`) with a `FAILED (... 'Unsupported Operation')` line even though the real partition write that follows still succeeds (`Writing '<partition>' OKAY`). `_fb_cmd` (since v2.4.0, from PR #25's engine) strips that specific known-benign preflight line (`fetching super`, `failed to fetch first`) before judging success; a genuine write failure (`FAILED`, `error:`) is still caught. No further change was needed for v2.4.1.
- **Clearer post-error diagnostics**: when an unlock/restore/fix-recovery run fails while the headset is in fastboot/bootloader mode, the automatic diagnostic snapshot used to read Android properties over adb - which cannot reach a device in fastboot - and printed every field blank with a wall of "is not a Meta Quest 2"/"firmware build '' != supported" style messages that reads like the headset is unrecognized or damaged. It now detects this case and prints live **read-only** fastboot state via the new `q2core.fastboot_diagnostic()` helper (only `getvar current-slot`/`product`/`unlocked`/`is-userspace` + `oem device-info`, never `reboot`/`flash`/`erase`/`continue`; dump saved to `<data_dir>/diag_fastboot/fastboot_device_info.txt`), and tolerates failing fastboot commands - used by both the unified wrapper and the standalone Quest2Unlocker CLI.

## Credits
hi lol - land

- **GoshaByte** - original Quest3Unlocker project, exploit integration, ROP chains, tooling.
- **meewene** - Quest3Unlocker 1.0.2 hardening, build-id keyed assets, Linux support, boot/recovery fixes (source mirrored in `sources/Quest3Unlocker-source.zip`).
- **Land64** - contributor, original Quest2Unlocker project.
- **URFAVF3MBOY** - PR #17: 256GB Quest 2 support (factory byte8 `0x14` -> `0x17`), critical unlock (unlock + critical bits in one RPMB write), critical-upgrade path, and dynamic PTBL/byte8 handling. Thank you!
- **Jamman101213** - [Cranberry-Quest-3-Root](https://github.com/Jamman101213/Cranberry-Quest-3-Root): CVE-2026-98276 runtime-only root + HorizonX Magisk payload for Quest 3 build `53145330044500520` (and Quest 3S port), bundled under the Quest 3 engine's `assets/cranberry/`. Thank you!
- **Redroadsl** - PR #21: Quest 3 build `52345320035400520` support (OTA-derived vbmeta/syspatch data + runtime boot patch) and bundled preload/IonStack temporary root. Thank you!
- **meeyao** - PR #23: Quest 2 build `52242990024200150` profile (stock hashes, vbmeta flags=3 images, build-matched `k3rw`), root-mode bootstrap (`root_lkm.py`, existing `su` + `/proc/kallsyms` symbol resolution), Linux host adb/fastboot + XDG data dir handling. Thank you!
- **ajglas** - PR #25: Quest 2 multi-build profile engine (`q2profiles.py`), build `52371960030000150` support, fastbootd/`is-userspace` handling, fastboot output filtering and Linux-aware selftest. Thank you!
- **SaltyGarb** - PR #31: Meta Quest 3S (`panther`) critical unlock engine for build `4183210031400610` (`engines/panther/`: keymaster64 ROP unlock/relock with `unlocked-reboot-count` (`+0x9f8`) bypass of ABL `EnforceBootCountLimit`, bit-preserving OVR0 state writes, EL1 `rpmb_dump` cross-checks, no partition flashing). Thank you!
- **Unixityyy** - issue #39: Quest 3S build `4183210034000610` device data + OTA dump, enabling the second panther build. Thank you!
- **callbacked** - PR #34: Quest 3 build `53145330047400520` support (stock hashes, 64 KiB vbmeta images, 4-block `/system` delta, runtime boot patching) and the [exegol](https://github.com/callbacked/exegol) root lead for kernel 5.10.252. Thank you!
- **niko-tar-gz** - PR #30: field verification of the retail 64GB Quest 2 (`OVR0` byte8 `0x1C` is shared by 64GB and 128GB units), `0x1C` labelled as 64GB/128GB across engine docs/logs/selftest, and fastboot-mode post-error diagnostics. Thank you!
- Upstream third-party projects listed in `THIRD_PARTY_NOTICES.md`.
