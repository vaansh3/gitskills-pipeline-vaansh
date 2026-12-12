# gitskill-pipeline

Turns a large database of `SKILL.md` files into a clean, searchable library.
Type keywords, get the best matching skills (terminal or web page) and download them with their code files.


## How it works

![Workflow, methods and features](docs/diagrams/workflow.png)

Results on the full release (3.8 million `SKILL.md` files):

| | Count |
|---|---|
| Rows in the whole release (every `SKILL.md` file, in every repository) | 3,797,117 |
| Distinct files with text (the originals) | 1,877,980 |
| Unique skills kept after cleaning | 1,471,969 |
| Near-duplicates (kept, hidden unless asked for) | 363,093 |
| Set aside: stubs 35,977, test or vendor folders 3,881, malware-sample folders 3,060 (kept, hidden unless asked for) | 42,918 |
| Exact copies of those files in other repositories (kept; each borrows the text of its original) | 1,919,136 |
| Empty text: the release lists the file but has no text for it (kept, hidden unless asked for) | 1 (no copies of it) |
| Skills in the search database | 3,797,117: every row above, nothing missing (`2_add_gaps.py` prints `MATCH`) |
| Poisoned skills flagged by the safety scan | 7,503 distinct files, plus 7,741 exact copies of them = 15,244 rows in the page's "Poisoned skills" filter |
| Bulk repositories (flagged, not removed) | 2,410 repositories holding 548,405 skills |

The search page header shows the whole database. The **Database Split** filter lets you tick which group to search:
Unique (default), Exact copy, Near-duplicate, Empty text, Stub, Test or vendor folder, Malware sample.
Only the Unique group is searched unless you tick more. An exact copy is found by the same words as its original but shows
its own repository, stars and license.

**Poisoned skills.** A safety scan reads every skill (its `SKILL.md` and its script files) once while the database is built and
stores the verdict, so searching never waits for it. It flags skills that steal data (read credentials or environment variables and
send them out, post to a Discord or Telegram webhook), hide or plant code (encoded or downloaded code that runs, reverse shells,
planted login keys, crypto miners) or hijack the AI agent ("ignore previous instructions", hidden comments that switch off its
safety rules, invisible characters). The rules are patterns: they catch the clear cases and can be wrong either way. A skill about
security (pentest, malware analysis) quotes the same commands as examples, so its prose is not judged by the code-like patterns.
The number flagged is printed at the end of the build (`safety scan done: N flagged`). On the full release it flagged 7,503 files
(4,020 unique, 2,758 near-duplicates, 577 in malware-sample folders, 75 stubs, 73 in test or vendor folders). An exact copy inherits
its original's verdict, so the page's "Poisoned skills" count is higher (15,244 = 7,503 + 7,741 copies); a skill can match more than one
category, so the three category counts add up to more than the total. The *Malware sample* group above is
different: it is every skill inside a folder named like a malware sample, whatever the skill says. Only 577 of its 3,060 skills match the
scanner's patterns.

## Project layout

The project has two parts. Part 1 prepares the data, Part 2 searches it.

```
gitskill-pipeline/
├── dataset_pipeline/        PART 1 - the dataset: raw database -> clean skills
│   ├── 1_ingest_parse.py        read the database, tidy every skill
│   ├── 1b_ingest_copies.py      add the exact copies to data you already built (see Part 1)
│   ├── 2_clean.py               remove junk, set duplicates aside, write the cleaning report
│   ├── 3_export_files.py        write real SKILL.md files + a CSV list
│   └── fix_description_source.py  one-time repair for data built with an older version
│
├── search_app/              PART 2 - search and download
│   ├── 1_build_index.py         build the fast search database (parallel safety scan)
│   ├── 2_add_gaps.py            add every release row without text as "Empty text", so the header total is the release total
│   ├── 4_scan_risk.py           re-run the safety scan on a finished database
│   ├── search_cli.py            terminal search tool
│   └── web_app/                 local web page (server.py, index.html, static/)
│
├── src/gitskills/           the code behind both parts
│   ├── dataset/                 ingest, parse, clean, export
│   └── search/                  index, engine, gaps (Empty text), risk scan
│
├── jarvis/                  cluster job scripts (run_pipeline.sbatch: the sample; build_database.sbatch: the full release)
├── tests/                   automated tests (dataset/ and search/)
├── docs/                    cleaning report and workflow diagram
└── data/                    generated files (never uploaded to GitHub)
```

