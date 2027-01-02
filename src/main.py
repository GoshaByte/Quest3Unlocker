#!/usr/bin/env python3
"""QuestUnlocker - unified Meta Quest 2 + Meta Quest 3 bootloader unlocker with auto-detection."""
import argparse
import datetime
import importlib
import json
import os
import re
import subprocess
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import common
import selftest as selftest_mod

BANNER = r"""
  ___                  _   _            _        _
 / _ \ _   _  ___  ___| |_| |_   _ _ __| | ___  | | _____ _ __
| | | | | | |/ _ \/ __| __| | | | | '__| |/ _ \ | |/ / _ \ '__|
| |_| | |_| |  __/\__ \ |_| | |_| | |  | | (_) ||   <  __/ |
 \__\_\\__,_|\___||___/\__|_|\__,_|_|  |_|\___/ |_|\_\___|_|
      QuestUnlocker v%s  -  Quest 2 + Quest 3 bootloader unlock (auto-detect)
""" % common.VERSION


def pause_if_needed(args):
    if args.no_pause:
        return
    try:
        if sys.stdin and sys.stdin.isatty():
            input("\nPress Enter to close...")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Quest 3 branch (uses the bundled Quest3Unlocker 1.0.2 engine)
# ---------------------------------------------------------------------------
def _q3_pending_state(serial):
    try:
        import unlock_core
        p = os.path.join(unlock_core.app_data_dir(create=False), "work", "pending_flash.json")
        if os.path.isfile(p):
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get("serial") == serial:
                return data
    except Exception:
        pass
    return None


def _q3_recovery_warning(state, log):
    if state.get("completed") or state.get("already_patched"):
        return
    if state.get("flash_done"):
        log("[!] IMPORTANT: boot/vbmeta flashing finished, but Android boot or final verification did not complete.")
        if state.get("need_wipe"):
            log("    Keep or enter fastboot mode and re-run with --resume-fastboot --wipe, or inspect the log.")
        else:
            log("    Inspect the log. If this headset was just unlocked for the first time without wiping,")
            log("    enter fastboot mode and re-run with --resume-fastboot --wipe.")
    elif state.get("syspatch_done"):
        log("[!] IMPORTANT: /system has already been patched while boot/vbmeta flashing did not finish.")
        if state.get("need_wipe"):
            log("    Keep or enter fastboot mode and re-run with --resume-fastboot (will finish flashing and wipe data).")
        else:
            log("    Keep or enter fastboot mode and re-run with --resume-fastboot.")
    elif state.get("rpmb_unlocked") or state.get("rpmb_touching"):
        log("[!] IMPORTANT: Bootloader unlock bits may already be written to RPMB while /system & boot are not done.")
        log("    Do NOT reboot the headset - keep it awake on USB and re-run immediately (temporary root preserved).")


def _q3_preflight(q3_res, args, log):
    import linux_env
    import unlock_core
    data_dir = unlock_core.app_data_dir()
    frozen = getattr(sys, "frozen", False)
    if not frozen:
        linux_env.maybe_reexec_venv(q3_res, data_dir=data_dir)
        linux_env.ensure_pylibs_on_path(data_dir)
    interactive = bool(sys.stdin and sys.stdin.isatty())
    pf = linux_env.preflight_host(
        q3_res, data_dir=data_dir, log=log, interactive=interactive,
        auto_yes=args.yes, from_source=args.from_source)
    venv_py = pf.get("venv_python")
    if venv_py and os.path.abspath(venv_py) != os.path.abspath(sys.executable):
        if not frozen and os.environ.get("Q3_REEXEC") != "1":
            log("[*] Re-executing with Quest 3 venv Python: %s" % venv_py)
            log.close()
            env = dict(os.environ)
            env["Q3_REEXEC"] = "1"
            os.execve(venv_py, [venv_py] + list(sys.argv), env)
    if not pf.get("ok"):
        msg = "Host dependency preflight failed; resolve the [!!] items above"
        if os.name != "nt":
            msg += " or run with --setup"
        raise unlock_core.UnlockError(msg + ".")
    return data_dir


def run_quest3_branch(res, serial, args, log, fastboot_only=False):
    import unlock_core
    import q3_cli

    q3_res = os.environ["Q3_RES"]
    data_dir = _q3_preflight(q3_res, args, log)
    state = {}
    dev = None
    success = False
    try:
        dev = unlock_core.QuestDevice(log, resources=q3_res, serial=serial)
        q3_args = argparse.Namespace(
            wait=args.wait,
            resume_fastboot=bool(args.resume_fastboot),
            wipe=bool(args.wipe),
            build=args.build,
            yes=True,
        )
        slot = q3_cli.run_unlock(dev, log, q3_args, state=state)
        state["completed"] = True
        success = True
        log("")
        log("=" * 72)
        log("  SUCCESS: Quest 3 unlocked + rooted + boot fix verified (slot %s)." % slot)
        log("=" * 72)
        log("  Bootloader unlocked, critical unlocked, SELinux permissive, /system patched,")
        log("  patched boot + vbmeta (verity/verification disabled) present and verified.")
        return 0
    except Exception:
        _q3_recovery_warning(state, log)
        raise
    finally:
        if not success and dev is not None and getattr(dev, "root_mode", None) and getattr(dev, "serial", None):
            try:
                if any(s == dev.serial and st == "device" for s, st in dev.list_adb()):
                    dev.cleanup(preserve_root=True)
            except Exception:
                pass


