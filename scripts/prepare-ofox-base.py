#!/usr/bin/env python3
"""Prepare an LZ4-newc ramdisk from the known-good OrangeFox recovery image
for Skyward: trim TWRP UI resources, remove conflicting command binaries and
disable OrangeFox's own KeyMint/vendorfix startup so Skyward brings up the
installed system's services itself.

Usage: prepare-ofox-base.py <orangefox.img> <out-ramdisk.lz4>
"""
import os
import struct
import subprocess
import sys
import tempfile

PAGE = 4096


def align(n):
    return (n + PAGE - 1) // PAGE * PAGE


def lz4_decompress(data, out_path):
    p = subprocess.run(["lz4", "-d", "-c"], input=data, stdout=subprocess.PIPE, check=True)
    with open(out_path, "wb") as f:
        f.write(p.stdout)


def lz4_compress(data, out_path):
    with tempfile.NamedTemporaryFile() as tmp:
        tmp.write(data)
        tmp.flush()
        subprocess.run(["lz4", "-l", "-12", "-f", "-q", tmp.name, out_path], check=True)


def parse_cpio(data):
    entries = []
    pos = 0
    magic = b"070701"
    while True:
        if data[pos:pos + 6] != magic:
            raise SystemExit(f"bad cpio magic at {pos}: {data[pos:pos+6]!r}")
        hdr = data[pos:pos + 110]
        fields = [int(hdr[6 + i * 8:6 + (i + 1) * 8], 16) for i in range(13)]
        ino, mode, uid, gid, nlink, mtime, filesize, devmajor, devminor, rdevmajor, rdevminor, namesize, check = fields
        pos += 110
        name = data[pos:pos + namesize - 1].decode("utf-8", "surrogateescape")
        pos += namesize
        pos = (pos + 3) & ~3
        body = data[pos:pos + filesize]
        pos += filesize
        pos = (pos + 3) & ~3
        if name == "TRAILER!!!":
            break
        entries.append({
            "name": name, "mode": mode, "uid": uid, "gid": gid, "nlink": nlink,
            "mtime": mtime, "devmajor": devmajor, "devminor": devminor,
            "rdevmajor": rdevmajor, "rdevminor": rdevminor, "data": body,
        })
    return entries


def encode_cpio(entries):
    out = bytearray()
    ino = 1
    for e in entries:
        name = e["name"].encode("utf-8", "surrogateescape")
        hdr = b"070701" + b"".join(
            f"{v:08x}".encode() for v in (
                ino, e["mode"], e["uid"], e["gid"], e["nlink"], e["mtime"],
                len(e["data"]), e["devmajor"], e["devminor"], e["rdevmajor"],
                e["rdevminor"], len(name) + 1, 0,
            )
        )
        out += hdr + name + b"\0"
        out += b"\0" * ((-len(out)) & 3)
        out += e["data"]
        out += b"\0" * ((-len(out)) & 3)
        ino += 1
    name = b"TRAILER!!!"
    hdr = b"070701" + b"".join(f"{v:08x}".encode() for v in (0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name) + 1, 0))
    out += hdr + name + b"\0"
    out += b"\0" * ((-len(out)) & 3)
    return bytes(out)


