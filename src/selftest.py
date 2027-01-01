"""Offline self-test for QuestUnlocker (unified Quest 3 + Quest 2 engines + auto-detection)."""
import os
import sys


def _require(cond, msg):
    if not cond:
        raise AssertionError(msg)


def run_check(res, log=print):
    import common

    engines = common.prepare_engines(res)
    q3 = engines["quest3"]
    q2 = engines["quest2"]
    for rel in ("unlock_core.py", "q3_cli.py", "q3_selftest.py", "q3boot.py", "rop_unlock.py", "linux_env.py",
                "tw/bootchain_5314/keymaster_b.img", "assets/syspatch.json", "assets/q3_builds.json",
                "assets/images/manifest.json", "assets/bin/adb.exe",
                "assets/images/vbmeta_52345320035400520_stock.img",
                "assets/images/vbmeta_system_52345320035400520_stock.img",
                "assets/tiramisu/libtiramisu.so", "assets/device/cc_passthrough",
                "assets/cranberry/host/cranberry_oneclick.ps1",
                "assets/cranberry/out/wq7x_run",
                "assets/cranberry/payload/HorizonX-Magisk.apk",
                "assets/cranberry/payload/filterprobe2",
                "assets/preload/preload", "assets/preload/ionstack.conf"):
        p = os.path.join(q3, *rel.split("/"))
        _require(os.path.exists(p), "missing Quest 3 engine file: " + rel)
    for rel in ("q2core.py", "q2_selftest.py", "work/lkm/k3rw.ko", "work/ota_2310/keymaster.img",
                "work/der_import_fuzz/live_phase1_unlock_read.py", "assets/stock_hashes.json",
                "assets/bin/adb.exe", "assets/vbmeta/vbmeta.img", "assets/vbmeta/vbmeta_system.img",
                "assets/vbmeta/vbmeta_vendor.img",
                "work/root_lkm.py", "work/lkm/k3rw_52242990024200150.ko",
                "assets/stock_hashes_52242990024200150.json",
                "assets/vbmeta_52242990024200150/vbmeta.img",
                "assets/vbmeta_52242990024200150/vbmeta_system.img",
                "assets/vbmeta_52242990024200150/vbmeta_vendor.img"):
        p = os.path.join(q2, *rel.split("/"))
        _require(os.path.exists(p), "missing Quest 2 engine file: " + rel)
    log("[ok] unified engine trees present (Quest 3 1.0.2 + Quest 2)")

    # Auto-detection classification
    q3_props = {"ro.product.model": "Quest 3", "ro.product.device": "eureka",
                "ro.boot.hardware": "eureka", "ro.build.version.incremental": "53145330044500520"}
    q2_props = {"ro.product.model": "Quest 2", "ro.product.device": "hollywood",
                "ro.boot.hardware": "hollywood", "ro.build.version.incremental": "52371960030000150"}
    _require(common.classify_props(q3_props) == "quest3", "classify_props did not detect Quest 3")
    _require(common.classify_props(q2_props) == "quest2", "classify_props did not detect Quest 2")
    for _qb in common.Q2_BUILDS:
        _qp = dict(q2_props, **{"ro.build.version.incremental": _qb})
        _require(common.classify_props(_qp) == "quest2",
                 "classify_props did not detect Quest 2 build " + _qb)
    for _q3b in common.Q3_BUILDS:
        _qp3 = dict(q3_props, **{"ro.build.version.incremental": _q3b})
        _require(common.classify_props(_qp3) == "quest3",
                 "classify_props did not detect Quest 3 build " + _q3b)
    _require(common.classify_props({"ro.product.model": "Quest 3", "ro.product.device": "eureka",
                                    "ro.build.version.incremental": "53145330037100520"}) == "quest3",
             "classify_props Quest 3 by model/device fallback failed")
    _require(common.classify_props({"ro.product.model": "Oculus Quest 2", "ro.product.device": "hollywood"}) == "quest2",
             "classify_props Quest 2 by model fallback failed")
    _require(common.classify_props({"ro.product.model": "Pixel 9", "ro.product.device": "tokay"}) is None,
             "unknown device must not be classified")
    _require(common.classify_props({"ro.product.model": "Quest Pro", "ro.product.device": "seacliff"}) is None,
             "Quest Pro must be rejected")
    _require(common.classify_props({"ro.product.device": "eureka",
                                    "cmdline": "androidboot.hardware=eureka"}) == "quest3",
             "classify_props cmdline hardware fallback failed")
    _require(common.classify_props({"ro.product.device": "hollywood",
                                    "cmdline": "androidboot.hardware=hollywood"}) == "quest2",
             "classify_props cmdline hardware fallback failed (Q2)")
    parsed = common.parse_prop_lines("ro.product.model=Quest 2\ntainted=\nwifi_on=1\ncmdline=androidboot.hardware=hollywood\n")
    _require(parsed.get("tainted") == "" and parsed.get("wifi_on") == "1"
             and common.classify_props(parsed) == "quest2",
             "probe parser merged labels across empty lines: %r" % parsed)
    log("[ok] auto-detection: Quest 2 (hollywood) / Quest 3 (eureka) accepted; unknown + Quest Pro refused; probe parsing safe on empty lines")

    # Wrapper build lists must stay in sync with the bundled engine registries
    import json as _json
    _q3reg = _json.load(open(os.path.join(q3, "assets", "q3_builds.json"), encoding="utf-8"))["builds"]
    _require(set(common.Q3_BUILDS) == set(_q3reg) and len(common.Q3_BUILDS) == 28,
             "wrapper Q3_BUILDS out of sync with engine q3_builds.json: %r" % (sorted(set(common.Q3_BUILDS) ^ set(_q3reg)),))
    import q2profiles
    _require(set(common.Q2_BUILDS) == set(q2profiles.supported_builds()),
             "wrapper Q2_BUILDS out of sync with engine q2profiles: %r" % (sorted(set(common.Q2_BUILDS) ^ set(q2profiles.supported_builds())),))
    for _b in common.Q2_BUILDS:
        _require(common.Q2_KERNELS.get(_b) == q2profiles.get(_b)["kernel"],
                 "wrapper Q2 kernel for %s out of sync" % _b)
    log("[ok] wrapper build registries in sync (Quest 3 %d builds, Quest 2 %d builds)" % (len(common.Q3_BUILDS), len(common.Q2_BUILDS)))

    # Bundled (Windows) / system (Linux) adb/fastboot presence & smoke test
    adb_exe = common.find_tool(res, "adb")
    fb_exe = common.find_tool(res, "fastboot")
    _require(adb_exe and os.path.isfile(adb_exe), "adb not found")
    _require(fb_exe and os.path.isfile(fb_exe), "fastboot not found")
    rc, out, err = common.run_process([adb_exe, "version"], timeout=15)
    _require(rc == 0 and "Android Debug Bridge" in (out + err), "adb failed smoke test")
    rc, out, err = common.run_process([fb_exe, "--version"], timeout=15)
    _require(rc == 0 and "fastboot" in (out + err).lower(), "fastboot failed smoke test")
    log("[ok] %s adb + fastboot smoke test" % ("bundled" if os.name == "nt" else "system"))

    # Quest 3 host-dependency + asset audit (works inside the frozen exe as well)
    import linux_env
    import unlock_core
    py = linux_env.check_python_deps(q3)
    _require(py.get("unicorn_ok") and py.get("lief_ok") and py.get("lz4_ok"), "Quest 3 Python deps unavailable in this build: %r" % (py,))
    missing = linux_env.check_bundled_assets(q3)
    _require(not missing, "Quest 3 bundled assets missing: %r" % (missing[:6],))
    q3_data = unlock_core.app_data_dir(create=False)
    adb3 = linux_env.resolve_host_tool("adb", res_root=q3, data_dir=q3_data)
    fb3 = linux_env.resolve_host_tool("fastboot", res_root=q3, data_dir=q3_data)
    if os.name == "nt":
        _require(adb3 and os.path.isfile(adb3) and os.path.normcase(adb3).startswith(os.path.normcase(q3)),
                 "Quest 3 engine did not resolve bundled adb: %r" % (adb3,))
        _require(fb3 and os.path.isfile(fb3) and os.path.normcase(fb3).startswith(os.path.normcase(q3)),
                 "Quest 3 engine did not resolve bundled fastboot: %r" % (fb3,))
    else:
        _require(adb3 and os.path.isfile(adb3) and os.access(adb3, os.X_OK),
                 "Quest 3 engine did not resolve host adb: %r" % (adb3,))
        _require(fb3 and os.path.isfile(fb3) and os.access(fb3, os.X_OK),
                 "Quest 3 engine did not resolve host fastboot: %r" % (fb3,))
    log("[ok] Quest 3 host deps + bundled asset audit (unicorn, lief, lz4, adb, fastboot)")

    # Quest 3 engine offline self-test (assets, syspatch, ROP chain builders)
    import q3_selftest
    q3_selftest.run_check(log)
    log("[ok] Quest 3 engine offline self-test passed")

    # Quest 2 engine offline self-test (assets, stock hashes, KM/k3rw pins, guards, gates, mocked flows)
    import q2_selftest
    q2_selftest.run_check(log)
    log("[ok] Quest 2 engine offline self-test passed")

    log("[ok] unified self-test PASSED")
    return True
