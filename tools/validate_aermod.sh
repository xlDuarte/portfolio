#!/usr/bin/env bash
# Run EPA's own sample case (Martin's Creek 1992-93) through the binaries built by build_aermod.sh
# and compare against EPA's reference outputs (*_ORG.*) shipped with v24142.
#
#   bash tools/validate_aermod.sh
#
# Checks: AERMET .sfc and .pfl identical (header line excepted: it carries the run date), AERMAP
# receptor file identical below its comment header, and every number with five decimals in the
# AERMOD listing identical to the reference listing.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BIN="$ROOT/tools/aermod/bin"
MAN="$ROOT/tools/aermod_sources.json"
read -r repo commit < <(python3 -c "import json;p=json.load(open('$MAN'))['aermet'];print(p['repo'],p['commit'])")
SRC="$ROOT/tools/aermod/src/samplerun"
if [ ! -d "$SRC/.git" ]; then
  git clone -q --filter=blob:none --no-checkout "https://github.com/$repo.git" "$SRC"
fi
(cd "$SRC" && git -c advice.detachedHead=false checkout -q "$commit" -- AERMOD/v24142/SampleRun)
W="$(mktemp -d)"
cp -r "$SRC/AERMOD/v24142/SampleRun/"* "$W/"
cd "$W"
# the sample was written for Windows: CRLF, backslash paths and mixed-case file names
find . -type f \( -name "*.inp" \) -exec sed -i 's/\r$//' {} +
ln -sfn AERMET aermet; ln -sfn AERMAP aermap
(cd AERMET && ln -sf 14737.DAT 14737.dat && ln -sf MCOSPFL.DAT mcospfl.dat \
  && "$BIN/aermet" aermet1.inp >/dev/null && "$BIN/aermet" aermet2.inp >/dev/null)
(cd AERMAP && ln -sf newark-w.dem NEWARK-W.DEM && ln -sf newark-e.dem NEWARK-E.DEM \
  && "$BIN/aermap" aermap.inp >/dev/null && ln -sf aermap.rec aermap.REC)
(cd AERMOD && sed -i -e 's#\.\.\\aermap\\aermap\.REC#../aermap/aermap.REC#' -e 's#\.\.\\aermet\\#../aermet/#g' aermod.inp \
  && "$BIN/aermod" >/dev/null)
python3 - "$W" <<'PY'
import re, sys
from pathlib import Path
w = Path(sys.argv[1])
rd = lambda p: (w / p).read_text(errors="replace").replace("\r", "")
ok = True
for f in ("sfc", "pfl"):
    a, b = rd(f"AERMET/aermet_ORG.{f}").splitlines(), rd(f"AERMET/aermet.{f}").splitlines()
    same = (a[1:] == b[1:]) if f == "sfc" else (a == b)
    print(f"AERMET .{f}: {len(b)} lines, {'identical' if same else 'DIFFERENT'}"); ok &= same
body = lambda t: [l for l in t.splitlines() if not l.startswith("**")]
same = body(rd("AERMAP/aermap_ORG.rec")) == body(rd("AERMAP/aermap.rec"))
print(f"AERMAP receptors: {'identical' if same else 'DIFFERENT'}"); ok &= same
num = lambda t: re.findall(r"\d+\.\d{5}", t)
a, b = num(rd("AERMOD/aermod_ORG.out")), num(rd("AERMOD/aermod.out"))
same = a == b
print(f"AERMOD listing: {len(b)} values, {sum(x != y for x, y in zip(a, b))} different, {'identical' if same else 'DIFFERENT'}")
ok &= same
sys.exit(0 if ok else 1)
PY
rm -rf "$W"
