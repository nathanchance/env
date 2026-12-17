#!/usr/bin/env fish
# SPDX-License-Identifier: MIT
# Copyright (C) 2025 Nathan Chancellor

function cbl_bld_tot_gcc -d "Build tip of tree GCC (often for comparison against clang)"
    if not set -q gcc_src
        set gcc_src $CBL_SRC_C/gcc
    end
    if not test -d $gcc_src
        git clone https://git.gcc.coretoolchain.dev/gcc $gcc_src
        or return
    end

    set binutils_src $CBL_SRC_C/binutils
    if not test -d $binutils_src
        __clone_repo_from_bundle (path basename $binutils_src) $binutils_src
        or return
    end
    begin
        python3 -c (string match -er '^LATEST_BINUTILS_RELEASE =' <$CBL_GIT/tc-build/build-binutils.py)"; print('binutils-' + '_'.join(str(x) for x in LATEST_BINUTILS_RELEASE if x))" | read binutils_tag
        and git -C $binutils_src remote update -p
        and git -C $binutils_src switch -d $binutils_tag
    end
    or return

    set date_time (date +%F_%H-%M-%S)
    set gcc_base_ver (cat $gcc_src/gcc/BASE-VER)
    set gcc_hash (git -C $gcc_src sha)
    set prefix $CBL_TC_GCC_STORE/$gcc_base_ver-$date_time-$gcc_hash

    set make_flags -j(nproc)

    set buildall $CODEBERG_FOLDER/buildall
    if not test -d $buildall
        git clone https://codeberg.org/nathanchance/buildall $buildall
        or return
    end

    pushd $buildall
    or return

    git cl

    make $make_flags
    or return

    for target in (PYTHONPATH=$PY_S uv run --with requests python3 -c "from korg_tc import GCCManager; print('\n'.join(item for item in sorted(target for target in GCCManager.TARGETS if target not in ('arm64', 'loongarch', 'riscv'))))")
        set -l extra_conf
        switch $target
            case s390
                set target s390x
            case x86_64
                set extra_conf EXTRA_GCC_CONF=--disable-multilib
        end

        begin
            echo "BINUTILS_SRC=$binutils_src
CHECKING=release
ECHO=/bin/echo
EXTRA_BINUTILS_CONF=--disable-gprofng"
            if test -n "$extra_conf"
                echo $extra_conf
            end
            echo "GCC_SRC=$gcc_src
MAKEOPTS=$make_flags
PREFIX=$prefix"
        end >config
        cat config

        ./build --toolchain $target
        or return
    end
end
