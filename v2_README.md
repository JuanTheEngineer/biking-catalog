# Biking Catalog v2

Biking Catalog v2 is a small, local-first cataloging tool for raw POV biking footage.  
It tracks raw video files in one or more directories, and lets you annotate what happens in each video using a simple desktop UI.

The system is built around:

- A minimal SQLite schema for **videos** and **annotations**.
- A small **service layer** for programmatic access.
- A **CLI** for scripted workflows.
- A **Tkinter GUI** for interactive “annotation mode”.

It is designed to be extended later with NLP, embeddings, or computer vision, without changing the core data model.

---

## Description

The project is organized into three main layers:

- **Persistence**: [`v2_db.py`](./v2_db.py) defines the SQLite schema and filesystem scanning logic.
- **Service layer**: [`v2_service.py`](./v2_service.py) exposes a stable Python API for listing videos, adding annotations, and updating ingestion state.
- **UX layers**:
  - CLI in [`v2_app.py`](./v2_app.py) using [Typer](https://typer.tiangolo.com/) and [Rich](https://rich.readthedocs.io/).
  - Desktop UI in [`v2_gui.py`](./v2_gui.py) using [Tkinter’s](https://docs.python.org/3/library/tkinter.html) `ttk` widgets.

You can:

- Register raw videos by scanning one or more directories.
- Track ingestion status for each video (`unreviewed`, `in_progress`, `done`).
- Open a single video in “annotation mode” and add:
  - **Video-level** notes.
  - **Instant** annotations at a single point in time.
  - **Span** annotations across a time range.
- See all annotations for a video, and a simple global annotation count.

The core entities are:

- `videos` — one per file on disk.
- `annotations` — one per narrated comment tied to a video and optional timestamps.

---

## Interesting Techniques

This project is intentionally small, but it uses a few patterns and APIs that are useful in larger systems:

1. **SQLite with explicit foreign key enforcement**

   [`v2_db.py`](./v2_db.py) enables SQLite foreign keys via `PRAGMA foreign_keys = ON`, and uses [`sqlite3.Row`](https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.row_factory) as `row_factory` for dict-like access from queries. This keeps the schema simple while still enforcing basic integrity between `videos` and `annotations`.

2. **Path-based, configurable database location**

   The `DB_PATH` in [`v2_db.py`](./v2_db.py) is a [`pathlib.Path`](https://docs.python.org/3/library/pathlib.html) that can be changed at runtime. The GUI lets users pick or create a DB file, then updates `v2_db.DB_PATH` and calls `init_db()`. This pattern makes it easy to move the database between disks (e.g., laptop SSD vs external drive).

3. **Layered architecture: DB → service → CLI/GUI**

   [`v2_service.py`](./v2_service.py) sits on top of the raw DB functions and exposes higher-level operations:

   - `list_videos(status=...)`
   - `set_ingestion_status(video_ref, status)`
   - `add_annotation(...)`
   - `list_annotations(video_ref)`

   Both the CLI ([`v2_app.py`](./v2_app.py)) and GUI ([`v2_gui.py`](./v2_gui.py)) call into this service layer. This keeps SQL out of the UI and makes future refactors (e.g., swapping SQLite for another backend) localized.

4. **Flexible time parsing with simple formats**

   The service layer provides a helper that parses human-friendly time strings into seconds:

   - `10`, `42`
   - `1:27` (mm:ss)
   - `00:01:27` (hh:mm:ss)

   This approach keeps the UI and CLI free from time parsing logic while letting users annotate quickly.

5. **Typer-based CLI with typed commands**

   [`v2_app.py`](./v2_app.py) uses [Typer](https://typer.tiangolo.com/) (which builds on `click`) to define explicit, typed commands like:

   - `init-db`
   - `scan-dir`
   - `list-videos`
   - `set-status`
   - `add-annotation`
   - `list-annotations`

   This yields readable, self-documenting CLI entrypoints and nice `--help` output with minimal boilerplate.

6. **Rich-powered terminal tables**

   The CLI uses [Rich](https://rich.readthedocs.io/en/stable/tables.html) tables (`rich.table.Table`) to present video and annotation data in a more readable format than raw `print()`. This improves the developer UX for scripting and inspection.

7. **Tkinter `ttk` UI with dynamic controls**

   [`v2_gui.py`](./v2_gui.py) uses `ttk` widgets from [Tkinter](https://docs.python.org/3/library/tkinter.ttk.html) to implement:

   - A `Notebook` with multiple tabs (Videos, Annotations Overview).
   - A `Treeview` for listing videos and annotations.
   - A separate `Toplevel` window for per-video annotation mode.
   - Dynamic enable/disable behavior for sliders based on the selected annotation scope.

   The “annotation mode” window uses two sliders to represent **instant** and **span** selection patterns, with live updates of formatted timecodes.

8. **Simple JSON-based configuration**

   [`v2_gui.py`](./v2_gui.py) persists configuration (DB path and sync directories) in a JSON file (`biking_catalog_v2_config.json`) using the standard [`json`](https://docs.python.org/3/library/json.html) library. This is a small but pragmatic way to avoid hard-coding paths or requiring environment variables.

---

## Non-obvious Technologies and Libraries

These are the parts that might be interesting to a mid-level developer who hasn’t used them deeply before:

- **[Typer](https://typer.tiangolo.com/)**  
  A modern CLI library that leverages type hints to generate nice help messages, parse options, and validate input. It’s used in [`v2_app.py`](./v2_app.py) to define commands concisely.

- **[Rich](https://rich.readthedocs.io/)**  
  A library for rendering rich text and tables to the terminal. It’s used here for displaying tabular data (videos and annotations) in a more readable way from the CLI.

- **[Tkinter + ttk](https://docs.python.org/3/library/tkinter.html)**  
  The built-in Python GUI toolkit. The code relies on `ttk.Notebook`, `ttk.Treeview`, `ttk.Scale`, `ttk.LabelFrame`, and `Toplevel` windows to build a basic but functional desktop app without external GUI frameworks.

- **[`sqlite3` row factories](https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.row_factory)**  
  The DB layer uses `conn.row_factory = sqlite3.Row` so rows can be accessed as mappings (`row["column_name"]`), which simplifies mapping results into `dict` objects the service layer returns.

- **[`pathlib`](https://docs.python.org/3/library/pathlib.html)**  
  Paths and DB locations are handled with `Path.resolve()`, `Path.expanduser()`, and joined paths rather than raw strings, which tends to reduce path bugs and increases portability.

> Fonts: The GUI uses the default fonts provided by the host OS through Tkinter. No custom font files or font libraries are referenced directly in this project.

---

## Project Structure

```text
.
├── README.md                    # This file
├── app.py                       # v1 CLI (legacy)
├── db.py                        # v1 DB schema (legacy)
├── gui.py                       # v1 Tkinter GUI (legacy)
├── v2_db.py                     # SQLite setup + scanning for raw videos
├── v2_service.py                # Service layer API (videos + annotations)
├── v2_app.py                    # Typer-based CLI for v2
├── v2_gui.py                    # Tkinter-based desktop UI for v2
├── biking_catalog_v2.db         # (optional) SQLite DB file created at runtime
└── biking_catalog_v2_config.json# (optional) JSON config file created at runtime
```

- **Root Python files**  
  The v2 implementation lives in [`v2_db.py`](./v2_db.py), [`v2_service.py`](./v2_service.py), [`v2_app.py`](./v2_app.py), and [`v2_gui.py`](./v2_gui.py). The v1 files ([`app.py`](./app.py), [`db.py`](./db.py), [`gui.py`](./gui.py)) can coexist during migration.

- **Database file (`biking_catalog_v2.db`)**  
  The actual DB file can live anywhere. The GUI lets you pick or create it, and updates `v2_db.DB_PATH` accordingly.

- **Config file (`biking_catalog_v2_config.json`)**  
  Stores the DB path and the list of sync directories so you do not need to re-enter them on each run.

---

## How to Use

### 1. Prerequisites

- Python 3.9+ (standard library only, plus Typer and Rich for the CLI).
- A virtual environment is recommended.

Install dependencies:

```bash
python -m venv .venv
source .venv/bin/activate   # On Windows: .venv\Scripts\activate

pip install typer[all] rich
```

Tkinter is part of the standard Python distribution on most platforms.  
If it’s missing, you may need to install the OS-specific Tk libraries.

---

### 2. Initialize or select a database (GUI)

Run the desktop UI:

```bash
python v2_gui.py
```

Then:

1. In the **Database** box at the top:
   - Click **“New DB…”** to create a new `biking_catalog_v2.db`, or
   - Click **“Open Existing…”** to select an existing DB.
2. The status label will show the active DB path.

Internally, this sets [`v2_db.DB_PATH`](./v2_db.py) and runs `init_db()`.

---

### 3. Configure sync directories

In the GUI:

1. Click **“Manage Sync Dirs…”** in the top-right **Sync** box.
2. Add one or more entries:
   - **Root**: the root directory where raw footage lives (e.g. `/Volumes/SSD/Raw/GoPro`).
   - **Camera** (optional): a label like `gopro_hero12` or `insta360_x4`.
3. These are saved in `biking_catalog_v2_config.json` for future sessions.

When you click **“Sync Now”**, each sync directory is scanned using `scan_dir()` from [`v2_service.py`](./v2_service.py), which in turn calls `scan_directory_for_videos()` in [`v2_db.py`](./v2_db.py).

New video files are inserted into the `videos` table with:

- `ingestion_status = "unreviewed"`.
- `video_key` from the file stem.
- `file_path` as the resolved absolute path.

Existing entries are not overwritten; only `camera` and `updated_at` may be updated.

---

### 4. Browse and filter videos

In the **Videos** tab of the GUI:

- Use the status dropdown to filter by `unreviewed`, `in_progress`, or `done`.
- Click **“Refresh”** to reload the list.

Each row shows:

- `id`, `video_key`, `camera`, `file_name`
- `status`
- `last_reviewed` (formatted `hh:mm:ss`)
- `created_at`

Double-click a row or click **“Annotate Selected”** to open that video in annotation mode.

---

### 5. Annotate a video

Double-click a video in the **Videos** tab, or use **“Annotate Selected”**.  
This opens an **Annotation Window** (`Toplevel`):

At the top:

- Video metadata: `id`, `video_key`, `file_name`.
- Current annotation count for this video.

In the **Create Annotation** panel:

#### Text box

Type your annotation. OS-level voice dictation works here (e.g., macOS dictation) since it’s a normal text widget.

#### Scope

Choose one of the radio buttons:

- **Video** — annotation applies to the whole video (no timestamps).
- **Instant** — annotation is tied to a single point in time.
- **Span** — annotation covers a time range.

#### Time selector

- For **Instant**:
  - Use the **Instant time** slider to choose a position (0–3600 seconds by default).
  - The label shows the selected time formatted as `hh:mm:ss`.
- For **Span**:
  - Use **Span start** and **Span end** sliders.
  - The labels show start and end times in `hh:mm:ss`.
  - Logic ensures `start <= end`.
- For **Video**:
  - All sliders are disabled.

#### Submit

Click **“Submit Annotation”**.

The UI calls `add_annotation()` in [`v2_service.py`](./v2_service.py), which:

- Resolves the video reference.
- Parses the slider value(s) into seconds.
- Inserts a row into `annotations`.
- Optionally updates `last_reviewed_second` on the video.

Below, the **Existing Annotations** table shows:

- `id`, `scope`, `start`, `end`, `text`, `source`, `created_at`.

This data comes from `list_annotations()` in [`v2_service.py`](./v2_service.py).

---

### 6. CLI usage (optional)

If you prefer the terminal, you can also use the CLI defined in [`v2_app.py`](./v2_app.py):

```bash
python v2_app.py init-db
python v2_app.py scan-dir /path/to/raw --camera gopro_hero12
python v2_app.py list-videos --status unreviewed
python v2_app.py add-annotation GX012345 "Taxi cuts me off" --start 1:27
python v2_app.py list-annotations GX012345
```

The CLI is helpful for scripting or batch operations, but the GUI is designed for interactive review.
