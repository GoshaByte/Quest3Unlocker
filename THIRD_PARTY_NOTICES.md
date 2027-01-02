# Third-party and redistribution notes

QuestUnlocker is a unified wrapper around three engines: two kept as source zips in `sources/`, plus the Meta Quest 3S (panther) engine in `engines/panther/` (contributed in PR #31 by **SaltyGarb**):

- `sources/Quest3Unlocker-source.zip` - based on **GoshaByte/Quest3Unlocker** v1.0.2 (https://github.com/GoshaByte/Quest3Unlocker), whose 1.0.2 source was hardened by **meewene** (https://github.com/meewene/Quest3Unlocker), plus 29-build support (incl. build `52345320035400520` from PR #21 by **Redroadsl** with bundled preload/IonStack root assets, and build `53145330047400520` from PR #34 by **callbacked** with its vbmeta images and syspatch data), bundled **Cranberry-Quest-3-Root** by **Jamman101213**, and the v2.4.0 `syspatch.json`/OVR0 `0x14` fixes. All upstream attribution and notices are preserved in that zip (see its `THIRD_PARTY_NOTICES.md`).
- `sources/Quest2Unlocker-source.zip` - Quest2Unlocker source (Keymaster64 chain modules, prebuilt ARM64 helpers, stock hashes, selftest), with multi-build profiles, root-mode bootstrap (PR #23 by **meeyao**, PR #25 by **ajglas**), build `52242990024200150` support, 64GB Quest 2 field-verification + read-only fastboot diagnostics (PR #30 by **niko-tar-gz**), build `52202280028100150` support (64 KiB vbmeta images + stock hashes from the locked/green device dump published by **Aurora-StFM**, `github.com/Aurora-StFM/quest_2_dump` tag V1, issue #24; `module_layout` CRC for `k3rw_52202280028100150.ko` derived from `facebookincubator/oculus-linux-kernel @ 6e428607392d72708bc95cb7126768494c6b5ac0` + the device config), and build `52371960032600150` support (stock hashes + 4 KiB vbmeta images from the OTA `q2_52371960032600150.zip`, `k3rw_52371960032600150.ko`, per-build `k3_root_success_52371960032600150` helper + source; PR #55 by **corvusmod**).

Both engines bundle unmodified third-party binaries/data and use third-party libraries. They remain under their own upstream licenses and are not covered by any license that may be applied to the QuestUnlocker wrapper code.

## Quest 3 engine (in `sources/Quest3Unlocker-source.zip`)

| Component | Where | Upstream / license |
| --- | --- | --- |
| Android SDK Platform-Tools (`adb.exe`, `fastboot.exe`, `AdbWinApi.dll`, `AdbWinUsbApi.dll`) | `src/assets/bin/` (staged `quest3/assets/bin/`) | https://developer.android.com/tools/releases/platform-tools - Apache License 2.0 |
| MinGW-w64 winpthreads (`libwinpthread-1.dll`) | `src/assets/bin/` | https://www.mingw-w64.org - MIT / BSD-3-Clause-style (`winpthreads` license) |
| Tiramisu / KernelSU components (`libtiramisu.so`, `tiramisu-root`, `ksud`, `kernelsu-quest.ko`) | `src/assets/tiramisu/` | Tiramisu / KernelSU ecosystem |
| SukiSU Ultra (`SukiSU_Nova.apk`) | `src/assets/tiramisu/` | https://sukisu.org - SukiSU project |
| Cranberry Quest 3 Root (`cranberry_oneclick.ps1`, `wq7x_run`, `HorizonX-Magisk.apk`, payload helpers) | `src/assets/cranberry/` | https://github.com/Jamman101213/Cranberry-Quest-3-Root - by **Jamman101213** (CVE-2026-98276 runtime root) |
| Preload / IonStack temp-root assets (`preload`, `ionstack.conf`) | `src/assets/preload/` | Build `52345320035400520` root assets contributed in PR #21 by **Redroadsl** |
| Unicorn Engine (`unicorn`, `libunicorn`/`unicorn.dll`) | runtime/build dependency | https://www.unicorn-engine.org - GPL-2.0 |
| LIEF (`lief`) | runtime/build dependency | https://lief.re - Apache License 2.0 |
| lz4 (`lz4`) | runtime dependency (Quest 3 boot ramdisk recompression) | https://github.com/python-lz4/python-lz4 - BSD-3-Clause |
| PyInstaller (bootloader) | build tool / bundled bootloader | https://pyinstaller.org - GPL-2.0 with bootloader exception |

## Quest 2 engine (in `sources/Quest2Unlocker-source.zip`)

| Component | Where | Upstream / license |
| --- | --- | --- |
| Android SDK Platform-Tools (`adb.exe`, `fastboot.exe`, `AdbWinApi.dll`, `AdbWinUsbApi.dll`, `libwinpthread-1.dll`) | `src/assets/bin/` (staged `quest2/assets/bin/`) | Apache License 2.0; `winpthreads` license |
| Qualcomm QSEECom / ION client libs (`libQSEEComAPI.so`, `libion.so`) | `src/work/km_channel/out/` | Proprietary Qualcomm blobs extracted from the headset / matching firmware |
| Keymaster64 TA image (`keymaster.img`) | `src/work/ota_2310/` | Signed Qualcomm/Meta firmware image (used on PC for command-table verification) |
| `clean_controlled_write.json` | `src/work/der_import_fuzz/` | DER request template derived from the Quest 2 Keymaster TA analysis |
| Custom ARM64 binaries (`k3rw.ko`, `k3rw_52371960023100150.ko`, `k3rw_52242990024200150.ko`, `k3rw_52202280028100150.ko`, `lkm_loader`, `k3mb_client`, `slide_bin`, `k3_root_success`, `km_cmd_server`, `rpmb_sg`) | `src/work/` | Built for Quest 2 `hollywood` kernels `4.19.325-cip132-st16-g78e749c3966f` / `4.19.325-cip132-st16-g54e66a0d196d`, plus the build-matched `k3rw_52242990024200150.ko` for `4.19.325-cip128-st12-g49638c7a8637` (PR #23 by **meeyao**) and `k3rw_52202280028100150.ko` for `4.19.325-cip128-st12-g4b63ca9fd613` (same `cip128-st12` ABI, `module_layout` CRC `0x74b4ebeb` computed from the public kernel source at `6e428607392d72708bc95cb7126768494c6b5ac0` + build config), and `k3rw_52371960032600150.ko` + `k3_root_success_52371960032600150` (+ source) for `4.19.325-cip132-st16-g0cbbd49353ff` (PR #55 by **corvusmod**; `cip132-st16` CRC `0x499d5efd`); C sources included; `km_cmd_server`/`rpmb_sg` rebuilt in v2.9.0 with a 180 s startup wait (issue #46) |
| Python `cryptography` | runtime dependency (AES-ECB in `LiveKMPrims`) | https://cryptography.io - Apache-2.0 / BSD |
| Python `pyelftools` (`elftools`) | runtime dependency (ELF symbol/table parsing) | https://github.com/eliben/pyelftools - Public Domain |

## Quest 3S (panther) engine (`engines/panther/`, bundled into the exe/binary as `panther/`)

| Component | Where | Upstream / license |
| --- | --- | --- |
| `panther_bypass_unlock.py`, `panther_relock.py`, `rop_unlock.py`, `tw/` modules | `engines/panther/src/` | Original code contributed in PR #31 by **SaltyGarb**; builds on the same keymaster64 ROP technique as Quest3Unlocker (GoshaByte) and the `meewene` hardening |
| `tw/km_words.json`, `tw/libqsee_words.json`, `tw/tz_libs_syms.json`, `tw/template_kb_cache.bin` | `engines/panther/src/tw/` | Derived ROP symbol/gadget tables from Quest3Unlocker (same files as the Quest 3 engine) |
| `tw/bootchain_5314/keymaster_b.img`, `tw/bootchain_5314/tz_b.img` | `engines/panther/src/tw/bootchain_5314/` | Signed Meta/Qualcomm firmware images from Quest 3S (panther) build `4183210031400610` (keymaster/tz partitions are byte-identical in build `4183210034000610`), used on the PC only for LOAD-segment/code-offset verification |
| `assets/q3_builds.json` | `engines/panther/src/assets/` | Build registry with panther build `4183210031400610` and `4183210034000610` stock hashes (the latter derived from the OTA linked in issue #39 by **Unixityyy**) |

## Unity / privacy notes

- No author device serial number or author OVR0 baseline backup is bundled in either engine. Quest 2 baseline backups are created only from the connected headset's own RPMB.
- Quest 2 flow makes no network connections, turns the headset's Wi-Fi off for the session, and does not contact Meta servers. Quest 3 flow uses the bundled Tiramisu, Cranberry (Windows; CVE-2026-98276 by Jamman101213) or preload/IonStack runtime root plus ADB/fastboot only, and makes no network connections. Quest 3S (panther) flow uses ADB/root (`su`) + `cc_passthrough`/`rpmb_dump` on the headset only, makes no network connections, and keeps its RPMB dumps in `<temp>/QuestUnlocker/panther_partitions`.
- Linux source mode uses the host's own `adb`/`fastboot` from `PATH` (or `Q2_ADB`/`Q2_FASTBOOT`); the bundled Windows `.exe` copies are only used on Windows. Host Python dependencies (`cryptography`, `pyelftools`, `unicorn`, `lief`, `lz4`) are installed by the user via `requirements-build.txt` or `--setup`.
- If you redistribute `QuestUnlocker.exe` or the source zips, keep the upstream license notices above.
