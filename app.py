from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from rich import print
from rich.table import Table

from db import get_connection, init_db as _init_db

app = typer.Typer(help="Biking video catalog CLI")


# ---------- Helpers ----------


def format_timecode(seconds: Optional[int]) -> str:
    """Convert plain seconds to HH:MM:SS timecode."""
    if seconds is None:
        return ""
    if seconds < 0:
        return "00:00:00"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def parse_time_to_seconds(time_str: str) -> int:
    """
    Parse a time string into seconds.

    Supported formats:
      - "5" or "42"          -> seconds
      - "1:23" or "01:23"    -> minutes:seconds
      - "1:02:03"            -> hours:minutes:seconds
    """
    time_str = time_str.strip()
    if not time_str:
        raise typer.BadParameter("Time value cannot be empty.")

    # No colon: treat as seconds
    if ":" not in time_str:
        if not time_str.isdigit():
            raise typer.BadParameter(
                f"Invalid time '{time_str}'. Use formats like 87, 1:27, 00:01:27."
            )
        return int(time_str)

    parts = time_str.split(":")
    if not all(p.isdigit() for p in parts):
        raise typer.BadParameter(
            f"Invalid time '{time_str}'. Only digits and ':' are allowed."
        )

    if len(parts) == 2:
        # mm:ss
        minutes = int(parts[0])
        seconds = int(parts[1])
        total = minutes * 60 + seconds
    elif len(parts) == 3:
        # hh:mm:ss
        hours = int(parts[0])
        minutes = int(parts[1])
        seconds = int(parts[2])
        total = hours * 3600 + minutes * 60 + seconds
    else:
        raise typer.BadParameter(
            f"Invalid time '{time_str}'. Use s, m:ss, or h:mm:ss formats."
        )

    return total


# ---------- Commands ----------


@app.command("init-db")
def init_db_cmd() -> None:
    """Initialize the SQLite database with the current schema."""
    _init_db()
    print("[green]Database initialized.[/green]")


@app.command("add-video")
def add_video(
    file_path: Path = typer.Argument(..., help="Path to the video file"),
    season: Optional[str] = typer.Option(None, help="winter/spring/summer/fall"),
    borough: Optional[str] = typer.Option(None),
    neighborhood: Optional[str] = typer.Option(None),
    audio_quality: Optional[int] = typer.Option(
        None,
        help="1–5 star rating for general audio quality",
    ),
    audio_profile: Optional[str] = typer.Option(
        None,
        help='Comma-separated audio labels, e.g. "clear,wind_noise" '
        "(clear, scratchy, wind_noise, no_audio)",
    ),
    time_of_day: Optional[str] = typer.Option(
        None, help="morning/day/evening/night/indoor"
    ),
    low_light: bool = typer.Option(
        False, help="Mark this video as low-light footage"
    ),
    blurry: bool = typer.Option(
        False, help="Mark this video as generally blurry"
    ),
    weather: Optional[str] = typer.Option(
        None,
        help='Comma-separated weather labels, e.g. "sunny,windy" '
        "(sunny, sunset, rainy, cloudy, foggy, windy, wet, snowy)",
    ),
    notes: Optional[str] = typer.Option(None),
) -> None:
    """
    Register a video in the catalog.

    Example:
      python app.py add-video /Volumes/MyPassport/GX012345.MP4 \
        --season winter --borough Manhattan \
        --audio-quality 4 \
        --audio-profile clear,wind_noise \
        --time-of-day night \
        --low-light \
        --weather sunny,windy
    """
    conn = get_connection()
    cur = conn.cursor()

    file_path = file_path.expanduser().resolve()
    file_name = file_path.name
    video_id = file_path.stem  # e.g. GX012345 from GX012345.MP4

    # Normalize audio_profile (strip spaces)
    audio_profile_norm = None
    if audio_profile:
        parts = [p.strip() for p in audio_profile.split(",") if p.strip()]
        audio_profile_norm = ",".join(parts) if parts else None

    # Normalize weather
    weather_norm = None
    if weather:
        parts = [p.strip() for p in weather.split(",") if p.strip()]
        weather_norm = ",".join(parts) if parts else None

    # Upsert pattern: try update, if no rows affected then insert
    cur.execute(
        """
        UPDATE videos
        SET file_name = :file_name,
            file_path = :file_path,
            season = :season,
            borough = :borough,
            neighborhood = :neighborhood,
            audio_quality = :audio_quality,
            audio_profile = :audio_profile,
            time_of_day = :time_of_day,
            low_light = :low_light,
            blurry = :blurry,
            weather = :weather,
            notes = :notes
        WHERE video_id = :video_id;
        """,
        {
            "video_id": video_id,
            "file_name": file_name,
            "file_path": str(file_path),
            "season": season,
            "borough": borough,
            "neighborhood": neighborhood,
            "audio_quality": audio_quality,
            "audio_profile": audio_profile_norm,
            "time_of_day": time_of_day,
            "low_light": 1 if low_light else 0,
            "blurry": 1 if blurry else 0,
            "weather": weather_norm,
            "notes": notes,
        },
    )

    if cur.rowcount == 0:
        cur.execute(
            """
            INSERT INTO videos (
                video_id, file_name, file_path,
                season, borough, neighborhood,
                audio_quality, audio_profile,
                time_of_day, low_light, blurry,
                weather, notes
            ) VALUES (
                :video_id, :file_name, :file_path,
                :season, :borough, :neighborhood,
                :audio_quality, :audio_profile,
                :time_of_day, :low_light, :blurry,
                :weather, :notes
            );
            """,
            {
                "video_id": video_id,
                "file_name": file_name,
                "file_path": str(file_path),
                "season": season,
                "borough": borough,
                "neighborhood": neighborhood,
                "audio_quality": audio_quality,
                "audio_profile": audio_profile_norm,
                "time_of_day": time_of_day,
                "low_light": 1 if low_light else 0,
                "blurry": 1 if blurry else 0,
                "weather": weather_norm,
                "notes": notes,
            },
        )

    conn.commit()
    conn.close()

    print(f"[green]Added/updated video[/green] {video_id} ({file_name})")