def _status_q3(props, log):
    import unlock_core

    def g(k):
        return (props.get(k) or "").strip()

    log("[*] QuestUnlocker status (read-only; nothing was changed):")
    log("    model=%r device=%r hardware=%r slot=%r" % (
        g("ro.product.model"), g("ro.product.device"),
        g("ro.boot.hardware") or g("ro.hardware"), g("ro.boot.slot_suffix")))
    log("    build=%r display=%r kernel=%r" % (
        g("ro.build.version.incremental"), g("ro.build.display.id"), g("uname_r")))
    log("    flash.locked=%r verifiedbootstate=%r vbmeta.device_state=%r" % (
        g("ro.boot.flash.locked"), g("ro.boot.verifiedbootstate"), g("ro.boot.vbmeta.device_state")))
    log("    SELinux=%r boot_completed=%r serial=%r" % (
        g("getenforce"), g("sys.boot_completed"), g("ro.serialno") or g("ro.boot.serialno")))
    problems = []
    if g("ro.product.model") != unlock_core.MODEL_NAME:
        problems.append("ro.product.model=%r (expected %r)" % (g("ro.product.model"), unlock_core.MODEL_NAME))
    if g("ro.product.device") != unlock_core.DEVICE_CODENAME:
        problems.append("ro.product.device=%r (expected %r)" % (g("ro.product.device"), unlock_core.DEVICE_CODENAME))
    if g("ro.build.display.id") != unlock_core.DISPLAY_ID:
        problems.append("ro.build.display.id=%r (expected %r)" % (g("ro.build.display.id"), unlock_core.DISPLAY_ID))
    build = g("ro.build.version.incremental")
    if build not in unlock_core.ACCEPTED_BUILDS:
        problems.append("build %r not in supported Quest 3 builds %s" % (build, ", ".join(unlock_core.ACCEPTED_BUILDS)))
    if g("ro.boot.slot_suffix") not in ("_a", "_b"):
        problems.append("unexpected slot suffix %r" % g("ro.boot.slot_suffix"))
    if g("sys.boot_completed") != "1":
        problems.append("Android is not fully booted (sys.boot_completed=%r)" % g("sys.boot_completed"))
    if problems:
        for p in problems:
            log("    [FAIL] %s" % p)
        log("    NOT ready / NOT supported.")
        return 2
    locked = g("ro.boot.flash.locked")
    vbs = g("ro.boot.verifiedbootstate")
    state = "locked" if (locked == "1" or vbs == "green") else ("unlocked" if (locked == "0" and vbs == "orange") else "unknown")
    log("    SUPPORTED Quest 3 on build %s. Current state: %s." % (build, state))
    if build == "53145330037100520":
        log("    [note] Build 53145330037100520 uses bundled Tiramisu temporary root when root is not already present.")
    elif build == "53145330044500520":
        log("    [note] Build 53145330044500520 uses bundled Cranberry runtime root on Windows; on Linux it needs pre-existing root.")
    elif build == "52345320035400520":
        log("    [note] Build 52345320035400520 uses the bundled preload/IonStack temporary root when root is not already present.")
    elif build == "53145330047400520":
        log("    [note] Build 53145330047400520 requires pre-existing root (for example exegol) before unlock.")
    else:
        log("    [note] This build has no bundled automatic root; pre-existing root (uid=0/su) is required.")
    if state == "locked":
        log("    [note] First-time unlock erases metadata/userdata/vision (factory reset); back up first.")
    return 0


# ---------------------------------------------------------------------------
# Quest 3S (panther) branch (uses the contributed engines/panther engine)
# ---------------------------------------------------------------------------
def _panther_res(res):
    """Directory holding the bundled Quest 3S (panther) engine files."""
    for cand in (os.path.join(res, "panther"), os.path.join(res, "engines", "panther", "src")):
        if os.path.isdir(cand):
            return cand
    return os.path.join(res, "panther")


def _run_panther_child():
    """Internal re-exec entry: run the bundled Quest 3S (panther) engine in a clean process.

    The panther engine has its own top-level module names (rop_unlock, tw/*) that collide
    with the Quest 3 engine, so the wrapper launches it in a separate process selected by
    QUESTUNLOCKER_PANTHER_CHILD=unlock|relock|selftest and relays its output into the log.
    """
    action = os.environ.get("QUESTUNLOCKER_PANTHER_CHILD", "")
    res = common.resource_root()
    src = _panther_res(res)
    if not os.path.isdir(src):
        print("[!] bundled Quest 3S (panther) engine not found at %s" % src, flush=True)
        return 2
    os.chdir(src)
    if src not in sys.path:
        sys.path.insert(0, src)
    if action == "selftest":
        ru = importlib.import_module("rop_unlock")
        pu = importlib.import_module("panther_bypass_unlock")
        pr = importlib.import_module("panther_relock")
        ru.init_tw("./tw")
        code = ru.km_file_va(0x1ACBC, 16).hex()
        for _m in (pu, pr):
            for _fn in ("detect_su", "root_sh"):
                if not callable(getattr(_m, _fn, None)):
                    raise SystemExit("panther engine missing root helper %s.%s" % (_m.__name__, _fn))
            _sb = tuple(getattr(_m, "SUPPORTED_BUILDS", ()))
            if not _sb or pu.BUILD != _m.BUILD:
                raise SystemExit("panther engine supported-build table malformed: %r" % (_sb,))
            for _b in _sb:
                _exp = _m.load_expected("_a", _b)
                if set(_exp) != {"boot_a", "vbmeta_a", "system_a"} or not all(len(v) == 64 for v in _exp.values()):
                    raise SystemExit("panther stock-hash table malformed for %s: %r" % (_b, _exp))
                if set(_m.load_expected("_b", _b)) != {"boot_b", "vbmeta_b", "system_b"}:
                    raise SystemExit("panther slot-_b hash table malformed for %s" % (_b,))
        if tuple(pu.SUPPORTED_BUILDS) != tuple(pr.SUPPORTED_BUILDS):
            raise SystemExit("panther engine build lists differ: %r vs %r" % (pu.SUPPORTED_BUILDS, pr.SUPPORTED_BUILDS))
        print("PANTHER_SELFTEST_OK code_1acbc=%s count_off=%#x unlock_bits=%#x build=%s builds=%s su_helpers=ok" % (
            code, ru.COUNT_OFF, ru.STATE_UNLOCK_BITS, pu.BUILD, ",".join(pu.SUPPORTED_BUILDS)), flush=True)
        return 0
    modname = "panther_relock" if action == "relock" else "panther_bypass_unlock"
    mod = importlib.import_module(modname)
    # Keep RPMB dumps in the per-user temp dir instead of the author's Linux path
    # (/tmp/opencode/...) so the engine also works on Windows; engine source stays untouched.
    mod.TMP = os.path.join(tempfile.gettempdir(), "QuestUnlocker", "panther_partitions")
    serial = os.environ.get("QUESTUNLOCKER_PANTHER_SERIAL") or ""
    old_argv = sys.argv
    sys.argv = [modname + ".py"] + (["--serial", serial] if serial else [])
    try:
        mod.main()
    finally:
        sys.argv = old_argv
    return 0


def _q3s_push_device_tools(res, serial, log):
    """Push the bundled cc_passthrough + rpmb_dump helpers to /data/local/tmp for the panther engine."""
    adb_exe = common.find_tool(res, "adb")
    if not adb_exe:
        log("[!] adb not found - cannot push cc_passthrough/rpmb_dump for the Quest 3S engine.")
        return
    dev_dir = os.path.join(res, "quest3", "assets", "device")
    base = [adb_exe] + (["-s", serial] if serial else [])
    pushed = []
    for name in ("cc_passthrough", "rpmb_dump"):
        local = os.path.join(dev_dir, name)
        if not os.path.isfile(local):
            log("[!] bundled Quest 3 helper missing (%s) - the Quest 3S engine needs /data/local/tmp/%s" % (local, name))
            continue
        rc, out, err = common.run_process(base + ["push", local, "/data/local/tmp/" + name], timeout=60)
        if rc == 0:
            pushed.append(name)
        else:
            log("[!] Could not push %s to /data/local/tmp: %s" % (name, ((out or "") + (err or "")).strip()[:200]))
    if pushed:
        common.run_process(base + ["shell", "chmod 755 /data/local/tmp/cc_passthrough /data/local/tmp/rpmb_dump"], timeout=20)
        log("[*] Pushed bundled helper(s) to /data/local/tmp: %s" % ", ".join(pushed))


