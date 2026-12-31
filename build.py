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
import importlib.util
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

    # ---------------- unified wrapper ----------------
    for fn in ("main.py", "common.py", "selftest.py"):
        shutil.copy2(os.path.join(SRC, fn), os.path.join(UNIFIED, fn))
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
