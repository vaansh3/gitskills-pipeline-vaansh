#!/bin/bash
#SBATCH --job-name=gitskills
#SBATCH --partition=compute
#SBATCH --nodes=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=64G
#SBATCH --time=02:00:00
#SBATCH --output=%x_%j.log
# Runs the GitSkills pipeline (ingest, parse, clean, index) on one source database.
#   NAME   a short label; the run lives in ~/gs-run-NAME
#   DB     full path of the source database
#   SLICE  optional: keep 1 repository in every SLICE (a test run on part of the data)
# Example:  NAME=slice100 DB=$HOME/gitskills-full/agent_skills_release.db SLICE=100 sbatch ~/gitskill-pipeline/jarvis/run_pipeline.sbatch
set -eu
: "${NAME:?set NAME, for example NAME=slice100}"
: "${DB:?set DB, the full path of the source database}"
SRC="$HOME/gitskill-pipeline"
WORK="$HOME/gs-run-$NAME"
mkdir -p "$WORK"
tar --exclude=data -C "$SRC" -cf - . | tar -C "$WORK" -xf -
cd "$WORK"
export PYTHONUNBUFFERED=1
run() { if [ -x /usr/bin/time ]; then /usr/bin/time -v "$@"; else "$@"; fi; }
echo "Node: $(hostname)   started $(date)"
if [ -n "${SLICE:-}" ]; then
  echo "== slice: 1 repository in $SLICE"; date
  python3 dataset_pipeline/0_make_slice.py "$DB" "$WORK/slice.db" "$SLICE"
  DB="$WORK/slice.db"
fi
echo "== steps 1-2: ingest and parse"; date
run python3 dataset_pipeline/1_ingest_parse.py "$DB"
echo "== step 3: clean"; date
run python3 dataset_pipeline/2_clean.py > "$WORK/clean_report.txt"
tail -3 "$WORK/clean_report.txt"
echo "== step 4: build the search index"; date
run python3 search_app/1_build_index.py
echo "== finished $(date)"; ls -lh "$WORK/data/processed/skills.db"
