from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

# Path to the v2 database file (side-by-side with this script by default)
DB_PATH = (Path(__file__).parent / "biking_catalog_v2.db").resolve()


def get_connection() -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys enabled."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _now_iso() -> str:
    """Current UTC time as an ISO-8601 string."""
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def init_db() -> None:
    """Create the v2 schema if it doesn't exist."""
    conn = get_connection()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS videos (
            id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            video_key            TEXT NOT NULL,           -- e.g. GX012345
            camera               TEXT,                    -- gopro_hero12, insta360_x4, etc.
            file_name            TEXT NOT NULL,
            file_path            TEXT NOT NULL UNIQUE,
            file_hash            TEXT,                    -- optional, for dedupe
            recorded_at          TEXT,                    -- optional ISO timestamp

            ingestion_status     TEXT NOT NULL DEFAULT 'unreviewed', -- unreviewed | in_progress | done
            last_reviewed_second INTEGER,                -- where you left off

            created_at           TEXT NOT NULL,
            updated_at           TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS annotations (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id    INTEGER NOT NULL,
            scope       TEXT NOT NULL,        -- video | instant | span
            start_sec   INTEGER,
            end_sec     INTEGER,
            text        TEXT NOT NULL,
            source      TEXT NOT NULL DEFAULT 'manual', -- manual, asr, cv_model_v1, etc.
            created_at  TEXT NOT NULL,

            FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_videos_video_key
            ON videos (video_key);

        CREATE INDEX IF NOT EXISTS idx_annotations_video
            ON annotations (video_id);

        CREATE INDEX IF NOT EXISTS idx_annotations_video_time
            ON annotations (video_id, start_sec);
        """
    )

    conn.commit()
    conn.close()


def compute_file_hash(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute a SHA-1 hash of a file for dedupe / integrity checks."""
    h = hashlib.sha1()
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def upsert_video_from_path(
    file_path: Path,
    camera: Optional[str] = None,
    compute_hash_flag: bool = False,
) -> int:
    """
    Ensure there's a row in `videos` for this file.
    Returns the video id (PK).

    - video_key is derived from the file stem (e.g. GX012345).
    - if file_path already exists, we update camera and updated_at.
    """
    conn = get_connection()
    cur = conn.cursor()

    file_path = file_path.resolve()
    file_name = file_path.name
    video_key = file_path.stem
    now = _now_iso()
    file_hash = None

    if compute_hash_flag:
        file_hash = compute_file_hash(file_path)

    # Try update first
    cur.execute(
        """
        UPDATE videos
        SET camera = COALESCE(:camera, camera),
            updated_at = :updated_at
        WHERE file_path = :file_path;
        """,
        {
            "camera": camera,
            "updated_at": now,
            "file_path": str(file_path),
        },
    )

    if cur.rowcount == 0:
        cur.execute(
            """
            INSERT INTO videos (
                video_key, camera, file_name, file_path,
                file_hash, ingestion_status,
                created_at, updated_at
            ) VALUES (
                :video_key, :camera, :file_name, :file_path,
                :file_hash, 'unreviewed',
                :created_at, :updated_at
            );
            """,
            {
                "video_key": video_key,
                "camera": camera,
                "file_name": file_name,
                "file_path": str(file_path),
                "file_hash": file_hash,
                "created_at": now,
                "updated_at": now,
            },
        )

    # Return id
    cur.execute("SELECT id FROM videos WHERE file_path = ?;", (str(file_path),))
    row = cur.fetchone()
    conn.commit()
    conn.close()

    return int(row["id"])


VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".insv", ".360"}


def scan_directory_for_videos(
    root: Path,
    camera: Optional[str] = None,
    compute_hash_flag: bool = False,
) -> int:
    """
    Recursively scan `root` for video files and upsert them into the DB.
    Returns how many *new* rows were inserted.
    """
    root = root.expanduser().resolve()

    conn = get_connection()
    cur = conn.cursor()

    inserted = 0

    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() not in VIDEO_EXTENSIONS:
            continue

        file_path = str(path.resolve())

        # check if exists
        cur.execute("SELECT id FROM videos WHERE file_path = ?;", (file_path,))
        row = cur.fetchone()
        if row:
            # already known, maybe update camera & updated_at
            now = _now_iso()
            cur.execute(
                """
                UPDATE videos
                SET camera = COALESCE(:camera, camera),
                    updated_at = :updated_at
                WHERE id = :id;
                """,
                {
                    "camera": camera,
                    "updated_at": now,
                    "id": row["id"],
                },
            )
        else:
            # new video
            conn.commit()  # flush any prior changes
            upsert_video_from_path(path, camera=camera, compute_hash_flag=compute_hash_flag)
            inserted += 1
            conn = get_connection()
            cur = conn.cursor()

    conn.commit()
    conn.close()
    return inserted
