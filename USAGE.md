# Usage (all commands)

## Linux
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
## Windows
```powershell
QuestUnlocker.exe                      # auto-detect Quest 2, Quest 3 or Quest 3S (panther) and unlock (Quest 2: unlock + critical unlock + boot fix/wipe; already-unlocked regular Quest 2 -> critical upgrade)
QuestUnlocker.exe --status             # read-only device/firmware/state report (adb or fastboot)
QuestUnlocker.exe --fix-recovery        # Quest 2 ONLY: repair recovery loop (vbmeta flags=3 + clear misc; no wipe)
QuestUnlocker.exe --fix-recovery --wipe-data  # Quest 2 ONLY: same + factory reset (erase metadata/userdata/vision)
QuestUnlocker.exe --restore "C:\...\phase1\manifest_....json"   # Quest 2 ONLY: reflash stock vbmeta + restore locked baseline
QuestUnlocker.exe --panther-relock     # Quest 3S (panther) ONLY: clear RPMB OVR0 unlock bits + set unlocked-reboot-count=1
QuestUnlocker.exe --allow-permissive-root  # Quest 2 ONLY (opt-in): existing root provider must stay Permissive (no setenforce 1)
QuestUnlocker.exe --check              # offline self-test of all engines (no headset needed)
```

## All Commands
| Option | Description |
| --- | --- |
| `--status` | Read-only report. Works in adb mode for Quest 2 / Quest 3 / Quest 3S, and in fastboot mode (prints `getvar unlocked`, `current-slot`, `oem device-info`). |
| `--panther-relock` | **Quest 3S (panther) only.** Verifies unlocked/orange state + stock `boot`/`vbmeta`/`system` hashes, then via the keymaster64 ROP clears RPMB `OVR0` state bits 0/1 (all other bits preserved) and sets `unlocked-reboot-count` (`+0x9f8`) back to 1. No `boot`/`vbmeta`/`system` flashing; `/data` FBE keys are bound to the unlocked state, so a factory wipe (`metadata`/`userdata`/`vision`/`misc`) is normally required afterwards. |
| `--fix-recovery` | **Quest 2 only.** Repair an unlocked Quest 2 stuck in Android recovery ("Can't load Android system. Your data may be corrupt") / boot loop. Works with the headset in recovery mode (adb state `recovery`) or already in fastboot: flashes active-slot `vbmeta`/`vbmeta_system`/`vbmeta_vendor` with `flags=3` (stock OTA images, byte 123 changed), erases `misc` BCB, boots Android via `fastboot continue`, verifies. No wipe by default. Refuses Quest 3 and unidentified devices. |
| `--set-enforcing-with-root` | **Quest 2 only, off by default.** If an existing root shell is detected and SELinux is Permissive, run `setenforce 1` for the session before the gate (via the detected `su` style). Some per-boot root providers (e.g. Singularity-style Magisk setups on `52242990024200150`) can freeze their UI/adbd when switched to Enforcing at runtime - a reboot recovers. Without this flag a Permissive device is refused and the gate problem text points at the flags. |
| `--allow-permissive-root` | **Quest 2 only, opt-in / experimental.** With an existing root shell and SELinux Permissive, do **not** run `setenforce 1` (avoiding the Singularity-style runtime freeze from #37); keep SELinux Permissive and run the whole unlock / critical-upgrade chain as-is. The read-only Phase 1 still runs first and verifies everything before the single `0x203` write. Cannot be combined with `--set-enforcing-with-root`, `--restore`, `--fix-recovery`, `--status`, `--resume-fastboot`, `--panther-relock`, `--wipe` or `--build`. |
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
