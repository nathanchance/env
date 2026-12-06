#!/usr/bin/env python3

import functools
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import rpm  # ty:ignore[import-not-found]

DEBUG = os.environ.get('DEBUG_RPMCACHE')
RETAIN_NUM = 2
MIL = 1000000
BIL = 1000000000


@dataclass
class Rpm:
    path: Path
    hdr: rpm.hdr


def debug(str_to_print: str) -> None:
    if DEBUG:
        print(str_to_print)


def rpmvercmp(a: Rpm, b: Rpm) -> int:
    return rpm.versionCompare(a.hdr, b.hdr)


def main():
    pkg_dir = Path(sys.argv[1])
    if len(pkg_files := list(pkg_dir.glob('*.rpm'))) == 0:
        debug(f"[-] No .rpm files in {pkg_dir}")
        return

    ts = rpm.ts()

    debug('[+] Ensuring that all Fedora GPG keys are imported')
    keyring = rpm.keyring()
    for gpg_key_file in Path('/usr/share/pki/rpm-gpg').glob('RPM-GPG-KEY-*'):
        pubkey = rpm.pubkey(gpg_key_file.read_bytes())
        keyring.addKey(pubkey)
    ts.setKeyring(keyring)

    debug('[+] Generating package database')
    pkg_db: dict[str, list[Rpm]] = {}
    for pkg_file in pkg_files:
        fd = rpm.fd(str(pkg_file), 'r')
        hdr = ts.hdrFromFdno(fd)
        if (pkg_name := hdr.name) in pkg_db:
            pkg_db[pkg_name].append(Rpm(path=pkg_file, hdr=hdr))
        else:
            pkg_db[pkg_name] = [Rpm(path=pkg_file, hdr=hdr)]

    saved = 0
    for cached_pkgs in pkg_db.values():
        if len(cached_pkgs) > RETAIN_NUM:
            sorted_cached_pkgs = sorted(
                cached_pkgs, key=functools.cmp_to_key(rpmvercmp), reverse=True
            )
            for cached_pkg in sorted_cached_pkgs[RETAIN_NUM:]:
                saved += cached_pkg.path.stat().st_size
                print(f"[+] removing {cached_pkg.path.name}")
                cached_pkg.path.unlink()

    if saved > 0:
        size_str = f"{saved / MIL:.2f} MB" if saved < BIL else f"{saved / BIL:.2f} GB"
        print(f"[+] cleaned {size_str} of space")


if __name__ == '__main__':
    main()