def run_quest3s_branch(res, serial, args, log):
    action = "relock" if getattr(args, "panther_relock", False) else "unlock"
    _q3s_push_device_tools(res, serial, log)
    env = dict(os.environ)
    env["QUESTUNLOCKER_PANTHER_CHILD"] = action
    if serial:
        env["QUESTUNLOCKER_PANTHER_SERIAL"] = serial
    cmd = [sys.executable]
    if not getattr(sys, "frozen", False):
        cmd.append(os.path.abspath(__file__))
    log("[*] Launching bundled Quest 3S (panther) engine in a separate process (%s)..." % action)
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            bufsize=1, env=env)
    try:
        for line in proc.stdout:
            log(line.rstrip("\r\n"))
        rc = proc.wait()
    finally:
        if proc.poll() is None:
            proc.kill()
    if rc != 0:
        raise common.QuestUnlockerError(
            "Quest 3S (panther) %s engine exited with code %d (nothing else was attempted)." % (action, rc))
    log("")
    log("=" * 72)
    if action == "unlock":
        log("  Quest 3S (panther) critical unlock write finished (RPMB OVR0 flags + count=0).")
        log("=" * 72)
        log("  Next steps (manual, as documented for the panther engine):")
        log("    1. adb reboot bootloader; fastboot getvar unlocked -> yes; fastboot oem device-info ->")
        log("       Device unlocked: true / Device critical unlocked: true")
        log("    2. fastboot erase metadata; fastboot erase userdata; fastboot erase vision; fastboot erase misc")
        log("    3. fastboot reboot - first boot sets up fresh unlocked-state keys")
        log("  No boot/vbmeta/system partitions were modified by this engine.")
    else:
        log("  Quest 3S (panther) relock write finished (RPMB OVR0 flags cleared, count=1).")
        log("=" * 72)
        log("  /data FBE keys are bound to the unlocked state - a factory wipe (metadata/userdata/")
        log("  vision/misc) is normally required before Android boots cleanly again.")
        log("  Reboot to bootloader and check fastboot oem device-info (Device unlocked: false).")
    return 0


def _status_q3s(props, log):
    def g(k):
        return (props.get(k) or "").strip()

    log("[*] QuestUnlocker status (read-only; nothing was changed):")
    log("    model=%r device=%r hardware=%r slot=%r" % (
        g("ro.product.model"), g("ro.product.device"),
        g("ro.boot.hardware") or g("ro.hardware"), g("ro.boot.slot_suffix")))
    log("    build=%r display=%r kernel=%r" % (
        g("ro.build.version.incremental"), g("ro.build.display.id"), g("uname_r")))
    log("    flash.locked=%r verifiedbootstate=%r vbmeta.device_state=%r" % (
        g("ro.boot.flash.locked"), g("ro.boot.verifiedbootstate"), g("ro.boot.vbmeta.device_state")))
    log("    SELinux=%r boot_completed=%r serial=%r" % (
        g("getenforce"), g("sys.boot_completed"), g("ro.serialno") or g("ro.boot.serialno")))
    problems = []
    if "quest 3s" not in g("ro.product.model").lower():
        problems.append("ro.product.model=%r (expected %r)" % (g("ro.product.model"), common.Q3S_MODEL))
    if g("ro.product.device") != common.Q3S_CODENAME:
        problems.append("ro.product.device=%r (expected %r)" % (g("ro.product.device"), common.Q3S_CODENAME))
    if g("ro.build.display.id") != common.Q3S_DISPLAY:
        problems.append("ro.build.display.id=%r (expected %r)" % (g("ro.build.display.id"), common.Q3S_DISPLAY))
    if g("ro.build.version.incremental") not in common.Q3S_BUILDS:
        problems.append("build %r is not a supported Quest 3S build (%s)" % (
            g("ro.build.version.incremental"), ", ".join(common.Q3S_BUILDS)))
    if g("ro.boot.slot_suffix") not in ("_a", "_b"):
        problems.append("unexpected slot suffix %r" % g("ro.boot.slot_suffix"))
    if g("sys.boot_completed") != "1":
        problems.append("Android is not fully booted (sys.boot_completed=%r)" % g("sys.boot_completed"))
    if problems:
        for p in problems:
            log("    [FAIL] %s" % p)
        log("    NOT ready / NOT supported.")
        return 2
    locked = g("ro.boot.flash.locked")
    vbs = g("ro.boot.verifiedbootstate")
    state = "locked" if (locked == "1" or vbs == "green") else ("unlocked" if (locked == "0" and vbs == "orange") else "unknown")
    log("    SUPPORTED Quest 3S (panther) on build %s. Current state: %s." % (g("ro.build.version.incremental"), state))
    log("    [note] Quest 3S engine: keymaster64 ROP writes RPMB OVR0 state bits and unlocked-reboot-count=0")
    log("           (no boot/vbmeta/system flashing). Requires a per-boot root shell (su) and")
    log("           /data/local/tmp/{cc_passthrough,rpmb_dump}.")
    log("    [note] Use --panther-relock to restore the locked state (flags cleared, count=1).")
    if state == "locked":
        log("    [note] First-time unlock wipes /data (FBE keys are bound to the locked state); back up first.")
    return 0


# ---------------------------------------------------------------------------
# Quest 2 branch (uses the bundled Quest2Unlocker engine)
# ---------------------------------------------------------------------------
def _q2_data_dir(args):
    import q2core
    if args.data_dir:
        return os.path.abspath(os.path.expanduser(args.data_dir))
    return q2core.default_data_dir()


def _q2_known_serial(serial, args):
    """True if a previous Quest2Unlocker run directory exists for this adb/fastboot serial."""
    if not serial:
        return False
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", serial)
    runs = os.path.join(_q2_data_dir(args), "runs")
    try:
        if os.path.isdir(runs):
            for name in os.listdir(runs):
                if name.startswith(safe + "_"):
                    return True
    except Exception:
        pass
    return False


def _wait_for_adb_device_or_recovery(adb_exe, serial_hint, timeout, log):
    import time
    t0 = time.time()
    last = 0.0
    while time.time() - t0 < timeout:
        entries = common.list_adb(adb_exe)
        if serial_hint:
            st = next((s for ser, s in entries if ser == serial_hint), None)
            if st in ("device", "recovery"):
                return serial_hint, st
        else:
            ready = [(s, st) for s, st in entries if st in ("device", "recovery")]
            if len(ready) == 1:
                return ready[0]
            if len(ready) > 1:
                raise common.QuestUnlockerError(
                    "Multiple adb devices are online (%s). Connect only one headset or pass --serial <SERIAL>."
                    % ", ".join(s for s, _ in ready))
        if time.time() - t0 - last >= 15:
            last = time.time() - t0
            log("[*] Waiting for Quest headset (adb Android or recovery mode)... (%.0fs)" % (time.time() - t0))
        time.sleep(1.5)
    return None, None


