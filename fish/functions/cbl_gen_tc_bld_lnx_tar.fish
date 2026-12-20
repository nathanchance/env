#!/usr/bin/env fish
# SPDX-License-Identifier: MIT
# Copyright (C) 2026 Nathan Chancellor

function cbl_gen_tc_bld_lnx_tar -d "Generate Linux tarball for $CBL_TC_BLD from local sources"
    if not test -d $CBL_TC_BLD
        __print_error "$CBL_TC_BLD not cloned?"
        return 1
    end

    string match -grq "(?<prefix>linux-(?<ver>\d+.\d+(?:-rc\d+)?))'" <$CBL_TC_BLD/build-llvm.py

    set dst $CBL_TC_BLD/src/$prefix.tar.gz
    if test -e $dst
        __print_warning (path basename $dst)" already generated, skipping"
        return 0
    end

    cbl_upd_src c m
    git -C $CBL_TC_BLD cl src 2>/dev/null

    set fish_trace 1
    git -C $CBL_SRC_C/linux archive -o $dst --prefix=$prefix/ v$ver
end