def patch_text(entries, name, fn):
    for e in entries:
        if e["name"] == name:
            if e["mode"] & 0o170000 != 0o100000:
                raise SystemExit(f"{name} is not a regular file")
            old = e["data"].decode("utf-8")
            new = fn(old)
            if new == old:
                raise SystemExit(f"no change made to {name}")
            e["data"] = new.encode("utf-8")
            return
    raise SystemExit(f"{name} not in ramdisk")


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    image_path, out_path = sys.argv[1], sys.argv[2]
    with open(image_path, "rb") as f:
        img = f.read()
    if img[:8] != b"ANDROID!":
        raise SystemExit(f"{image_path}: not an Android boot image")
    kernel_size, ramdisk_size = struct.unpack_from("<II", img, 8)
    version = struct.unpack_from("<I", img, 40)[0]
    if version != 4:
        raise SystemExit(f"{image_path}: expected boot header v4, got {version}")
    ramdisk_off = PAGE + align(kernel_size)
    compressed = img[ramdisk_off:ramdisk_off + ramdisk_size]
    if compressed[:4] != b"\x02\x21\x4c\x18":
        raise SystemExit(f"{image_path}: ramdisk is not LZ4 legacy")
    with tempfile.TemporaryDirectory(prefix="ofox-ramdisk-") as tmp:
        cpio_path = os.path.join(tmp, "ramdisk.cpio")
        lz4_decompress(compressed, cpio_path)
        with open(cpio_path, "rb") as f:
            raw_cpio = f.read()
        entries = parse_cpio(raw_cpio)
        print(f"OrangeFox ramdisk: {len(entries)} entries, {len(raw_cpio)} cpio bytes")

    def drop(pred, why):
        before = len(entries)
        kept = [e for e in entries if not pred(e["name"])]
        removed = before - len(kept)
        if removed == 0:
            raise SystemExit(f"expected to remove {why}, removed none")
        entries[:] = kept
        print(f"removed {removed} entries: {why}")

    # TWRP UI resources are unused by Skyward; they also buy room for the
    # larger Skyward binary without exceeding the bootloader ramdisk limit.
    drop(lambda n: n == "twres" or n.startswith("twres/"), "TWRP twres UI resources")
    drop(lambda n: n == "FFiles" or n.startswith("FFiles/"), "OrangeFox FFiles scripts")
    drop(lambda n: n == "res" or n.startswith("res/"), "TWRP res images")
    # TWRP-only programs/libraries and the old KeyMint/keystore2 stack from the
    # old OTA. Skyward replaces the recovery binary and starts the installed
    # system's own key services after mounting super.
    drop(lambda n: n in (
        "system/bin/keystore2", "system/bin/twrp", "system/bin/fox",
        "sbin/magiskboot", "system/lib64/libaosprecovery.so",
        "system/lib64/libminuitwrp.so",
        "system/bin/avbctl", "system/bin/resetprop", "system/bin/unzip",
    ), "TWRP-only tools and command binaries replaced by Skyward links")
    drop(lambda n: n == "vendor/bin" or n.startswith("vendor/bin/"), "old ramdisk KeyMint/TEE binaries")
    drop(lambda n: n == "vendor/lib64" or n.startswith("vendor/lib64/"), "old ramdisk vendor library overrides")

    # Do not race Skyward's own discovery/startup of the installed system's
    # KeyMint/Gatekeeper/qseecomd chain with OrangeFox's old ramdisk copies.
    def patch_qcom(s):
        changes = [
            ("    start vendor.qseecomd\n", "    # start vendor.qseecomd  # Skyward starts the installed system's services\n"),
            ("    setprop odm.recovery.start_qsee true\n", "    # setprop odm.recovery.start_qsee true  # handled by Skyward\n"),
            ("    setprop odm.recovery.start_svice true\n", "    # setprop odm.recovery.start_svice true  # handled by Skyward\n"),
        ]
        for old, new in changes:
            if old not in s:
                raise SystemExit(f"init.recovery.qcom.rc: missing expected line {old!r}")
            s = s.replace(old, new)
        return s

    patch_text(entries, "init.recovery.qcom.rc", patch_qcom)

    def patch_honor(s):
        changes = [
            # Keep the original exported trigger name (the block is never
            # triggered without vendorfix); just do not start vendorfix.
            ("    start vendorfix\n", "    # start vendorfix  # Skyward handles key services\n"),
        ]
        for old, new in changes:
            if old not in s:
                raise SystemExit(f"init.recovery.honor.rc: missing expected line {old!r}")
            s = s.replace(old, new)
        return s

    patch_text(entries, "vendor/etc/init/init.recovery.honor.rc", patch_honor)

    cpio = encode_cpio(entries)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    lz4_compress(cpio, out_path)
    print(f"wrote {out_path}: {len(entries)} entries, cpio {len(cpio)} bytes, lz4 {os.path.getsize(out_path)} bytes")


if __name__ == "__main__":
    main()