## Part 1 - The dataset

(The numbers in this table are from the 29,786-skill sample, `agent_skills_sample.db`. The full-release numbers are at the top.)

| Step | Script | Code | What it does |
|---|---|---|---|
| 1. Ingest | `1_ingest_parse.py` | `dataset/ingest.py` | Reads the SQLite database (read-only), keeps skills that have content (29,786 -> 13,000) and collects the files next to each SKILL.md. The other 16,786 are exact copies (same file hash as a kept skill, in another repository); they are listed in `copies.jsonl` and have no text of their own |
| 2. Parse | `1_ingest_parse.py` | `dataset/parse.py` | Splits each file into name, description, tags and sections; repairs broken headers |
| 3. Clean | `2_clean.py` | `dataset/clean.py` | Sets stubs, test folders and malware samples aside (`set_aside.jsonl`) and near-duplicates aside (13,000 -> 12,527 unique skills + 174 near-duplicates in `duplicates.jsonl`); flags bulk repos |
| 4. Export | `3_export_files.py` | `dataset/export.py` | Writes every kept skill as a real `SKILL.md` file (with its code files) + `skills_index.csv` |

**Very large source database (millions of skills)?** First try a slice: `python dataset_pipeline/0_make_slice.py <big database> <small database> 100` keeps 1 repository in 100 with all its files. Run the whole pipeline on the slice, note the time and memory, and scale up from there. Step 3 (`2_clean.py`) holds every skill's text in memory at once, so the full 3.8-million-skill release needs a node with a lot of memory.

**Already built your data with an earlier version?** To add the 16,786 exact copies and the set-aside skills without repeating step 1, run `python dataset_pipeline/1b_ingest_copies.py <path to agent_skills_sample.db>`, then `python dataset_pipeline/2_clean.py`, then `python search_app/1_build_index.py`. The search database becomes about 1 GB.

**Built your data with an older version?** Run `python dataset_pipeline/fix_description_source.py` once, then `python search_app/1_build_index.py`. It relabels descriptions that were wrongly marked as coming from the skill's own header. A fresh build does not need it.

## Part 2 - Search and download

| Piece | Code | What it does |
|---|---|---|
| Index | `search_app/1_build_index.py`, `search/index.py` | Builds a SQLite full-text index (stemming, Chinese/Japanese/Korean aware) with a status for every skill (Unique, Exact copy, Near-duplicate, Stub, Test or vendor folder, Malware sample). The text of a skill is stored once: an exact copy is a small row that points to its original, borrows its text, files and safety verdict, and is found by the same words, but shows its own repository, stars and license. Rows live in the table `skills_base`; the view `skills` (the name the search engine reads) fills in a copy's text. The safety scan runs in parallel (set `GS_RISK_WORKERS`) |
| Gaps | `search_app/2_add_gaps.py`, `search/gaps.py` | Compares the finished database with the release and adds every row the index lacks (a file the release lists without text, or a copy of one) as **Empty text**, found by name and repository. Safe to run twice. It prints `MATCH` when the database holds exactly as many rows as the release |
| Engine | `search/engine.py` | All-words search first, then partial matches; "phrases", `-exclude`; choose where to look (name / description / body); show all matches; choose which statuses to search (Kept by default); filters; ranking |
| Terminal | `search_app/search_cli.py` | Search, print, save or zip results |
| Web page | `search_app/web_app/` | Search, preview, file browser, SKILL.md / folder / zip downloads |

## Setup

**You need**