def run_quest2_branch(res, serial, args, log):
    import q2core

    q2_res = os.environ["Q2_RES"]
    data_dir = _q2_data_dir(args)
    os.makedirs(data_dir, exist_ok=True)
    q2core.setup_runtime(q2_res, data_dir)
    dev = q2core.Device(q2_res, serial=serial)
    a2 = argparse.Namespace(
        serial=serial,
        wait=args.wait,
        yes=True,
        data_dir=data_dir,
        restore=args.restore,
        fix_recovery=bool(getattr(args, "fix_recovery", False)),
        wipe_data=bool(getattr(args, "wipe_data", False)),
        known_q2=_q2_known_serial(serial, args),
        set_enforcing_with_root=bool(getattr(args, "set_enforcing_with_root", False)),
        allow_permissive_root=bool(getattr(args, "allow_permissive_root", False)),
        fix_recovery_build=args.build,
        phase1_manifest=getattr(args, "phase1_manifest", None),
    )
    if getattr(args, "phase1_manifest", None) and not a2.fix_recovery and args.restore is None:
        _p1m = os.path.abspath(os.path.expanduser(args.phase1_manifest))
        if not os.path.isfile(_p1m):
            raise common.QuestUnlockerError("--phase1-manifest file not found: %s" % _p1m)
        os.environ["Q2_SKIP_PHASE1"] = "1"
        os.environ["Q2_PHASE1_MANIFEST"] = _p1m
        log("[*] --phase1-manifest: skipping the read-only Phase 1 session; Phase 2A will verify the live OVR0 "
            "against %s before writing." % _p1m)
    try:
        if a2.fix_recovery:
            rc, _ = q2core.flow_fix_recovery(dev, a2, log)
        elif args.restore is not None:
            rc, _ = q2core.flow_restore(dev, a2, log)
        else:
            rc, _ = q2core.flow_unlock(dev, a2, log)
        return rc
    except Exception:
        try:
            log("")
            log("[*] Diagnostic snapshot (no changes):")
            in_fastboot = False
            try:
                in_fastboot = dev.serial in q2core.list_fastboot(dev.fastboot_exe)
            except Exception:
                pass
            if in_fastboot:
                log("    Headset is in FASTBOOT/bootloader mode right now. adb cannot see a device that")
                log("    is sitting in fastboot, so every Android property below would read blank and")
                log("    look like the headset is unrecognized - it is NOT damaged or bricked, it is just")
                log("    not booted into Android yet. Reading live fastboot state instead (read-only):")
                q2core.fastboot_diagnostic(dev, log, out_dir=os.path.join(data_dir, "diag_fastboot"))
            else:
                info = q2core.collect_info(dev)
                q2core.print_device_report(log, info)
                _ap = bool(getattr(q2core, "_allow_permissive_active", lambda: False)())
                verdict = q2core.evaluate_gate(info, allow_permissive=_ap)
                log("    gate: ok=%s state=%s problems=%s" % (verdict["ok"], verdict["state"], verdict["problems"]))
                if verdict["state"] in ("locked", "unlocked") and verdict["ok"]:
                    q2core.sg_read_ovr0_diagnostic(dev, log)
        except Exception as de:
            log("    diagnostics unavailable: %s" % de)
        raise


def _status_q2(res, serial, args, log):
    import q2core

    q2_res = os.environ["Q2_RES"]
    data_dir = _q2_data_dir(args)
    os.makedirs(data_dir, exist_ok=True)
    q2core.setup_runtime(q2_res, data_dir)
    dev = q2core.Device(q2_res, serial=serial)
    a2 = argparse.Namespace(serial=serial, wait=5, yes=True, data_dir=data_dir, restore=None)
    rc, _ = q2core.flow_status(dev, a2, log)
    return rc


