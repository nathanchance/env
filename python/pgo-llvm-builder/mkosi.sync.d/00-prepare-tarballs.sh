#!/bin/sh
# Description: Download tarballs that will be used during the prepare and build stages

set -eu

cd "$SRCDIR"/pgo-llvm-builder/src

fetch_tarball() {
    name=$1
    url=$2

    tarball="${2##*/}"
    if [ -f "$tarball" ]; then
        echo "[+] $tarball already downloaded"
    else
        echo "[+] Downloading $tarball"
        rm -fr "$name"*.tar.*
        curl -LSso "$tarball" "$url"
    fi

    if [ -z "${no_extract:-}" ]; then
        echo "[+] Cleaning old copy of $name/"
        rm -fr "$name"
        mkdir "$name"

        echo "[+] Extracting $tarball to $name/"
        tar -C "$name" --strip-components=1 -x -f "$PWD/$tarball"
    else
        echo "[-] Extracting $tarball skipped"
    fi
}

cmake_version=4.5.2
case "$ARCHITECTURE" in
    "arm64") arch=aarch64 ;;
    "x86-64") arch=x86_64 ;;
esac
no_extract=1 fetch_tarball cmake https://github.com/Kitware/CMake/releases/download/v"$cmake_version"/cmake-"$cmake_version"-linux-"$arch".tar.gz

fish_version=4.10.0
fetch_tarball fish-shell https://github.com/fish-shell/fish-shell/archive/refs/tags/"$fish_version".tar.gz

fish_cmake_fix_url=https://github.com/fish-shell/fish-shell/commit/95dccbe55eefe73e526563296beded4a8407b8a8.patch
fish_cmake_fix_patch=${fish_cmake_fix_url##*/}
if [ ! -f "$fish_cmake_fix_patch" ]; then
    echo "[+] Downloading $fish_cmake_fix_patch"
    curl -LSso "$fish_cmake_fix_patch" "$fish_cmake_fix_url"
fi
echo "[+] Applying $fish_cmake_fix_patch"
git -C fish-shell apply -v "$PWD/$fish_cmake_fix_patch"

ninja_version=1.13.2
fetch_tarball ninja https://github.com/ninja-build/ninja/archive/refs/tags/v"$ninja_version".tar.gz

zstd_version=1.6.0
fetch_tarball zstd https://github.com/facebook/zstd/releases/download/v"$zstd_version"/zstd-"$zstd_version".tar.gz
