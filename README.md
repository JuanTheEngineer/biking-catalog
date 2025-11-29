# 🏙️ Biking Catalog  
### A local CLI tool for cataloging GoPro biking videos and timestamped events

`biking_catalog` is a lightweight Python + SQLite tool designed to help organize NYC biking videos, record timestamped events (like taxi cutoffs, dog crossings, performers, near-misses, etc.), and query those events quickly for editing and storytelling.

The system stores **metadata only** (no video files) and runs entirely on your local drive (MyPassport → 4TB SSD later).

---

# 📦 Features

- 📂 Register videos with rich metadata:
  - season, borough, neighborhood, notes
  - **audio profile** labels (clear, scratchy, wind_noise, no_audio)
  - **time of day**: morning / day / evening / night / indoor
  - **flags**: low-light, blurry
- 🏷️ Log timestamped “moments” with flexible time input:
  - `5`
  - `42`
  - `1:23`
  - `00:01:23`
  - `1:02:03`
- ⏳ Support for **optional duration** for each moment
- 🔎 Search all videos for any event type  
  `python app.py find-events taxi_cutoff`
- 📊 Get statistics  
  `python app.py stats dog_crossing`
- 📈 Inspect database contents with:  
  - `list-videos`
  - `list-moments`
  - `db-stats`
  - `has-video`
- 💾 Uses SQLite (portable, single-file database)
- 🖥️ Optional Tkinter GUI: `python gui.py`
- 🚀 Fast ingestion workflow to help you tag clips ASAP

---

# 🧠 Conceptual Overview

You maintain two tables:

1. **videos**  
   One row per GoPro file with metadata (location, season, audio profile, time of day, low-light / blurry flags, notes…)
2. **video_moments**  
   One row per timestamped moment in a video

Together, these form a **searchable index** of your entire biking archive.

---

# 🗃️ Database Schema (Updated)

```mermaid
erDiagram
    VIDEOS {
        TEXT    video_id PK
        TEXT    file_name
        TEXT    file_path
        TEXT    date_recorded
        INTEGER duration_seconds
        TEXT    season
        TEXT    ride_type
        TEXT    borough
        TEXT    neighborhood
        TEXT    audio_profile      -- e.g. "clear,wind_noise"
        TEXT    time_of_day        -- morning/day/evening/night/indoor
        INTEGER low_light          -- 0/1
        INTEGER blurry             -- 0/1
        TEXT    notes
    }

    VIDEO_MOMENTS {
        INTEGER id PK
        TEXT    video_id FK
        INTEGER timestamp_seconds
        INTEGER duration_seconds
        TEXT    event_type
        TEXT    description
        TEXT    tags
    }

    VIDEOS ||--o{ VIDEO_MOMENTS : "has many"
```

---

# 🧭 User Workflow (Updated & Decoupled)

```mermaid
flowchart TD
    A[Start] --> B[Initialize DB<br/>python app.py init-db]

    %% Ingest Branch
    B --> C[Ingest Videos Anytime<br/>python app.py add-video ...]
    C --> J[Repeat as needed]
    J --> C

    %% Tagging Branch
    B --> D[Watch Clips Anytime<br/>GyroFlow / Premiere]
    D --> E[Notice a Moment<br/>Taxi cutoff, dog, performer, etc.]
    E --> F[Log Moment<br/>python app.py add-moment VIDEO_ID TIME EVENT_TYPE<br/>--duration optional]
    F --> D
    F --> E


    %% Query Branch
    B --> G[Query Catalog Anytime<br/>python app.py find-events EVENT_TYPE]
    G --> H[Get Stats<br/>python app.py stats EVENT_TYPE]
    H --> I[Use Results for Editing<br/>Find clips faster]
```

---

# ⚙️ Installation

### 1. Clone this repo  
```bash
git clone <your_repo_url>
cd biking_catalog
```

### 2. Set up virtual environment  
```bash
python -m venv .venv
source .venv/bin/activate          # macOS/Linux
# OR: .venv\Scripts\activate       # Windows
```

### 3. Install dependencies  
```bash
pip install typer[all] rich
```

(Tkinter is included with standard Python on macOS/Windows.)

### 4. Initialize / migrate database  
```bash
python app.py init-db
```

Your DB will live at (configurable):

```
/Volumes/MyPassport/biking_catalog.db
```

---

# 🚀 Usage (CLI)

## Register a Video

```bash
python app.py add-video /Volumes/MyPassport/GX012345.MP4 \
  --season winter \
  --ride-type night \
  --borough Manhattan \
  --neighborhood "Madison Ave" \
  --audio-profile clear,wind_noise \
  --time-of-day night \
  --low-light \
  --notes "Windy, clear night. Good sound except for gusts."
```

Notes:
- `video_id` is derived automatically from filename (e.g. GX012345)
- `--audio-profile` accepts a comma-separated list of labels:
  - `clear`, `scratchy`, `wind_noise`, `no_audio`
- `--time-of-day` can be: `morning`, `day`, `evening`, `night`, `indoor`
- `--low-light` and `--blurry` are boolean flags (present = true)
- You can re-run this to update metadata (uses UPDATE / INSERT-or-replace logic)