@app.command("add-moment")
def add_moment(
    video_id: str = typer.Argument(..., help="Video ID, e.g. GX012345"),
    time: str = typer.Argument(
        ..., help="Time into the video: e.g. 87, 1:27, 00:01:27"
    ),
    event_type: str = typer.Argument(..., help="e.g. taxi_cutoff, dog_crossing"),
    description: Optional[str] = typer.Option(None),
    tags: Optional[str] = typer.Option(
        None, help='Comma-separated tags like "yellow_taxi,madison_ave"'
    ),
    duration: Optional[str] = typer.Option(
        None,
        "--duration",
        "-d",
        help="Optional duration: 3, 0:05, 1:00, 00:00:05, etc.",
    ),
) -> None:
    """
    Add a timestamped moment to a video.
    """
    conn = get_connection()
    cur = conn.cursor()

    # Ensure the video exists
    cur.execute("SELECT 1 FROM videos WHERE video_id = ?;", (video_id,))
    if cur.fetchone() is None:
        print(f"[red]Video ID {video_id} not found. Add it with add-video first.[/red]")
        conn.close()
        raise typer.Exit(code=1)

    try:
        timestamp_seconds = parse_time_to_seconds(time)
    except typer.BadParameter as e:
        conn.close()
        raise e

    duration_seconds: Optional[int] = None
    if duration is not None:
        try:
            duration_seconds = parse_time_to_seconds(duration)
        except typer.BadParameter as e:
            conn.close()
            raise e

    cur.execute(
        """
        INSERT INTO video_moments (
            video_id, timestamp_seconds, duration_seconds,
            event_type, description, tags
        ) VALUES (
            :video_id, :timestamp_seconds, :duration_seconds,
            :event_type, :description, :tags
        );
        """,
        {
            "video_id": video_id,
            "timestamp_seconds": timestamp_seconds,
            "duration_seconds": duration_seconds,
            "event_type": event_type,
            "description": description,
            "tags": tags,
        },
    )

    conn.commit()
    conn.close()

    duration_str = (
        f" for {format_timecode(duration_seconds)}"
        if duration_seconds is not None
        else ""
    )

    print(
        f"[green]Added moment[/green] {event_type} at "
        f"{format_timecode(timestamp_seconds)}{duration_str} in video {video_id}"
    )