- **Python 3.9 or newer** (developed on 3.13; the `python3` built into many Macs is 3.9 and works). Check yours with `python3 --version` (Windows: `py -3 --version`). Its SQLite must have FTS5 search; the python.org and Homebrew installers include it, and step 3 below checks yours.
- **Git**.
- The source database file `agent_skills_sample.db`. It is not in this repository (it is large), so get it from the project owner.
- Node.js is optional: it only runs one web-page security test, which is skipped without it.

### Shortcut: you were given the finished database

If someone gave you the ready-made search database (`skills.db`, tens of GB), you can skip the build entirely (no source database, no steps 4):

1. Get the code (step 1 below, or unzip the project zip).
2. Put the file at `data/processed/skills.db` inside the project folder (create the folders if they are missing).
3. Run `python3 search_app/web_app/server.py` (Windows: `py -3 search_app\web_app\server.py`) and open http://127.0.0.1:8000.

The web page and terminal search use only the Python standard library, so no virtual environment or packages are needed for this.
Your Python still needs FTS5 (step 3 shows the check). The first start can take several minutes while the page prepares its filter lists
on a database this large; later starts are faster. You need free disk space for the database and, ideally, a fast disk (an SSD).

### Building the full release on a cluster (Slurm)

The full release is too big for a laptop. On a cluster, with the release database in your home folder:

```
mkdir -p ~/gitskills-pipeline && cd ~/gitskills-pipeline        # put this project here
sbatch jarvis/run_pipeline.sbatch                                # steps 1-3 on the release (see the header of that file)
sbatch jarvis/build_database.sbatch                              # step 4: index + safety scan + Empty text, built on the node's own disk
sbatch jarvis/serve_ui.sbatch                                    # step 5: the search page on a node (see below)
tail -f gs-database_<jobid>.log                                      # progress lines: "skills inserted: ...", "safety scan done: ..."
```

`build_database.sbatch` builds on the node's local disk (the shared disk is far slower for a database this size), scans for poisoned
skills on all the CPUs it was given, runs `2_add_gaps.py` and copies the finished database to `data/processed/skills_full.db` (rename it to `skills.db` to use it). Edit the
`GS_SRC`, `GS_RELEASE` and `GS_OUT` defaults at the top if your folders differ. `GS_CACHE_GB` (default 120 in that script, 1 elsewhere) is the
SQLite page cache used while building: SQLite's own default of 2 MB makes a build of this size read and rewrite the same disk pages over and over.
Use a large-memory partition and keep `--mem` within your account's per-node limit (a request above it is refused when you submit).

`serve_ui.sbatch` runs the search page on a node, on a copy of the database placed on the node's own disk (searching a database this big on the
shared disk is much slower). When the log says `GitSkills Search is running`, open a tunnel from your laptop and browse to http://127.0.0.1:8000:

```
squeue -u $USER                                          # the NODELIST column is <node>
ssh -N -L 8000:<node>:8000 <user>@<login node>           # leave this running
```

**Why searches are fast.** Next to the main table the database keeps a small `skills_filter` table with only the columns the filters use
(status, stars, licence, language, safety verdict). A search ranks the matches using that table and then reads the full text of only the
best few. Without it, each filter check reads the whole text of every match, which is many seconds on millions of skills.
`1_build_index.py` builds it; for a database built earlier, `python3 search_app/3_add_filter_table.py <skills.db>` adds it (`serve_ui.sbatch` does
this for you). Results are identical with and without it (a test checks this).

### 1. Get the code (same on every system)

```
git clone https://github.com/SE4AIResearch/gitskill-pipeline.git
cd gitskill-pipeline
```

### 2. Create a virtual environment and install the two packages

The commands differ here. Pick the block for your system.

**macOS / Linux (Terminal)**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Windows (PowerShell)**

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Windows (Command Prompt)**

```bat
py -3 -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
```

When it works, the prompt starts with `(.venv)`. Activate it again in every new terminal window.