---

## Add a Timestamped Moment  
Supports `s`, `ss`, `m:ss`, `mm:ss`, `h:mm:ss`, `hh:mm:ss`.

```bash
python app.py add-moment GX012345 1:27 taxi_cutoff \
  --description "Yellow cab cuts into lane" \
  --tags "yellow_taxi,madison_ave"
```

With optional duration:

```bash
python app.py add-moment GX012345 1:27 taxi_cutoff \
  --duration 3 \
  --description "Cab blocks lane for 3 seconds"
```

---

## Find All Events of a Type

```bash
python app.py find-events taxi_cutoff
```

---

## Get Statistics

```bash
python app.py stats dog_crossing
```

---

## List All Videos

```bash
python app.py list-videos
```

This will show each video’s:
- season, ride_type, borough, neighborhood  
- time_of_day, low_light / blurry flags  
- audio_profile labels and notes

---

## List All Moments in a Video

```bash
python app.py list-moments GX012345
```

---

## Check if a Video Exists

```bash
python app.py has-video GX012345
```

---

## View Database Summary

```bash
python app.py db-stats
```

Shows:
- total videos  
- total moments  
- moment counts per event type  

---

# 🖥️ Tkinter GUI (Optional)

You can use a simple desktop GUI instead of the CLI for common tasks:

```bash
python gui.py
```

Tabs:

- **Add Video** – pick file, set season/borough, time-of-day, audio profile (checkboxes), low-light & blurry flags, notes.
- **Add Moment** – choose video, time, optional duration, event type, description, tags.
- **Browse Data** – view/filter/sort videos and moments in tables.
- **Help** – quick usage notes.

The GUI and CLI share the same SQLite database.

---

# 🔄 Moving to a New SSD Later

When you get your 4TB SSD:

```bash
cp /Volumes/MyPassport/biking_catalog.db /Volumes/NewSSD/biking_catalog.db
```

Update `DB_PATH` in `db.py`:

```python
DB_PATH = Path("/Volumes/NewSSD/biking_catalog.db")
```

Done. Everything moves cleanly because SQLite is file-based.

---

# 🧬 Evolving the Schema Safely

This project uses a single SQLite file as the **source of truth**. All videos, moments, and metadata live inside:

```
biking_catalog.db
```

If you modify the schema manually, the app will only work if the structure still matches what the code expects. Follow the rules below to evolve the schema safely.

## ☂️ Always Back Up Before Schema Changes

```bash
cp biking_catalog.db biking_catalog_$(date +%Y%m%d_%H%M).bak
```

## ✅ Safe Schema Changes

These are safe and will **not break the app**:

- Add new columns  
  ```sql
  ALTER TABLE video_moments ADD COLUMN my_new_column TEXT;
  ```

- Add indexes  
  ```sql
  CREATE INDEX idx_moment_event ON video_moments(event_type);
  ```

- Add new standalone tables

The app ignores extra columns/tables it doesn't use.

## ❌ Dangerous Schema Changes

These **can break the app**:

- Removing or renaming tables (`videos`, `video_moments`)
- Renaming or deleting required columns
- Changing a column type from INTEGER → TEXT where the app expects integers

If you do this, you may see errors like:  
`no such column`, `datatype mismatch`, or `no such table`.

## 🧪 What `init-db` Does (and Does NOT Do)

- Creates tables **only if they don't exist**  
- Does **not** drop, modify, or repair tables  
- Does **not** migrate schema changes  
- Does **not** restore missing columns  

If you delete the DB file, `init-db` creates a **brand new empty** schema.

## 🛠️ Example: Migrating to Add a New Column

```bash
sqlite3 biking_catalog.db
```

Inside SQLite:

```sql
ALTER TABLE video_moments ADD COLUMN duration_seconds INTEGER;
.quit
```

Existing rows will have `NULL` for the new column, which is fine.

---

# 📦 Moving the Database to a New Location (Safely)

SQLite stores everything in a single portable file.  
You can freely move the database to a new drive or folder.

## 1. Copy the DB to the new location

```bash
cp /Volumes/MyPassport/biking_catalog.db \
   /Volumes/4TBSSD/biking_catalog.db
```

## 2. Update the path in `db.py`

```python
DB_PATH = Path("/Volumes/4TBSSD/biking_catalog.db")
```

## 3. Run any command to verify

```bash
python app.py db-stats
```

You should see all your existing videos and moments.

## ❗ Important Notes

- Do **NOT** run `init-db` on a new empty file unless you *intend* to reset everything.  
- Moving the DB file **never deletes data** unless you overwrite it.  
- You can keep multiple DBs by changing `DB_PATH` when needed.

---

# 🧱 Future Enhancements

- Auto-detect video duration using ffprobe  
- Extract thumbnails at moment timestamps  
- FastAPI-based web dashboard  
- “Clip export” function to automatically cut ranges into new MP4 files  
- Auto-detect weather/season from recording date  
- ML-based event suggestions (detect taxis, dogs, pedestrians)  
- Batch folder ingestion  
- Sync with cloud backup

---

# ❤️ Author

Built for the **NYC Biking Video Production Workflow** — helping you create, organize, search, and edit your best moments faster.
