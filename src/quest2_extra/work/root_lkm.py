"""Root-mode bootstrap for already-rooted Quest 2 builds (Magisk/root shell available).

Reuses existing uid=0 root instead of the uinput temp-root exploit, resolves kernel
symbols from /proc/kallsyms (with kptr_restrict=0), loads the build-matched k3rw.ko
via lkm_loader and disarms its rollback guard. No kernel R/W is used before load.
"""
import os
import shlex
import time

SYM_NAMES = ("_text", "kallsyms_lookup_name", "tainted_mask", "init_cred",
             "linux_banner", "init_task", "init_mm", "kimage_voffset",
             "memstart_addr", "modules")


def has_root(dev):
    try:
        rc, out, err = dev.adb(["shell", "su -c 'id'"], timeout=10)
        return "uid=0" in (out + err)
    except Exception:
        return False


def su_cmd(dev, cmd, timeout=30):
    return dev.adb(["shell", "su -c " + shlex.quote(cmd)], timeout=timeout)


def set_enforcing(dev, log=None):
    rc, out, err = su_cmd(dev, "setenforce 1", timeout=10)
    if log is not None:
        log("[*] Existing root detected: SELinux set to Enforcing for the unlock session.")
    return rc, out, err


def resolve_syms(dev):
    su_cmd(dev, "echo 0 > /proc/sys/kernel/kptr_restrict", timeout=10)
    pat = "|".join(SYM_NAMES)
    rc, out, err = su_cmd(dev, "grep -E ' (%s)$' /proc/kallsyms" % pat, timeout=15)
    syms = {}
    for line in (out + "\n" + err).splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[2] in SYM_NAMES:
            try:
                syms[parts[2]] = int(parts[0], 16)
            except ValueError:
                pass
    missing = [n for n in SYM_NAMES if n not in syms or not syms[n]]
    if missing:
        raise RuntimeError("could not resolve kernel symbols from /proc/kallsyms: %s" % ", ".join(missing))
    return syms


def g_job_offset(ko_path):
    from elftools.elf.elffile import ELFFile
    with open(ko_path, "rb") as f:
        e = ELFFile(f)
        symtab = e.get_section_by_name(".symtab")
        gs = next(s for s in symtab.iter_symbols() if s.name == "g_job")
        sec = e.get_section(gs["st_shndx"])
        return sec["sh_offset"] + gs["st_value"]


def load_lkm(dev, res, log, k3rw_rel="work/lkm/k3rw.ko"):
    """Push build-matched k3rw.ko + helpers, load via existing root, disarm guard, enforce SELinux."""
    k3rw_local = os.path.join(res, *k3rw_rel.split("/"))
    if not os.path.isfile(k3rw_local):
        raise RuntimeError("missing build-matched k3rw module: %s" % k3rw_local)
    lkm_dir = os.path.join(res, "work", "lkm")
    for local, remote in ((k3rw_local, "/data/local/tmp/k3rw.ko"),
                          (os.path.join(lkm_dir, "lkm_loader"), "/data/local/tmp/lkm_loader"),
                          (os.path.join(lkm_dir, "k3mb_client"), "/data/local/tmp/k3mb_client")):
        rc, out, err = dev.adb(["push", local, remote], timeout=60)
        if rc != 0:
            raise RuntimeError("adb push failed for %s: %s" % (remote, (out + err)[:200]))
    dev.adb(["shell", "chmod 755 /data/local/tmp/lkm_loader /data/local/tmp/k3mb_client"], timeout=15)
    syms = resolve_syms(dev)
    goff = g_job_offset(k3rw_local)
    cmd = ("/data/local/tmp/lkm_loader /data/local/tmp/k3rw.ko %d %d %d %d 0 100 0 0 0 0 0 - - - ; "
           "RC=$?; /data/local/tmp/k3mb_client one 999 0 0 0 0 0 - - - ; echo LOADER_RC=$RC"
           % (goff, syms["kallsyms_lookup_name"], syms["tainted_mask"], syms["init_cred"]))
    rc, out, err = su_cmd(dev, cmd, timeout=60)
    txt = out + "\n" + err
    log("[*] root k3rw load output:\n%s" % txt.strip())
    if "init_module ret=0" not in txt or "LOADER_RC=0" not in txt:
        raise RuntimeError("k3rw module failed to load for this kernel")
    time.sleep(0.3)
    su_cmd(dev, "setenforce 1", timeout=10)
    return syms
