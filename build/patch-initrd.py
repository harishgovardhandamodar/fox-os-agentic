#!/usr/bin/env python3
"""Replace file members inside a (possibly compressed) newc cpio initrd.

Usage: patch-initrd.py IN OUT suffix=replacement [suffix=replacement ...]
Suffixes match member names (with or without a leading ./), e.g.
  usr/share/pixmaps/ubuntu-logo-text-dark.png=/path/to/evil.png
All other members are copied byte-for-byte. Outer compression
(gzip/xz/zstd/none, detected by magic) is preserved.
"""
import subprocess, sys
from pathlib import Path

def decompress(data):
    if data[:3] == b"\x1f\x8b\x08": return subprocess.run(["gzip", "-dc"], input=data, capture_output=True, check=True).stdout, "gzip"
    if data[:6] == b"\xfd7zXZ\x00": return subprocess.run(["xz", "-dc"], input=data, capture_output=True, check=True).stdout, "xz"
    if data[:4] == b"\x28\xb5\x2f\xfd": return subprocess.run(["zstd", "-dc"], input=data, capture_output=True, check=True).stdout, "zstd"
    return data, "none"

def recompress(data, kind):
    if kind == "gzip": return subprocess.run(["gzip", "-9"], input=data, capture_output=True, check=True).stdout
    if kind == "xz": return subprocess.run(["xz", "-6"], input=data, capture_output=True, check=True).stdout
    if kind == "zstd": return subprocess.run(["zstd", "-q", "-19"], input=data, capture_output=True, check=True).stdout
    return data

def pad4(n): return (4 - n % 4) % 4

def _patch_cpio_stream(data, replacements, hit):
    """Patch one uncompressed cpio stream that may contain several
    concatenated newc archives (microcode/firmware segments)."""
    out = bytearray(); pos = 0
    while pos + 110 <= len(data) and data[pos:pos+6] == b"070701":
        hdr = data[pos:pos+110]
        f = [hdr[6+i*8:14+i*8].decode() for i in range(13)]
        namesize = int(f[11], 16); filesize = int(f[6], 16)
        name = data[pos+110:pos+110+namesize-1].decode(errors="replace")
        body_start = pos + 110 + namesize + pad4(110 + namesize)
        seg_end = body_start + filesize + pad4(filesize)
        norm = name[2:] if name.startswith("./") else name
        key = next((k for k in replacements if norm.endswith(k)), None)
        if key:
            new = Path(replacements[key]).read_bytes()
            f[6] = f"{len(new):08x}"
            out += hdr[:6] + "".join(f).encode()[:104]
            out += data[pos+110:pos+110+namesize] + b"\0" * pad4(110 + namesize)
            out += new + b"\0" * pad4(len(new))
            hit.add(key)
        else:
            out += data[pos:seg_end]
        pos = seg_end
    return bytes(out), pos

def _process(data, replacements, hit):
    out = bytearray(); pos = 0
    while pos < len(data):
        if data[pos:pos+6] == b"070701":
            patched, consumed = _patch_cpio_stream(data[pos:], replacements, hit)
            out += patched; pos += consumed; continue
        if data[pos] == 0:  # inter-segment padding
            out += b"\0"; pos += 1; continue
        # compressed segment (the main archive is last in Ubuntu's layout)
        inner, kind = decompress(data[pos:])
        if kind == "none":
            raise SystemExit(f"unrecognized initrd segment at offset {pos}: {data[pos:pos+8]!r}")
        out += recompress(_process(inner, replacements, hit), kind)
        pos = len(data)
    return bytes(out)

def patch_stream(data, replacements, allow_missing=False):
    """Walk a segmented initramfs stream: uncompressed newc segments and
    compressed segments (gzip/xz/zstd), replacing matching members and
    copying everything else byte-for-byte."""
    hit = set()
    out = _process(data, replacements, hit)
    missing = set(replacements) - hit
    if missing and not allow_missing: raise SystemExit(f"initrd members not found: {sorted(missing)}")
    if missing: print(f"WARN: members not present (allowed): {sorted(missing)}", file=sys.stderr)
    return out

def main():
    if len(sys.argv) < 5: raise SystemExit(__doc__)
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    replacements = {}; allow_missing = False
    for arg in sys.argv[3:]:
        if arg == "--allow-missing": allow_missing = True; continue
        k, _, v = arg.partition("="); replacements[k] = v
    raw, kind = decompress(src.read_bytes())
    patched = patch_stream(raw, replacements, allow_missing=allow_missing)
    dst.write_bytes(recompress(patched, kind))
    print(f"patched {len(replacements)} members (outer compression: {kind})")

if __name__ == "__main__":
    main()