# ---------------------------------------------------------------------------
# Detection / confirmation / fastboot status
# ---------------------------------------------------------------------------
def _resolve_target(res, args, log):
    adb_exe = common.find_tool(res, "adb")
    fb_exe = common.find_tool(res, "fastboot")
    if not adb_exe:
        raise common.QuestUnlockerError("adb binary not found (bundled adb missing).")
    out = {"adb_exe": adb_exe, "fb_exe": fb_exe, "serial": None, "props": {}, "kind": None, "transport": None}

    if args.resume_fastboot:
        fbs = common.list_fastboot(fb_exe)
        serial = common.wait_for_fastboot_device(fb_exe, args.serial, min(args.wait, 30), log)
        if not serial:
            if len(fbs) > 1:
                raise common.QuestUnlockerError("Multiple fastboot devices connected (%s). Pass --serial <SERIAL>." % ", ".join(fbs))
            raise common.QuestUnlockerError(
                "No fastboot device found. --resume-fastboot must be used on a Quest 3 that is in bootloader fastboot mode."
                + (" On Windows the 'USB Update Mode' bootloader needs its own USB driver: in Device Manager update the "
                   "headset device to the Meta/Oculus ADB driver bootloader interface (android_winusb.inf) or bind it to "
                   "WinUSB with Zadig, then retry (issue #19)." if os.name == "nt" else ""))
        _fbkind = common.identify_fastboot(fb_exe, serial)
        if _fbkind == "quest2":
            raise common.QuestUnlockerError(
                "The headset in fastboot is a Meta Quest 2 (hollywood), not a Quest 3. --resume-fastboot is Quest 3 "
                "only. For a Quest 2 use --fix-recovery (it applies the vbmeta flags=3 boot fix and boots Android) - "
                "add --wipe-data if it keeps returning to recovery (factory reset, erases all user data).")
        if _fbkind == "quest3s":
            raise common.QuestUnlockerError(
                "The headset in fastboot is a Meta Quest 3S (panther), not a Quest 3. --resume-fastboot is Quest 3 "
                "only; boot the Quest 3S normally into Android and run QuestUnlocker in adb mode.")
        out.update(transport="fastboot", serial=serial, kind="quest3")
        log("[*] Detected Quest 3 in fastboot mode: %s" % serial)
        return out

    wait_s = min(args.wait, 8) if args.status else args.wait
    if getattr(args, "fix_recovery", False):
        serial_r, state_r = _wait_for_adb_device_or_recovery(adb_exe, args.serial, wait_s, log)
        if serial_r and state_r == "recovery":
            log("[*] Detected device in recovery mode (adb state 'recovery'): %s" % serial_r)
            if _q2_known_serial(serial_r, args):
                log("    [ok] found a previous Quest 2 run for this serial in the Quest2Unlocker data directory.")
            else:
                log("    [warn] no previous Quest 2 run found for this serial yet; will verify fastboot identity before flashing.")
            return {"adb_exe": adb_exe, "fb_exe": fb_exe, "serial": serial_r, "props": {},
                    "kind": "quest2", "transport": "recovery"}
        serial = serial_r
    else:
        serial = common.wait_for_adb_device(adb_exe, args.serial, wait_s, log)
    if serial:
        props = common.collect_props(adb_exe, serial)
        kind = common.classify_props(props)
        log("[*] Detected adb device: %s" % serial)
        log("    model=%r device=%r hardware=%r build=%r display=%r kernel=%r" % (
            (props.get("ro.product.model") or "").strip(),
            (props.get("ro.product.device") or "").strip(),
            (props.get("ro.boot.hardware") or props.get("ro.hardware") or "").strip(),
            (props.get("ro.build.version.incremental") or "").strip(),
            (props.get("ro.build.display.id") or "").strip(),
            (props.get("uname_r") or "").strip()))
        if kind is None:
            raise common.QuestUnlockerError(
                "Unsupported or unidentified device. QuestUnlocker supports Meta Quest 2 (hollywood, builds %s), "
                "Meta Quest 3 (eureka, builds %s) and Meta Quest 3S (panther, builds %s). "
                "Detected model=%r device=%r build=%r. Nothing was changed."
                % (" / ".join(common.Q2_BUILDS), " / ".join(common.Q3_BUILDS), " / ".join(common.Q3S_BUILDS),
                   (props.get("ro.product.model") or "").strip(),
                   (props.get("ro.product.device") or "").strip(),
                   (props.get("ro.build.version.incremental") or "").strip()))
        out.update(transport="adb", serial=serial, props=props, kind=kind)
        return out

    # No adb device: check fastboot
    fbs = common.list_fastboot(fb_exe)
    if args.serial:
        fbs = [s for s in fbs if s == args.serial]
    if fbs:
        if len(fbs) > 1:
            raise common.QuestUnlockerError("Multiple fastboot devices are connected (%s). Pass --serial <SERIAL>." % ", ".join(fbs))
        fserial = fbs[0]
        if args.status:
            out.update(transport="fastboot_status", serial=fserial)
            return out
        kind = common.identify_fastboot(fb_exe, fserial)
        saved = _q3_pending_state(fserial)
        log("[*] Device %s is in fastboot mode (detected: %s)." % (fserial, kind or "unknown"))
        if getattr(args, "fix_recovery", False):
            if kind in ("quest3", "quest3s"):
                raise common.QuestUnlockerError(
                    "--fix-recovery is Quest 2 only. The connected fastboot device identifies as a %s. "
                    "Nothing was changed." % ("Quest 3 (eureka)" if kind == "quest3" else "Quest 3S (panther)"))
            if kind != "quest2" and not _q2_known_serial(fserial, args):
                raise common.QuestUnlockerError(
                    "A fastboot device is connected but could not be positively identified as a Quest 2 (hollywood), "
                    "and no previous Quest 2 run was found for serial %s. Refusing to touch it. Nothing was changed."
                    % fserial)
            log("[*] Quest 2 in fastboot mode (detected: %s); --fix-recovery will repair the recovery boot loop."
                % (kind or "known Quest 2 serial"))
            out.update(transport="fastboot", serial=fserial, kind="quest2", props={})
            return out
        if kind == "quest3s":
            raise common.QuestUnlockerError(
                "The Quest 3S (panther) is in fastboot mode. Boot it normally into Android (home screen), enable "
                "USB debugging and re-run QuestUnlocker. The Quest 3S engine works in adb mode and needs a per-boot "
                "root shell (su) with /data/local/tmp/{cc_passthrough,rpmb_dump}. Nothing was changed.")
        if kind == "quest3" or saved is not None:
            if saved is not None:
                out.update(transport="fastboot", serial=fserial, kind="quest3")
                log("[*] Found saved Quest 3 pending-flash state; resuming fastboot flash.")
                return out
            raise common.QuestUnlockerError(
                "The Quest 3 is in fastboot mode with no saved pending-flash state. Re-run with "
                "--resume-fastboot --build <build> (add --wipe if this was an unfinished first-time unlock).")
        if kind == "quest2":
            raise common.QuestUnlockerError(
                "The Quest 2 is in fastboot mode. If an unlock run was interrupted and the bootloader is unlocked, "
                "re-run with --fix-recovery (applies the vbmeta flags=3 boot fix, clears misc and boots Android; add "
                "--wipe-data if it still lands in recovery - that factory-resets the headset). If the bootloader is "
                "still locked, run 'fastboot reboot' / choose Boot Device, then boot it normally into Android, enable "
                "USB debugging and re-run QuestUnlocker.")
        raise common.QuestUnlockerError(
            "A device is in fastboot mode, but its model could not be identified. Boot it to Android, or for an "
            "interrupted Quest 3 flash use --resume-fastboot.")
    rec = [s for s, st in common.list_adb(adb_exe) if st == "recovery"]
    if rec:
        raise common.QuestUnlockerError(
            "Headset %s is in recovery mode (adb state 'recovery'). If it is a Quest 2 showing \"Can't load Android "
            "system. Your data may be corrupt\", run QuestUnlocker with --fix-recovery (Quest 2 boot fix, no data wipe)."
            % rec[0])
    raise common.QuestUnlockerError(
        "No Quest headset found in adb or fastboot mode. Connect the Quest 2, Quest 3 or Quest 3S via USB, enable "
        "Developer Mode + USB Debugging, unlock it to the home screen and accept the USB debugging prompt.")


def _q2_target_text():
    parts = []
    for _b in common.Q2_BUILDS:
        _k = common.Q2_KERNELS.get(_b, "")
        _extra = ", existing root required" if _b in common.Q2_ROOT_ONLY else ""
        parts.append("build %s (kernel %s%s)" % (_b, _k, _extra))
    return "Meta Quest 2 (hollywood) on " + ", ".join(parts[:-1]) + ", or " + parts[-1]


