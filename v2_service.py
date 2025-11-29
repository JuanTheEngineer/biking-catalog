from __future__ import annotations

from pathlib import Path
from typing import Optional, Tuple, List, Dict

from v2_db import get_connection, init_db as db_init_db, scan_directory_for_videos, _now_iso


# ---------- Time helpers ----------

def parse_time_to_seconds(time_str: Optional[str]) -> Optional[int]:
    """
    Parse a time string into seconds.

    Supported:
      - None / ""      -> None
      - "5", "42"      -> seconds
      - "1:23"         -> mm:ss
      - "01:23:45"     -> hh:mm:ss
    """
    if time_str is None:
        return None
    time_str = time_str.strip()
    if not time_str:
        return None

    if ":" not in time_str:
        if not time_str.isdigit():
            raise ValueError(
                f"Invalid time '{time_str}'. Use formats like 87, 1:27, 00:01:27."
            )
        return int(time_str)

    parts = time_str.split(":")
    if not all(p.isdigit() for p in parts):
        raise ValueError(
            f"Invalid time '{time_str}'. Only digits and ':' are allowed."
        )

    if len(parts) == 2:
        minutes = int(parts[0])
        seconds = int(parts[1])
        return minutes * 60 + seconds
    elif len(parts) == 3:
        hours = int(parts[0])
        minutes = int(parts[1])
        seconds = int(parts[2])
        return hours * 3600 + minutes * 60 + seconds
    else:
        raise ValueError(
            f"Invalid time '{time_str}'. Use s, m:ss, or h:mm:ss formats."
        )


def format_timecode(seconds: Optional[int]) -> str:
    if seconds is None:
        return ""
    if seconds < 0:
        seconds = 0
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


# ---------- Service-level API ----------

def init_db() -> None:
    """Initialize the v2 database (delegates to v2_db.init_db)."""
    db_init_db()


def scan_dir(root: Path, camera: Optional[str] = None, compute_hash: bool = False) -> int:
    """Scan a root directory for video files and add them to the catalog."""
    return scan_directory_for_videos(root, camera=camera, compute_hash_flag=compute_hash)


def list_videos(status: Optional[str] = None) -> List[Dict]:
    """
    Return a list of videos as dicts.
    Optional filter by ingestion_status.
    """
    conn = get_connection()
    cur = conn.cursor()

    if status:
        cur.execute(
            """
            SELECT id, video_key, camera, file_name, ingestion_status,
                   last_reviewed_second, created_at, updated_at
            FROM videos
            WHERE ingestion_status = ?
            ORDER BY created_at DESC;
            """,
            (status,),
        )
    else:
        cur.execute(
            """
            SELECT id, video_key, camera, file_name, ingestion_status,
                   last_reviewed_second, created_at, updated_at
            FROM videos
            ORDER BY created_at DESC;
            """
        )

    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def _resolve_video_id(video_ref: str) -> int:
    """
    Resolve a video reference (numeric id or video_key) to a numeric id.
    Raises ValueError if not found.
    """
    conn = get_connection()
    cur = conn.cursor()

    # first try numeric id
    if video_ref.isdigit():
        cur.execute("SELECT id FROM videos WHERE id = ?;", (int(video_ref),))
        row = cur.fetchone()
        if row:
            conn.close()
            return int(row["id"])

    # fall back to video_key
    cur.execute("SELECT id FROM videos WHERE video_key = ?;", (video_ref,))
    row = cur.fetchone()
    conn.close()

    if not row:
        raise ValueError(f"Video '{video_ref}' not found.")

    return int(row["id"])


def set_ingestion_status(video_ref: str, status: str) -> int:
    """
    Set ingestion_status for a video.
    Returns the numeric video id.
    """
    if status not in {"unreviewed", "in_progress", "done"}:
        raise ValueError("Status must be one of: unreviewed, in_progress, done")

    video_id = _resolve_video_id(video_ref)

    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE videos
        SET ingestion_status = :status,
            updated_at = :updated_at
        WHERE id = :id;
        """,
        {
            "status": status,
            "updated_at": _now_iso(),
            "id": video_id,
        },
    )

    conn.commit()
    conn.close()
    return video_id


def add_annotation(
    video_ref: str,
    text: str,
    start: Optional[str] = None,
    end: Optional[str] = None,
    source: str = "manual",
    update_last_reviewed: bool = True,
) -> Dict:
    """
    Add an annotation for a video, returning a dict with the new annotation.
    - video_ref can be numeric id or video_key.
    - start/end are flexible time strings (or None).
    """
    if not text.strip():
        raise ValueError("Annotation text cannot be empty.")

    video_id = _resolve_video_id(video_ref)

    start_sec = parse_time_to_seconds(start)
    end_sec = parse_time_to_seconds(end)

    if start_sec is None and end_sec is not None:
        raise ValueError("You cannot specify end time without a start time.")

    if start_sec is None and end_sec is None:
        scope = "video"
    elif start_sec is not None and end_sec is None:
        scope = "instant"
    else:
        scope = "span"

    if start_sec is not None and end_sec is not None and end_sec < start_sec:
        raise ValueError("End time cannot be before start time.")

    conn = get_connection()
    cur = conn.cursor()

    now = _now_iso()
    cur.execute(
        """
        INSERT INTO annotations (
            video_id, scope, start_sec, end_sec,
            text, source, created_at
        ) VALUES (
            :video_id, :scope, :start_sec, :end_sec,
            :text, :source, :created_at
        );
        """,
        {
            "video_id": video_id,
            "scope": scope,
            "start_sec": start_sec,
            "end_sec": end_sec,
            "text": text,
            "source": source,
            "created_at": now,
        },
    )

    annotation_id = cur.lastrowid

    if update_last_reviewed:
        last = end_sec if end_sec is not None else start_sec
        if last is not None:
            cur.execute(
                """
                UPDATE videos
                SET last_reviewed_second =
                      CASE
                        WHEN last_reviewed_second IS NULL OR last_reviewed_second < :last
                        THEN :last
                        ELSE last_reviewed_second
                      END,
                    updated_at = :updated_at
                WHERE id = :video_id;
                """,
                {
                    "last": last,
                    "updated_at": now,
                    "video_id": video_id,
                },
            )

    conn.commit()
    conn.close()

    return {
        "id": annotation_id,
        "video_id": video_id,
        "scope": scope,
        "start_sec": start_sec,
        "end_sec": end_sec,
        "text": text,
        "source": source,
        "created_at": now,
    }


def list_annotations(video_ref: str) -> Tuple[Dict, List[Dict]]:
    """
    List annotations for a given video.
    Returns (video_header, annotations_list).
    - video_header has keys: id, video_key, file_name
    - annotations_list is a list of dicts for each annotation.
    """
    video_id = _resolve_video_id(video_ref)

    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        "SELECT id, video_key, file_name FROM videos WHERE id = ?;",
        (video_id,),
    )
    header_row = cur.fetchone()
    if not header_row:
        conn.close()
        raise ValueError(f"Video '{video_ref}' not found.")

    video_header = dict(header_row)

    cur.execute(
        """
        SELECT id, scope, start_sec, end_sec, text, source, created_at
        FROM annotations
        WHERE video_id = ?
        ORDER BY
            CASE WHEN start_sec IS NULL THEN 1 ELSE 0 END,
            start_sec;
        """,
        (video_id,),
    )

    annotations = [dict(r) for r in cur.fetchall()]
    conn.close()

    return video_header, annotations
