from __future__ import annotations

from pathlib import Path
from typing import List, Tuple, Optional

import tkinter as tk
from tkinter import ttk, filedialog

from db import get_connection
from app import parse_time_to_seconds, format_timecode  # reuse logic


# -------------------------
# DB helper functions
# -------------------------

def fetch_all_videos() -> List[dict]:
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
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def fetch_all_event_types() -> List[str]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT DISTINCT event_type
        FROM video_moments
        ORDER BY event_type;
        """
    )
    rows = [r["event_type"] for r in cur.fetchall()]
    conn.close()
    return rows


def fetch_distinct(table: str, column: str) -> List[str]:
    conn = get_connection()
    cur = conn.cursor()
    query = f"""
        SELECT DISTINCT {column} AS val
        FROM {table}
        WHERE {column} IS NOT NULL AND {column} != ''
        ORDER BY {column};
    """
    cur.execute(query)
    vals = [r["val"] for r in cur.fetchall()]
    conn.close()
    return vals


def insert_or_update_video(
    file_path: Path,
    season: Optional[str],
    borough: Optional[str],
    neighborhood: Optional[str],
    audio_quality: Optional[int],
    audio_profile: Optional[str],
    time_of_day: Optional[str],
    low_light: bool,
    blurry: bool,
    weather: Optional[str],
    notes: Optional[str],
) -> None:
    conn = get_connection()
    cur = conn.cursor()

    file_path = file_path.expanduser().resolve()
    file_name = file_path.name
    video_id = file_path.stem

    # normalize audio_profile & weather
    audio_profile_norm = None
    if audio_profile:
        parts = [p.strip() for p in audio_profile.split(",") if p.strip()]
        audio_profile_norm = ",".join(parts) if parts else None

    weather_norm = None
    if weather:
        parts = [p.strip() for p in weather.split(",") if p.strip()]
        weather_norm = ",".join(parts) if parts else None

    # upsert base fields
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


def insert_moment(
    video_id: str,
    time_str: str,
    event_type: str,
    description: Optional[str],
    tags: Optional[str],
    duration_str: Optional[str],
) -> tuple[bool, str]:
    """Return (success, message)."""
    conn = get_connection()
    cur = conn.cursor()

    # ensure video exists
    cur.execute("SELECT 1 FROM videos WHERE video_id = ?;", (video_id,))
    if cur.fetchone() is None:
        conn.close()
        return False, f"Video ID {video_id} not found. Add it first."

    try:
        timestamp_seconds = parse_time_to_seconds(time_str)
    except Exception as e:
        conn.close()
        return False, f"Invalid time '{time_str}': {e}"

    duration_seconds: Optional[int] = None
    if duration_str:
        try:
            duration_seconds = parse_time_to_seconds(duration_str)
        except Exception as e:
            conn.close()
            return False, f"Invalid duration '{duration_str}': {e}"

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
            "description": description or None,
            "tags": tags or None,
        },
    )
    conn.commit()
    conn.close()

    return True, f"Added {event_type} at {format_timecode(timestamp_seconds)}."


def fetch_videos_filtered(
    season: Optional[str] = None,
    borough: Optional[str] = None,
    time_of_day: Optional[str] = None,
    sort_by: str = "file_name",
    ascending: bool = True,
) -> tuple[list[str], list[list[str]]]:
    conn = get_connection()
    cur = conn.cursor()

    where_clauses = []
    params: list = []
    if season:
        where_clauses.append("season = ?")
        params.append(season)
    if borough:
        where_clauses.append("borough = ?")
        params.append(borough)
    if time_of_day:
        where_clauses.append("time_of_day = ?")
        params.append(time_of_day)

    where_sql = ""
    if where_clauses:
        where_sql = "WHERE " + " AND ".join(where_clauses)

    sort_column = {
        "File Name": "file_name",
        "Video ID": "video_id",
        "Season": "season",
        "Borough": "borough",
        "Time of day": "time_of_day",
    }.get(sort_by, "file_name")

    order_sql = f"ORDER BY {sort_column} {'ASC' if ascending else 'DESC'}"

    cur.execute(
        f"""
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
        {where_sql}
        {order_sql};
        """,
        params,
    )
    rows = cur.fetchall()
    conn.close()

    headings = [
        "video_id",
        "file_name",
        "season",
        "borough",
        "neighborhood",
        "audio_quality",
        "audio_profile",
        "time_of_day",
        "low_light",
        "blurry",
        "weather",
        "notes",
    ]
    data = []
    for r in rows:
        data.append(
            [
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
            ]
        )
    return headings, data


def fetch_moments_filtered(
    event_type: Optional[str] = None,
    video_id: Optional[str] = None,
    sort_by: str = "timestamp_seconds",
    ascending: bool = True,
) -> tuple[list[str], list[list[str]]]:
    conn = get_connection()
    cur = conn.cursor()

    where_clauses = []
    params: list = []
    if event_type:
        where_clauses.append("m.event_type = ?")
        params.append(event_type)
    if video_id:
        where_clauses.append("m.video_id = ?")
        params.append(video_id)

    where_sql = ""
    if where_clauses:
        where_sql = "WHERE " + " AND ".join(where_clauses)

    sort_column = {
        "Time": "m.timestamp_seconds",
        "Event Type": "m.event_type",
        "Video ID": "m.video_id",
        "ID": "m.id",
    }.get(sort_by, "m.timestamp_seconds")

    order_sql = f"ORDER BY {sort_column} {'ASC' if ascending else 'DESC'}"

    cur.execute(
        f"""
        SELECT
            m.id,
            v.file_name,
            m.video_id,
            m.timestamp_seconds,
            m.duration_seconds,
            m.event_type,
            m.description,
            m.tags
        FROM video_moments m
        JOIN videos v ON v.video_id = m.video_id
        {where_sql}
        {order_sql};
        """,
        params,
    )

    rows = cur.fetchall()
    conn.close()

    headings = [
        "id",
        "file_name",
        "video_id",
        "time",
        "duration",
        "event_type",
        "description",
        "tags",
    ]
    data = []
    for r in rows:
        data.append(
            [
                str(r["id"]),
                r["file_name"],
                r["video_id"],
                format_timecode(r["timestamp_seconds"]),
                format_timecode(r["duration_seconds"]),
                r["event_type"],
                r["description"] or "",
                r["tags"] or "",
            ]
        )

    return headings, data


# -------------------------
# Tkinter App
# -------------------------

class BikingCatalogApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Biking Catalog GUI")
        self.geometry("1150x750")

        self._create_widgets()
        self.refresh_video_lists()
        self.refresh_browse_filters()

    # ---- UI construction ----

    def _create_widgets(self):
        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True)

        self.tab_add_video = ttk.Frame(notebook)
        self.tab_add_moment = ttk.Frame(notebook)
        self.tab_browse = ttk.Frame(notebook)
        self.tab_help = ttk.Frame(notebook)

        notebook.add(self.tab_add_video, text="Add Video")
        notebook.add(self.tab_add_moment, text="Add Moment")
        notebook.add(self.tab_browse, text="Browse Data")
        notebook.add(self.tab_help, text="Help")

        self._build_add_video_tab()
        self._build_add_moment_tab()
        self._build_browse_tab()
        self._build_help_tab()

    def _build_add_video_tab(self):
        frame = self.tab_add_video

        # Video file selector
        row0 = ttk.Frame(frame)
        row0.pack(fill="x", pady=5, padx=10)
        ttk.Label(row0, text="Video file").pack(side="left")
        self.vid_file_var = tk.StringVar()
        ttk.Entry(row0, textvariable=self.vid_file_var, width=60).pack(side="left", padx=5)
        ttk.Button(row0, text="Browse", command=self._browse_video_file).pack(side="left")

        # Season / borough
        row1 = ttk.Frame(frame)
        row1.pack(fill="x", pady=5, padx=10)
        ttk.Label(row1, text="Season", width=10).pack(side="left")
        self.vid_season_var = tk.StringVar()
        self.vid_season_combo = ttk.Combobox(
            row1,
            textvariable=self.vid_season_var,
            values=["", "winter", "spring", "summer", "fall"],
            width=15,
        )
        self.vid_season_combo.pack(side="left", padx=5)

        ttk.Label(row1, text="Borough", width=10).pack(side="left")
        self.vid_borough_var = tk.StringVar()
        self.vid_borough_combo = ttk.Combobox(
            row1,
            textvariable=self.vid_borough_var,
            values=["", "Manhattan", "Brooklyn", "Queens", "Bronx", "Staten Island", "Other"],
            width=20,
        )
        self.vid_borough_combo.pack(side="left", padx=5)

        # Neighborhood
        row1b = ttk.Frame(frame)
        row1b.pack(fill="x", pady=5, padx=10)
        ttk.Label(row1b, text="Neighborhood/Street", width=16).pack(side="left")
        self.vid_neighborhood_var = tk.StringVar()
        ttk.Entry(row1b, textvariable=self.vid_neighborhood_var, width=30).pack(side="left", padx=5)

        # Time of day (row 2)
        row2 = ttk.Frame(frame)
        row2.pack(fill="x", pady=5, padx=10)
        ttk.Label(row2, text="Time of day", width=12).pack(side="left")
        self.vid_time_of_day_var = tk.StringVar()
        self.vid_time_of_day_combo = ttk.Combobox(
            row2,
            textvariable=self.vid_time_of_day_var,
            values=["", "morning", "day", "evening", "night", "indoor"],
            width=15,
        )
        self.vid_time_of_day_combo.pack(side="left", padx=5)

        # Audio quality row (NEW, its own row)
        row2a = ttk.Frame(frame)
        row2a.pack(fill="x", pady=5, padx=10)
        ttk.Label(row2a, text="Audio quality (1–5⭐)", width=20).pack(side="left")
        self.vid_audio_q_var = tk.StringVar(value="3")
        ttk.Spinbox(
            row2a, from_=1, to=5, textvariable=self.vid_audio_q_var, width=5
        ).pack(side="left", padx=5)

        # Audio profile checkboxes
        row3 = ttk.Frame(frame)
        row3.pack(fill="x", pady=5, padx=10)
        ttk.Label(row3, text="Audio profile").pack(side="left")
        self.audio_flags = {
            "clear": tk.BooleanVar(),
            "scratchy": tk.BooleanVar(),
            "wind_noise": tk.BooleanVar(),
            "no_audio": tk.BooleanVar(),
        }
        ttk.Checkbutton(row3, text="Clear", variable=self.audio_flags["clear"]).pack(side="left", padx=3)
        ttk.Checkbutton(row3, text="Scratchy", variable=self.audio_flags["scratchy"]).pack(side="left", padx=3)
        ttk.Checkbutton(row3, text="Wind noise", variable=self.audio_flags["wind_noise"]).pack(side="left", padx=3)
        ttk.Checkbutton(row3, text="No audio", variable=self.audio_flags["no_audio"]).pack(side="left", padx=3)

        # Weather checkboxes
        row3b = ttk.Frame(frame)
        row3b.pack(fill="x", pady=5, padx=10)
        ttk.Label(row3b, text="Weather").pack(side="left")
        self.weather_flags = {
            "sunny": tk.BooleanVar(),
            "sunset": tk.BooleanVar(),
            "rainy": tk.BooleanVar(),
            "cloudy": tk.BooleanVar(),
            "foggy": tk.BooleanVar(),
            "windy": tk.BooleanVar(),
            "wet": tk.BooleanVar(),
            "snowy": tk.BooleanVar(),
            "overcast": tk.BooleanVar(),
        }
        for label in ["sunny", "sunset", "rainy", "cloudy", "foggy", "windy", "wet", "snowy", "overcast"]:
            ttk.Checkbutton(row3b, text=label.capitalize(), variable=self.weather_flags[label]).pack(side="left", padx=3)

        # Low light / blurry
        row4 = ttk.Frame(frame)
        row4.pack(fill="x", pady=5, padx=10)
        self.vid_low_light_var = tk.BooleanVar()
        self.vid_blurry_var = tk.BooleanVar()
        ttk.Checkbutton(row4, text="Low light", variable=self.vid_low_light_var).pack(side="left", padx=5)
        ttk.Checkbutton(row4, text="Blurry", variable=self.vid_blurry_var).pack(side="left", padx=5)

        # Notes
        row5 = ttk.Frame(frame)
        row5.pack(fill="both", pady=5, padx=10, expand=True)
        ttk.Label(row5, text="Notes").pack(anchor="w")
        self.vid_notes_text = tk.Text(row5, height=8)
        self.vid_notes_text.pack(fill="both", expand=True)

        # Status + button
        row6 = ttk.Frame(frame)
        row6.pack(fill="x", pady=5, padx=10)
        self.vid_status_label = ttk.Label(row6, text="")
        self.vid_status_label.pack(side="left", fill="x", expand=True)
        ttk.Button(row6, text="Add / Update Video", command=self.on_add_video).pack(side="right")

    def _build_add_moment_tab(self):
        frame = self.tab_add_moment

        # Video selector
        row0 = ttk.Frame(frame)
        row0.pack(fill="x", pady=5, padx=10)
        ttk.Label(row0, text="Video", width=8).pack(side="left")
        self.mom_video_var = tk.StringVar()
        self.mom_video_combo = ttk.Combobox(row0, textvariable=self.mom_video_var, width=50)
        self.mom_video_combo.pack(side="left", padx=5)
        ttk.Button(row0, text="Refresh", command=self.refresh_video_lists).pack(side="left")

        # Time
        row1 = ttk.Frame(frame)
        row1.pack(fill="x", pady=5, padx=10)
        ttk.Label(row1, text="Time", width=8).pack(side="left")
        self.mom_time_var = tk.StringVar()
        ttk.Entry(row1, textvariable=self.mom_time_var, width=12).pack(side="left", padx=5)
        ttk.Label(row1, text="(e.g. 87, 1:27, 00:01:27)", foreground="gray").pack(side="left")

        # Duration
        row2 = ttk.Frame(frame)
        row2.pack(fill="x", pady=5, padx=10)
        ttk.Label(row2, text="Duration", width=8).pack(side="left")
        self.mom_duration_var = tk.StringVar()
        ttk.Entry(row2, textvariable=self.mom_duration_var, width=12).pack(side="left", padx=5)
        ttk.Label(row2, text="(optional, same format as time)", foreground="gray").pack(side="left")

        # Event type
        row3 = ttk.Frame(frame)
        row3.pack(fill="x", pady=5, padx=10)
        ttk.Label(row3, text="Event type", width=8).pack(side="left")
        self.mom_event_var = tk.StringVar()
        default_event_types = [
            "taxi_cutoff",
            "dog_crossing",
            "cop_interaction",
            "street_performer",
            "tourist_blocking_lane",
            "race_sprint",
        ]
        existing = fetch_all_event_types()
        all_events = sorted(set(default_event_types + existing))
        self.mom_event_combo = ttk.Combobox(row3, textvariable=self.mom_event_var, width=30, values=all_events)
        self.mom_event_combo.pack(side="left", padx=5)

        # Description
        row4 = ttk.Frame(frame)
        row4.pack(fill="both", pady=5, padx=10, expand=True)
        ttk.Label(row4, text="Description").pack(anchor="w")
        self.mom_desc_text = tk.Text(row4, height=5)
        self.mom_desc_text.pack(fill="both", expand=True)

        # Tags
        row5 = ttk.Frame(frame)
        row5.pack(fill="x", pady=5, padx=10)
        ttk.Label(row5, text="Tags", width=8).pack(side="left")
        self.mom_tags_var = tk.StringVar()
        ttk.Entry(row5, textvariable=self.mom_tags_var, width=40).pack(side="left", padx=5)
        ttk.Label(row5, text='Comma-separated, e.g. "yellow_taxi,madison_ave"', foreground="gray").pack(side="left")

        # Status + button
        row6 = ttk.Frame(frame)
        row6.pack(fill="x", pady=5, padx=10)
        self.mom_status_label = ttk.Label(row6, text="")
        self.mom_status_label.pack(side="left", fill="x", expand=True)
        ttk.Button(row6, text="Add Moment", command=self.on_add_moment).pack(side="right")

    def _build_browse_tab(self):
        frame = self.tab_browse

        # View type
        row0 = ttk.Frame(frame)
        row0.pack(fill="x", pady=5, padx=10)
        ttk.Label(row0, text="View").pack(side="left")
        self.br_view_var = tk.StringVar(value="Videos")
        self.br_view_combo = ttk.Combobox(row0, textvariable=self.br_view_var, values=["Videos", "Moments"], width=10)
        self.br_view_combo.pack(side="left", padx=5)
        self.br_view_combo.bind("<<ComboboxSelected>>", self.on_view_change)

        # Video filters frame
        self.br_vid_filters = ttk.LabelFrame(frame, text="Video Filters")
        self.br_vid_filters.pack(fill="x", pady=5, padx=10)

        row1 = ttk.Frame(self.br_vid_filters)
        row1.pack(fill="x", pady=2)
        ttk.Label(row1, text="Season").pack(side="left")
        self.br_vid_season_var = tk.StringVar()
        self.br_vid_season_combo = ttk.Combobox(row1, textvariable=self.br_vid_season_var, width=12)
        self.br_vid_season_combo.pack(side="left", padx=5)

        ttk.Label(row1, text="Borough").pack(side="left")
        self.br_vid_borough_var = tk.StringVar()
        self.br_vid_borough_combo = ttk.Combobox(row1, textvariable=self.br_vid_borough_var, width=12)
        self.br_vid_borough_combo.pack(side="left", padx=5)

        ttk.Label(row1, text="Time of day").pack(side="left")
        self.br_vid_tod_var = tk.StringVar()
        self.br_vid_tod_combo = ttk.Combobox(row1, textvariable=self.br_vid_tod_var, width=12)
        self.br_vid_tod_combo.pack(side="left", padx=5)

        row2 = ttk.Frame(self.br_vid_filters)
        row2.pack(fill="x", pady=2)
        ttk.Label(row2, text="Sort by").pack(side="left")
        self.br_vid_sort_var = tk.StringVar(value="File Name")
        self.br_vid_sort_combo = ttk.Combobox(
            row2,
            textvariable=self.br_vid_sort_var,
            values=["File Name", "Video ID", "Season", "Borough", "Time of day"],
            width=12,
        )
        self.br_vid_sort_combo.pack(side="left", padx=5)

        self.br_vid_desc_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row2, text="Descending", variable=self.br_vid_desc_var).pack(side="left", padx=5)
        ttk.Button(row2, text="Load Videos", command=self.load_videos_table).pack(side="left", padx=10)

        # Moment filters frame
        self.br_mom_filters = ttk.LabelFrame(frame, text="Moment Filters")
        self.br_mom_filters.pack(fill="x", pady=5, padx=10)
        self.br_mom_filters.pack_forget()  # start hidden

        row3 = ttk.Frame(self.br_mom_filters)
        row3.pack(fill="x", pady=2)
        ttk.Label(row3, text="Event type").pack(side="left")
        self.br_mom_event_var = tk.StringVar()
        self.br_mom_event_combo = ttk.Combobox(row3, textvariable=self.br_mom_event_var, width=20)
        self.br_mom_event_combo.pack(side="left", padx=5)

        ttk.Label(row3, text="Video ID").pack(side="left")
        self.br_mom_video_var = tk.StringVar()
        self.br_mom_video_combo = ttk.Combobox(row3, textvariable=self.br_mom_video_var, width=20)
        self.br_mom_video_combo.pack(side="left", padx=5)

        row4 = ttk.Frame(self.br_mom_filters)
        row4.pack(fill="x", pady=2)
        ttk.Label(row4, text="Sort by").pack(side="left")
        self.br_mom_sort_var = tk.StringVar(value="Time")
        self.br_mom_sort_combo = ttk.Combobox(
            row4,
            textvariable=self.br_mom_sort_var,
            values=["Time", "Event Type", "Video ID", "ID"],
            width=12,
        )
        self.br_mom_sort_combo.pack(side="left", padx=5)
        self.br_mom_desc_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row4, text="Descending", variable=self.br_mom_desc_var).pack(side="left", padx=5)
        ttk.Button(row4, text="Load Moments", command=self.load_moments_table).pack(side="left", padx=10)

        # Table
        table_frame = ttk.Frame(frame)
        table_frame.pack(fill="both", expand=True, pady=5, padx=10)

        self.br_table = ttk.Treeview(table_frame, show="headings")
        self.br_table.pack(side="left", fill="both", expand=True)

        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.br_table.yview)
        scrollbar.pack(side="right", fill="y")
        self.br_table.configure(yscrollcommand=scrollbar.set)

    def _build_help_tab(self):
        frame = self.tab_help
        text = tk.Text(frame, wrap="word")
        text.pack(fill="both", expand=True, padx=10, pady=10)

        help_text = """
