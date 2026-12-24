#!/usr/bin/env python3
"""Fox-Agentic-OS layered-squashfs helpers (Ubuntu 26.04 fsimage-layered layout).

Subcommands:
  delta-list STOCK FOX OUTFILE [DELETIONS_OUTFILE]
      Walk both trees; list relative paths that are new/changed in FOX.
      Volatile paths (tmp/, run/, proc/, dpkg db, logs, caches, snapd
      state, __pycache__) are excluded — dpkg/status is handled per-layer
      by merge-status instead.
  merge-status LAYER_STATUS FOX_STATUS STOCK_MERGED_STATUS OUT
      OUTPUT = LAYER_STATUS with the stanzas that differ between
      FOX_STATUS and STOCK_MERGED_STATUS replaced/added.
  manifest STATUS OUTFILE
      "name<TAB>version" lines (installed packages only), sorted.
  dedup-size DIR
      Sum of regular-file sizes, hardlinks counted once.
"""
import hashlib, os, shutil, stat, sys
from pathlib import Path

EXCLUDE_PREFIXES = ("tmp/", "run/", "proc/", "sys/", "dev/", "var/log/",
                    "var/cache/", "var/lib/dpkg/", "var/lib/systemd/",
                    "var/lib/snapd/", "root/.cache/", "root/.npm/")
EXCLUDE_FILES = {"etc/resolv.conf", "etc/machine-id", "etc/ld.so.cache"}
EXCLUDE_PARTS = {"__pycache__"}

def excluded(rel: str) -> bool:
    if rel in EXCLUDE_FILES: return True
    if any(rel.startswith(x) for x in EXCLUDE_PREFIXES): return True
    return any(part in EXCLUDE_PARTS for part in rel.split("/")) or rel.endswith(".pyc")

def snapshot(root: Path):
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not excluded(os.path.relpath(os.path.join(dirpath, d), root) + "/")]
        for d in dirnames:
            rel = (Path(dirpath) / d).relative_to(root).as_posix()
            if not os.path.islink(Path(dirpath) / d):
                out[rel] = ("dir", oct(os.lstat(Path(dirpath) / d).st_mode))
        for name in filenames + [d for d in dirnames if os.path.islink(os.path.join(dirpath, d))]:
            p = Path(dirpath) / name
            rel = p.relative_to(root).as_posix()
            if excluded(rel): continue
            if p.is_symlink():
                out[rel] = ("link", os.readlink(p))
            elif p.is_file():
                h = hashlib.sha256()
                with p.open("rb") as f:
                    for chunk in iter(lambda: f.read(1 << 20), b""): h.update(chunk)
                out[rel] = ("file", h.hexdigest(), p.stat().st_size)
            elif p.is_dir():
                out[rel] = ("dir", oct(p.stat().st_mode))
    return out

def parse_status(path: Path):
    text = path.read_text(errors="replace")
    stanzas, cur = [], []
    for line in text.splitlines():
        if line.strip():
            cur.append(line)
        elif cur:
            stanzas.append(cur); cur = []
    if cur: stanzas.append(cur)
    return stanzas

def stanza_key(lines):
    pkg = arch = ""
    for ln in lines:
        if ln.startswith("Package: "): pkg = ln[9:].strip()
        elif ln.startswith("Architecture: "): arch = ln[14:].strip()
    return (pkg, arch)

def merge_status(layer_status, fox_status, stock_merged_status, out):
    stock_merged = {stanza_key(s): "\n".join(s) for s in parse_status(stock_merged_status)}
    fox = parse_status(fox_status)
    delta = {}
    for s in fox:
        k = stanza_key(s)
        if stock_merged.get(k) != "\n".join(s):
            delta[k] = s
    layer = parse_status(layer_status)
    seen, result = set(), []
    for s in layer:
        k = stanza_key(s)
        if k in delta:
            result.append(delta.pop(k)); seen.add(k)
        else:
            result.append(s); seen.add(k)
    for k, s in delta.items():
        result.append(s)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n\n".join("\n".join(s) for s in result) + "\n")

def manifest(status_path, out):
    lines = []
    for s in parse_status(status_path):
        fields = {}
        for ln in s:
            if ": " in ln and not ln.startswith(" "):
                k, v = ln.split(": ", 1); fields[k] = v
        if fields.get("Status", "").startswith("install ok installed"):
            lines.append(f"{fields['Package']}\t{fields['Version']}")
    out.write_text("\n".join(sorted(lines)) + "\n")

