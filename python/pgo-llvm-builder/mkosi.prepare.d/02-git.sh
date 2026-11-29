#!/bin/sh
# Description: Install git from backports to support negative refspecs

set -ex

if [ "$1" != "final" ]; then
    exit 0
fi

apt install -t buster-backports -y git