def _confirm_action(kind, props, args, log):
    if args.yes:
        log("[*] --yes: skipping confirmation.")
        return True
    if not sys.stdin or not sys.stdin.isatty():
        raise common.QuestUnlockerError("Confirmation required: run in an interactive terminal or pass --yes.")
    print()
    print("This tool will:")
    if kind == "quest3":
        locked = (props.get("ro.boot.flash.locked") or "").strip()
        vbs = (props.get("ro.boot.verifiedbootstate") or "").strip()
        first = bool(props) and (locked != "0" or vbs != "orange")
        print("  1. deploy root (Tiramisu / Cranberry / preload-IonStack, or reuse existing root) on the connected Quest 3")
        print("  2. unlock the bootloader + critical unlock (RPMB OVR0 0x1c -> 0x1f via keymaster64 ROP)")
        print("  3. patch 4 blocks of the active /system partition (root + FBE boot fix)")
        print("  4. flash patched boot + vbmeta with verity/verification disabled for the active slot")
        if first:
            print("  5. on this first-time unlock (currently locked bootloader), wipe metadata, userdata,")
            print("     and vision (factory reset) so Android can create fresh unlocked encryption keys")
        print("  6. reboot and verify the rooted, unlocked state")
        print()
        if first:
            print("WARNING: First-time unlocking ERASES ALL USER DATA AND APPS on the headset")
            print("         (already-unlocked headsets are not wiped). Back up anything important first.")
        print("Only for Meta Quest 3 on the %d supported builds (including 52345320035400520)." % len(common.Q3_BUILDS))
        print("Keep the headset connected over USB and do not unplug it until the tool finishes.")
    elif kind == "quest3s":
        if getattr(args, "panther_relock", False):
            print("  - Quest 3S (panther) RELOCK: verify unlocked/orange state and stock boot/vbmeta/system hashes,")
            print("    then via keymaster64 ROP clear RPMB OVR0 state bits 0/1 (all other bits preserved) and set")
            print("    unlocked-reboot-count (+0x9f8) back to 1")
            print("  - NO boot/vbmeta/system flashing; /data FBE keys are bound to the unlocked state, so a")
            print("    factory wipe (metadata/userdata/vision/misc) is normally required before Android boots again")
        else:
            print("  - Quest 3S (panther) CRITICAL UNLOCK: verify locked/green state and stock boot/vbmeta/system")
            print("    hashes, then via keymaster64 ROP set RPMB OVR0 state bit 0 (unlocked), then bit 1 (critical),")
            print("    preserving all other bits (e.g. 0x6014 -> 0x6015 -> 0x6017), and set")
            print("    unlocked-reboot-count (+0x9f8) 1 -> 0 (Unlimited) so ABL's EnforceBootCountLimit does not")
            print("    auto-relock on the first reboot")
            print("  - NO boot/vbmeta/system flashing (stock partitions stay untouched)")
            print("  - first unlock wipes /data (FBE keys are bound to the locked state)")
            print()
            print("WARNING: First-time unlocking ERASES ALL USER DATA AND APPS on the Quest 3S. Back up first.")
        print("  - requires a per-boot root shell (su) and /data/local/tmp/{cc_passthrough,rpmb_dump} on the headset")
        print("  - manual post-steps (bootloader verify + factory wipe via fastboot) are printed when the engine finishes")
        print()
        print("Only for Meta Quest 3S (panther) on builds %s (display %s)." % (", ".join(common.Q3S_BUILDS), common.Q3S_DISPLAY))
        print("Keep the headset connected over USB and do not unplug it until the tool finishes.")
    else:
        if getattr(args, "fix_recovery", False):
            print("  - Quest 2 recovery repair (--fix-recovery): flash active-slot vbmeta/vbmeta_system/vbmeta_vendor")
            print("    with flags=3 (stock OTA images, only byte 123 changed; disables AVB verification + dm-verity)")
            if getattr(args, "build", None):
                print("  - Using Quest 2 build %s for the vbmeta images." % args.build)
            else:
                print("  - Build: auto-detected from the previous Quest 2 run for this serial (or pass --build %s)"
                      % "/".join(common.Q2_BUILDS))
            print("  - erase misc BCB (stale recovery/wipe prompt), fastboot continue, boot Android and verify")
            if getattr(args, "wipe_data", False):
                print("  - WIPE metadata/userdata/vision (factory reset) because old locked-state userdata cannot")
                print("    be decrypted while unlocked")
                print()
                print("WARNING: --wipe-data ERASES ALL USER DATA AND APPS on the headset. Back up first if possible.")
            else:
                print("  - NO userdata/metadata wipe; boot/system/devinfo untouched; requires an unlocked Quest 2")
                print("    (if it still lands in recovery, re-run with --fix-recovery --wipe-data)")
            print()
            print("Only for %s." % _q2_target_text())
        elif args.restore is not None:
            print("  - restore the RPMB OVR0 lock byte8 0x1D -> 0x1C from YOUR OWN Quest 2 baseline manifest")
            print("  - first reflash the three active-slot STOCK vbmeta images (flags=0) while still unlocked")
            print("  - verify stock boot/vbmeta partitions, write via ONE Keymaster 0x203, reboot to bootloader")
            print("  - verify locked state, boot Android via fastboot continue, verify locked/green")
            print("  - NO userdata wipe and NO boot/system change")
            print()
            print("Only for %s." % _q2_target_text())
        else:
            locked = (props.get("ro.boot.flash.locked") or "").strip()
            unlocked_now = (locked == "0")
            print("  - deploy temporary root (uinput k3_root_success, or reuse existing su root) + hidden k3rw LKM on the connected Quest 2")
            if unlocked_now:
                print("  - already unlocked: check critical-unlock state in fastboot; if OFF, upgrade to CRITICAL")
                print("    unlock (set RPMB OVR0 byte8 bit 1: 0x1D -> 0x1F 128GB, 0x15 -> 0x17 256GB) in ONE")
                print("    authenticated Keymaster 0x203 write; re-apply vbmeta flags=3; NO data wipe")
            else:
                print("  - verify stock boot/vbmeta hashes, then CRITICALLY UNLOCK in ONE Keymaster 0x203 write:")
                print("    set RPMB OVR0 unlock+critical bits (0x1C -> 0x1F 128GB, 0x14 -> 0x17 256GB; one")
                print("    authenticated write, verified via 0x202 + SG_IO + write counter)")
                print("  - flash active-slot vbmeta/vbmeta_system/vbmeta_vendor with flags=3 (AVB verification + dm-verity disabled)")
                print("  - erase misc BCB, wipe metadata/userdata/vision (factory reset), boot Android via fastboot continue")
                print("  - NO boot/system change (Wi-Fi is turned OFF for the session)")
                print()
                print("WARNING: First-time unlocking ERASES ALL USER DATA AND APPS on this Quest 2 (factory reset) because")
                print("         old locked-state userdata cannot be decrypted once the bootloader is unlocked. Back up first.")
            print("  - WARNING: critical unlock lets fastboot write critical partitions; never flash unsigned")
            print("    xbl/abl/tz/keymaster images (hard-brick risk). Secure Boot stays enabled.")
            print()
            print("Only for %s." % _q2_target_text())
        if getattr(args, "set_enforcing_with_root", False):
            print("  - --set-enforcing-with-root: if an existing root shell is found and SELinux is Permissive, the")
            print("    tool will run 'setenforce 1' before the gate (some per-boot root providers may freeze the")
            print("    UI when switched at runtime - a reboot recovers)")
        if getattr(args, "allow_permissive_root", False):
            print("  - --allow-permissive-root: if an existing root shell is found and SELinux is Permissive, the")
            print("    tool will NOT switch SELinux; the unlock chain runs while staying Permissive (experimental;")
            print("    for root providers that freeze when switched to Enforcing at runtime)")
        if getattr(args, "phase1_manifest", None):
            print("  - --phase1-manifest: SKIP the read-only Phase 1 Keymaster session; Phase 2A verifies the live")
            print("    OVR0 against %s (byte-exact) before the single 0x203 write." % args.phase1_manifest)
        print("Keep the headset connected over USB and do not unplug it until the tool finishes.")
    print()
    try:
        ans = input("Type YES to continue: ").strip()
    except (EOFError, KeyboardInterrupt):
        return False
    return ans.upper() == "YES"