def dedup_size(root: Path):
    seen, total = set(), 0
    for dirpath, _, filenames in os.walk(root):
        for name in filenames:
            p = Path(dirpath) / name
            st = p.lstat()
            if not p.is_file() or p.is_symlink(): continue
            key = (st.st_dev, st.st_ino)
            if key in seen: continue
            seen.add(key); total += st.st_size
    return total

def _remove_any(p: Path):
    if not os.path.lexists(p): return
    if p.is_dir() and not p.is_symlink(): shutil.rmtree(p)
    else: p.unlink()

def _copy_attrs(s: Path, d: Path):
    st = s.lstat()
    try: os.chown(d, st.st_uid, st.st_gid, follow_symlinks=False)
    except Exception: pass
    try: os.chmod(d, stat.S_IMODE(st.st_mode), follow_symlinks=False)
    except Exception: pass
    try:
        for name in os.listxattr(s, follow_symlinks=False):
            try: os.setxattr(d, name, os.getxattr(s, name, follow_symlinks=False), follow_symlinks=False)
            except Exception: pass
    except Exception: pass
    try: os.utime(d, ns=(st.st_atime_ns, st.st_mtime_ns), follow_symlinks=False)
    except Exception: pass

def apply_layer(src, dst):
    """Overlay-apply SRC tree onto DST tree (layer stacking semantics):
    type conflicts (dir vs file/symlink) replace the destination entry,
    hardlinks/devices/fifos/xattrs/ownership are preserved."""
    src, dst = Path(src), Path(dst)
    dst.mkdir(parents=True, exist_ok=True)
    inode_map = {}
    for dirpath, dirnames, filenames in os.walk(src):
        rel_dir = Path(dirpath).relative_to(src)
        for name in list(dirnames) + filenames:
            s = Path(dirpath) / name; d = dst / rel_dir / name; st = s.lstat()
            if os.path.islink(s):
                _remove_any(d); os.symlink(os.readlink(s), d)
            elif stat.S_ISDIR(st.st_mode):
                if os.path.lexists(d) and (d.is_symlink() or not d.is_dir()): _remove_any(d)
                d.mkdir(exist_ok=True); _copy_attrs(s, d)
            elif stat.S_ISREG(st.st_mode):
                key = (st.st_dev, st.st_ino)
                if st.st_nlink > 1 and key in inode_map:
                    _remove_any(d); os.link(inode_map[key], d)
                else:
                    _remove_any(d); shutil.copyfile(s, d); _copy_attrs(s, d)
                    if st.st_nlink > 1: inode_map[key] = d
            elif stat.S_ISFIFO(st.st_mode):
                _remove_any(d); os.mkfifo(d, stat.S_IMODE(st.st_mode)); _copy_attrs(s, d)
            elif stat.S_ISCHR(st.st_mode) or stat.S_ISBLK(st.st_mode):
                _remove_any(d); os.mknod(d, st.st_mode, st.st_rdev); _copy_attrs(s, d)
    _copy_attrs(src, dst)

def main():
    cmd = sys.argv[1]
    if cmd == "delta-list":
        stock, fox = snapshot(Path(sys.argv[2])), snapshot(Path(sys.argv[3]))
        changed = sorted(r for r in fox if fox[r] != stock.get(r))
        Path(sys.argv[4]).write_text("\n".join(changed) + ("\n" if changed else ""))
        deleted = sorted(r for r in stock if r not in fox)
        if len(sys.argv) > 5:
            Path(sys.argv[5]).write_text("\n".join(deleted) + ("\n" if deleted else ""))
        print(f"delta: {len(changed)} changed/new, {len(deleted)} deleted (see deletions file)")
    elif cmd == "merge-status":
        merge_status(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]), Path(sys.argv[5]))
        print("merged status ->", sys.argv[5])
    elif cmd == "manifest":
        manifest(Path(sys.argv[2]), Path(sys.argv[3])); print("manifest ->", sys.argv[3])
    elif cmd == "dedup-size":
        print(dedup_size(Path(sys.argv[2])))
    elif cmd == "apply-layer":
        apply_layer(Path(sys.argv[2]), Path(sys.argv[3])); print("applied", sys.argv[2], "->", sys.argv[3])
    elif cmd == "filter-existing":
        # filter-existing LIST ROOT OUTFILE: keep list entries that exist under ROOT
        root = Path(sys.argv[3]); lines = Path(sys.argv[2]).read_text().splitlines()
        kept = [ln for ln in lines if ln and os.path.lexists(root / ln)]
        Path(sys.argv[4]).write_text("\n".join(kept) + ("\n" if kept else ""))
        print(f"filter-existing: kept {len(kept)}/{len(lines)}")
    else:
        sys.exit(f"unknown subcommand {cmd}")

if __name__ == "__main__":
    main()
