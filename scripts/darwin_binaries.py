"""Keep macOS Mach-O binaries out of the Linux extension-host tree.

Extensions run in Linux ARM64 Node.js under iSH, so a Mach-O file in Exthost can never load.
Some upstream extension builds still copy host-platform binaries (microsoft-authentication's
esbuild recipe copies the macOS MSAL broker when it runs on a Mac). Sideloading tools re-sign
every Mach-O file they find in an IPA, which changes its bytes. CodiPad verifies Exthost
against the SHA-256 inventory in BuildReceipt.json before publishing it, so one re-signed
dylib makes the whole extension host, terminal, and built-in extension catalog unavailable.

Usage: darwin_binaries.py check <directory>
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

THIN_MAGICS = {bytes.fromhex(magic) for magic in ("feedface", "cefaedfe", "feedfacf", "cffaedfe")}
FAT_MAGICS = {bytes.fromhex(magic) for magic in ("cafebabe", "cafebabf")}
# x86, x86_64, arm, arm64, arm64_32, ppc, ppc64. Java class files share the fat magic, but
# their next word is a class-file version (45 or higher), never a small count plus a CPU type.
FAT_CPU_TYPES = {7, 0x01000007, 12, 0x0100000C, 0x0200000C, 18, 0x01000012}


def is_macho(path: Path) -> bool:
    with path.open("rb") as handle:
        header = handle.read(12)
    if header[:4] in THIN_MAGICS:
        return True
    if header[:4] in FAT_MAGICS and len(header) == 12:
        count = int.from_bytes(header[4:8], "big")
        cpu = int.from_bytes(header[8:12], "big")
        return 1 <= count <= 32 and cpu in FAT_CPU_TYPES
    return False


def find(root: Path) -> list[str]:
    found = []
    for directory, subdirectories, names in os.walk(root):
        subdirectories.sort()
        for name in sorted(names):
            path = Path(directory) / name
            if not path.is_symlink() and path.is_file() and is_macho(path):
                found.append(path.relative_to(root).as_posix())
    return found


def strip(root: Path) -> list[str]:
    """Delete Mach-O files under root and drop them from the generated manifests."""
    removed = find(root)
    for relative in removed:
        (root / relative).unlink()
    dropped = set(removed)
    modes = root / "executable-modes.json"
    if dropped and modes.is_file():
        data = json.loads(modes.read_text())
        data["entries"] = [row for row in data["entries"] if row["path"] not in dropped]
        modes.write_text(json.dumps(data, indent=2) + "\n")
    inventory = root / "extension-inventory.json"
    if inventory.is_file():
        data = json.loads(inventory.read_text())
        data["strippedDarwinBinaries"] = removed
        inventory.write_text(json.dumps(data, indent=2) + "\n")
    return removed


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] != "check":
        print(__doc__.strip().splitlines()[-1], file=sys.stderr)
        return 2
    root = Path(argv[2])
    if not root.is_dir():
        print(f"error: {root} is not a directory", file=sys.stderr)
        return 2
    found = find(root)
    for relative in found:
        print(f"Mach-O binary in a receipt-verified tree: {relative}", file=sys.stderr)
    if found:
        print("error: sideload re-signing would change these files and fail the SHA-256 check", file=sys.stderr)
        return 1
    print(f"No Mach-O binaries under {root}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
