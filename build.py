#!/usr/bin/env python3
"""Build dist/QuestUnlocker.exe from the two engine source zips in sources/.

Repository layout:
  sources/Quest3Unlocker-source.zip   snapshot of GoshaByte/Quest3Unlocker (v1.0.2, commit 46e87d6)
  sources/Quest2Unlocker-source.zip   Quest2Unlocker source snapshot
  src/main.py, src/common.py, src/selftest.py, src/assets/meta.ico   unified auto-detecting wrapper

build.py:
  1. extracts both zips into build/unified/{quest3,quest2}
  2. applies the small integration renames/patches so both engines live side by side
  3. copies the unified wrapper (main.py / common.py / selftest.py)
  4. runs PyInstaller (one-file console exe) -> dist/QuestUnlocker.exe

Usage:
  python build.py                # stage + build exe
  python build.py --stage-only   # stage build/unified/ only
  python build/unified/main.py --check   # source-mode self-test after staging
"""
import argparse
import ast
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
SOURCES = os.path.join(HERE, "sources")
BUILD = os.path.join(HERE, "build")
UNIFIED = os.path.join(BUILD, "unified")
DIST = os.path.join(HERE, "dist")
Q3_ZIP = os.path.join(SOURCES, "Quest3Unlocker-source.zip")
Q2_ZIP = os.path.join(SOURCES, "Quest2Unlocker-source.zip")


