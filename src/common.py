"""Shared helpers for QuestUnlocker (unified Meta Quest 2 + Quest 3 unlocker)."""
import datetime
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

VERSION = "2.10.0"

Q3_BUILDS = (
    "52433670017700520", "52433670023300520", "52433670026500520", "52433670028200520",
    "52433670030600520", "52433670032200520", "52433670035200520", "52433670036000520",
    "52433670048800520", "52641960013400520", "52641960018200520", "52641960020000520",
    "52641960021500520", "52641960026500520", "52641960028000520", "52641960030600520",
    "52641960031600520", "52641960034500520", "53145330016600520", "53145330020900520",
    "53145330022100520", "53145330025800520", "53145330026600520", "53145330033300520",
    "53145330034700520", "53145330037100520", "53145330044500520", "52345320035400520",
    "53145330047400520",
)
Q3_MODEL = "Quest 3"
Q3_CODENAME = "eureka"
Q3_DISPLAY = "UP1A.231005.007.A1"

# Meta Quest 3S (panther): standalone critical-unlock engine (engines/panther), build-locked.
Q3S_BUILD = "4183210031400610"
Q3S_BUILDS = ("4183210031400610", "4183210034000610")
Q3S_KERNELS = {
    "4183210031400610": "5.10.252-ge3ce31dc3774",
    "4183210034000610": "5.10.252-g7372e2d97607",
}
Q3S_MODEL = "Quest 3S"
Q3S_CODENAME = "panther"
Q3S_DISPLAY = "UP1A.231005.007.A1"
Q3S_KERNEL = "5.10.252-ge3ce31dc3774"

Q2_BUILD = "52371960030000150"
Q2_BUILDS = ("52371960023100150", "52371960030000150", "52371960032600150", "52242990024200150", "52202280028100150")
Q2_MODEL = "Quest 2"
Q2_CODENAME = "hollywood"
Q2_DISPLAY = "UP1A.231005.007.A1"
Q2_KERNEL = "4.19.325-cip132-st16-g54e66a0d196d"
Q2_KERNELS = {
    "52371960023100150": "4.19.325-cip132-st16-g78e749c3966f",
    "52371960030000150": "4.19.325-cip132-st16-g54e66a0d196d",
    "52371960032600150": "4.19.325-cip132-st16-g0cbbd49353ff",
    "52242990024200150": "4.19.325-cip128-st12-g49638c7a8637",
    "52202280028100150": "4.19.325-cip128-st12-g4b63ca9fd613",
}
Q2_ROOT_ONLY = ("52242990024200150", "52202280028100150")


class QuestUnlockerError(RuntimeError):
    pass


def resource_root():
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def prepare_engines(res):
    """Set engine resource env vars and put both engine directories on sys.path."""
    q3 = os.path.join(res, "quest3")
    q2 = os.path.join(res, "quest2")
    os.environ["Q3_RES"] = q3
    os.environ["Q2_RES"] = q2
    for p in (q2, q3):
        if os.path.isdir(p) and p not in sys.path:
            sys.path.insert(0, p)
    return {"quest3": q3, "quest2": q2}


def default_data_dir():
    if os.name != "nt":
        base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
        return os.path.join(base, "QuestUnlocker")
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "QuestUnlocker")


class _Tee:
    def __init__(self, a, b):
        self.a = a
        self.b = b

    def write(self, s):
        try:
            self.a.write(s)
            self.a.flush()
        except Exception:
            pass
        try:
            self.b.write(s)
            self.b.flush()
        except Exception:
            pass
        return len(s)

    def flush(self):
        for x in (self.a, self.b):
            try:
                x.flush()
            except Exception:
                pass

    def isatty(self):
        return bool(getattr(self.a, "isatty", lambda: False)())

    def fileno(self):
        return self.a.fileno()

    @property
    def encoding(self):
        return getattr(self.a, "encoding", "utf-8")


