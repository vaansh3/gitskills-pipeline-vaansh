#!/bin/bash
#SBATCH --job-name=gs-database
#SBATCH --partition=bigmem
#SBATCH --nodes=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=350G
#SBATCH --time=2-00:00:00
#SBATCH --output=%x_%j.log
# Partition and memory: use a large-memory partition and stay within your account's per-node memory limit (a request
# above the limit is refused at submit time).
# Builds the GitSkills search database for the FULL release on the node's own disk (much faster than the shared disk),
# adds every release row that has no text as "Empty text", then copies the result to data/processed/skills_full.db.
set -eu
ulimit -d unlimited
SRC=${GS_SRC:-$HOME/gs-run-full2}               # where the cleaned data (jsonl files) are
CODE=${GS_CODE:-$HOME/gitskills-pipeline}      # this project folder (src/ and search_app/)
W=${GS_W:-/local/$USER/gs-database-build}           # build folder on the node's own disk
OUT=${GS_OUT:-$SRC/data/processed/skills_full.db}
RELEASE=${GS_RELEASE:-$HOME/gitskills-full/agent_skills_release.db}   # the original release database (read only)
export GS_RISK_WORKERS=${GS_RISK_WORKERS:-${SLURM_CPUS_PER_TASK:-4}}
export GS_CACHE_GB=${GS_CACHE_GB:-120}          # SQLite page cache in GB (default is 2 MB, far too small for a database this size)
export PYTHONUNBUFFERED=1

echo "== gs-database on $(hostname), $GS_RISK_WORKERS scan workers"; date
for f in clean duplicates set_aside; do test -s "$SRC/data/processed/$f.jsonl" || { echo "MISSING $SRC/data/processed/$f.jsonl"; exit 1; }; done
for f in ingested siblings copies; do test -s "$SRC/data/interim/$f.jsonl" || { echo "MISSING $SRC/data/interim/$f.jsonl"; exit 1; }; done
test -d "$CODE/src" && test -d "$CODE/search_app" || { echo "MISSING code in $CODE"; exit 1; }

rm -rf "$W"; mkdir -p "$W/data/interim" "$W/data/processed"
cp -r "$CODE/src" "$CODE/search_app" "$W/"
for f in ingested siblings copies; do ln -s "$SRC/data/interim/$f.jsonl" "$W/data/interim/$f.jsonl"; done
for f in clean duplicates set_aside; do ln -s "$SRC/data/processed/$f.jsonl" "$W/data/processed/$f.jsonl"; done
cd "$W"
df -h "$W" | tail -1

echo "== build"; date
python3 search_app/1_build_index.py
echo "== build finished"; date; ls -lh "$W/data/processed/skills.db"

echo "== adding every release row the index lacks as Empty text"; date
if [ -s "$RELEASE" ]; then
  # Read the release from the node's own disk: reading its 40+ GB in small pieces from the shared disk can take hours
  # (copying it first, as one sequential read, takes about a minute).
  cp "$RELEASE" "$W/release.db"
  python3 search_app/2_add_gaps.py "$W/release.db" "$W/data/processed/skills.db" || echo "!! the Empty text step reported a problem; the database is still copied below, run it again later"
  rm -f "$W/release.db"
else
  echo "!! $RELEASE not found, skipping the Empty text step (run search_app/2_add_gaps.py later)"
fi

echo "== copying to $OUT"; date
mkdir -p "$(dirname "$OUT")"
cp "$W/data/processed/skills.db" "$OUT.part"
mv "$OUT.part" "$OUT"
echo "== finished $(date)"; ls -lh "$OUT"
