#!/usr/bin/env python3
"""QuestUnlocker - unified Meta Quest 2 + Meta Quest 3 bootloader unlocker with auto-detection."""
import argparse
import datetime
import json
import os
import sys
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
    if build == "53145330044500520":
        log("    [note] Build 53145330044500520 requires pre-existing root (Tiramisu auto-root is wired for 53145330037100520).")
    if state == "locked":
        log("    [note] First-time unlock erases metadata/userdata/vision (factory reset); back up first.")
    return 0


# ---------------------------------------------------------------------------
# Quest 2 branch (uses the bundled Quest2Unlocker engine)
# ---------------------------------------------------------------------------
def _q2_data_dir(args):
    import q2core
    if args.data_dir:
        return os.path.abspath(os.path.expanduser(args.data_dir))
    return q2core.default_data_dir()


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
    )
    try:
        if args.restore is not None:
            rc, _ = q2core.flow_restore(dev, a2, log)
        else:
            rc, _ = q2core.flow_unlock(dev, a2, log)
        return rc
    except Exception:
        try:
            log("")
            log("[*] Diagnostic snapshot (no changes):")
            info = q2core.collect_info(dev)
            q2core.print_device_report(log, info)
            verdict = q2core.evaluate_gate(info)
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
                "No fastboot device found. --resume-fastboot must be used on a Quest 3 that is in bootloader fastboot mode.")
        out.update(transport="fastboot", serial=serial, kind="quest3")
        log("[*] Detected Quest 3 in fastboot mode: %s" % serial)
        return out

    wait_s = min(args.wait, 8) if args.status else args.wait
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
                "Unsupported or unidentified device. QuestUnlocker supports Meta Quest 2 (hollywood, build %s) and "
                "Meta Quest 3 (eureka, builds %s). Detected model=%r device=%r build=%r. Nothing was changed."
                % (common.Q2_BUILD, " / ".join(common.Q3_BUILDS),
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
                "The Quest 2 is in fastboot mode. Boot it normally into Android (home screen), enable USB debugging "
                "and re-run QuestUnlocker.")
        raise common.QuestUnlockerError(
            "A device is in fastboot mode, but its model could not be identified. Boot it to Android, or for an "
            "interrupted Quest 3 flash use --resume-fastboot.")
    raise common.QuestUnlockerError(
        "No Quest headset found in adb or fastboot mode. Connect the Quest 2 or Quest 3 via USB, enable Developer "
        "Mode + USB Debugging, unlock it to the home screen and accept the USB debugging prompt.")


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
        print("  1. deploy Tiramisu temporary root (or reuse existing root) on the connected Quest 3")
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
        print("Only for Meta Quest 3 on build 53145330037100520 or 53145330044500520.")
        print("Keep the headset connected over USB and do not unplug it until the tool finishes.")
    else:
        if args.restore is not None:
            print("  - restore the RPMB OVR0 lock byte8 0x1D -> 0x1C from YOUR OWN Quest 2 baseline manifest")
            print("  - verify stock boot/vbmeta partitions before writing, then write via ONE Keymaster 0x203")
            print("  - reboot to bootloader, verify locked state, boot Android via fastboot continue, verify")
            print("  - NO partition is flashed and NO data is wiped")
            print()
            print("Only for Meta Quest 2 (hollywood) on build %s / kernel %s." % (common.Q2_BUILD, common.Q2_KERNEL))
        else:
            print("  - deploy Tiramisu temporary root + hidden k3rw LKM on the connected Quest 2")
            print("  - verify stock boot/vbmeta hashes, then flip ONE bit in RPMB OVR0 (byte8 0x1C -> 0x1D)")
            print("    through Keymaster 0x203 (one authenticated write, verified via 0x202 + SG_IO + write counter)")
            print("  - reboot to bootloader, verify unlocked state, boot Android via fastboot continue, verify")
            print("  - NO partition is flashed and NO data is wiped (Wi-Fi is turned OFF for the session)")
            print()
            print("Only for Meta Quest 2 (hollywood) on build %s / kernel %s." % (common.Q2_BUILD, common.Q2_KERNEL))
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
    ap = argparse.ArgumentParser(
        prog="QuestUnlocker",
        description="Unified bootloader unlock/restore tool for Meta Quest 2 (hollywood) and Meta Quest 3 (eureka) "
                    "with automatic headset + firmware detection.")
    ap.add_argument("--check", action="store_true", help="run offline self-test of both engines (no headset needed)")
    ap.add_argument("--status", action="store_true", help="read-only device/firmware/state report; changes nothing")
    ap.add_argument("--restore", metavar="MANIFEST", default=None,
                    help="Quest 2 only: restore OVR0 to YOUR OWN Phase 1 baseline manifest and reboot locked/green")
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
    ap.add_argument("--build", choices=common.Q3_BUILDS, default=None,
                    help="Quest 3 only: explicit build id when resuming in fastboot without saved state")
    ap.add_argument("--setup", action="store_true", help="Linux only: install host dependencies and USB udev rules")
    ap.add_argument("--from-source", action="store_true", help="with --setup: build adb/fastboot and native deps from source")
    ap.add_argument("--version", action="store_true", help="print version and exit")
    args = ap.parse_args(argv)

    res = common.resource_root()
    common.prepare_engines(res)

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
            else:
                rc = _status_q2(res, tgt["serial"], args, log)
        else:
            if args.restore is not None and kind != "quest2":
                raise common.QuestUnlockerError(
                    "--restore is only supported for Meta Quest 2. The connected headset is a Quest 3.")
            if (args.wipe or args.build is not None) and kind != "quest3":
                raise common.QuestUnlockerError("--wipe and --build are Quest 3 fastboot-resume options only.")
            if not _confirm_action(kind, tgt["props"], args, log):
                log("")
                log("[*] Cancelled (nothing was changed).")
                rc = 1
            elif kind == "quest3":
                rc = run_quest3_branch(res, tgt["serial"], args, log,
                                       fastboot_only=(tgt["transport"] == "fastboot"))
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
