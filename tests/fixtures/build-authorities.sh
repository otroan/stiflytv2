#!/usr/bin/env bash
# Cut the fixtures of who manages the land (the feature `authorities`) from full deliveries: the areas round the
# test routes at Arentzbu in Breheimen, clipped to a box round them, in each delivery's own format.
#
#   tests/fixtures/build-authorities.sh <kommuner .gdb> <fylker .gdb> <vern .gdb> <villrein .gdb> \
#       <reinbeitedistrikt .gml> <reinkonsesjonsomrade .gml>
#
# The two GML files are whole responses of NIBIO's WFS (see the adapter `reindrift`). No reindeer are herded near
# the test routes, so of them a small piece of a district and the licensed area of a tame reindeer company are kept
# whole, elsewhere.
# Data: Administrative enheter, (c) Kartverket, CC BY 4.0. Naturvernområder and Villreinområder,
# (c) Miljødirektoratet, NLOD. Reindrift, (c) Landbruksdirektoratet, NLOD.
set -euo pipefail

kom=$1 fyl=$2 vern=$3 vill=$4 dist=$5 kons=$6
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
box="95000 6845000 111000 6871000"      # round the summer routes of turrutebasen.zip, in EPSG:25833

cut() {  # cut <source gdb> <target gdb> <layer> [ogr2ogr options]
    local src=$1 dst=$2 layer=$3; shift 3
    ogr2ogr -f OpenFileGDB "$dst" "$src" "$layer" -spat $box -clipsrc spat_extent -nlt MULTIPOLYGON "$@"
}

pack() {  # pack <gdb> <zip>
    rm -f "$2"
    (cd "$(dirname "$1")" && python3 -m zipfile -c "$2" "$(basename "$1")")
}

# Luster and Skjåk, and their counties.
cut "$kom" "$work/kommuner.gdb" kommune
pack "$work/kommuner.gdb" "$here/kommuner.zip"
cut "$fyl" "$work/fylker.gdb" fylke
pack "$work/fylker.gdb" "$here/fylker.zip"
# Breheimen and Jostedalsbreen national parks, and two landscape protection areas that Breheimen's board manages.
cut "$vern" "$work/vern.gdb" "Naturvernområde"
pack "$work/vern.gdb" "$here/vern.zip"
# Reinheimen-Breheimen: the living area, its summer grazing and passages the herds migrate through.
cut "$vill" "$work/villrein.gdb" villrein_omr
pack "$work/villrein.gdb" "$here/villrein.zip"

# A response cut down to some of its features, with the counts it states made to agree.
python3 - "$dist" "$here/reinbeitedistrikt.gml" "Skjomen" "$kons" "$here/reinkonsesjonsomrade.gml" "Lom Tamreinlag" <<'PY'
import re
import sys

for src, dst, keep in (sys.argv[1:4], sys.argv[4:7]):
    head, *members = open(src, encoding="utf-8").read().split("<wfs:member>")
    kept = sorted((m for m in members if f"<ms:distriktnavn>{keep}" in m), key=len)[:2]      # the smallest
    last = kept[-1].split("</wfs:member>")[0] + "</wfs:member>\n</wfs:FeatureCollection>\n"
    head = re.sub(r'numberMatched="\d+" numberReturned="\d+"', f'numberMatched="{len(kept)}" numberReturned="{len(kept)}"', head)
    head = re.sub(r'\s+next="[^"]*"', "", head)
    open(dst, "w", encoding="utf-8").write("<wfs:member>".join([head, *kept[:-1], last]))
PY