class Logger:
    """Console + log-file logger (also tees all other stdout/stderr, e.g. engine scripts)."""

    def __init__(self, path):
        self.path = path
        self.closed = False
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.fp = open(path, "a", encoding="utf-8", buffering=1)
        self._out = sys.stdout
        self._err = sys.stderr
        sys.stdout = _Tee(self._out, self.fp)
        sys.stderr = _Tee(self._err, self.fp)

    def __call__(self, msg=""):
        print(msg, flush=True)

    def close(self):
        if self.closed:
            return
        self.closed = True
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except Exception:
            pass
        sys.stdout = self._out
        sys.stderr = self._err
        try:
            self.fp.close()
        except Exception:
            pass


def run_process(cmd, timeout=30.0, stdin_bytes=None):
    """Run a command capturing stdout/stderr via temp files (no inherited-pipe hangs on Windows)."""
    tmpdir = tempfile.mkdtemp(prefix="quproc_")
    p_in = os.path.join(tmpdir, "in.bin")
    p_out = os.path.join(tmpdir, "out.txt")
    p_err = os.path.join(tmpdir, "err.txt")
    try:
        if stdin_bytes is None:
            in_f = open(os.devnull, "rb")
        else:
            with open(p_in, "wb") as f:
                f.write(stdin_bytes)
            in_f = open(p_in, "rb")
        with open(p_out, "wb") as out_f, open(p_err, "wb") as err_f:
            try:
                proc = subprocess.Popen(cmd, stdin=in_f, stdout=out_f, stderr=err_f)
            except OSError as e:
                return -998, "", "could not start %s: %s" % (cmd[0], e)
            try:
                rc = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                proc.kill()
                try:
                    proc.wait(timeout=5)
                except Exception:
                    pass
                rc = -999
        in_f.close()
        out = open(p_out, "rb").read().decode("utf-8", "replace")
        err = open(p_err, "rb").read().decode("utf-8", "replace")
        if rc == -999 and "TIMEOUT" not in err:
            err = (err + "\nTIMEOUT after %.0fs" % timeout).strip()
        return rc, out, err
    finally:
        try:
            in_f.close()
        except Exception:
            pass
        shutil.rmtree(tmpdir, ignore_errors=True)


def find_tool(res, name):
    """Locate bundled adb/fastboot on Windows, or host adb/fastboot on Linux/macOS.

    Linux lookup order: Q3_<TOOL>/Q2_<TOOL> env override, PATH, Google platform-tools
    installed by `--setup` into the Quest data dir (~/.local/share/Quest*Unlocker/platform-tools),
    then common Android SDK / distro locations.
    """
    if os.name == "nt":
        for sub in ("quest3", "quest2"):
            p = os.path.join(res, sub, "assets", "bin", name + ".exe")
            if os.path.isfile(p):
                return p
        return shutil.which(name)
    for key in ("Q3_" + name.upper(), "Q2_" + name.upper()):
        v = os.environ.get(key)
        if v and os.path.isfile(v) and os.access(v, os.X_OK):
            return v
    w = shutil.which(name)
    if w:
        return w
    home = os.path.expanduser("~")
    xdg = os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share")
    cands = [os.path.join(xdg, app, "platform-tools", name)
             for app in ("Quest3Unlocker", "Quest2Unlocker", "QuestUnlocker")]
    cands += [
        os.path.join(home, "Android", "Sdk", "platform-tools", name),
        os.path.join(home, "Android", "platform-tools", name),
        os.path.join("/usr/local/bin", name),
        os.path.join("/usr/bin", name),
    ]
    for p in cands:
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return None


