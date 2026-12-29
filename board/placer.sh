#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# builds nextpnr of openxc7's package from 2026-12-27 again, with one open change of theirs on top, which keeps more
# hold time between clock regions, see https://github.com/openXC7/nextpnr/pull/336
# usage placer.sh folder_of_openxc7, needs git, cmake, eigen and boost
set -e
at=$1
package=fbefa69ef5073a5d6bbb72d16bdd25b6a95a7a17
before=431d1b4b37f8b6509fb58dd6fd506ec82e25310a
after=1eb7fd8a7fac865619d301c9d904b48f138ce717

cd "$(mktemp -d)"
git init -q
git fetch -q --depth 1 https://github.com/openXC7/nextpnr $package $before $after
git checkout -q $package
git diff $before $after -- himbaechel/uarch/xilinx > change.diff
git apply --3way change.diff
cmake -S . -B out -DARCH=himbaechel -DHIMBAECHEL_UARCH=xilinx -DHIMBAECHEL_XILINX_DEVICES= -DBUILD_PYTHON=OFF \
  -DUSE_IPO=OFF -DHIMBAECHEL_PRJXRAY_DB="$at/share/nextpnr/external/prjxray-db" > log 2>&1 || { tail -40 log; exit 1; }
cmake --build out -j "$(nproc)" --target nextpnr-himbaechel > log 2>&1 || { grep -A 5 "error" log | head -60; exit 1; }
rm "$at/bin/nextpnr-xilinx"
install -s out/nextpnr-himbaechel "$at/bin/nextpnr-xilinx"
"$at/bin/nextpnr-xilinx" --version
