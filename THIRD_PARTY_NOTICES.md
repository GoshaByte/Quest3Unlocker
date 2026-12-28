# Third-party components

Quest3Unlocker bundles unmodified third-party binaries and libraries. They remain under
their own upstream licenses and are not covered by any license that may be applied to the
original Quest3Unlocker code.

| Component | Where | Upstream / notes |
| --- | --- | --- |
| Android SDK Platform-Tools (`adb.exe`, `fastboot.exe`, `AdbWinApi.dll`, `AdbWinUsbApi.dll`) | `src/assets/bin/` | https://developer.android.com/tools/releases/platform-tools — Apache License 2.0 |
| Tiramisu root components (`libtiramisu.so`, `tiramisu-root`, `ksud`, `kernelsu-quest.ko`) | `src/assets/tiramisu/` | Tiramisu / KernelSU ecosystem; see the upstream projects for source and licenses |
| SukiSU Ultra (`SukiSU_Nova.apk`) | `src/assets/tiramisu/` | https://sukisu.org — SukiSU project |
| Unicorn Engine (Python package + `unicorn.dll`, bundled into the exe) | build dependency | https://www.unicorn-engine.org — GPL-2.0 |
| LIEF (Python package, bundled into the exe) | build dependency | https://lief.re — Apache License 2.0 |
| PyInstaller (bootloader bundled into the exe) | build dependency | https://pyinstaller.org — GPL-2.0 with bootloader exception |

If you redistribute `Quest3Unlocker.exe` or `Quest3Unlocker-source.zip`, keep the upstream
license notices for the components listed above.