### 3. Check that your Python has FTS5 (same on every system)

```
python -c "import sqlite3; c = sqlite3.connect(':memory:'); c.execute('create virtual table t using fts5(x)'); print('FTS5 OK')"
```

> **Windows: do this first.** In the same terminal, before step 4, run `$env:PYTHONUTF8 = "1"` (PowerShell) or `set PYTHONUTF8=1` (Command Prompt). Repeat it in every new terminal window. It is needed to finish the setup on Windows, not only to display Chinese text (see "What is UTF-8?" below).

### 4. Build the data (needs the database file; it is never committed)

Only the path to the database differs. Everything else is identical on macOS and Windows.

**macOS / Linux**

```bash
python dataset_pipeline/1_ingest_parse.py ~/Downloads/agent_skills_sample.db
```

**Windows**

```powershell
python dataset_pipeline/1_ingest_parse.py C:\Users\YourName\Downloads\agent_skills_sample.db
```

**Then, on both systems** (run these one per line):

```
python dataset_pipeline/2_clean.py
python dataset_pipeline/3_export_files.py
python search_app/1_build_index.py
```

The first writes `docs/dataset_clean_report.md`, the duplicates file and the set-aside file. The second writes the real skill files into `data/skills/` and `data/skills_index.csv`. The third builds the search database (about 1 GB).

### Differences between macOS and Windows