def ensure_host_tools_on_path(res):
    """Prepend the directories of resolved adb/fastboot to PATH.

    The engine work modules spawn bare `adb`/`fastboot` commands, so tools that
    find_tool() located outside PATH (e.g. --setup's platform-tools dir) must also
    be reachable by name. Returns (adb_path, fastboot_path).
    """
    found = {}
    for name in ("adb", "fastboot"):
        p = find_tool(res, name)
        found[name] = p
        if not p:
            continue
        d = os.path.dirname(os.path.abspath(p))
        parts = os.environ.get("PATH", "").split(os.pathsep)
        if d not in parts:
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
    return found["adb"], found["fastboot"]


def list_adb(adb_exe):
    rc, out, err = run_process([adb_exe, "devices"], timeout=15)
    entries = []
    for line in out.replace("\r", "").split("\n"):
        line = line.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) >= 2:
            entries.append((parts[0], parts[1]))
    return entries


def list_fastboot(fb_exe):
    if not fb_exe:
        return []
    rc, out, err = run_process([fb_exe, "devices"], timeout=15)
    entries = []
    for line in out.replace("\r", "").split("\n"):
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "fastboot":
            entries.append(parts[0])
    return entries


def wait_for_adb_device(adb_exe, serial_hint, timeout, log):
    """Wait for an authorized adb device. Returns serial or None (never raises on timeout)."""
    t0 = time.time()
    last_note = 0.0
    saw_unauth = False
    saw_other = False
    while time.time() - t0 < timeout:
        entries = list_adb(adb_exe)
        if serial_hint:
            st = next((s for ser, s in entries if ser == serial_hint), None)
            if st == "device":
                return serial_hint
            if st == "unauthorized" and not saw_unauth:
                saw_unauth = True
                log("[!] Headset %s is connected but USB debugging is not authorized." % serial_hint)
                log('    Put on the headset and tap "Allow" on the "Allow USB debugging?" prompt.')
            elif st in ("recovery", "sideload") and not saw_other:
                saw_other = True
                log("[!] Headset %s is in %s mode; boot it normally to Android first." % (serial_hint, st))
            elif st is None and time.time() - t0 > 5 and not saw_unauth and not saw_other:
                if time.time() - t0 - last_note >= 15:
                    last_note = time.time() - t0
                    log("[*] Waiting for Quest headset (adb serial %s) in USB debugging mode... (%.0fs)"
                        % (serial_hint, time.time() - t0))
        else:
            ready = [s for s, st in entries if st == "device"]
            if len(ready) == 1:
                return ready[0]
            if len(ready) > 1:
                raise QuestUnlockerError(
                    "Multiple adb devices are online (%s). Connect only one headset or pass --serial <SERIAL>."
                    % ", ".join(ready))
            unauth = [s for s, st in entries if st == "unauthorized"]
            if unauth and not saw_unauth:
                saw_unauth = True
                log("[!] Headset is connected but USB debugging is not authorized.")
                log('    Put on the headset and tap "Allow" on the "Allow USB debugging?" prompt.')
            if time.time() - t0 - last_note >= 15:
                last_note = time.time() - t0
                if entries:
                    log("[*] Waiting for authorized adb device (states: %s)..."
                        % ", ".join("%s:%s" % e for e in entries))
                elif not saw_unauth:
                    log("[*] Waiting for a Quest 2 or Quest 3 in USB debugging mode... (%.0fs)"
                        % (time.time() - t0))
        time.sleep(2)
    return None


def wait_for_fastboot_device(fb_exe, serial_hint, timeout, log):
    """Wait for a fastboot device (matching serial_hint if given). Returns serial or None."""
    t0 = time.time()
    last_note = 0.0
    while time.time() - t0 < timeout:
        devs = list_fastboot(fb_exe)
        if serial_hint:
            if serial_hint in devs:
                return serial_hint
        elif len(devs) == 1:
            return devs[0]
        elif len(devs) > 1:
            raise QuestUnlockerError(
                "Multiple fastboot devices are online (%s). Pass --serial <SERIAL>." % ", ".join(devs))
        if time.time() - t0 - last_note >= 15:
            last_note = time.time() - t0
            log("[*] Waiting for Quest headset in fastboot mode... (%.0fs)" % (time.time() - t0))
        time.sleep(1)
    return None


