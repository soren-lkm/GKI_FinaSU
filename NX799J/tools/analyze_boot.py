#!/usr/bin/env python3
"""Analyze the boot.img of the NX799J ColorOS 17 port and extract the embedded GKI kernel config.

Usage:
    python analyze_boot.py <boot.img> <outdir>

The script is read-only with respect to the input boot image.
"""
import gzip
import hashlib
import json
import os
import re
import struct
import sys

PAGE = 4096


def align(v, p=PAGE):
    return (v + p - 1) // p * p


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_boot(data: bytes) -> dict:
    if data[:8] != b"ANDROID!":
        raise SystemExit("not an Android boot image (bad magic)")
    kernel_size, ramdisk_size, os_version, header_size = struct.unpack_from("<IIII", data, 8)
    header_version = struct.unpack_from("<I", data, 40)[0]
    cmdline = data[44:1580].split(b"\0", 1)[0].decode("utf-8", "replace")
    signature_size = struct.unpack_from("<I", data, 1580)[0] if header_size >= 1584 else None

    kernel_off = PAGE
    kernel = data[kernel_off:kernel_off + kernel_size]
    if len(kernel) != kernel_size:
        raise SystemExit("truncated kernel")

    # v4 boot has no ramdisk in the boot partition on this device (ramdisk lives in init_boot)
    after_kernel = kernel_off + align(kernel_size)
    tail_nonzero = any(data[after_kernel:])

    return {
        "image_size": len(data),
        "image_sha256": sha256(data),
        "magic": data[:8].decode(),
        "header_version": header_version,
        "header_size": header_size,
        "os_version_raw": hex(os_version),
        "os_version_decoded": decode_os_version(os_version),
        "kernel_size": kernel_size,
        "kernel_offset": kernel_off,
        "kernel_sha256": sha256(kernel),
        "ramdisk_size": ramdisk_size,
        "cmdline": cmdline,
        "signature_size": signature_size,
        "data_after_kernel_pages": tail_nonzero,
        "kernel": kernel,
    }


def decode_os_version(v):
    # boot_img_hdr os_version layout: (A<<14) | (B<<7) | C, A/B/C 7-bit
    a = (v >> 14) & 0x7F
    b = (v >> 7) & 0x7F
    c = v & 0x7F
    patch = (v >> 25) & 0x7F if False else None  # patch level is in os_patch_level field, not here
    return f"{a}.{b}.{c}"


def extract_ikconfig(kernel: bytes) -> bytes:
    start = kernel.find(b"IKCFG_ST")
    end = kernel.find(b"IKCFG_ED", start)
    if start < 0 or end < 0:
        raise SystemExit("IKCONFIG blob not found in kernel image")
    blob = kernel[start + 8:end]
    try:
        return gzip.decompress(blob)
    except Exception:
        # some toolchains store raw deflate after gzip header; try gzip with wbits fallback
        import zlib
        return zlib.decompress(blob, 16 + zlib.MAX_WBITS)


def find_linux_banner(kernel: bytes) -> list[str]:
    out = []
    for m in re.finditer(rb"Linux version [^\x00]{10,400}", kernel):
        s = m.group(0).decode("utf-8", "replace")
        out.append(s)
    return out[:5]


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    boot_path, outdir = sys.argv[1], sys.argv[2]
    os.makedirs(outdir, exist_ok=True)
    with open(boot_path, "rb") as f:
        data = f.read()

    info = parse_boot(data)
    kernel = info.pop("kernel")
    ikcfg = extract_ikconfig(kernel)
    banners = find_linux_banner(kernel)

    with open(os.path.join(outdir, "Image"), "wb") as f:
        f.write(kernel)
    cfg_path = os.path.join(outdir, "kernel_config.txt")
    with open(cfg_path, "wb") as f:
        f.write(ikcfg)

    cfg_text = ikcfg.decode("utf-8", "replace")
    lines = cfg_text.splitlines()
    key_prefixes = [
        "CONFIG_LOCALVERSION", "CONFIG_LOCALVERSION_AUTO", "CONFIG_ARM64_4K_PAGES",
        "CONFIG_PREEMPT", "CONFIG_MODULES=", "CONFIG_MODVERSIONS", "CONFIG_MODULE_SIG",
        "CONFIG_LTO", "CONFIG_CFI", "CONFIG_SHADOW_CALL_STACK", "CONFIG_ANDROID_VENDOR_HOOKS",
        "CONFIG_KPROBES", "CONFIG_KALLSYMS", "CONFIG_COMPAT", "CONFIG_IKCONFIG", "CONFIG_KSU",
        "CONFIG_KVM", "CONFIG_ZRAM", "CONFIG_ARM64_VA_BITS", "CONFIG_ARM64_PA_BITS",
        "CONFIG_LSM", "CONFIG_SECURITY_SELINUX", "CONFIG_MODULE_SIG_PROTECT",
        "CONFIG_RANDOMIZE_BASE", "CONFIG_HARDENED_USERCOPY", "CONFIG_BPF_SYSCALL",
    ]
    key_opts = [l for l in lines if any(l.startswith(p) for p in key_prefixes)]

    result = {
        "boot": info,
        "kernel_config": {
            "lines": len(lines),
            "sha256": sha256(ikcfg),
            "path": "kernel_config.txt",
            "key_options": key_opts,
        },
        "linux_banner": banners,
    }
    with open(os.path.join(outdir, "boot_analysis.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
