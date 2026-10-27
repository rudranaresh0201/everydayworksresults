#!/usr/bin/env bash
# PR 4 follow-up, the Linux half (NOT RUN YET: written on Windows, untested on Linux).
#
# The same two questions as the Windows run, through AT-SPI on a private Xvfb display:
#   (a) a window of more than 10,000 nodes: Chrome + --force-renderer-accessibility
#       on bigtable.html (2,500 rows; its tree had 22,684 nodes in how-the-screen-changes)
#       and midtable.html (400 rows);
#   (b) the 100,001 x 52 xlsx in LibreOffice Calc 26.8.1.
# Each: 1 warm-up + 10 snapshots with the accessibility-tree-first-look dumper
# (Linux has one read mode: one property per call).
#
# Run from how-the-screen-changes-after-a-click/linux/code/ (it has xs, pages/ and
# the dumper with the Linux walker), after copying this script and ../code/{make_bigsheet.py,
# analyze_pr4.py,a11y_analyze.py} next to it:
#   (cd dumper && cargo build --release)
#   python3 make_bigsheet.py fixtures/sheet-100000x52.xlsx     # sha256 must be df371a1d...45415
#   bash run_linux_pr4.sh /var/tmp/pr4-run/out
#   python3 -I analyze_pr4.py /var/tmp/pr4-run/out PR4-lx > analysis-pr4-linux.md
# Plug in first. Chrome is the unpacked .deb in /var/tmp/xp-apps/chrome (as before).
set -u
OUT="${1:?usage: run_linux_pr4.sh OUTDIR}"
HERE="$(cd "$(dirname "$0")" && pwd)"
N=45
DUMPER="$HERE/dumper/target/release/dumper"
CHROME=/var/tmp/xp-apps/chrome/opt/google/chrome/chrome
SHEET="$HERE/fixtures/sheet-100000x52.xlsx"
SOFFICE=/opt/libreoffice26.8/program/soffice
mkdir -p "$OUT"
{
  echo "label: PR4-lx"; date -Is; uname -r; lsb_release -ds 2>/dev/null
  echo "power: $(cat /sys/class/power_supply/AC*/online 2>/dev/null)"
  echo "dumper: $(sha256sum "$DUMPER" | cut -c1-16)"
  echo "sheet: $(sha256sum "$SHEET" | cut -c1-64)"
  "$SOFFICE" --version 2>/dev/null
} | tee "$OUT/PR4-lx-machine.txt"

"$HERE/xs" start $N a11y-on
for page in midtable bigtable; do
  title=$([ $page = midtable ] && echo "Mid table" || echo "Big table")
  "$HERE/xs" run $N "$CHROME" --no-sandbox --test-type --force-renderer-accessibility --password-store=basic \
      --user-data-dir=/var/tmp/xs-$N/home/c-$page --no-first-run --window-size=1100,900 \
      --app="file://$HERE/pages/$page.html" >/dev/null 2>&1 &
  sleep 12
  "$HERE/xs" run $N "$DUMPER" --title "$title" --wait 0 --snapshots 11 \
      --label "PR4-lx-plain-chrome-$page" --out "$OUT" 2>&1 | tee -a "$OUT/PR4-lx-console.txt"
  "$HERE/xs" kill $N "c-$page"
done

cp "$SHEET" /var/tmp/xs-$N/home/
"$HERE/xs" run $N "$SOFFICE" --calc --norestore --nologo /var/tmp/xs-$N/home/sheet-100000x52.xlsx >/dev/null 2>&1 &
sleep 60   # 5.2 M cells take a while to load
"$HERE/xs" run $N "$DUMPER" --title "sheet-100000x52" --wait 0 --snapshots 11 \
    --label "PR4-lx-plain-sheet100k" --out "$OUT" 2>&1 | tee -a "$OUT/PR4-lx-console.txt"
"$HERE/xs" stop $N
echo FINISHED
