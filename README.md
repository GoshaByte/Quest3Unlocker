# QuestUnlocker (GoshaByte/Quest3Unlocker)

[![Repository](https://img.shields.io/badge/GitHub-GoshaByte%2FQuest3Unlocker-blue)](https://github.com/GoshaByte/Quest3Unlocker)

Add nox.games on Discord for any Inquiries.

A bootloader unlocker for Quest 2, 3, and 3S.

## Requirements

- **Host**:
  - **Windows 10/11 x64:** `QuestUnlocker.exe` — Python, `adb` and `fastboot` are bundled.
  - **Linux x86_64:** `QuestUnlocker-linux-x86_64` (glibc 2.28+). Needs `adb`/`fastboot` on `PATH`, or run `--setup` once.
  - **macOS / from source:** Python 3.10+ and `adb`/`fastboot`, then run `./questunlocker.sh` to setup dependencies.
- A Quest 2, 3, or 3S with Developer Mode and USB Debugging enabled. You may need to allow USB debugging in the headset when you connect.
- A USB data cable

## Quick Start

1. Check your build in **Support** below. If your build requires root, do so first.
2. Back up anything on your headset you care about: first-time unlock erases all data and apps.
3. Connect the headset, download the release for your OS from [Releases](https://github.com/GoshaByte/Quest3Unlocker/releases/latest), run the tool, type `YES`, and wait.
4. Finish headset setup and re-enable Developer Mode & USB Debugging.
5. Congrats, you own a bootloader-unlocked headset.

```powershell
# Windows
.\QuestUnlocker.exe --check
.\QuestUnlocker.exe
```

```bash
# Linux x86_64
chmod +x QuestUnlocker-linux-x86_64
./QuestUnlocker-linux-x86_64 --check
./QuestUnlocker-linux-x86_64 --setup   # once: adb/fastboot + udev rules
./QuestUnlocker-linux-x86_64
```

On macOS run `./questunlocker.sh` from a source checkout.

See [USAGE.md](USAGE.md) for every command and option.

## Support
| Headset | Supported firmware builds | Root needed? |
| --- | --- | --- |
| **Meta Quest 2** (`hollywood`) | `52371960023100150`, `52371960030000150` | No (bundled temp root) |
|  | `52242990024200150`, `52202280028100150` |  Yes |
| **Meta Quest 3** (`eureka`) | `53145330037100520` | No (bundled Tiramisu root) |
|  | `52345320035400520` | No (bundled preload root) |
|  | `53145330044500520` | No on Windows (bundled Cranberry), **Yes** on macOS / Linux |
|  | `53145330047400520` + 25 other builds (list below) | Yes |
| **Meta Quest 3S** (`panther`) | `4183210031400610`, `4183210034000610` | Yes |
<details>
<summary><b>Meta Quest 3</b> — the 26 builds that need an existing root shell</summary>

`52433670017700520`, `52433670023300520`, `52433670026500520`, `52433670028200520`, `52433670030600520`, `52433670032200520`, `52433670035200520`, `52433670036000520`, `52433670048800520`, `52641960013400520`, `52641960018200520`, `52641960020000520`, `52641960021500520`, `52641960026500520`, `52641960028000520`, `52641960030600520`, `52641960031600520`, `52641960034500520`, `53145330016600520`, `53145330020900520`, `53145330022100520`, `53145330025800520`, `53145330026600520`, `53145330033300520`, `53145330034700520`, `53145330047400520`

</details>

> [!NOTE]
> For Quest 2 users:
> - Don't delete `phase1\manifest_*.json` or its `.bin` files, in case you need to `--restore` your headset.
> - On `52242990024200150` and `52202280028100150`, some root setups leave SELinux permissive. Use `--allow-permissive-root`.
> - Sometimes an older unlock can leave you stuck in recovery. Use `--fix-recovery`. If it still returns to recovery, factory reset (or use `--fix-recovery --wipe-data` then try unlocking again.

> [!CAUTION]
> - This exploit is **ONLY** supported on Quest 3, Quest 2, and Quest 3S. All other headsets are unsupported.
> - First time unlock **ERASES ALL USER DATA AND APPS**. Backup first.
> - **Never relock** a Quest 3 after using this tool. For Quest 2 use only `--restore` with your own baseline manifest.
> - **Never flash `xbl*`, `abl*`, `imagefv*`, `tz*`, `hyp*`, `devcfg*`, `keymaster*`** or any other bootloader/firmware partition. Never use `fastboot flashing unlock*` / `lock*`. You WILL brick your headset.
> - **Do not unplug USB** while the tool is running.
> - Only run on a headset you own.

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
- **Aurora-StFM** - issue #24: locked/green Quest 2 build `52202280028100150` device dump (boot/vbmeta/keymaster + hashes) and kernel source/config (`oculus-linux-kernel @ 6e428607…` + `config_g4b63ca9fd613.txt`), enabling the fourth Quest 2 build profile and `k3rw_52202280028100150.ko`. Thank you!
- **SubZeroNexii** - issue #46: v2.8.2 Phase 1 log showing the `task ... is a kernel thread (mm==0)` traceback, leading to the `km_cmd_server`/`rpmb_sg` 30 s startup-wait fix. Thank you!
- **root-Dante42** - issue #37: v2.7.1/v2.8.2 test logs on `52242990024200150` with Singularity root (Permissive gate refusal + `setenforce 1` freeze + diagnostics), driving `--set-enforcing-with-root` and `--allow-permissive-root`. Thank you!
- **kuroneko759**, **akistheprogamer95** - issue #19: v2.8.2 Quest 3 logs showing the Windows fastboot timeout after `/system` patch + USB Update Mode. Thank you!
- **Unixityyy**, **deadpixel134**, **resucutie** and everyone who tested and confirmed fixes in issues #33/#35/#39/#42 - thank you!
- Upstream third-party projects listed in `THIRD_PARTY_NOTICES.md`.
