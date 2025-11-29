from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from rich import print
from rich.table import Table

from v2_service import (
    init_db,
    scan_dir,
    list_videos,
    set_ingestion_status,
    add_annotation,
    list_annotations,
    format_timecode,
)


app = typer.Typer(help="Biking Catalog v2 - raw videos + annotations (CLI)")


@app.command("init-db")
def init_db_cmd() -> None:
    """Initialize the v2 SQLite database (videos + annotations)."""
    init_db()
    print("[green]v2 Database initialized.[/green]")


@app.command("scan-dir")
def scan_dir_cmd(
    root: Path = typer.Argument(..., help="Root directory of raw footage"),
    camera: Optional[str] = typer.Option(
        None,
        help="Camera name to tag these files with (e.g. gopro_hero12, insta360_x4)",
    ),
    compute_hash: bool = typer.Option(
        False,
        "--hash",
        help="Compute file hash for each video (slower, useful for dedupe).",
    ),
) -> None:
    """
    Scan a directory for video files and add them to the catalog as `unreviewed`.

    Example:
      python v2_app.py scan-dir /Volumes/SSD/Raw/GoPro --camera gopro_hero12
    """
    try:
        inserted = scan_dir(root, camera=camera, compute_hash=compute_hash)
    except Exception as e:
        print(f"[red]Error while scanning directory:[/red] {e}")
        raise typer.Exit(code=1)

    if inserted:
        print(f"[green]Discovered {inserted} new video(s).[/green]")
    else:
        print("[yellow]No new videos found.[/yellow]")


@app.command("list-videos")
def list_videos_cmd(
    status: Optional[str] = typer.Option(
        None,
        "--status",
        help="Filter by ingestion_status: unreviewed, in_progress, done",
    )
) -> None:
    """List videos in the catalog (optionally filtered by ingestion status)."""
    try:
        rows = list_videos(status=status)
    except Exception as e:
        print(f"[red]Error:[/red] {e}")
        raise typer.Exit(code=1)

    if not rows:
        print("[yellow]No videos in catalog yet.[/yellow]")
        return

    table = Table(title="Videos (v2)")
    table.add_column("id", justify="right")
    table.add_column("video_key")
    table.add_column("camera")
    table.add_column("file_name")
    table.add_column("status")
    table.add_column("last_reviewed")
    table.add_column("created_at")
    table.add_column("updated_at")

    for r in rows:
        table.add_row(
            str(r["id"]),
            r["video_key"],
            r.get("camera") or "",
            r["file_name"],
            r["ingestion_status"],
            format_timecode(r.get("last_reviewed_second")),
            r["created_at"],
            r["updated_at"],
        )

    print(table)


@app.command("set-status")
def set_status_cmd(
    video: str = typer.Argument(
        ...,
        help="Video to update: can be numeric id or video_key (e.g. GX012345)",
    ),
    status: str = typer.Argument(
        ...,
        help="New ingestion status: unreviewed, in_progress, done",
    ),
) -> None:
    """Update a video's ingestion_status."""
    try:
        video_id = set_ingestion_status(video, status)
    except ValueError as e:
        print(f"[red]Error:[/red] {e}")
        raise typer.Exit(code=1)

    print(f"[green]Updated video {video_id} to status '{status}'.[/green]")


@app.command("add-annotation")
def add_annotation_cmd(
    video: str = typer.Argument(
        ..., help="Video id or video_key (e.g. 12 or GX012345)"
    ),
    text: str = typer.Argument(
        ..., help="Text of the annotation (what is happening)"
    ),
    start: Optional[str] = typer.Option(
        None,
        "--start",
        "-s",
        help="Start time: 10, 1:27, 00:01:27. If omitted, it's a whole-video note.",
    ),
    end: Optional[str] = typer.Option(
        None,
        "--end",
        "-e",
        help="End time (optional). If provided, annotation is a span.",
    ),
    source: str = typer.Option(
        "manual",
        help="Source of annotation: manual, asr, cv_model_v1, etc.",
    ),
    update_last_reviewed: bool = typer.Option(
        True,
        help="If true, update video's last_reviewed_second to the end of this annotation.",
    ),
) -> None:
    """
    Attach a narrated annotation to a video.

    Examples:

      Whole-video note:
        python v2_app.py add-annotation GX012345 "Calm rainy ride, low traffic."

      Instant:
        python v2_app.py add-annotation GX012345 "Taxi cuts me off" --start 1:27

      Span:
        python v2_app.py add-annotation GX012345 "Racing the bus" --start 2:10 --end 2:25
    """
    try:
        result = add_annotation(
            video_ref=video,
            text=text,
            start=start,
            end=end,
            source=source,
            update_last_reviewed=update_last_reviewed,
        )
    except ValueError as e:
        print(f"[red]Error:[/red] {e}")
        raise typer.Exit(code=1)

    scope = result["scope"]
    start_sec = result["start_sec"]
    end_sec = result["end_sec"]

    if scope == "video":
        scope_str = "whole video"
    elif scope == "instant":
        scope_str = f"@ {format_timecode(start_sec)}"
    else:
        scope_str = f"{format_timecode(start_sec)} → {format_timecode(end_sec)}"

    print(
        f"[green]Added annotation[/green] to video {result['video_id']} "
        f"({scope_str}): {result['text']}"
    )


@app.command("list-annotations")
def list_annotations_cmd(
    video: str = typer.Argument(
        ..., help="Video id or video_key (e.g. 12 or GX012345)"
    )
) -> None:
    """List annotations for a given video, ordered by time."""
    try:
        header, rows = list_annotations(video)
    except ValueError as e:
        print(f"[red]Error:[/red] {e}")
        raise typer.Exit(code=1)

    if not rows:
        print("[yellow]No annotations yet for this video.[/yellow]")
        return

    title = f"Annotations for {header['video_key']} ({header['file_name']})"
    table = Table(title=title)
    table.add_column("id", justify="right")
    table.add_column("scope")
    table.add_column("start")
    table.add_column("end")
    table.add_column("text")
    table.add_column("source")
    table.add_column("created_at")

    for r in rows:
        table.add_row(
            str(r["id"]),
            r["scope"],
            format_timecode(r.get("start_sec")),
            format_timecode(r.get("end_sec")),
            r["text"],
            r["source"],
            r["created_at"],
        )

    print(table)


if __name__ == "__main__":
    app()
