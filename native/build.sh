#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/wlrctl
for xml in native/wlrctl/protocol/*.xml; do
    name=$(basename "$xml" .xml)
    wayland-scanner client-header "$xml" "build/wlrctl/$name-client-protocol.h"
    wayland-scanner private-code "$xml" "build/wlrctl/$name-protocol.c"
done
gcc -std=gnu11 -DWLRCTL_VERSION='"0.2.2"' -DMEMFD_CREATE -I native/wlrctl/include -I build/wlrctl native/wlrctl/*.c build/wlrctl/*-protocol.c -o build/wlrctl/wlrctl $(pkg-config --cflags --libs wayland-client xkbcommon)
if protocols=$(pkg-config --variable=pkgdatadir wayland-protocols) &&
   [[ -f "$protocols/staging/ext-foreign-toplevel-list/ext-foreign-toplevel-list-v1.xml" ]]; then
    mkdir -p build/observation
    xml="$protocols/staging/ext-foreign-toplevel-list/ext-foreign-toplevel-list-v1.xml"
    wayland-scanner client-header "$xml" build/observation/ext-foreign-toplevel-list-v1.h
    wayland-scanner private-code "$xml" build/observation/ext-foreign-toplevel-list-v1.c
    gcc -std=gnu11 -Wall -Wextra -I build/observation native/observation/toplevel.c build/observation/ext-foreign-toplevel-list-v1.c -o build/observation/toplevel $(pkg-config --cflags --libs wayland-client)
fi