| Task | macOS / Linux | Windows |
|---|---|---|
| Terminal to use | Terminal | PowerShell (or Command Prompt) |
| Python command before the environment exists | `python3` | `py -3` |
| Activate the environment | `source .venv/bin/activate` | PowerShell: `.venv\Scripts\Activate.ps1`<br>Command Prompt: `.venv\Scripts\activate.bat` |
| Python command after activating | `python` | `python` |
| PowerShell says "running scripts is disabled" | not applicable | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned`, then activate again |
| Several commands on one line with `&&` | works | works in PowerShell 7 and Command Prompt, not in Windows PowerShell 5: use separate lines |
| Path to the database | `~/Downloads/agent_skills_sample.db` | `C:\Users\YourName\Downloads\agent_skills_sample.db` |
| Slashes in script paths (`dataset_pipeline/2_clean.py`) | `/` | `/` also works, so the commands below are the same |
| Saving and showing text such as arrows (→) and Chinese / Japanese / Korean | works | run `$env:PYTHONUTF8 = "1"` (PowerShell) or `set PYTHONUTF8=1` (Command Prompt) **before step 4**. The project already saves its own files as UTF-8, so this is a safety net; see "What is UTF-8?" below |
| "Port 8000 is busy": find the program | `lsof -i :8000` | `netstat -ano \| findstr :8000` |
| "Port 8000 is busy": stop it | `pkill -f "[w]eb_app/server.py"` | `taskkill /PID <number from the line above> /F` |
| Or simply use another port | `--port 8050` | `--port 8050` |
| Stop the running web app | `Ctrl+C` | `Ctrl+C` |
| Install Python | python.org installer or `brew install python` | python.org installer, tick "Add python.exe to PATH" |

The project was developed and tested on macOS. The Windows steps follow standard Python conventions but have not been run on a Windows machine by the authors.

### What is UTF-8?

UTF-8 is a way of saving text. Think of it as an alphabet that includes English, Chinese, arrows and other symbols. The cleaning report contains symbols such as the arrow →, and skills contain text in many languages. Older Windows setups save text in a format called CP1252, which has no arrow. If a program tries to save an arrow that way, Python stops with an error like *"'charmap' codec can't encode character '\u2192'"*. Saving as UTF-8 avoids it. The scripts in this project now name UTF-8 for every file they write, and print safely, but setting `PYTHONUTF8=1` as shown above protects any other program you run in the same window.

### If a step stops part-way

Some steps write several files. If one stops with an error, **some of its files may already exist, and the step has not finished**. Do not carry on to the next step. Each step prints a last line when it completes:

| Step | Finished when you see |
|---|---|
| `1_ingest_parse.py` | `Step 1-2 finished OK.` |
| `2_clean.py` | `Step 3 clean finished OK in ...s` |
| `3_export_files.py` | `Index (open in Excel): ...` |
| `1_build_index.py` | `Indexed ... skills ...` |

If that line is missing, read the error, fix the cause (for example set `PYTHONUTF8=1`), and **run the same step again from the start**. Every step overwrites its own files, so re-running is safe.

## Use it

Web page:

```bash
python search_app/web_app/server.py
python search_app/web_app/server.py --port 8050
```

The first opens http://127.0.0.1:8000. Use the second if port 8000 is busy.

Terminal:

```bash
python search_app/search_cli.py pdf extraction
python search_app/search_cli.py "git commit" --top 5 --min-stars 10
python search_app/search_cli.py docker --license MIT --license Apache-2.0 --hide-bulk
python search_app/search_cli.py "code review" --show 1
python search_app/search_cli.py "code review" --zip review.zip
python search_app/search_cli.py pdf-reader --in name
python search_app/search_cli.py docker --all
python search_app/search_cli.py docker --status exact_copy --status near_duplicate
```

What the last five do: `--show 1` prints the full SKILL.md of result 1. `--zip` saves each result as a skill folder (SKILL.md plus its scripts and references). `--in name` looks only in skill names (you can use name, description or body). `--all` lists every match instead of the top 10. `--status` chooses which group to search (kept is the default; also exact_copy, near_duplicate, stub, test_or_vendor, malware; repeat it for several). `--scripts` keeps only skills that ship scripts or references. `--code` keeps only skills that include code files.

On the web page, every filter is in the **Filters** panel on the left:

- **Search in** has Name / Description / Body tick boxes, each with the number of skills that match your words there.
- **Minimum stars** is a row of buttons (Any, 1+, 10+, 100+, 1k+).
- **License** and **Language** are tick lists with the number of skills for each. You can tick several at once. The five most common are shown, and "Show all" opens the full list with a small find box.
- **Has scripts / references**, **Includes code files**, **Hide bulk repositories** are tick boxes. **Why it was set aside** lists the six statuses with their counts; only **Kept** is ticked at first, and you tick others to add them (unticking everything returns to Kept). Each non-kept result carries a badge such as "Exact copy of owner/repo/path". **Includes code files** keeps only skills that ship code (scripts); every such result carries a small `</>` tag in its top-left corner, and the top-left of the page reminds you what the tag means. **Clear all** resets every filter.
- **Show ... Max (all)** is above the results. With Max, the limit of 3 results per repository is lifted so nothing is hidden, and "Download all as .zip" packs every skill in the list (a very broad search can make a large zip).

On a narrow screen the panel folds away behind a **Filters** button.

Web app downloads: "Download SKILL.md" gets one file, "Download folder" gets SKILL.md plus its code files.
Files the original dataset never captured (about 44%, and the contents of sub-folders) are listed in
`_NOT_INCLUDED.txt` with a GitHub link.

Query tips: `"exact phrase"`, `-excluded_word`. Words you type must all match; skills matching only some
of the words are listed after them and marked "partial match".

**Match %.** Results are ordered by where your words are found: **Name** first, then **Description**, then **Body**. Each result shows one percentage and a small bar, with the place it matched written next to it. A name match scores 80-100%, a description match 50-79% and a body match 20-49%. Inside a band, the better text match (and a small nudge for repository stars) scores higher. Partial matches come after all-word matches and score 5-19%. It is a ranking score, not a probability.

## Use of AI (LLM) disclaimer

- Built with the help of **Claude** (Anthropic's AI assistant).
- No AI runs inside the finished software: cleaning and search use fixed rules and standard methods (SQLite FTS5 / BM25), and skill text is never rewritten.
- AI-written code and tests can contain mistakes, and the precision figure is only an automatic proxy, not a human judgement.
- Skills belong to their original authors; check each licence before reuse.
