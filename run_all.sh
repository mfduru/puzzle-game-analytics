#!/usr/bin/env bash
# Rebuild everything, from raw data to report/index.html, the site pages and the Excel file.
#
#   ./run_all.sh           reuse the App Store snapshot in data/raw/appstore if there is one,
#                          so the report reproduces exactly
#   ./run_all.sh --fresh   collect today's App Store charts and reviews again (numbers will change;
#                          see "Reproducibility" in README.md for what to re-check by hand)
#
# Uses `python` and `Rscript` from the active environment; override with PYTHON=... RSCRIPT=...
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONHASHSEED=0 LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8
PY=${PYTHON:-python}
RS=${RSCRIPT:-Rscript}
mkdir -p data/raw data/processed results

fetch() {  # url target: download once, never overwrite a file that is already there
  [ -s "$2" ] && return 0
  echo "download $2"
  curl -fsSL --retry 3 -o "$2.part" "$1" && mv "$2.part" "$2"
}
fetch https://openml.org/datasets/0004/43471/dataset_43471.pq data/raw/candy_crush_openml_43471.pq
fetch https://raw.githubusercontent.com/robguilarr/ab_testing_cookie_cats/main/datasets/cookie_cats.csv data/raw/cookie_cats.csv

if [ "${1:-}" = "--fresh" ] || [ ! -s data/raw/appstore/charts.jsonl ]; then
  echo; echo "== 01 App Store charts, ratings and reviews"
  "$PY" python/01_collect_appstore.py
fi

step() {  # title log command...: run one step and keep its console output next to its results
  local title=$1 log=$2; shift 2
  echo; echo "== $title"
  if [ -n "$log" ]; then "$@" 2>&1 | tee "results/$log"; else "$@"; fi
}
step "02 database (DuckDB)"         ""                "$PY" python/02_build_db.py
step "10 level difficulty (R)"      10_difficulty.log "$RS" R/10_difficulty_irt.R
step "20 gate experiment"           20_gate.log       "$PY" python/20_gate_experiment.py
step "30 review topics"             30_topics.log     "$PY" python/30_reviews_topics.py
step "30 review words (R)"          30_words.log      "$RS" R/30_reviews_words.R
step "40 market snapshot"           ""                "$PY" python/40_market.py
step "90 report"                    ""                "$PY" python/90_build_report.py
step "91 link preview images"      ""                "$PY" python/91_og_images.py
step "92 cleaned data (Excel)"     ""                "$PY" python/92_export_excel.py
echo; echo "done: report/index.html and report/site/puzzle/"