def _fastboot_status(serial, fb_exe, log):
    log("[*] Quest headset in fastboot mode (%s) - read-only status:" % serial)
    for label, cmd in (("getvar unlocked", ["getvar", "unlocked"]),
                       ("getvar current-slot", ["getvar", "current-slot"]),
                       ("oem device-info", ["oem", "device-info"])):
        rc, out, err = common.run_process([fb_exe, "-s", serial] + cmd, timeout=20)
        log("[fastboot %s]\n%s" % (label, (out + "\n" + err).strip()))
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _run_setup(res, args):
    print(BANNER)
    if os.name == "nt":
        print("[*] Host setup is only required on Linux (Python deps, adb/fastboot, udev rules).")
        print("    This Windows build is self-contained; run --check to verify bundled assets.")
        return 0
    import linux_env
    import unlock_core
    q3_res = os.environ["Q3_RES"]
    data_dir = unlock_core.app_data_dir(create=False)
    try:
        r = linux_env.run_setup(q3_res, data_dir=data_dir, auto_yes=args.yes,
                                from_source=args.from_source, log=print)
        print("\nSETUP COMPLETE" if r.get("ok") else "\nSETUP INCOMPLETE: resolve the items above and re-run --setup")
        return 0 if r.get("ok") else 1
    except Exception as e:
        print("\nSETUP FAILED: %s" % e)
        return 1