Biking Catalog GUI — Usage Guide

Add Video:
  • Pick a video file.
  • Set Season, Borough, Neighborhood.
  • Choose Time of day (morning / day / evening / night / indoor).
  • Audio quality: 1–5 star rating (its own row).
  • Audio profile: check all that apply:
      - Clear, Scratchy, Wind noise, No audio
  • Weather: check all that apply:
      - Sunny, Sunset, Rainy, Cloudy, Foggy, Windy, Wet, Snowy
  • Flags:
      - Low light, Blurry
  • Add free-form notes.
  • Click "Add / Update Video".

Add Moment:
  • Refresh and choose a video.
  • Enter Time (87, 1:27, 00:01:27).
  • Optional Duration (same format).
  • Pick or type an event type.
  • Enter description + tags.
  • Click "Add Moment".

Browse Data:
  • View = Videos:
      - Filter by Season / Borough / Time of day.
      - Load Videos to see audio quality, audio profile, weather, low_light, blurry, notes.
  • View = Moments:
      - Filter by event type and/or video id.
      - Load Moments to see all timestamped events.

Notes:
  • GUI and CLI share the same SQLite database.
  • You can still use CLI commands (find-events, stats, etc.) in parallel.
"""
        text.insert("1.0", help_text)
        text.config(state="disabled")

    # ---- Utility methods ----

    def _browse_video_file(self):
        filename = filedialog.askopenfilename(
            title="Select video file",
            filetypes=[("MP4 files", "*.mp4 *.MP4"), ("All files", "*.*")],
        )
        if filename:
            self.vid_file_var.set(filename)

    def refresh_video_lists(self, *_args):
        videos = fetch_all_videos()
        choices = [f"{v['video_id']} — {v['file_name']}" for v in videos]
        self.mom_video_combo["values"] = choices

        video_ids = [v["video_id"] for v in videos]
        self.br_mom_video_combo["values"] = [""] + video_ids

    def refresh_browse_filters(self):
        seasons = [""] + fetch_distinct("videos", "season")
        self.br_vid_season_combo["values"] = seasons
        boroughs = [""] + fetch_distinct("videos", "borough")
        self.br_vid_borough_combo["values"] = boroughs
        time_of_days = [""] + fetch_distinct("videos", "time_of_day")
        self.br_vid_tod_combo["values"] = time_of_days

        events = [""] + fetch_distinct("video_moments", "event_type")
        self.br_mom_event_combo["values"] = events

    # ---- Event handlers ----

    def on_add_video(self):
        file_str = self.vid_file_var.get().strip()
        if not file_str:
            self.vid_status_label.config(text="Please choose a video file.", foreground="red")
            return

        season = self.vid_season_var.get().strip() or None
        borough = self.vid_borough_var.get().strip() or None
        neighborhood = self.vid_neighborhood_var.get().strip() or None
        time_of_day = self.vid_time_of_day_var.get().strip() or None
        notes = self.vid_notes_text.get("1.0", "end-1c").strip() or None

        # audio quality
        try:
            audio_q_val = int(self.vid_audio_q_var.get())
        except ValueError:
            audio_q_val = None

        # audio profile comma string
        audio_labels = [name for name, var in self.audio_flags.items() if var.get()]
        audio_profile = ",".join(audio_labels) if audio_labels else None

        # weather comma string
        weather_labels = [name for name, var in self.weather_flags.items() if var.get()]
        weather_profile = ",".join(weather_labels) if weather_labels else None

        low_light = bool(self.vid_low_light_var.get())
        blurry = bool(self.vid_blurry_var.get())

        try:
            insert_or_update_video(
                Path(file_str),
                season=season,
                borough=borough,
                neighborhood=neighborhood,
                audio_quality=audio_q_val,
                audio_profile=audio_profile,
                time_of_day=time_of_day,
                low_light=low_light,
                blurry=blurry,
                weather=weather_profile,
                notes=notes,
            )
            self.vid_status_label.config(text="Video added/updated.", foreground="green")
            self.refresh_video_lists()
            self.refresh_browse_filters()
        except Exception as e:
            self.vid_status_label.config(text=f"Error: {e}", foreground="red")

    def on_add_moment(self):
        video_choice = self.mom_video_var.get().strip()
        if "—" in video_choice:
            video_id = video_choice.split("—", 1)[0].strip()
        else:
            video_id = video_choice

        time_str = self.mom_time_var.get().strip()
        duration_str = self.mom_duration_var.get().strip()
        event_type = self.mom_event_var.get().strip()
        desc = self.mom_desc_text.get("1.0", "end-1c").strip()
        tags = self.mom_tags_var.get().strip()

        if not video_id:
            self.mom_status_label.config(text="Please select a video.", foreground="red")
            return
        if not time_str:
            self.mom_status_label.config(text="Please enter a time.", foreground="red")
            return
        if not event_type:
            self.mom_status_label.config(text="Please enter an event type.", foreground="red")
            return

        success, msg = insert_moment(
            video_id=video_id,
            time_str=time_str,
            event_type=event_type,
            description=desc or None,
            tags=tags or None,
            duration_str=duration_str or None,
        )
        self.mom_status_label.config(text=msg, foreground="green" if success else "red")
        if success:
            self.refresh_browse_filters()

    def on_view_change(self, _event=None):
        view = self.br_view_var.get()
        if view == "Videos":
            self.br_vid_filters.pack(fill="x", pady=5, padx=10)
            self.br_mom_filters.pack_forget()
            self.load_videos_table()
        else:
            self.br_mom_filters.pack(fill="x", pady=5, padx=10)
            self.br_vid_filters.pack_forget()
            self.load_moments_table()

    def load_videos_table(self):
        season = self.br_vid_season_var.get().strip() or None
        borough = self.br_vid_borough_var.get().strip() or None
        tod = self.br_vid_tod_var.get().strip() or None
        sort_by = self.br_vid_sort_var.get() or "File Name"
        descending = self.br_vid_desc_var.get()

        headings, data = fetch_videos_filtered(
            season=season,
            borough=borough,
            time_of_day=tod,
            sort_by=sort_by,
            ascending=not descending,
        )
        self._update_table(headings, data)

    def load_moments_table(self):
        event_type = self.br_mom_event_var.get().strip() or None
        video_id = self.br_mom_video_var.get().strip() or None
        sort_by = self.br_mom_sort_var.get() or "Time"
        descending = self.br_mom_desc_var.get()

        headings, data = fetch_moments_filtered(
            event_type=event_type,
            video_id=video_id,
            sort_by=sort_by,
            ascending=not descending,
        )
        self._update_table(headings, data)

    def _update_table(self, headings: list[str], rows: list[list[str]]):
        self.br_table.delete(*self.br_table.get_children())
        self.br_table["columns"] = headings
        for col in headings:
            self.br_table.heading(col, text=col)
            self.br_table.column(col, width=120, anchor="w")
        for row in rows:
            self.br_table.insert("", "end", values=row)


def main():
    app = BikingCatalogApp()
    app.mainloop()


if __name__ == "__main__":
    main()