def _extract_zip(zip_path, dst):
    if not os.path.isfile(zip_path):
        raise SystemExit("missing source zip: %s" % zip_path)
    os.makedirs(dst, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        bad = z.testzip()
        if bad is not None:
            raise SystemExit("corrupt source zip %s: %s" % (zip_path, bad))
        z.extractall(dst)


def _find_root(d, expected):
    p = os.path.join(d, expected)
    if os.path.isdir(p):
        return p
    dirs = [e for e in os.listdir(d) if os.path.isdir(os.path.join(d, e))]
    if len(dirs) == 1:
        return os.path.join(d, dirs[0])
    raise SystemExit("unexpected zip layout in %s" % d)


def _patch_once(path, old, new, label):
    with open(path, "r", encoding="utf-8") as f:
        txt = f.read()
    n = txt.count(old)
    if n != 1:
        raise SystemExit("integration patch failed (%s): expected 1 match in %s, found %d" % (label, path, n))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(txt.replace(old, new))


def _install_q2_extra(unified):
    """Copy extra Quest 2 build profiles/assets and add them to the asset manifest."""
    q2 = os.path.join(unified, "quest2")
    extra = os.path.join(SRC, "quest2_extra")
    if not os.path.isdir(extra):
        return
    shutil.copytree(extra, q2, dirs_exist_ok=True)
    man_path = os.path.join(q2, "assets", "manifest.json")
    with open(man_path, "r", encoding="utf-8") as f:
        man = json.load(f)
    existing = {e["path"] for e in man.get("files", [])}
    for ent in man.get("files", []):
        p = os.path.join(q2, *ent["path"].replace("\\", "/").split("/"))
        if os.path.isfile(p):
            with open(p, "rb") as f:
                data = f.read()
            ent["size"] = len(data)
            ent["sha256"] = hashlib.sha256(data).hexdigest()
    for root, _dirs, files in os.walk(extra):
        for fn in files:
            rel = os.path.relpath(os.path.join(root, fn), extra).replace(os.sep, "/")
            if rel in existing:
                continue
            p = os.path.join(q2, *rel.split("/"))
            with open(p, "rb") as f:
                data = f.read()
            man["files"].append({"path": rel, "size": len(data),
                                 "sha256": hashlib.sha256(data).hexdigest()})
            existing.add(rel)
    man["files"].sort(key=lambda e: e["path"])
    with open(man_path, "w", encoding="utf-8") as f:
        json.dump(man, f, indent=1)


def stage():
    if os.path.exists(UNIFIED):
        shutil.rmtree(UNIFIED)
    os.makedirs(UNIFIED)
    tmp3 = os.path.join(BUILD, "_extract_q3")
    tmp2 = os.path.join(BUILD, "_extract_q2")
    for d in (tmp3, tmp2):
        if os.path.exists(d):
            shutil.rmtree(d)
    _extract_zip(Q3_ZIP, tmp3)
    _extract_zip(Q2_ZIP, tmp2)
    r3 = _find_root(tmp3, "Quest3Unlocker")
    r2 = _find_root(tmp2, "Quest2Unlocker")
    shutil.copytree(os.path.join(r3, "src"), os.path.join(UNIFIED, "quest3"))
    shutil.copytree(os.path.join(r2, "src"), os.path.join(UNIFIED, "quest2"))

    # ---------------- Quest 3 engine integration ----------------
    q3 = os.path.join(UNIFIED, "quest3")
    os.replace(os.path.join(q3, "selftest.py"), os.path.join(q3, "q3_selftest.py"))
    os.replace(os.path.join(q3, "main.py"), os.path.join(q3, "q3_cli.py"))
    _patch_once(os.path.join(q3, "q3_cli.py"),
                "import selftest\n",
                "import q3_selftest as selftest\n",
                "Q3 CLI selftest import rename")
    _patch_once(
        os.path.join(q3, "unlock_core.py"),
        "def resource_root():\n"
        "    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):\n"
        "        return sys._MEIPASS\n"
        "    return os.path.dirname(os.path.abspath(__file__))\n",
        "def resource_root():\n"
        "    env = os.environ.get('Q3_RES')\n"
        "    if env:\n"
        "        return env\n"
        "    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):\n"
        "        return os.path.join(sys._MEIPASS, 'quest3')\n"
        "    return os.path.dirname(os.path.abspath(__file__))\n",
        "Q3 resource_root")

    # ---------------- Quest 2 engine integration ----------------
    q2 = os.path.join(UNIFIED, "quest2")
    os.replace(os.path.join(q2, "selftest.py"), os.path.join(q2, "q2_selftest.py"))
    os.replace(os.path.join(q2, "main.py"), os.path.join(q2, "q2_standalone_cli.py"))
    _patch_once(
        os.path.join(q2, "q2core.py"),
        "def resource_root():\n"
        "    if getattr(sys, \"frozen\", False) and hasattr(sys, \"_MEIPASS\"):\n"
        "        return sys._MEIPASS\n"
        "    return os.path.dirname(os.path.abspath(__file__))\n",
        "def resource_root():\n"
        "    env = os.environ.get(\"Q2_RES\")\n"
        "    if env:\n"
        "        return env\n"
        "    if getattr(sys, \"frozen\", False) and hasattr(sys, \"_MEIPASS\"):\n"
        "        return os.path.join(sys._MEIPASS, \"quest2\")\n"
        "    return os.path.dirname(os.path.abspath(__file__))\n",
        "Q2 resource_root")
    _patch_once(
        os.path.join(q2, "q2core.py"),
        "def default_data_dir():\n"
        "    base = os.environ.get(\"LOCALAPPDATA\") or os.path.expanduser(\"~\")\n"
        "    return os.path.join(base, \"Quest2Unlocker\")\n",
        "def default_data_dir():\n"
        "    if os.name == \"nt\":\n"
        "        base = os.environ.get(\"LOCALAPPDATA\") or os.path.expanduser(\"~\")\n"
        "        return os.path.join(base, \"Quest2Unlocker\")\n"
        "    base = os.environ.get(\"XDG_DATA_HOME\") or os.path.join(os.path.expanduser(\"~\"), \".local\", \"share\")\n"
        "    return os.path.join(base, \"Quest2Unlocker\")\n",
        "Q2 default_data_dir")
    _patch_once(
        os.path.join(q2, "q2core.py"),
        "    bin_dir = os.path.join(res, \"assets\", \"bin\")\n"
        "    path = os.environ.get(\"PATH\", \"\")\n"
        "    parts = path.split(os.pathsep)\n"
        "    if bin_dir not in parts:\n"
        "        os.environ[\"PATH\"] = bin_dir + os.pathsep + path\n",
        "    if os.name == \"nt\":\n"
        "        bin_dir = os.path.join(res, \"assets\", \"bin\")\n"
        "        path = os.environ.get(\"PATH\", \"\")\n"
        "        parts = path.split(os.pathsep)\n"
        "        if bin_dir not in parts:\n"
        "            os.environ[\"PATH\"] = bin_dir + os.pathsep + path\n"
        "    else:\n"
        "        for tool in (_adb_exe(res), _fb_exe(res)):\n"
        "            d = os.path.dirname(tool) if os.path.isabs(tool) else \"\"\n"
        "            if d and os.path.isdir(d):\n"
        "                path = os.environ.get(\"PATH\", \"\")\n"
        "                parts = path.split(os.pathsep)\n"
        "                if d not in parts:\n"
        "                    os.environ[\"PATH\"] = d + os.pathsep + path\n",
        "Q2 setup_runtime PATH")
    _patch_once(
        os.path.join(q2, "q2core.py"),
        "def _adb_exe(res):\n"
        "    return os.path.join(res, \"assets\", \"bin\", \"adb.exe\")\n"
        "\n"
        "\n"
        "def _fb_exe(res):\n"
        "    return os.path.join(res, \"assets\", \"bin\", \"fastboot.exe\")\n",
        "def _adb_exe(res):\n"
        "    if os.name == \"nt\":\n"
        "        return os.path.join(res, \"assets\", \"bin\", \"adb.exe\")\n"
        "    return os.environ.get(\"Q2_ADB\") or shutil.which(\"adb\") or \"adb\"\n"
        "\n"
        "\n"
        "def _fb_exe(res):\n"
        "    if os.name == \"nt\":\n"
        "        return os.path.join(res, \"assets\", \"bin\", \"fastboot.exe\")\n"
        "    return os.environ.get(\"Q2_FASTBOOT\") or shutil.which(\"fastboot\") or \"fastboot\"\n",
        "Q2 host adb/fastboot resolution")
    _patch_once(
        os.path.join(q2, "q2_selftest.py"),
        "        # 3. Bundled adb/fastboot smoke test -----------------------------------------\n"
        "        rc, out, err = q2core.run_process([os.path.join(res, \"assets\", \"bin\", \"adb.exe\"), \"version\"], timeout=15)\n"
        "        _require(rc == 0 and \"Android Debug Bridge\" in (out + err), \"bundled adb.exe failed: %r %r\" % (out[:120], err[:120]))\n"
        "        rc, out, err = q2core.run_process([os.path.join(res, \"assets\", \"bin\", \"fastboot.exe\"), \"--version\"], timeout=15)\n"
        "        _require(rc == 0 and \"fastboot\" in (out + err).lower(), \"bundled fastboot.exe failed: %r %r\" % (out[:120], err[:120]))\n"
        "        which_adb = shutil.which(\"adb\")\n"
        "        _require(which_adb and os.path.normcase(os.path.abspath(which_adb)).endswith(\n"
        "            os.path.normcase(os.path.join(\"assets\", \"bin\", \"adb.exe\"))),\n"
        "            \"bundled adb.exe is not first on PATH: %r\" % (which_adb,))\n",
        "        # 3. Bundled (Windows) / host (Linux) adb+fastboot smoke test ----------------\n"
        "        if os.name == \"nt\":\n"
        "            adb_bin = os.path.join(res, \"assets\", \"bin\", \"adb.exe\")\n"
        "            fb_bin = os.path.join(res, \"assets\", \"bin\", \"fastboot.exe\")\n"
        "        else:\n"
        "            adb_bin = q2core._adb_exe(res)\n"
        "            fb_bin = q2core._fb_exe(res)\n"
        "        rc, out, err = q2core.run_process([adb_bin, \"version\"], timeout=15)\n"
        "        _require(rc == 0 and \"Android Debug Bridge\" in (out + err), \"adb failed: %r %r\" % (out[:120], err[:120]))\n"
        "        rc, out, err = q2core.run_process([fb_bin, \"--version\"], timeout=15)\n"
        "        _require(rc == 0 and \"fastboot\" in (out + err).lower(), \"fastboot failed: %r %r\" % (out[:120], err[:120]))\n"
        "        if os.name == \"nt\":\n"
        "            which_adb = shutil.which(\"adb\")\n"
        "            _require(which_adb and os.path.normcase(os.path.abspath(which_adb)).endswith(\n"
        "                os.path.normcase(os.path.join(\"assets\", \"bin\", \"adb.exe\"))),\n"
        "                \"bundled adb.exe is not first on PATH: %r\" % (which_adb,))\n",
        "Q2 selftest host adb/fastboot")
    _patch_once(
        os.path.join(q2, "q2_selftest.py"),
        "        log(\"[ok] bundled adb.exe/fastboot.exe run, bundled adb wins on PATH, cryptography AES backend works\")\n",
        "        if os.name == \"nt\":\n"
        "            log(\"[ok] bundled adb.exe/fastboot.exe run, bundled adb wins on PATH, cryptography AES backend works\")\n"
        "        else:\n"
        "            log(\"[ok] system adb/fastboot run (%s, %s), cryptography AES backend works\" % (adb_bin, fb_bin))\n",
        "Q2 selftest smoke log")

    # ---------------- Quest 2 multi-build + root-mode support ----------------
    _patch_once(
        os.path.join(q2, "q2core.py"),
        "EXPECTED_VERMAGIC = \"4.19.325-cip132-st16-g78e749c3966f SMP preempt mod_unload modversions aarch64\"\n"
        "\n"
        "\n"
        "class Q2Error(RuntimeError):\n",
        "EXPECTED_VERMAGIC = \"4.19.325-cip132-st16-g78e749c3966f SMP preempt mod_unload modversions aarch64\"\n"
        "_RES = None\n"
        "_PROFILES = None\n"
        "_ACTIVE_PROFILE = None\n"
        "\n"
        "\n"
        "def load_builds(res=None):\n"
        "    global _PROFILES\n"
        "    if _PROFILES is None:\n"
        "        r = res or globals().get(\"_RES\")\n"
        "        p = os.path.join(r, \"assets\", \"q2_builds.json\")\n"
        "        with open(p, \"r\", encoding=\"utf-8\") as f:\n"
        "            _PROFILES = (json.load(f).get(\"builds\") or {})\n"
        "    return _PROFILES\n"
        "\n"
        "\n"
        "def select_build(res, build):\n"
        "    global BUILD_ID, DISPLAY_ID, KERNEL_RELEASE, EXPECTED_VERMAGIC, _ACTIVE_PROFILE\n"
        "    try:\n"
        "        profs = load_builds(res)\n"
        "    except Exception:\n"
        "        profs = {}\n"
        "    if build not in profs:\n"
        "        _ACTIVE_PROFILE = None\n"
        "        return False\n"
        "    p = profs[build]\n"
        "    BUILD_ID = build\n"
        "    DISPLAY_ID = p.get(\"display_id\", DISPLAY_ID)\n"
        "    KERNEL_RELEASE = p.get(\"kernel\", KERNEL_RELEASE)\n"
        "    EXPECTED_VERMAGIC = p.get(\"vermagic\", EXPECTED_VERMAGIC)\n"
        "    _ACTIVE_PROFILE = p\n"
        "    return True\n"
        "\n"
        "\n"
        "def active_profile():\n"
        "    return _ACTIVE_PROFILE or {}\n"
        "\n"
        "\n"
        "def supported_builds(res=None):\n"
        "    try:\n"
        "        return sorted(load_builds(res).keys())\n"
        "    except Exception:\n"
        "        return [BUILD_ID]\n"
        "\n"
        "\n"
        "class Q2Error(RuntimeError):\n",
        "Q2 build profiles")
    _patch_once(
        os.path.join(q2, "q2core.py"),
        "    os.environ[\"Q2_CRED_INFO_JSON\"] = os.path.join(state_dir, \"module_cred_addrs.json\")\n"
        "    return res\n",
        "    os.environ[\"Q2_CRED_INFO_JSON\"] = os.path.join(state_dir, \"module_cred_addrs.json\")\n"
        "    globals()[\"_RES\"] = res\n"
        "    return res\n",
        "Q2 setup_runtime _RES")
    _patch_once(
        os.path.join(q2, "q2core.py"),
        "    if build != BUILD_ID:\n"
        "        problems.append(\"firmware build %r != supported %r\" % (build, BUILD_ID))\n",
        "    _res = globals().get(\"_RES\")\n"
        "    if _res and select_build(_res, build):\n"
        "        pass\n"
        "    elif build != BUILD_ID:\n"
        "        problems.append(\"firmware build %r != supported %r\" % (\n"
        "            build, \", \".join(supported_builds(_res)) if _res else BUILD_ID))\n",
        "Q2 gate build selection")
    _patch_once(
        os.path.join(q2, "q2core.py"),
        "def stock_hashes(res):\n"
        "    p = os.path.join(res, \"assets\", \"stock_hashes.json\")\n"
        "    with open(p, \"r\", encoding=\"utf-8\") as f:\n"
        "        data = json.load(f)\n"
        "    if data.get(\"format\") != \"q2-stock-hashes-v1\" or data.get(\"build\") != BUILD_ID:\n"
        "        raise Q2Error(\"bundled stock_hashes.json format/build mismatch\")\n"
        "    return data\n",
        "def stock_hashes(res):\n"
        "    prof = active_profile()\n"
        "    rel = prof.get(\"stock_hashes\") or \"assets/stock_hashes.json\"\n"
        "    p = os.path.join(res, *rel.split(\"/\"))\n"
        "    with open(p, \"r\", encoding=\"utf-8\") as f:\n"
        "        data = json.load(f)\n"
        "    if data.get(\"format\") != \"q2-stock-hashes-v1\" or data.get(\"build\") != BUILD_ID:\n"
        "        raise Q2Error(\"bundled stock_hashes.json format/build mismatch\")\n"
        "    return data\n",
        "Q2 stock_hashes profile")
    _patch_once(
        os.path.join(q2, "q2core.py"),
        "def root_tcp_cmd(dev, cmd, timeout=30.0):\n"
        "    \"\"\"Run one command through the temporary-root daemon (k3_rootd on TCP 4455).\"\"\"\n"
        "    dev.adb([\"forward\", \"tcp:4455\", \"tcp:4455\"], timeout=10)\n",
        "def _ensure_enforcing_with_root(dev, log):\n"
        "    try:\n"
        "        import root_lkm\n"
        "        if not root_lkm.has_root(dev):\n"
        "            return\n"
        "        dev.adb([\"shell\", \"su -c 'setenforce 1'\"], timeout=10)\n"
        "        log(\"[*] Existing root detected: SELinux set to Enforcing for the unlock session.\")\n"
        "    except Exception:\n"
        "        pass\n"
        "\n"
        "\n"
        "def root_tcp_cmd(dev, cmd, timeout=30.0):\n"
        "    \"\"\"Run one command through the temporary-root daemon (k3_rootd on TCP 4455).\"\"\"\n"
        "    import shlex\n"
        "    try:\n"
        "        import root_lkm\n"
        "        if root_lkm.has_root(dev):\n"
        "            rc, out, err = dev.adb([\"shell\", \"su -c \" + shlex.quote(cmd)], timeout=timeout)\n"
        "            return out + err\n"
        "    except Exception:\n"
        "        pass\n"
        "    dev.adb([\"forward\", \"tcp:4455\", \"tcp:4455\"], timeout=10)\n",
        "Q2 root_tcp_cmd su support")
    _patch_once(
        os.path.join(q2, "q2core.py"),
        "    log(\"[*] Step: staging k3rw.ko / lkm_loader / k3mb_client / k3_slide to /data/local/tmp...\")\n",
        "    import root_lkm\n"
        "    if root_lkm.has_root(dev):\n"
        "        log(\"[*] Existing root detected (su) - using root bootstrap (no uinput temp-root exploit).\")\n"
        "        if slot_suffix:\n"
        "            log(\"[*] Step: verifying stock boot/vbmeta partitions against build %s OTA hashes...\" % BUILD_ID)\n"
        "            verify_stock_partitions(dev, slot_suffix, run_dir, log, stock_stage)\n"
        "        log(\"[*] Step: loading hidden k3rw.ko for this kernel via existing root...\")\n"
        "        root_lkm.load_lkm(dev, res, log, k3rw_rel=active_profile().get(\"k3rw\", \"work/lkm/k3rw.ko\"))\n"
        "        st = recover_stealth.is_stealth_lkm_live()\n"
        "        log(\"    stealth LKM state: %s\" % st)\n"
        "        if not (st.get(\"live\") and st.get(\"tainted\") == 0 and st.get(\"enforcing\")):\n"
        "            raise Q2Error(\"stealth LKM verification failed: %s\" % st)\n"
        "        return st\n"
        "    log(\"[*] Step: staging k3rw.ko / lkm_loader / k3mb_client / k3_slide to /data/local/tmp...\")\n",
        "Q2 root bootstrap branch")
    _patch_once(
        os.path.join(q2, "q2core.py"),
        "def flow_unlock(dev, args, log):\n"
        "    serial = wait_for_device(dev, args.serial, args.wait, log)\n"
        "    log(\"[*] Using adb device: %s\" % serial)\n",
        "def flow_unlock(dev, args, log):\n"
        "    serial = wait_for_device(dev, args.serial, args.wait, log)\n"
        "    _ensure_enforcing_with_root(dev, log)\n"
        "    log(\"[*] Using adb device: %s\" % serial)\n",
        "Q2 flow_unlock root enforcing")
    _patch_once(
        os.path.join(q2, "q2core.py"),
        "    serial = wait_for_device(dev, args.serial, args.wait, log)\n"
        "    log(\"[*] Using adb device: %s\" % serial)\n"
        "    info = collect_info(dev)\n"
        "    verdict = evaluate_gate(info)\n"
        "    log(\"[*] Connected device:\")\n"
        "    print_device_report(log, info, verdict)\n"
        "    if not verdict[\"ok\"]:\n"
        "        raise Q2Error(\"Device/firmware gate FAILED - refusing to do anything:\\n  - \"\n"
        "                      + \"\\n  - \".join(verdict[\"problems\"]))\n"
        "    dev_serial = serial_from_info(info)\n",
        "    serial = wait_for_device(dev, args.serial, args.wait, log)\n"
        "    _ensure_enforcing_with_root(dev, log)\n"
        "    log(\"[*] Using adb device: %s\" % serial)\n"
        "    info = collect_info(dev)\n"
        "    verdict = evaluate_gate(info)\n"
        "    log(\"[*] Connected device:\")\n"
        "    print_device_report(log, info, verdict)\n"
        "    if not verdict[\"ok\"]:\n"
        "        raise Q2Error(\"Device/firmware gate FAILED - refusing to do anything:\\n  - \"\n"
        "                      + \"\\n  - \".join(verdict[\"problems\"]))\n"
        "    dev_serial = serial_from_info(info)\n",
        "Q2 flow_restore root enforcing")
    _patch_once(
        os.path.join(q2, "q2core.py"),
        "    info = None\n"
        "    if where == \"device\":\n"
        "        info = collect_info(dev)\n",
        "    info = None\n"
        "    if where == \"device\":\n"
        "        _ensure_enforcing_with_root(dev, log)\n"
        "        info = collect_info(dev)\n",
        "Q2 flow_fix_recovery root enforcing")
    _patch_once(
        os.path.join(q2, "q2core.py"),
        "def _flow_upgrade_critical_or_noop(dev, args, log, serial, info):\n"
        "    log(\"[=] This Quest 2 is already unlocked (ro.boot.flash.locked=0, verifiedbootstate=orange).\")\n",
        "def _flow_upgrade_critical_or_noop(dev, args, log, serial, info):\n"
        "    _ensure_enforcing_with_root(dev, log)\n"
        "    log(\"[=] This Quest 2 is already unlocked (ro.boot.flash.locked=0, verifiedbootstate=orange).\")\n",
        "Q2 upgrade flow root enforcing start")
    _patch_once(
        os.path.join(q2, "q2core.py"),
        "    fastboot_continue(dev, log)\n"
        "    wait_for_android_boot(dev, log, timeout=360)\n"
        "    info = collect_info(dev)\n"
        "    verdict = evaluate_gate(info)\n"
        "    log(\"[*] Connected device:\")\n"
        "    print_device_report(log, info, verdict)\n"
        "    if not verdict[\"ok\"] or verdict[\"state\"] != \"unlocked\":\n"
        "        raise Q2Error(\"Device did not return to clean unlocked Android: state=%s problems=%s\"\n",
        "    fastboot_continue(dev, log)\n"
        "    wait_for_android_boot(dev, log, timeout=360)\n"
        "    _ensure_enforcing_with_root(dev, log)\n"
        "    info = collect_info(dev)\n"
        "    verdict = evaluate_gate(info)\n"
        "    log(\"[*] Connected device:\")\n"
        "    print_device_report(log, info, verdict)\n"
        "    if not verdict[\"ok\"] or verdict[\"state\"] != \"unlocked\":\n"
        "        raise Q2Error(\"Device did not return to clean unlocked Android: state=%s problems=%s\"\n",
        "Q2 upgrade flow root enforcing reboot")
    _patch_once(
        os.path.join(q2, "work", "k3lkm.py"),
        "        if auto_disarm:\n"
        "            self.disarm_guard()\n",
        "        self.syms = {}\n"
        "        try:\n"
        "            _r = subprocess.run(base_cmd + [\"shell\", \"su -c 'echo 0 > /proc/sys/kernel/kptr_restrict; grep -E \\\" (_text|kallsyms_lookup_name|tainted_mask|init_cred|linux_banner|init_task|init_mm|kimage_voffset|memstart_addr|modules)$\\\" /proc/kallsyms'\"],\n"
        "                                capture_output=True, text=True, timeout=10)\n"
        "            for _line in _r.stdout.splitlines():\n"
        "                _p = _line.split()\n"
        "                if len(_p) >= 3:\n"
        "                    try:\n"
        "                        self.syms[_p[2]] = int(_p[0], 16)\n"
        "                    except ValueError:\n"
        "                        pass\n"
        "            if self.syms.get(\"_text\"):\n"
        "                self.base = self.syms[\"_text\"]\n"
        "                try:\n"
        "                    import k3proc\n"
        "                    k3proc.SYMS = self.syms\n"
        "                except Exception:\n"
        "                    pass\n"
        "        except Exception:\n"
        "            pass\n"
        "\n"
        "        if auto_disarm:\n"
        "            self.disarm_guard()\n",
        "Q2 k3lkm kallsyms symbols")
    _patch_once(
        os.path.join(q2, "work", "k3lkm.py"),
        "        list_head = b + 0x1b4b580 + 0x538\n",
        "        list_head = (self.syms.get(\"init_task\") or (b + 0x1b4b580)) + 0x538\n",
        "Q2 k3lkm init_task symbol")
    _patch_once(
        os.path.join(q2, "work", "k3proc.py"),
        "IMG_BASE_DEFAULT = 0xFFFFFF8008080000\n"
        "INIT_TASK_OFF = 0x1B4B580\n"
        "MEMSTART_OFF = 0x145EA78  # memstart_addr symbol VA 0xffffff80094dea78 - IMG_BASE\n"
        "LINEAR_BASE = 0xFFFFFFC000000000\n",
        "IMG_BASE_DEFAULT = 0xFFFFFF8008080000\n"
        "INIT_TASK_OFF = 0x1B4B580\n"
        "MEMSTART_OFF = 0x145EA78  # memstart_addr symbol VA 0xffffff80094dea78 - IMG_BASE\n"
        "LINEAR_BASE = 0xFFFFFFC000000000\n"
        "SYMS = None\n",
        "Q2 k3proc SYMS global")
    _patch_once(
        os.path.join(q2, "work", "k3proc.py"),
        "        self.base = base if base is not None else IMG_BASE_DEFAULT\n"
        "        self.init_task = init_task if init_task is not None else (self.base + INIT_TASK_OFF)\n",
        "        syms = globals().get(\"SYMS\") or {}\n"
        "        self.base = base if base is not None else (syms.get(\"_text\") or IMG_BASE_DEFAULT)\n"
        "        self.init_task = init_task if init_task is not None else (syms.get(\"init_task\") or (self.base + INIT_TASK_OFF))\n",
        "Q2 k3proc symbol base/init_task")
    _patch_once(
        os.path.join(q2, "work", "k3proc.py"),
        "        # kimage_voffset at base + 0x145ea88 (verified: banner_va - kv_off == banner_pa via pread).\n"
        "        kv_off = struct.unpack(\"<Q\", self._kr(self.base + 0x145EA88, 8))[0]\n"
        "        # Verify kernel image mapping with linux_banner (rodata physical read only).\n"
        "        banner_va = self.base + 0xFB0018\n",
        "        syms = globals().get(\"SYMS\") or {}\n"
        "        kv_off = struct.unpack(\"<Q\", self._kr(syms.get(\"kimage_voffset\", self.base + 0x145EA88), 8))[0]\n"
        "        # Verify kernel image mapping with linux_banner (rodata physical read only).\n"
        "        banner_va = syms.get(\"linux_banner\", self.base + 0xFB0018)\n",
        "Q2 k3proc kimage_voffset symbol")
    _patch_once(
        os.path.join(q2, "work", "k3proc.py"),
        "        # init_mm VA: symbol 0xffffff8009c00960 relative to link sh_addr 0xffffff8008080000 (base).\n"
        "        init_mm_va = self.base + (0xFFFFFF8009C00960 - 0xFFFFFF8008080000)\n",
        "        init_mm_va = syms.get(\"init_mm\", self.base + (0xFFFFFF8009C00960 - 0xFFFFFF8008080000))\n",
        "Q2 k3proc init_mm symbol")
    _patch_once(
        os.path.join(q2, "work", "km_channel", "km_channel.py"),
        "        base = kl.base if getattr(kl, \"base\", None) else None\n"
        "        # Prefer live k3_slide base to be safe\n"
        "        out = _sh(\"/data/local/tmp/k3_slide\")\n"
        "        m = re.search(r\"SLIDE=(0x[0-9a-fA-F]+|\\d+)\", out)\n"
        "        if m:\n"
        "            base = 0xFFFFFF8008080000 + int(m.group(1), 0)\n"
        "        assert base, \"no kernel base\"\n",
        "        base = kl.base if getattr(kl, \"base\", None) else None\n"
        "        if base is None:\n"
        "            out = _sh(\"/data/local/tmp/k3_slide\")\n"
        "            m = re.search(r\"SLIDE=(0x[0-9a-fA-F]+|\\d+)\", out)\n"
        "            if m:\n"
        "                base = 0xFFFFFF8008080000 + int(m.group(1), 0)\n"
        "        assert base, \"no kernel base\"\n",
        "Q2 km_channel kallsyms base")
    _patch_once(
        os.path.join(q2, "work", "rpmb_sg", "rpmb_sg.py"),
        "        out = _sh(\"/data/local/tmp/k3_slide\")\n"
        "        m = re.search(r\"SLIDE=(0x[0-9a-fA-F]+|\\d+)\", out)\n"
        "        assert m, f\"k3_slide did not return SLIDE= (is k3_slide deployed? out={out!r})\"\n"
        "        base = 0xFFFFFF8008080000 + int(m.group(1), 0)\n"
        "        self.pm = KProcMem(kl.kread, kl.kwrite, base=base, pread=kl.pread, pwrite=kl.pwrite)\n",
        "        base = kl.base if getattr(kl, \"base\", None) else None\n"
        "        if base is None:\n"
        "            out = _sh(\"/data/local/tmp/k3_slide\")\n"
        "            m = re.search(r\"SLIDE=(0x[0-9a-fA-F]+|\\d+)\", out)\n"
        "            assert m, f\"k3_slide did not return SLIDE= (is k3_slide deployed? out={out!r})\"\n"
        "            base = 0xFFFFFF8008080000 + int(m.group(1), 0)\n"
        "        self.pm = KProcMem(kl.kread, kl.kwrite, base=base, pread=kl.pread, pwrite=kl.pwrite)\n",
        "Q2 rpmb_sg kallsyms base")
    _patch_once(
        os.path.join(q2, "work", "recover_stealth.py"),
        "def is_stealth_lkm_live():\n"
        "    \"\"\"Return dict {live, enforcing, tainted, locked, vbs, banner_ok} checking mailbox banner + tainted.\"\"\"\n"
        "    from k3lkm import K3Lkm\n"
        "\n"
        "    rc, out, _ = _adb([\"shell\", \"getenforce; getprop ro.boot.flash.locked; getprop ro.boot.verifiedbootstate; ls -l /data/local/tmp/.k3mb_io\"], timeout=10)\n"
        "    lines = [l.strip() for l in out.splitlines() if l.strip()]\n"
        "    enforcing = bool(lines) and lines[0] == \"Enforcing\"\n"
        "    locked = lines[1] if len(lines) > 1 else \"\"\n"
        "    vbs = lines[2] if len(lines) > 2 else \"\"\n"
        "    mb_exists = any(\".k3mb_io\" in l for l in lines[3:]) or (len(lines) >= 4 and \".k3mb_io\" in lines[-1])\n"
        "    if not (enforcing and mb_exists):\n"
        "        return {\"live\": False, \"enforcing\": enforcing, \"mb_exists\": mb_exists, \"locked\": locked, \"vbs\": vbs}\n"
        "\n"
        "    # Also read slide directly and compute base independently of module_cred_addrs.json staleness\n"
        "    _, s_out, _ = _adb([\"shell\", \"/data/local/tmp/k3_slide\"], timeout=10)\n"
        "    import re\n"
        "    m = re.search(r\"SLIDE=(0x[0-9a-fA-F]+|\\d+)\", s_out)\n"
        "    if not m:\n"
        "        return {\"live\": False, \"enforcing\": enforcing, \"reason\": \"no k3_slide\", \"locked\": locked, \"vbs\": vbs}\n"
        "    base = 0xFFFFFF8008080000 + int(m.group(1), 0)\n"
        "\n"
        "    try:\n"
        "        with K3Lkm(timeout=12.0) as kl:\n"
        "            banner = kl.kread(base + OFF_BANNER, 48)\n"
        "            import struct\n"
        "            tainted = struct.unpack(\"<I\", kl.kread(base + OFF_TAINT_MASK, 4))[0]\n"
        "        banner_ok = banner == EXPECTED_BANNER\n"
        "        return {\n"
        "            \"live\": bool(banner_ok and enforcing and tainted == 0),\n"
        "            \"banner_ok\": banner_ok,\n"
        "            \"enforcing\": enforcing,\n"
        "            \"tainted\": tainted,\n"
        "            \"locked\": locked,\n"
        "            \"vbs\": vbs,\n"
        "            \"base\": hex(base),\n"
        "        }\n"
        "    except Exception as e:\n"
        "        return {\"live\": False, \"enforcing\": enforcing, \"error\": str(e)[:200], \"locked\": locked, \"vbs\": vbs}\n",
        "def _root_kallsyms():\n"
        "    rc, out, _ = _adb([\"shell\", \"su -c 'grep -E \\\" (_text|linux_banner|tainted_mask)$\\\" /proc/kallsyms'\"], timeout=10)\n"
        "    syms = {}\n"
        "    for line in out.splitlines():\n"
        "        p = line.split()\n"
        "        if len(p) >= 3:\n"
        "            try:\n"
        "                syms[p[2]] = int(p[0], 16)\n"
        "            except ValueError:\n"
        "                pass\n"
        "    if all(k in syms for k in (\"_text\", \"linux_banner\", \"tainted_mask\")):\n"
        "        return syms\n"
        "    return None\n"
        "\n"
        "\n"
        "def is_stealth_lkm_live():\n"
        "    \"\"\"Return dict {live, enforcing, tainted, locked, vbs, banner_ok} checking mailbox banner + tainted.\"\"\"\n"
        "    from k3lkm import K3Lkm\n"
        "\n"
        "    rc, out, _ = _adb([\"shell\", \"getenforce; getprop ro.boot.flash.locked; getprop ro.boot.verifiedbootstate; ls -l /data/local/tmp/.k3mb_io\"], timeout=10)\n"
        "    lines = [l.strip() for l in out.splitlines() if l.strip()]\n"
        "    enforcing = bool(lines) and lines[0] == \"Enforcing\"\n"
        "    locked = lines[1] if len(lines) > 1 else \"\"\n"
        "    vbs = lines[2] if len(lines) > 2 else \"\"\n"
        "    mb_exists = any(\".k3mb_io\" in l for l in lines[3:]) or (len(lines) >= 4 and \".k3mb_io\" in lines[-1])\n"
        "    if not (enforcing and mb_exists):\n"
        "        return {\"live\": False, \"enforcing\": enforcing, \"mb_exists\": mb_exists, \"locked\": locked, \"vbs\": vbs}\n"
        "\n"
        "    syms = _root_kallsyms()\n"
        "    if syms:\n"
        "        base = syms[\"_text\"]\n"
        "        banner_addr = syms[\"linux_banner\"]\n"
        "        taint_addr = syms[\"tainted_mask\"]\n"
        "        _, rel, _ = _adb([\"shell\", \"uname -r\"], timeout=10)\n"
        "        exp_prefix = b\"Linux version \" + rel.strip().encode()\n"
        "    else:\n"
        "        _, s_out, _ = _adb([\"shell\", \"/data/local/tmp/k3_slide\"], timeout=10)\n"
        "        import re\n"
        "        m = re.search(r\"SLIDE=(0x[0-9a-fA-F]+|\\d+)\", s_out)\n"
        "        if not m:\n"
        "            return {\"live\": False, \"enforcing\": enforcing, \"reason\": \"no k3_slide\", \"locked\": locked, \"vbs\": vbs}\n"
        "        base = 0xFFFFFF8008080000 + int(m.group(1), 0)\n"
        "        banner_addr = base + OFF_BANNER\n"
        "        taint_addr = base + OFF_TAINT_MASK\n"
        "        exp_prefix = EXPECTED_BANNER\n"
        "\n"
        "    try:\n"
        "        with K3Lkm(timeout=12.0) as kl:\n"
        "            kl.base = base\n"
        "            banner = kl.kread(banner_addr, 48)\n"
        "            import struct\n"
        "            tainted = struct.unpack(\"<I\", kl.kread(taint_addr, 4))[0]\n"
        "        banner_ok = banner.startswith(exp_prefix)\n"
        "        return {\n"
        "            \"live\": bool(banner_ok and enforcing and tainted == 0),\n"
        "            \"banner_ok\": banner_ok,\n"
        "            \"enforcing\": enforcing,\n"
        "            \"tainted\": tainted,\n"
        "            \"locked\": locked,\n"
        "            \"vbs\": vbs,\n"
        "            \"base\": hex(base),\n"
        "        }\n"
        "    except Exception as e:\n"
        "        return {\"live\": False, \"enforcing\": enforcing, \"error\": str(e)[:200], \"locked\": locked, \"vbs\": vbs}\n",
        "Q2 recover_stealth kallsyms")
    _patch_once(
        os.path.join(q2, "work", "der_import_fuzz", "live_phase1_unlock_read.py"),
        "            from deploy_op100_consts import OFF_TAINT_MASK\n"
        "            _, s_out, _ = sh_adb(\"/data/local/tmp/k3_slide\")\n"
        "            import re\n"
        "            m = re.search(r\"SLIDE=(0x[0-9a-fA-F]+|\\d+)\", s_out)\n"
        "            base_k = 0xFFFFFF8008080000 + int(m.group(1), 0)\n"
        "            tainted_end = struct.unpack(\"<I\", kl2.kread(base_k + OFF_TAINT_MASK, 4))[0]\n",
        "            from deploy_op100_consts import OFF_TAINT_MASK\n"
        "            from recover_stealth import _root_kallsyms\n"
        "            syms = _root_kallsyms()\n"
        "            if syms:\n"
        "                taint_addr = syms[\"tainted_mask\"]\n"
        "            else:\n"
        "                _, s_out, _ = sh_adb(\"/data/local/tmp/k3_slide\")\n"
        "                import re\n"
        "                m = re.search(r\"SLIDE=(0x[0-9a-fA-F]+|\\d+)\", s_out)\n"
        "                base_k = 0xFFFFFF8008080000 + int(m.group(1), 0)\n"
        "                taint_addr = base_k + OFF_TAINT_MASK\n"
        "            tainted_end = struct.unpack(\"<I\", kl2.kread(taint_addr, 4))[0]\n",
        "Q2 phase1 taint symbol")
    _patch_once(
        os.path.join(q2, "q2_selftest.py"),
        "        author_serial = b\"1WMHHA\"\n",
        "        # Extra build profile 52242990024200150 assets\n"
        "        _require(q2core.select_build(res, \"52242990024200150\"), \"build profile 52242990024200150 missing\")\n"
        "        try:\n"
        "            sh522 = q2core.stock_hashes(res)\n"
        "            _require(sh522[\"build\"] == \"52242990024200150\", \"522 stock hash build mismatch\")\n"
        "            _d522, v522 = q2core.vbmeta_assets(res)\n"
        "            for nm in q2core.VBMETA_NAMES:\n"
        "                ent = v522[nm]\n"
        "                vp = os.path.join(res, *ent[\"file\"].split(\"/\"))\n"
        "                raw = open(vp, \"rb\").read()\n"
        "                _require(len(raw) == 4096 and raw[:4] == b\"AVB0\" and raw[120:124] == b\"\\x00\\x00\\x00\\x00\",\n"
        "                         \"522 vbmeta header invalid: \" + nm)\n"
        "                _require(hashlib.sha256(raw).hexdigest() == ent[\"stock_sha256\"], \"522 vbmeta stock hash: \" + nm)\n"
        "                patched = bytearray(raw)\n"
        "                patched[123] = 3\n"
        "                _require(hashlib.sha256(bytes(patched)).hexdigest() == ent[\"flags3_sha256\"],\n"
        "                         \"522 vbmeta flags3 hash: \" + nm)\n"
        "            from elftools.elf.elffile import ELFFile\n"
        "            ko522 = os.path.join(res, \"assets\", \"k3rw_52242990024200150.ko\")\n"
        "            with open(ko522, \"rb\") as _f:\n"
        "                _e = ELFFile(_f)\n"
        "                _mi = _e.get_section_by_name(\".modinfo\").data()\n"
        "                _ver = _e.get_section_by_name(\"__versions\")\n"
        "                _tm = _e.get_section_by_name(\".gnu.linkonce.this_module\")\n"
        "            _require(b\"vermagic=4.19.325-cip128-st12-g49638c7a8637 SMP preempt mod_unload modversions aarch64\" in _mi,\n"
        "                     \"522 k3rw vermagic mismatch\")\n"
        "            _require(_ver is not None and _ver[\"sh_size\"] == 64, \"522 k3rw __versions size mismatch\")\n"
        "            _require(_tm is not None and _tm[\"sh_size\"] == 0x340, \"522 k3rw this_module size mismatch\")\n"
        "        finally:\n"
        "            q2core.select_build(res, \"52371960023100150\")\n"
        "        log(\"[ok] build 52242990024200150 profile: stock hashes, vbmeta flags3, k3rw vermagic/CRC\")\n"
        "        author_serial = b\"1WMHHA\"\n",
        "Q2 selftest 522 profile")
    _patch_once(
        os.path.join(q2, "q2_selftest.py"),
        "        good_b = _good_info(**{\"ro.boot.slot_suffix\": \"_b\"})\n"
        "        _require(q2core.evaluate_gate(good_b)[\"ok\"], \"slot _b must be accepted\")\n"
        "        groups += 1\n"
        "        log(\"[ok] device/firmware gate: accepts only Quest 2 hollywood build 52371960023100150 + exact kernel\")\n",
        "        good_b = _good_info(**{\"ro.boot.slot_suffix\": \"_b\"})\n"
        "        _require(q2core.evaluate_gate(good_b)[\"ok\"], \"slot _b must be accepted\")\n"
        "        _p522 = {\"ro.build.version.incremental\": \"52242990024200150\",\n"
        "                 \"uname_r\": \"4.19.325-cip128-st12-g49638c7a8637\"}\n"
        "        _require(q2core.evaluate_gate(_good_info(**_p522))[\"ok\"], \"supported build 52242990024200150 must pass gate\")\n"
        "        must_fail(\"522 build with wrong kernel\", {\"ro.build.version.incremental\": \"52242990024200150\"})\n"
        "        q2core.select_build(res, \"52371960023100150\")\n"
        "        groups += 1\n"
        "        log(\"[ok] device/firmware gate: accepts supported Quest 2 builds 52371960023100150 + 52242990024200150 with exact kernel\")\n",
        "Q2 selftest 522 gate")

    # ---------------- unified wrapper ----------------
    for fn in ("main.py", "common.py", "selftest.py"):
        shutil.copy2(os.path.join(SRC, fn), os.path.join(UNIFIED, fn))
    _install_q2_extra(UNIFIED)
    for d in (tmp3, tmp2):
        shutil.rmtree(d, ignore_errors=True)
    for root, dirs, files in os.walk(UNIFIED):
        for dn in list(dirs):
            if dn == "__pycache__":
                shutil.rmtree(os.path.join(root, dn), ignore_errors=True)
                dirs.remove(dn)
    print("Staged unified tree: %s" % UNIFIED, flush=True)
    return UNIFIED


def _stdlib_hidden_imports(unified):
    """Engine .py files are bundled as data (loaded dynamically), so explicitly collect every
    stdlib module they import (PyInstaller's static analysis cannot see them)."""
    names = set()
    for eng in ("quest3", "quest2"):
        for root, dirs, files in os.walk(os.path.join(unified, eng)):
            for fn in files:
                if not fn.endswith(".py"):
                    continue
                p = os.path.join(root, fn)
                try:
                    tree = ast.parse(open(p, "r", encoding="utf-8").read(), filename=p)
                except Exception:
                    continue
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for a in node.names:
                            names.add(a.name)
                    elif isinstance(node, ast.ImportFrom):
                        if node.level == 0 and node.module:
                            names.add(node.module)
    stdlib = getattr(sys, "stdlib_module_names", set())
    out = []
    for n in sorted(names):
        root_mod = n.split(".")[0]
        if root_mod not in stdlib:
            continue
        try:
            spec = importlib.util.find_spec(n)
        except Exception:
            spec = None
        if spec is None:
            continue
        out.append(n)
    return out


def build(unified):
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        raise SystemExit("PyInstaller is not installed. Run: %s -m pip install -r requirements-build.txt" % sys.executable)
    sep = ";" if os.name == "nt" else ":"
    hidden = _stdlib_hidden_imports(unified)
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--onefile", "--console",
        "--name", "QuestUnlocker",
        "--distpath", DIST,
        "--workpath", os.path.join(BUILD, "pyinstaller"),
        "--specpath", os.path.join(BUILD, "pyinstaller"),
        "--paths", unified,
        "--collect-all", "unicorn",
        "--collect-all", "lief",
        "--collect-all", "cryptography",
        "--collect-all", "lz4",
        "--collect-submodules", "elftools",
        "--hidden-import", "unicorn.arm64_const",
        "--exclude-module", "tkinter",
        "--exclude-module", "capstone",
        "--add-data", "%s%squest3" % (os.path.join(unified, "quest3"), sep),
        "--add-data", "%s%squest2" % (os.path.join(unified, "quest2"), sep),
    ]
    icon = os.path.join(SRC, "assets", "meta.ico")
    if os.name == "nt" and os.path.isfile(icon):
        cmd += ["--icon", icon]
    for h in hidden:
        cmd += ["--hidden-import", h]
    cmd.append(os.path.join(unified, "main.py"))
    print("Hidden stdlib imports: %d" % len(hidden), flush=True)
    print("Running:", " ".join(cmd), flush=True)
    subprocess.check_call(cmd)
    exe = os.path.join(DIST, "QuestUnlocker.exe" if os.name == "nt" else "QuestUnlocker")
    if not os.path.exists(exe):
        raise SystemExit("build failed: %s not found" % exe)
    print("\nBuilt %s (%d bytes)" % (exe, os.path.getsize(exe)), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage-only", action="store_true", help="only extract/patch engines into build/unified")
    args = ap.parse_args()
    unified = stage()
    if not args.stage_only:
        build(unified)


if __name__ == "__main__":
    main()