PROBE_PROPS = [
    "ro.product.model", "ro.product.device", "ro.product.name", "ro.build.product",
    "ro.build.version.incremental", "ro.build.display.id", "ro.build.version.release",
    "ro.build.fingerprint", "ro.boot.hardware", "ro.hardware", "ro.boot.slot_suffix",
    "ro.boot.flash.locked", "ro.boot.vbmeta.device_state", "ro.boot.verifiedbootstate",
    "ro.boot.veritymode", "ro.secure", "ro.debuggable", "ro.serialno", "ro.boot.serialno",
    "sys.boot_completed", "sys.user.0.ce_available",
]


def parse_prop_lines(out):
    """Parse key=value lines from a probe shell output."""
    props = {}
    for line in out.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if "=" in line:
            k, v = line.split("=", 1)
            k = k.strip()
            if re.match(r"^[A-Za-z0-9_.]+$", k):
                props[k] = v.strip()
    return props


def collect_props(adb_exe, serial, timeout=25):
    # Every probe ends with an explicit newline so a failing/empty command (e.g. an
    # unreadable /proc/sys/kernel/tainted) can never merge its label with the next one.
    parts = ["printf '%s='; getprop %s; printf '\\n'" % (k, k) for k in PROBE_PROPS]
    parts += [
        "printf 'uname_r='; uname -r; printf '\\n'",
        "printf 'getenforce='; getenforce; printf '\\n'",
        "printf 'tainted='; cat /proc/sys/kernel/tainted 2>/dev/null; printf '\\n'",
        "printf 'wifi_on='; settings get global wifi_on 2>/dev/null; printf '\\n'",
        "printf 'cmdline='; cat /proc/cmdline 2>/dev/null; printf '\\n'",
    ]
    cmd = [adb_exe] + (["-s", serial] if serial else []) + ["shell", "; ".join(parts)]
    rc, out, err = run_process(cmd, timeout=timeout)
    props = {"_rc": rc, "_err": (err or "").strip()[:300]}
    props.update(parse_prop_lines(out))
    return props


def classify_props(props):
    """Classify a headset from Android properties: 'quest3s', 'quest3', 'quest2', or None.

    Quest 3S (panther) is checked before Quest 3 because the model string "Quest 3S"
    also contains the "quest 3" substring.
    """
    model = (props.get("ro.product.model") or "").strip().lower()
    device = (props.get("ro.product.device") or "").strip().lower()
    hardware = (props.get("ro.boot.hardware") or props.get("ro.hardware") or "").strip().lower()
    cmdline = (props.get("cmdline") or "").lower()
    if (device == "panther" or hardware == "panther" or "quest 3s" in model
            or "androidboot.hardware=panther" in cmdline):
        return "quest3s"
    if (device == "eureka" or hardware == "eureka" or "quest 3" in model
            or "androidboot.hardware=eureka" in cmdline):
        return "quest3"
    if (device == "hollywood" or hardware == "hollywood" or "quest 2" in model
            or "androidboot.hardware=hollywood" in cmdline):
        return "quest2"
    return None


def identify_fastboot(fb_exe, serial):
    """Best-effort identification of a fastboot-mode device (read-only getvar)."""
    if not fb_exe or not serial:
        return None
    chunks = []
    for var in ("product", "variant", "all"):
        rc, out, err = run_process([fb_exe, "-s", serial, "getvar", var], timeout=15)
        chunks.append(out + "\n" + err)
    low = "\n".join(chunks).lower()
    has3s = "panther" in low or "quest 3s" in low
    has3 = "eureka" in low or "quest 3" in low
    has2 = "hollywood" in low or "quest 2" in low
    if has3s and not has2:
        return "quest3s"
    if has3 and not has2 and not has3s:
        return "quest3"
    if has2 and not has3 and not has3s:
        return "quest2"
    return None