def main(argv=None):
    if os.environ.get("QUESTUNLOCKER_PANTHER_CHILD"):
        return _run_panther_child()
    ap = argparse.ArgumentParser(
        prog="QuestUnlocker",
        description="Unified bootloader unlock/restore tool for Meta Quest 2 (hollywood), Meta Quest 3 (eureka) and "
                    "Meta Quest 3S (panther) with automatic headset + firmware detection.")
    ap.add_argument("--check", action="store_true", help="run offline self-test of all engines (no headset needed)")
    ap.add_argument("--status", action="store_true", help="read-only device/firmware/state report; changes nothing")
    ap.add_argument("--panther-relock", action="store_true",
                    help="Quest 3S (panther) only: restore the locked state (clear RPMB OVR0 state bits, set "
                         "unlocked-reboot-count=1) via the keymaster64 ROP; no boot/vbmeta/system flashing")
    ap.add_argument("--restore", metavar="MANIFEST", default=None,
                    help="Quest 2 only: restore OVR0 to YOUR OWN Phase 1 baseline manifest and reboot locked/green")
    ap.add_argument("--fix-recovery", action="store_true",
                    help="Quest 2 only: repair an unlocked Quest 2 stuck in Android recovery (\"Can't load Android "
                         "system. Your data may be corrupt\"): flash active-slot vbmeta flags=3, clear misc BCB, boot "
                         "Android (no data wipe)")
    ap.add_argument("--wipe-data", action="store_true",
                    help="Quest 2 only, with --fix-recovery: erase metadata/userdata/vision (factory reset) because "
                         "old locked-state userdata cannot be decrypted while unlocked")
    ap.add_argument("--set-enforcing-with-root", action="store_true",
                    help="Quest 2 only: if an existing root shell is detected and SELinux is Permissive, run "
                         "'setenforce 1' for the session before the gate (off by default: some per-boot root "
                         "providers can freeze the UI when switched to Enforcing at runtime, issue #37)")
    ap.add_argument("--allow-permissive-root", action="store_true",
                    help="Quest 2 only: with an existing root shell (su uid 0) and SELinux Permissive, do NOT "
                         "switch to Enforcing (no 'setenforce 1' - which freezes Singularity-style root providers, "
                         "issue #37); run the unlock chain while staying Permissive (opt-in, experimental)")
    ap.add_argument("--phase1-manifest", metavar="MANIFEST", default=None,
                    help="Quest 2 unlock only: skip the read-only Phase 1 Keymaster session and pass your own "
                         "previously captured baseline manifest to Phase 2A (workaround when Phase 2A fails with "
                         "'Could not recover B_km via pure-R TLS list path' because only the first Keymaster session "
                         "after a clean boot works; Phase 2A still re-reads the live OVR0 and aborts unless it "
                         "matches this manifest byte-exact)")
    ap.add_argument("--yes", action="store_true", help="skip the YES confirmation prompt")
    ap.add_argument("--no-pause", action="store_true", help="do not wait for Enter before closing")
    ap.add_argument("--serial", default=None, help="adb/fastboot serial of the target headset")
    ap.add_argument("--wait", type=int, default=90, help="seconds to wait for an authorized adb/fastboot device (default 90)")
    ap.add_argument("--data-dir", default=None,
                    help="override data dir for Quest 2 backups/restore and unified logs "
                         "(default: Quest2Unlocker / QuestUnlocker under %%LOCALAPPDATA%%)")
    ap.add_argument("--resume-fastboot", action="store_true",
                    help="Quest 3 only: resume flashing boot/vbmeta directly from fastboot mode")
    ap.add_argument("--wipe", action="store_true",
                    help="Quest 3 only: with --resume-fastboot, wipe metadata/userdata/vision (required after first-time unlock)")
    ap.add_argument("--build", choices=tuple(common.Q3_BUILDS) + tuple(common.Q2_BUILDS), default=None,
                    help="explicit build id: with --resume-fastboot (Quest 3, one of the 29 Q3 builds) or with "
                         "--fix-recovery (Quest 2, one of %s; optional - otherwise auto-detected from the previous "
                         "run for this serial)" % ", ".join(common.Q2_BUILDS))
    ap.add_argument("--setup", action="store_true", help="Linux only: install host dependencies and USB udev rules")
    ap.add_argument("--from-source", action="store_true", help="with --setup: build adb/fastboot and native deps from source")
    ap.add_argument("--version", action="store_true", help="print version and exit")
    args = ap.parse_args(argv)

    res = common.resource_root()
    common.prepare_engines(res)
    common.ensure_host_tools_on_path(res)

    if args.version:
        print("QuestUnlocker %s" % common.VERSION)
        return 0

    if args.check:
        print(BANNER)
        try:
            selftest_mod.run_check(res, print)
            print("\nSELF-TEST PASSED")
            rc = 0
        except Exception as e:
            traceback.print_exc()
            print("\nSELF-TEST FAILED: %s" % e)
            rc = 1
        pause_if_needed(args)
        return rc

    if args.setup:
        rc = _run_setup(res, args)
        pause_if_needed(args)
        return rc

    if args.status and args.restore is not None:
        print("ERROR: --status and --restore cannot be combined.")
        return 2
    if args.fix_recovery and args.restore is not None:
        print("ERROR: --fix-recovery and --restore cannot be combined.")
        return 2
    if args.fix_recovery and args.resume_fastboot:
        print("ERROR: --fix-recovery and --resume-fastboot cannot be combined.")
        return 2
    if args.wipe_data and not args.fix_recovery:
        print("ERROR: --wipe-data requires --fix-recovery (Quest 2 recovery repair).")
        return 2
    if args.panther_relock and (args.restore is not None or args.fix_recovery or args.resume_fastboot
                                or args.wipe or args.build is not None):
        print("ERROR: --panther-relock (Quest 3S only) cannot be combined with --restore/--fix-recovery/"
              "--resume-fastboot/--wipe/--build.")
        return 2
    if args.allow_permissive_root and args.set_enforcing_with_root:
        print("ERROR: --allow-permissive-root and --set-enforcing-with-root are mutually exclusive.")
        return 2
    if args.allow_permissive_root and (args.restore is not None or args.fix_recovery or args.resume_fastboot
                                       or args.panther_relock or args.status or args.wipe or args.build is not None):
        print("ERROR: --allow-permissive-root is for the Quest 2 unlock / critical-upgrade flow only "
              "(cannot be combined with --status/--restore/--fix-recovery/--resume-fastboot/--panther-relock/"
              "--wipe/--build).")
        return 2
    if args.phase1_manifest and (args.status or args.restore is not None or args.fix_recovery or args.resume_fastboot
                                 or args.panther_relock or args.wipe or args.wipe_data):
        print("ERROR: --phase1-manifest is for the Quest 2 unlock flow only (cannot be combined with --status/"
              "--restore/--fix-recovery/--resume-fastboot/--panther-relock/--wipe/--wipe-data).")
        return 2
    if args.phase1_manifest and not os.path.isfile(os.path.abspath(os.path.expanduser(args.phase1_manifest))):
        print("ERROR: --phase1-manifest file not found: %s" % args.phase1_manifest)
        return 2

    base_data = os.path.abspath(os.path.expanduser(args.data_dir)) if args.data_dir else common.default_data_dir()
    log_path = os.path.join(base_data, "logs", "questunlocker-%s.log"
                            % datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    logger = common.Logger(log_path)
    log = logger
    rc = 3
    try:
        print(BANNER)
        log("Log file: %s" % log_path)
        log("Data directory: %s" % base_data)
        log("")
        tgt = _resolve_target(res, args, log)
        log("")
        kind = tgt["kind"]
        if tgt["transport"] == "fastboot_status":
            rc = _fastboot_status(tgt["serial"], tgt["fb_exe"], log)
        elif args.status:
            if kind == "quest3":
                rc = _status_q3(tgt["props"], log)
            elif kind == "quest3s":
                rc = _status_q3s(tgt["props"], log)
            else:
                rc = _status_q2(res, tgt["serial"], args, log)
        else:
            if args.restore is not None and kind != "quest2":
                raise common.QuestUnlockerError(
                    "--restore is only supported for Meta Quest 2. The connected headset is a Quest 3 or Quest 3S.")
            if args.fix_recovery and kind != "quest2":
                raise common.QuestUnlockerError(
                    "--fix-recovery is only supported for Meta Quest 2. The connected headset is a Quest 3 or Quest 3S.")
            if args.wipe_data and kind != "quest2":
                raise common.QuestUnlockerError(
                    "--wipe-data is only supported for Meta Quest 2.")
            if args.panther_relock and kind != "quest3s":
                raise common.QuestUnlockerError(
                    "--panther-relock is only supported for Meta Quest 3S (panther).")
            if getattr(args, "set_enforcing_with_root", False) and kind != "quest2":
                raise common.QuestUnlockerError(
                    "--set-enforcing-with-root is only supported for Meta Quest 2.")
            if getattr(args, "allow_permissive_root", False) and kind != "quest2":
                raise common.QuestUnlockerError(
                    "--allow-permissive-root is only supported for Meta Quest 2.")
            if getattr(args, "phase1_manifest", None) and kind != "quest2":
                raise common.QuestUnlockerError(
                    "--phase1-manifest is only supported for Meta Quest 2.")
            if args.wipe and kind != "quest3":
                raise common.QuestUnlockerError("--wipe is a Quest 3 --resume-fastboot option only.")
            if args.build is not None:
                if kind == "quest3":
                    if not args.resume_fastboot or args.build not in common.Q3_BUILDS:
                        raise common.QuestUnlockerError(
                            "--build with a Quest 3 requires --resume-fastboot and a Quest 3 build id (one of the 29 "
                            "supported Q3 builds); for Quest 2 use --fix-recovery with one of %s."
                            % ", ".join(common.Q2_BUILDS))
                elif kind == "quest2":
                    if not args.fix_recovery or args.build not in common.Q2_BUILDS:
                        raise common.QuestUnlockerError(
                            "--build on Quest 2 is only valid with --fix-recovery and a supported Quest 2 build id (%s)."
                            % ", ".join(common.Q2_BUILDS))
                else:
                    raise common.QuestUnlockerError(
                        "--build is only supported for Quest 3 --resume-fastboot and Quest 2 --fix-recovery.")
            if not _confirm_action(kind, tgt["props"], args, log):
                log("")
                log("[*] Cancelled (nothing was changed).")
                rc = 1
            elif kind == "quest3":
                rc = run_quest3_branch(res, tgt["serial"], args, log,
                                       fastboot_only=(tgt["transport"] == "fastboot"))
            elif kind == "quest3s":
                rc = run_quest3s_branch(res, tgt["serial"], args, log)
            else:
                rc = run_quest2_branch(res, tgt["serial"], args, log)
        log("")
        log("Done (exit %d). Full log: %s" % (rc, log_path))
    except KeyboardInterrupt:
        log("")
        log("[!] Interrupted by user. Full log: %s" % log_path)
        rc = 130
    except Exception as e:
        name = type(e).__name__
        if name in ("UnlockError", "Q2Error", "QuestUnlockerError"):
            log("")
            log("[!] ERROR: %s" % e)
            log("    Nothing further was attempted. Full log: %s" % log_path)
            rc = 2
        else:
            log("")
            log("[!] UNEXPECTED ERROR: %s" % e)
            log(traceback.format_exc())
            log("    Full log: %s" % log_path)
            rc = 3
    finally:
        logger.close()
    pause_if_needed(args)
    return rc


if __name__ == "__main__":
    sys.exit(main())
