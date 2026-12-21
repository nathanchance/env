#!/usr/bin/env fish
# SPDX-License-Identifier: MIT
# Copyright (C) 2026 Nathan Chancellor

function cbl_qualify_tc_bld_uprev -d "Lightly qualify updates to tc-build's PGO kernel and known good revision"
    if not set -q tc_bld
        set -x tc_bld $CBL_GIT/tc-build
    end
    if not set -q lnx_ver
        set lnx_ver $CBL_STABLE_VERSIONS[1]
    end

    cbl_clone_repo $tc_bld
    or return

    git -C $tc_bld urh
    or return

    git -C $tc_bld pll --no-{edit,ff} github $lnx_ver-kgr-uprev
    or return

    set lnx_tar_prefix linux-$lnx_ver
    set lnx_tar $tc_bld/src/$lnx_tar_prefix.tar.xz
    if not test -e $lnx_tar
        cbl_upd_src c m
        or return

        git -C $tc_bld cl src 2>/dev/null

        set -lx fish_trace 1
        git -C $CBL_SRC_C/linux archive -o $lnx_tar --prefix=$lnx_tar_prefix/ v$lnx_ver
    end

    cbl_bld_llvm_korg $argv -v kgr
end
