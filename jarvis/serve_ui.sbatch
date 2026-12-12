#!/bin/bash
#SBATCH --job-name=gs-ui
#SBATCH --partition=bigmem
#SBATCH --nodes=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=100G
#SBATCH --time=08:00:00
#SBATCH --output=%x_%j.log
# Runs the GitSkills search page on a cluster node, on a copy of the database placed on the node's own disk
# (searching a 60+ GB database on the shared disk is far slower). Reach it from your laptop with an SSH tunnel:
#     ssh -N -L 8000:<node>:8000 <user>@<login node>      then open http://127.0.0.1:8000
# <node> is the NODELIST shown by:  squeue -u $USER
#
# If the database has no filter table yet (a database built before it existed), this adds one first (a few minutes) and
# saves the improved database back, so the next start is quick.
set -eu
CODE=${GS_CODE:-$HOME/gitskills-pipeline}                                   # this project folder
DB=${GS_DB:-$HOME/gs-run-full2/data/processed/skills_slim.db}               # the finished search database
W=${GS_W:-/local/$USER/gs-ui}                                               # the node's own disk
PORT=${GS_PORT:-8000}
export PYTHONUNBUFFERED=1

echo "== gs-ui on $(hostname), port $PORT"; date
test -s "$DB" || { echo "MISSING $DB"; exit 1; }
test -d "$CODE/search_app" || { echo "MISSING code in $CODE"; exit 1; }
rm -rf "$W"; mkdir -p "$W"
echo "== copying the database to the node's disk"; date
cp "$DB" "$W/skills.db"
cd "$CODE"

HAS=$(python3 -c "
import sqlite3,sys
c=sqlite3.connect('file:$W/skills.db?mode=ro',uri=True)
print(c.execute(\"select count(*) from sqlite_master where type='table' and name='skills_filter'\").fetchone()[0])")
SAVE=0
if [ "$HAS" = "0" ]; then
  echo "== adding the filter table (one time, a few minutes)"; date
  python3 search_app/3_add_filter_table.py "$W/skills.db"
  SAVE=1
fi

echo "== starting the search page"; date
python3 -u search_app/web_app/server.py --host 0.0.0.0 --port "$PORT" --db "$W/skills.db" --no-browser &
SERVER=$!

if [ "$SAVE" = "1" ]; then
  # keep the improved database (with its filter table) next to the original; the search page keeps running meanwhile
  echo "== saving the improved database to $DB.new"; date
  cp "$W/skills.db" "$DB.new.part" && mv -f "$DB.new.part" "$DB.new"
  echo "== saved $DB.new (use it in place of the old file when you want: mv $DB.new $DB)"; date
fi
wait $SERVER
