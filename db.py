from __future__ import annotations

import sqlite3
from pathlib import Path

# 👉 CHANGE THIS if your drive mounts somewhere else
DB_PATH = Path("/Volumes/My Passport/biking_catalog.db")


def get_connection() -> sqlite3.Connection:
    """
    Open a SQLite connection to the DB on your external drive.
    Ensures parent directory exists and enables foreign keys.
    """
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    """
    Create tables if they don't exist.

    This is the "clean" schema, meant to be run when you first start using
    the catalog (or after deleting the old DB file).
    """
    conn = get_connection()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS videos (
            video_id         TEXT PRIMARY KEY,          -- e.g. GX012345
            file_name        TEXT NOT NULL,             -- GX012345.MP4
            file_path        TEXT NOT NULL,             -- full path on disk
            date_recorded    TEXT,                      -- ISO string, optional
            duration_seconds INTEGER,

            season           TEXT,                      -- winter/spring/summer/fall
            borough          TEXT,
            neighborhood     TEXT,

            audio_quality    INTEGER,                   -- 1–5 stars
            audio_profile    TEXT,                      -- e.g. "clear,wind_noise"
                                                        -- labels from:
                                                        --   clear, scratchy, wind_noise, no_audio

            time_of_day      TEXT,                      -- morning/day/evening/night/indoor
            low_light        INTEGER,                   -- 0/1
            blurry           INTEGER,                   -- 0/1

            weather          TEXT,                      -- e.g. "sunny,windy"
                                                        -- labels from:
                                                        --   sunny, sunset, rainy, cloudy,
                                                        --   foggy, windy, wet, snowy

            notes            TEXT                       -- free-form observations
        );

        CREATE TABLE IF NOT EXISTS video_moments (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id          TEXT NOT NULL,
            timestamp_seconds INTEGER NOT NULL,
            duration_seconds  INTEGER,
            event_type        TEXT NOT NULL,
            description       TEXT,
            tags              TEXT,

            CONSTRAINT fk_video
                FOREIGN KEY (video_id)
                REFERENCES videos (video_id)
                ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_moments_event_type
            ON video_moments (event_type);

        CREATE INDEX IF NOT EXISTS idx_moments_video_ts
            ON video_moments (video_id, timestamp_seconds);
        """
    )

    conn.commit()
    conn.close()