@app.command("find-events")
def find_events(
    event_type: str = typer.Argument(..., help="Event type to search for"),
) -> None:
    """List all video moments of a given type."""
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        SELECT
            v.file_name,
            v.video_id,
            m.timestamp_seconds,
            m.duration_seconds,
            m.description,
            m.tags
        FROM video_moments m
        JOIN videos v ON v.video_id = m.video_id
        WHERE m.event_type = ?
        ORDER BY v.file_name, m.timestamp_seconds;
        """,
        (event_type,),
    )

    rows = cur.fetchall()
    conn.close()

    if not rows:
        print(f"[yellow]No events found for type '{event_type}'.[/yellow]")
        return

    table = Table(title=f"Events of type '{event_type}'")
    table.add_column("File")
    table.add_column("Video ID")
    table.add_column("Timecode")
    table.add_column("Duration")
    table.add_column("Seconds", justify="right")
    table.add_column("Description")
    table.add_column("Tags")

    for row in rows:
        ts = row["timestamp_seconds"]
        dur = row["duration_seconds"]
        table.add_row(
            row["file_name"],
            row["video_id"],
            format_timecode(ts),
            format_timecode(dur),
            str(ts),
            row["description"] or "",
            row["tags"] or "",
        )

    print(table)


@app.command("stats")
def stats(
    event_type: str = typer.Argument(..., help="Event type to count"),
) -> None:
    """Count how many times an event type appears across all videos."""
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        "SELECT COUNT(*) AS count FROM video_moments WHERE event_type = ?;",
        (event_type,),
    )
    count = cur.fetchone()["count"]

    cur.execute(
        """
        SELECT COUNT(DISTINCT video_id) AS videos
        FROM video_moments
        WHERE event_type = ?;
        """,
        (event_type,),
    )
    videos = cur.fetchone()["videos"]

    conn.close()

    print(
        f"[cyan]{event_type}[/cyan]: [bold]{count}[/bold] events "
        f"across [bold]{videos}[/bold] videos."
    )


@app.command("db-stats")
def db_stats() -> None:
    """Show basic stats about videos and moments in the catalog."""
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) AS c FROM videos;")
    videos_count = cur.fetchone()["c"]

    cur.execute("SELECT COUNT(*) AS c FROM video_moments;")
    moments_count = cur.fetchone()["c"]

    cur.execute(
        """
        SELECT event_type, COUNT(*) AS c
        FROM video_moments
        GROUP BY event_type
        ORDER BY c DESC;
        """
    )
    per_type = cur.fetchall()

    conn.close()

    print(f"[bold]{videos_count}[/bold] videos in catalog.")
    print(f"[bold]{moments_count}[/bold] moments logged.\n")

    if per_type:
        table = Table(title="Moments per event_type")
        table.add_column("event_type")
        table.add_column("count", justify="right")
        for row in per_type:
            table.add_row(row["event_type"], str(row["c"]))
        print(table)
    else:
        print("[yellow]No moments logged yet.[/yellow]")


@app.command("list-videos")
def list_videos() -> None:
    """List all videos in the catalog."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT
            video_id,
            file_name,
            season,
            borough,
            neighborhood,
            audio_quality,
            audio_profile,
            time_of_day,
            low_light,
            blurry,
            weather,
            notes
        FROM videos
        ORDER BY file_name;
        """
    )
    rows = cur.fetchall()
    conn.close()

    if not rows:
        print("[yellow]No videos found.[/yellow]")
        return

    table = Table(title="Videos")
    table.add_column("video_id")
    table.add_column("file_name")
    table.add_column("season")
    table.add_column("borough")
    table.add_column("neighborhood")
    table.add_column("audio_q")
    table.add_column("audio_profile")
    table.add_column("time_of_day")
    table.add_column("low_light")
    table.add_column("blurry")
    table.add_column("weather")
    table.add_column("notes")

    for r in rows:
        table.add_row(
            r["video_id"],
            r["file_name"],
            r["season"] or "",
            r["borough"] or "",
            r["neighborhood"] or "",
            "" if r["audio_quality"] is None else str(r["audio_quality"]),
            r["audio_profile"] or "",
            r["time_of_day"] or "",
            "yes" if r["low_light"] else "",
            "yes" if r["blurry"] else "",
            r["weather"] or "",
            (r["notes"] or "")[:60],
        )

    print(table)


@app.command("list-moments")
def list_moments(video_id: str = typer.Argument(...)) -> None:
    """List all moments for a given video."""
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("SELECT file_name FROM videos WHERE video_id = ?;", (video_id,))
    vid = cur.fetchone()
    if not vid:
        print(f"[red]Video ID {video_id} not found.[/red]")
        conn.close()
        raise typer.Exit(code=1)

    cur.execute(
        """
        SELECT id, timestamp_seconds, duration_seconds,
               event_type, description, tags
        FROM video_moments
        WHERE video_id = ?
        ORDER BY timestamp_seconds;
        """,
        (video_id,),
    )
    rows = cur.fetchall()
    conn.close()

    if not rows:
        print(
            f"[yellow]No moments logged for video {video_id} ({vid['file_name']}).[/yellow]"
        )
        return

    table = Table(title=f"Moments for {video_id} ({vid['file_name']})")
    table.add_column("id", justify="right")
    table.add_column("Timecode")
    table.add_column("Duration")
    table.add_column("Seconds", justify="right")
    table.add_column("event_type")
    table.add_column("description")
    table.add_column("tags")

    for r in rows:
        ts = r["timestamp_seconds"]
        dur = r["duration_seconds"]
        table.add_row(
            str(r["id"]),
            format_timecode(ts),
            format_timecode(dur),
            str(ts),
            r["event_type"],
            r["description"] or "",
            r["tags"] or "",
        )

    print(table)


@app.command("has-video")
def has_video(video_id: str = typer.Argument(...)) -> None:
    """Check whether a video_id exists in the catalog."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT file_name FROM videos WHERE video_id = ?;", (video_id,))
    row = cur.fetchone()
    conn.close()

    if row:
        print(f"[green]Found[/green] {video_id} ({row['file_name']})")
    else:
        print(f"[red]Video ID {video_id} not found.[/red]")


if __name__ == "__main__":
    app()
