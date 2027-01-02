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
    Quest2Unlocker-source.zip    Quest2Unlocker source snapshot (engine + assets; 4 Quest 2 builds, root-mode bootstrap, --allow-permissive-root, 64 KiB vbmeta build 52202280028100150)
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
- **Quest 2**: `sources/Quest2Unlocker-source.zip` contains the complete Quest2Unlocker source (keymaster chain modules, prebuilt ARM64 helpers, stock hashes, selftest) with multi-build profiles (`52371960023100150`, `52371960030000150`, `52242990024200150`, `52202280028100150`), root-mode bootstrap (`work/root_lkm.py`, root/kallsyms symbol resolution in the live-chain modules), 64 KiB vbmeta image support for `52202280028100150`, the opt-in `Q2_ALLOW_PERMISSIVE=1` / `--allow-permissive-root` mode, and the 180 s `km_cmd_server`/`rpmb_sg` startup wait + single-pass helper task selection (#46).

`build.py` extracts both zips into `build/unified/{quest3,quest2}`, copies `engines/panther/src` to `build/unified/panther`, renames the Q3/Q2 `main.py`/`selftest.py` modules to avoid collisions (`q3_cli.py`, `q3_selftest.py`, `q2_selftest.py`), patches `resource_root()` in both cores to use `Q3_RES`/`Q2_RES` env dirs (and `_MEIPASS/quest3|quest2` when frozen), copies the unified wrapper, and builds a PyInstaller onefile console binary: `dist/QuestUnlocker.exe` on Windows, `dist/QuestUnlocker-linux-<arch>` (e.g. `QuestUnlocker-linux-x86_64`) on Linux. Engine `.py` files are bundled as data and imported at runtime; all stdlib modules they use are collected explicitly. On Linux the release workflow builds and `--check`-verifies the ELF binary on `ubuntu-latest`.

### Data Structure

### On Windows
- Main Log:  `%LOCALAPPDATA%\QuestUnlocker\logs\questunlocker-<date>-<time>.log`
- Quest 3 data: `%LOCALAPPDATA%\Quest3Unlocker\`
- Quest 2 data: `%LOCALAPPDATA%\Quest2Unlocker\`

### On Linux
- Main Log: `$XDG_DATA_HOME/QuestUnlocker/logs/questunlocker-<date>-<time>.log`
- Quest 3 data: `$XDG_DATA_HOME/Quest2Unlocker/`
- Quest 2 data: `$XDG_DATA_HOME/Quest2Unlocker/`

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
