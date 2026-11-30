#!/usr/bin/env bash
# Build EPA's AERMOD (v26135), AERMET (v24142) and AERMAP (v24142) from public GitHub mirrors.
#
#   bash tools/build_aermod.sh            # → tools/aermod/bin/{aermod,aermet,aermap}
#
# The EPA SCRAM site is not reachable from the build environment, so the Fortran sources come from
# mirrors pinned by commit. Every source file's git blob id must equal the one recorded in
# tools/aermod_sources.json, which was cross-checked against independent mirrors (see that file).
# Requires git and gfortran. Nothing here downloads binaries.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$ROOT/tools/aermod/src"
BIN="$ROOT/tools/aermod/bin"
MAN="$ROOT/tools/aermod_sources.json"
mkdir -p "$WORK" "$BIN"

fetch() {  # repo commit subdir dest
  local repo="$1" commit="$2" sub="$3" dest="$4"
  if [ ! -d "$dest/.git" ]; then
    git clone -q --filter=blob:none --no-checkout "https://github.com/$repo.git" "$dest"
  fi
  (cd "$dest" && git -c advice.detachedHead=false checkout -q "$commit" -- "$sub")
}

verify() {  # program
  python3 - "$MAN" "$1" "$WORK" <<'PY'
import json, subprocess, sys
from pathlib import Path
man, prog, work = json.load(open(sys.argv[1])), sys.argv[2], Path(sys.argv[3])
p = man[prog]
root = work / prog / p["subdir"]
bad = []
for name, blob in p["blobs"].items():
    got = subprocess.run(["git", "hash-object", str(root / name)], capture_output=True, text=True, check=True).stdout.strip()
    if got != blob:
        bad.append((name, got, blob))
if bad:
    sys.exit(f"{prog}: {len(bad)} source files differ from the manifest: {bad[:3]}")
print(f"{prog}: {len(p['blobs'])} source files verified")
PY
}

build() {  # program flags files...
  local prog="$1" flags="$2"; shift 2
  local dir; dir="$WORK/$prog/$(python3 -c "import json;print(json.load(open('$MAN'))['$prog']['subdir'])")"
  local tmp; tmp="$(mktemp -d)"
  cp "$dir"/*.f* "$tmp"/
  (cd "$tmp" && for f in "$@"; do gfortran -c $flags "$f"; done && gfortran -O2 -o "$BIN/$prog" ./*.o)
  rm -rf "$tmp"
  echo "built $BIN/$prog"
}

for prog in aermod aermet aermap; do
  read -r repo commit sub < <(python3 -c "import json;p=json.load(open('$MAN'))['$prog'];print(p['repo'],p['commit'],p['subdir'])")
  fetch "$repo" "$commit" "$sub" "$WORK/$prog"
  verify "$prog"
done

FIX="-O2 -fno-range-check -w"
build aermod "$FIX" modules.f grsm.f aermod.f setup.f coset.f soset.f reset.f meset.f ouset.f inpsum.f metext.f \
  iblval.f siggrid.f tempgrid.f windgrid.f calc1.f calc2.f prise.f arise.f prime.f sigmas.f pitarea.f uninam.f \
  output.f evset.f evcalc.f evoutput.f rline.f bline.f
build aermet "-O2 -w -std=f2008 -ffree-form" mod_file_units.f90 mod_main1.f90 mod_upperair.f90 mod_surface.f90 \
  mod_onsite.f90 mod_pbl.f90 mod_read_input.f90 mod_reports.f90 mod_misc.f90 aermet.f90
build aermap "$FIX" mod_main1.f mod_tifftags.f aermap.f sub_calchc.f sub_chkadj.f sub_chkext.f sub_demchk.f \
  sub_nedchk.f sub_cnrcnv.f sub_demrec.f sub_demsrc.f sub_domcnv.f sub_initer_dem.f sub_initer_ned.f sub_nadcon.f \
  sub_reccnv.f sub_recelv.f sub_srccnv.f sub_srcelv.f sub_utmgeo.f sub_read_tifftags.f
