#!/usr/bin/env bash
set -euo pipefail
project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
d=$(mktemp -d)
trap 'rm -rf -- "$d"' EXIT
"${IVERILOG:-iverilog}" -g2012 -Wall -s tb -o "$d/rtl.vvp" \
  "$project/src/project.v" "$project/test/tb_protocol_v0.sv"
"${VVP:-vvp}" "$d/rtl.vvp"
