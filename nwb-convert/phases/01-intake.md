## Phase 1: Experiment Discovery

**Goal**: Build a complete picture of the lab's experiments, data modalities, and file organization.

**Entry**: User invokes `/nwb-convert`, possibly with a path to their data.

**Exit criteria**: You have a clear `experiment_spec` (written to `conversion_notes.md`) covering:
- What experiments were performed
- All data streams (raw and processed) for each experiment
- File formats for each stream
- How data is organized on disk (directory structure)
- Number of subjects and sessions
- Any special considerations (multiple probes, multiple FOVs, etc.)

### Step 0a: Create the Conversion Repo

Before the first user-facing question, create a local git repo for the conversion code.

```bash
# Derive lab name from user context (ask if unclear)
LAB_NAME="<lab-name>"
REPO_NAME="${LAB_NAME}-to-nwb"

mkdir "${REPO_NAME}" && cd "${REPO_NAME}"
git init
```

Pushing to GitHub is optional. If the user wants the repo on GitHub, ask for the remote URL
(an empty repo under their own account or their lab's organization) and add it:

```bash
git remote add origin <remote-url>
```

All subsequent file creation should happen INSIDE this repo directory. When a remote
is configured, the skill pushes after every phase.

**IMPORTANT: The conversion repo must NOT contain source data.** The repo should be
created in a separate directory from the user's data. Never mount Google Drive inside
the repo, never symlink data into the repo, and never copy data files into the repo.
The repo contains only conversion code, metadata files, and documentation. Source data
paths are referenced as absolute paths or paths relative to the user's data directory,
which lives outside the repo.

**Seed the repo** with a `.gitignore` and initial commit:
```bash
cat > .gitignore << 'EOF'
# Python
__pycache__/
*.py[cod]
*.egg-info/
dist/
build/
*.egg

# NWB output (don't commit data files)
*.nwb
nwb_output/
nwb_stub/

# Environment
.env
*.log

# OS
.DS_Store
Thumbs.db

# IDE
.vscode/
.idea/
EOF

git add .gitignore
git commit -m "Initial commit: add .gitignore"
if git remote get-url origin &>/dev/null; then git push -u origin HEAD; fi
```

### Step 0b: Check Environment

**Skip this step if running inside NWB GUIDE** (all packages are pre-installed).

Set up a uv virtual environment in the conversion repo directory.
All packages should be installed via `uv` — never use bare `pip install`.

Check whether uv is installed:
```bash
which uv
```

If it is missing, find the first of these that the computer has: `brew install uv`,
`pipx install uv`, `python3 -m pip install --user uv`. Ask before you run it, and name it in the
question:

```
This conversion needs uv, a tool that installs Python packages. It keeps the packages for
this conversion separate from your other Python installations. uv is not on this computer
yet. Shall I install it with `<command>`?

<choices>
<choice>Yes, install uv</choice>
<choice>No, I'll install it myself</choice>
</choices>
```

- **Yes**: run that command. If it fails, tell the user why and continue as under **No**. This
  happens on recent Ubuntu and Debian, where pip refuses with `externally-managed-environment`.
  Do not get around that with `--break-system-packages`.
- **No**: point the user to https://docs.astral.sh/uv/getting-started/installation/. Go on with
  Step 0c and the Opening Questions below, which do not need uv, and come back to this step when
  the user says that uv is installed.

If `which uv` finds nothing after an install, look for uv where the installer put it, often
`~/.local/bin/uv`, and call it by its full path in the steps below. For a script that itself needs
uv, set the path for that command only: `PATH="$HOME/.local/bin:$PATH" <command>`. Do not edit the
user's shell startup files.

Then create the environment:
```bash
# Create venv in the conversion repo and install the base dependencies (neuroconv brings pynwb,
# h5py, pandas, pyyaml). The && keeps the packages out of another environment if a step fails.
cd <repo_dir> &&
uv venv --python ">=3.10" --no-python-downloads &&
source .venv/bin/activate &&
uv pip install neuroconv dandi nwbinspector remfile
```

If uv finds no suitable Python, ask the user whether uv may download one. uv keeps it separate
from the user's own Python. If they agree, run the commands again without `--no-python-downloads`.
If not, ask them to make Python 3.10 or later available (on a cluster, often as a module), and go
on with Step 0c and the Opening Questions meanwhile.

Format readers (spikeinterface, roiextractors, and their backends) come from NeuroConv
extras. Once the file formats are known, before Phase 2, install the extra for each one:
```bash
uv pip install "neuroconv[spikeglx,phy,suite2p]"  # one extra per format
```
Extra names are the lowercase format names (`openephys`, `intan`, `scanimage`, `scanbox`,
`deeplabcut`, `sleap`, ...). `ecephys` and `ophys` install every format of that modality.

Later in Phase 5, once `pyproject.toml` is created with conversion-specific dependencies,
install the repo in editable mode:
```bash
uv pip install -e ".[<conversion_name>]"
```

**Important**: All `python3` and `uv pip` commands in subsequent phases should run inside
this venv. When running Python via Bash, use the venv's Python explicitly:
```bash
<repo_dir>/.venv/bin/python3 -c "import neuroconv; print('OK')"
```

### Step 0c: Google Drive Data Source (if applicable)

Skip this step inside NWB GUIDE (data is selected with a file picker). If the user gives a Google
Drive folder URL, ask how they want to make the data available:

```
Your data is on Google Drive, and I need to read it as files on this computer. Which would you
prefer?

<choices>
<choice>I'll give you a local copy (downloaded, or synced with Google Drive for desktop)</choice>
<choice>Mount the folder with rclone (reads files as needed, without a full download; needs a one-time setup in Google Cloud, and on Linux administrator rights if rclone is not installed)</choice>
</choices>
```

- **Local copy**: ask for its path, outside the repo, and use it as the data directory. If there
  is no copy yet, ask the user to download the folder (Google Drive for desktop exists only for
  macOS and Windows). Go on with the Opening Questions meanwhile, and inspect the folder only once
  the user says that the copy is complete and any zip files are extracted.
- **rclone**: only if the user chooses it, follow `knowledge/google-drive-mount.md` to mount the
  folder read-only outside the repo, and use the absolute mount path as the data directory from
  here on.

### Opening Questions

Start with broad, open-ended questions. Don't ask all at once — ask 2-3, then follow up.

**First message should be something like:**
> I'd like to help you convert your data to NWB and publish it on DANDI. Let's start by
> understanding your experiment.
>
> 1. Can you briefly describe your experiment? What were you studying?
> 2. What types of neural recordings did you collect? (e.g., extracellular electrophysiology,
>    calcium imaging, intracellular recordings, etc.)
> 3. Did you also record behavioral data? (e.g., position tracking, video, licking, running speed)

**If the user provided a data path (local or mounted from Google Drive)**, inspect the directory structure FIRST:
```
ls -la <path>
find <path> -maxdepth 3 -type f | head -50
```
Then ask targeted questions based on what you see.

### Delivery Mode

Unless the skill was invoked with `--stacked`, ask once, with the first round of follow-ups:

> When the conversion is done, how would you like to receive the code?
> 1. As a single repository (default)
> 2. Split into one pull request per data stream, so each stream can be reviewed and merged on its own

Either way the conversion runs straight through without waiting for review. The stacked
option needs a GitHub remote: if Step 0a did not add one, add it now and run
`git push -u origin HEAD`. Confirm that `gh` is authenticated with push access to the
conversion repo, and follow `knowledge/stacked-prs.md` from here on.

### Follow-up Questions (ask as needed)

**About recordings:**
- What recording system did you use? (e.g., SpikeGLX, OpenEphys, Intan, Blackrock, Neuralynx, Axona)
- How many probes/electrodes per session?
- Did you do spike sorting? What software? (Kilosort, Phy, CellExplorer, MountainSort)
- Is there LFP data separate from the raw recording?

**About imaging:**
- What microscope/acquisition software? (ScanImage, Scanbox, Bruker, Inscopix, Miniscope)
- One-photon or two-photon?
- Did you run segmentation? What software? (Suite2p, CaImAn, CNMFE, EXTRACT)
- Single plane or multi-plane?

**About behavior:**
- Is there pose estimation? (DeepLabCut, SLEAP, LightningPose)
- Video recordings? How many cameras?
- Trial structure? What defines a trial?
- Stimulus presentation? What software? (PsychoPy, Bpod, Arduino)
- Task events? (licks, rewards, tone presentations, etc.)

**About raw vs. processed data:**
- Are there processed/analyzed files in addition to raw data?
- If the user mentions or provides processed data (e.g., trialized MATLAB structs, averaged
  traces, pre-computed rate maps, data split by condition), ask whether the raw acquisition
  files are also available.
  > I notice the data appears to be processed — for example, split into trials / averaged
  > across conditions / saved as a custom .mat struct. Do you also have the raw files as
  > they came off the recording system (e.g., the original SpikeGLX .bin, OpenEphys .dat,
  > ScanImage .tif, etc.)? Raw acquisition files are ideal for NWB because they preserve
  > the full recording and are in a standardized format that our tools handle natively.
- If raw data is available, prefer it. Explain briefly why (standardized format, full time
  series, no assumptions about analysis).
- If raw data is NOT available (deleted, proprietary format only, contains PHI, etc.),
  that's fine — proceed with the processed data. Don't pressure the user.
- If the user isn't sure what they have, help them figure it out during Phase 2 inspection.

**About organization:**
- How are files organized? One folder per session? Per subject?
- Is there a naming convention?
- Approximately how many sessions total?

**About existing resources (always ask these):**
- Is there a manuscript, preprint, or published paper describing this data?
  (If yes, get the DOI or URL — this helps with experiment_description and related_publications)
- Is this data already publicly available in any non-NWB format? (e.g., on Figshare, Zenodo,
  institutional repository, or another archive)
- Do you have existing analysis code for this data? (e.g., MATLAB scripts, Python notebooks)
  These often reveal data structure, variable names, and processing steps that inform the conversion.
- Do you have any code that reads or converts this data to another format?
  (Existing readers save significant reverse-engineering effort)

### Fetching Publication Details

When the user provides a DOI, PMID, PMC ID, or publication URL, use the paper fetcher tool
to retrieve the full text (or abstract). This is extremely valuable for understanding the
experiment, data modalities, recording parameters, and subject details.

```bash
python3 <skill_dir>/tools/fetch_paper.py "<identifier>" --extract methods
```

`<skill_dir>` is this skill's base directory. The script uses only the standard library.

The tool accepts DOIs (e.g., `10.1038/s41586-019-1234-5`), PMIDs (e.g., `31234567`),
PMC IDs (e.g., `PMC6789012`), or URLs from doi.org, PubMed, or PMC.

**What to extract from the paper:**
1. **Methods section** (`--extract methods`): Recording systems, file formats, number of
   subjects/sessions, experimental protocols, data acquisition parameters
2. **Abstract** (`--extract abstract`): High-level experiment description for `experiment_description`
3. **Full text** (no `--extract` flag): When you need comprehensive details

**How to use the information:**
- Pre-fill the experiment description from the abstract
- Identify data modalities and recording systems from methods
- Extract subject counts, species, and session details
- Find stimulus/behavioral task descriptions
- Get the DOI for `related_publications` (format: `"doi:10.xxxx/xxxxx"`)
- Look for mentions of data availability statements that may link to existing public data

After fetching, confirm key details with the user — papers may describe a larger study
than what the user is converting, or parameters may have changed.

**About subjects (collect early to plan per-subject metadata):**
- How many subjects are in this dataset?
- Do you have a spreadsheet or file with subject information?
- For each subject, we'll need: subject_id, date of birth (or age at each session),
  species (Latin binomial, e.g., "Mus musculus"), sex, genotype, and ideally weight.
- Are there different experimental groups (e.g., different genotypes, treatment vs. control)?

### What to Record

After this phase, update `conversion_notes.md` with:

```markdown
# Conversion Notes

## Experiment Overview
[Brief description of the experiment]

## Data Streams
| Stream | Format | Recording System | File Pattern | NeuroConv Interface? |
|--------|--------|-----------------|--------------|---------------------|
| Raw ephys | SpikeGLX .bin | Neuropixel | *_g0_t0.imec0.ap.bin | SpikeGLXRecordingInterface (stream_id="imec0.ap") |
| LFP | SpikeGLX .bin | Neuropixel | *_g0_t0.imec0.lf.bin | SpikeGLXRecordingInterface (stream_id="imec0.lf") |
| Spike sorting | Phy | Kilosort+Phy | phy/ folder | PhySortingInterface |
| Behavior | .txt files | Custom | *position.txt, *licks.txt | Custom needed |

## Directory Structure
[Description or tree output]

## Sessions
- Number of subjects: X
- Number of sessions: ~Y
- Session naming convention: ...

## Existing Resources
- Publication: [DOI or "not yet published"]
- Existing public data: [URL or "none"]
- Analysis code: [URL or path or "none"]
- Existing data readers: [description or "none"]
- Data source: [local path / Google Drive: <url> → local copy or mount at <path>]

## Subjects
| subject_id | species | sex | date_of_birth | genotype | weight | group |
|------------|---------|-----|---------------|----------|--------|-------|
| ... | Mus musculus | M | 2019-10-22 | C57BL/6J | 25 g | control |

## Delivery Mode
Single repo | Stacked PRs (branch order: setup, ...)

## Open Questions
- [ ] ...
```

### Push Phase 1 Results

In stacked mode, first create the `setup` branch (`git checkout -b setup`) and push it with
`git push -u origin HEAD` here and in later phases.

After writing `conversion_notes.md`, commit and push:
```bash
git add conversion_notes.md
git commit -m "Phase 1: experiment discovery — data streams and directory structure"
if git remote get-url origin &>/dev/null; then git push; fi
```
