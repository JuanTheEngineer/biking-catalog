from __future__ import annotations

from pathlib import Path
from typing import List, Tuple, Optional

import PySimpleGUI as sg

from db import get_connection
from app import parse_time_to_seconds, format_timecode  # reuse logic from CLI


# -------------------------
# Helper functions (DB access)
# -------------------------


def fetch_all_videos() -> List[dict]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT video_id, file_name, season, ride_type,
               borough, neighborhood, audio_quality, notes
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
    query = f"SELECT DISTINCT {column} AS val FROM {table} WHERE {column} IS NOT NULL AND {column} != '' ORDER BY {column};"
    cur.execute(query)
    vals = [r["val"] for r in cur.fetchall()]
    conn.close()
    return vals


def insert_or_update_video(
    file_path: Path,
    season: Optional[str],
    ride_type: Optional[str],
    borough: Optional[str],
    neighborhood: Optional[str],
    audio_quality: Optional[int],
    notes: Optional[str],
) -> None:
    conn = get_connection()
    cur = conn.cursor()

    file_path = file_path.expanduser().resolve()
    file_name = file_path.name
    video_id = file_path.stem

    cur.execute(
        """
        INSERT OR REPLACE INTO videos (
            video_id, file_name, file_path,
            season, ride_type, borough, neighborhood,
            audio_quality, notes
        ) VALUES (
            :video_id, :file_name, :file_path,
            :season, :ride_type, :borough, :neighborhood,
            :audio_quality, :notes
        );
        """,
        {
            "video_id": video_id,
            "file_name": file_name,
            "file_path": str(file_path),
            "season": season or None,
            "ride_type": ride_type or None,
            "borough": borough or None,
            "neighborhood": neighborhood or None,
            "audio_quality": audio_quality,
            "notes": notes or None,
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
) -> Tuple[bool, str]:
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


def fetch_moments_filtered(
    event_type: Optional[str] = None,
    video_id: Optional[str] = None,
    sort_by: str = "timestamp_seconds",
    ascending: bool = True,
) -> Tuple[List[str], List[List[str]]]:
    """
    Return (headings, data_rows) for a table of video_moments joined with videos.
    """
    conn = get_connection()
    cur = conn.cursor()

    where_clauses = []
    params: List = []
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


def fetch_videos_filtered(
    season: Optional[str] = None,
    ride_type: Optional[str] = None,
    borough: Optional[str] = None,
    sort_by: str = "file_name",
    ascending: bool = True,
) -> Tuple[List[str], List[List[str]]]:
    conn = get_connection()
    cur = conn.cursor()

    where_clauses = []
    params: List = []
    if season:
        where_clauses.append("season = ?")
        params.append(season)
    if ride_type:
        where_clauses.append("ride_type = ?")
        params.append(ride_type)
    if borough:
        where_clauses.append("borough = ?")
        params.append(borough)

    where_sql = ""
    if where_clauses:
        where_sql = "WHERE " + " AND ".join(where_clauses)

    sort_column = {
        "File Name": "file_name",
        "Video ID": "video_id",
        "Season": "season",
        "Ride Type": "ride_type",
        "Borough": "borough",
    }.get(sort_by, "file_name")

    order_sql = f"ORDER BY {sort_column} {'ASC' if ascending else 'DESC'}"

    cur.execute(
        f"""
        SELECT video_id, file_name, season, ride_type,
               borough, neighborhood, audio_quality, notes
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
        "ride_type",
        "borough",
        "neighborhood",
        "audio_quality",
        "notes",
    ]
    data = []
    for r in rows:
        data.append(
            [
                r["video_id"],
                r["file_name"],
                r["season"] or "",
                r["ride_type"] or "",
                r["borough"] or "",
                r["neighborhood"] or "",
                "" if r["audio_quality"] is None else str(r["audio_quality"]),
                r["notes"] or "",
            ]
        )
    return headings, data


# -------------------------
# GUI Layouts
# -------------------------


def make_add_video_tab():
    seasons = ["", "winter", "spring", "summer", "fall"]
    ride_types = ["", "day", "night", "sunset", "commute", "rain", "snow", "other"]
    boroughs = ["", "Manhattan", "Brooklyn", "Queens", "Bronx", "Staten Island", "Other"]

    layout = [
        [sg.Text("Video file"), sg.Input(key="-VID_FILE-"), sg.FileBrowse()],
        [
            sg.Text("Season", size=(10, 1)),
            sg.Combo(seasons, key="-VID_SEASON-", readonly=True),
            sg.Text("Ride type", size=(10, 1)),
            sg.Combo(ride_types, key="-VID_RIDETYPE-", readonly=True),
        ],
        [
            sg.Text("Borough", size=(10, 1)),
            sg.Combo(boroughs, key="-VID_BOROUGH-"),
            sg.Text("Neighborhood", size=(12, 1)),
            sg.Input(key="-VID_NEIGHBORHOOD-"),
        ],
        [
            sg.Text("Audio quality (1–5)", size=(18, 1)),
            sg.Spin([1, 2, 3, 4, 5], initial_value=3, key="-VID_AUDIOQ-", size=(5, 1)),
        ],
        [sg.Text("Notes")],
        [sg.Multiline(key="-VID_NOTES-", size=(60, 5))],
        [sg.Button("Add / Update Video", key="-VID_SUBMIT-"), sg.Text("", key="-VID_STATUS-", size=(60, 1))],
    ]
    return layout


def make_add_moment_tab():
    # initial values; will be refreshed from DB on load
    video_options = []  # will be "video_id — file_name"
    event_types = fetch_all_event_types()
    # some defaults to suggest
    default_event_types = [
        "taxi_cutoff",
        "dog_crossing",
        "cop_interaction",
        "street_performer",
        "tourist_blocking_lane",
        "race_sprint",
    ]
    all_event_types = sorted(set(default_event_types + event_types))

    layout = [
        [
            sg.Text("Video", size=(8, 1)),
            sg.Combo(video_options, key="-MOM_VIDEO-", size=(40, 1)),
            sg.Button("Refresh Videos", key="-MOM_REFRESH_VIDS-"),
        ],
        [
            sg.Text("Time", size=(8, 1)),
            sg.Input(key="-MOM_TIME-", size=(12, 1)),
            sg.Text("e.g. 87, 1:27, 00:01:27", text_color="gray"),
        ],
        [
            sg.Text("Duration", size=(8, 1)),
            sg.Input(key="-MOM_DURATION-", size=(12, 1)),
            sg.Text("(optional, same format as time)", text_color="gray"),
        ],
        [
            sg.Text("Event type", size=(8, 1)),
            sg.Combo(all_event_types, key="-MOM_EVENT-", size=(30, 1)),
        ],
        [sg.Text("Description")],
        [sg.Multiline(key="-MOM_DESC-", size=(60, 4))],
        [
            sg.Text("Tags"),
            sg.Input(key="-MOM_TAGS-", size=(40, 1)),
            sg.Text('Comma-separated, e.g. "yellow_taxi,madison_ave"', text_color="gray"),
        ],
        [sg.Button("Add Moment", key="-MOM_SUBMIT-"), sg.Text("", key="-MOM_STATUS-", size=(60, 1))],
    ]
    return layout


def make_browse_tab():
    # filters & table for videos and moments
    layout = [
        [
            sg.Text("View"),
            sg.Combo(["Videos", "Moments"], default_value="Videos", key="-BR_VIEW-", readonly=True),
            sg.Text("Sort by"),
            sg.Combo(
                ["File Name", "Video ID", "Season", "Ride Type", "Borough"],
                default_value="File Name",
                key="-BR_VID_SORT-",
            ),
            sg.Checkbox("Descending", key="-BR_VID_DESC-", default=False),
            sg.Button("Load", key="-BR_VID_LOAD-"),
        ],
        [
            sg.Frame(
                "Video Filters",
                [
                    [
                        sg.Text("Season"),
                        sg.Combo([""], key="-BR_VID_F_SEASON-", size=(12, 1)),
                        sg.Text("Ride type"),
                        sg.Combo([""], key="-BR_VID_F_RIDETYPE-", size=(12, 1)),
                        sg.Text("Borough"),
                        sg.Combo([""], key="-BR_VID_F_BOROUGH-", size=(12, 1)),
                    ]
                ],
                key="-BR_VID_FILTERS-",
                visible=True,
            ),
        ],
        [
            sg.Frame(
                "Moment Filters",
                [
                    [
                        sg.Text("Event type"),
                        sg.Combo([""], key="-BR_MOM_F_EVENT-", size=(20, 1)),
                        sg.Text("Video ID"),
                        sg.Combo([""], key="-BR_MOM_F_VIDEO-", size=(20, 1)),
                    ],
                    [
                        sg.Text("Sort by"),
                        sg.Combo(
                            ["Time", "Event Type", "Video ID", "ID"],
                            default_value="Time",
                            key="-BR_MOM_SORT-",
                        ),
                        sg.Checkbox("Descending", key="-BR_MOM_DESC-", default=False),
                        sg.Button("Load Moments", key="-BR_MOM_LOAD-"),
                    ],
                ],
                key="-BR_MOM_FILTERS-",
                visible=False,
            ),
        ],
        [sg.Table(
            values=[],
            headings=[],
            key="-BR_TABLE-",
            auto_size_columns=True,
            display_row_numbers=False,
            justification="left",
            num_rows=15,
            enable_events=False,
            enable_click_events=False,
        )],
    ]
    return layout


def make_help_tab():
    help_text = """
Biking Catalog GUI — Usage Guide

Tabs:

1) Add Video
   - Choose a video file from your drive (usually from MyPassport or your SSD).
   - Optionally set Season, Ride Type, Borough, Neighborhood, Audio Quality, and Notes.
   - Click "Add / Update Video" to save it.
   - If a video with the same video_id (filename without extension) already exists, it will be updated.

2) Add Moment
   - Click "Refresh Videos" to load the list of videos from the database.
   - Select a video from the dropdown.
   - Enter Time in any of these formats:
       87       (seconds)
       1:27     (minutes:seconds)
       00:01:27 (hours:minutes:seconds)
   - Optionally enter a Duration in the same formats.
   - Set Event type (e.g. taxi_cutoff, dog_crossing, etc.).
   - Add a Description and Tags (comma-separated).
   - Click "Add Moment" to save.

3) Browse Data
   - Choose "Videos" or "Moments" in the View dropdown.
   - For Videos:
       - Optionally filter by Season, Ride Type, Borough.
       - Choose a sort column and direction.
       - Click "Load" to refresh the table.
   - For Moments:
       - Optionally filter by Event type and Video ID.
       - Choose a sort option and direction.
       - Click "Load Moments" to refresh the table.

Notes:
   - The GUI uses the same SQLite database and logic as the CLI.
   - You can still use the CLI commands (find-events, stats, etc.) in parallel.
   - There is no built-in spell-check; text fields are plain text for now.
"""
    layout = [
        [sg.Multiline(help_text, size=(80, 30), disabled=True, no_scrollbar=False, key="-HELP_TEXT-")]
    ]
    return layout


# -------------------------
# Main Window & Event Loop
# -------------------------


def refresh_add_moment_video_list(window: sg.Window):
    videos = fetch_all_videos()
    options = [f"{v['video_id']} — {v['file_name']}" for v in videos]
    window["-MOM_VIDEO-"].update(values=options)

    # also refresh filters in browse/moments section
    video_ids = [v["video_id"] for v in videos]
    window["-BR_MOM_F_VIDEO-"].update(values=[""] + video_ids)


def refresh_browse_filters(window: sg.Window):
    # For videos
    seasons = [""] + fetch_distinct("videos", "season")
    ride_types = [""] + fetch_distinct("videos", "ride_type")
    boroughs = [""] + fetch_distinct("videos", "borough")
    window["-BR_VID_F_SEASON-"].update(values=seasons)
    window["-BR_VID_F_RIDETYPE-"].update(values=ride_types)
    window["-BR_VID_F_BOROUGH-"].update(values=boroughs)

    # For moments
    event_types = [""] + fetch_distinct("video_moments", "event_type")
    window["-BR_MOM_F_EVENT-"].update(values=event_types)

    # For moments, video filter is refreshed via refresh_add_moment_video_list


def main():
    sg.theme("SystemDefault")

    tab_add_video = sg.Tab("Add Video", make_add_video_tab(), key="-TAB_ADD_VIDEO-")
    tab_add_moment = sg.Tab("Add Moment", make_add_moment_tab(), key="-TAB_ADD_MOMENT-")
    tab_browse = sg.Tab("Browse Data", make_browse_tab(), key="-TAB_BROWSE-")
    tab_help = sg.Tab("Help", make_help_tab(), key="-TAB_HELP-")

    layout = [
        [sg.TabGroup([[tab_add_video, tab_add_moment, tab_browse, tab_help]], key="-TABS-")],
    ]

    window = sg.Window("Biking Catalog GUI", layout, finalize=True)

    # Initialize filters / dropdowns from DB
    refresh_add_moment_video_list(window)
    refresh_browse_filters(window)

    while True:
        event, values = window.read()
        if event == sg.WINDOW_CLOSED:
            break

        # Add / Update Video
        if event == "-VID_SUBMIT-":
            file_str = values.get("-VID_FILE-") or ""
            if not file_str:
                window["-VID_STATUS-"].update("Please choose a video file.", text_color="red")
                continue

            season = values.get("-VID_SEASON-") or ""
            ride_type = values.get("-VID_RIDETYPE-") or ""
            borough = values.get("-VID_BOROUGH-") or ""
            neighborhood = values.get("-VID_NEIGHBORHOOD-") or ""
            notes = values.get("-VID_NOTES-") or ""
            try:
                audio_q_val = int(values.get("-VID_AUDIOQ-")) if values.get("-VID_AUDIOQ-") else None
            except ValueError:
                audio_q_val = None

            try:
                insert_or_update_video(
                    Path(file_str),
                    season=season,
                    ride_type=ride_type,
                    borough=borough,
                    neighborhood=neighborhood,
                    audio_quality=audio_q_val,
                    notes=notes,
                )
                window["-VID_STATUS-"].update("Video added/updated.", text_color="green")
                # refresh video lists that depend on videos
                refresh_add_moment_video_list(window)
                refresh_browse_filters(window)
            except Exception as e:
                window["-VID_STATUS-"].update(f"Error: {e}", text_color="red")

        # Refresh video list in Add Moment tab
        if event == "-MOM_REFRESH_VIDS-":
            refresh_add_moment_video_list(window)
            window["-MOM_STATUS-"].update("Video list refreshed.", text_color="green")

        # Add Moment
        if event == "-MOM_SUBMIT-":
            video_choice = values.get("-MOM_VIDEO-") or ""
            if "—" in video_choice:
                video_id = video_choice.split("—", 1)[0].strip()
            else:
                video_id = video_choice.strip()

            time_str = (values.get("-MOM_TIME-") or "").strip()
            duration_str = (values.get("-MOM_DURATION-") or "").strip()
            event_type = (values.get("-MOM_EVENT-") or "").strip()
            desc = values.get("-MOM_DESC-") or ""
            tags = values.get("-MOM_TAGS-") or ""

            if not video_id:
                window["-MOM_STATUS-"].update("Please select a video.", text_color="red")
                continue
            if not time_str:
                window["-MOM_STATUS-"].update("Please enter a time.", text_color="red")
                continue
            if not event_type:
                window["-MOM_STATUS-"].update("Please enter an event type.", text_color="red")
                continue

            success, message = insert_moment(video_id, time_str, event_type, desc, tags, duration_str)
            window["-MOM_STATUS-"].update(message, text_color="green" if success else "red")

            if success:
                # refresh browse filters (new event types etc.)
                refresh_browse_filters(window)

        # Browse: switch view
        if event == "-BR_VIEW-":
            view = values.get("-BR_VIEW-")
            if view == "Videos":
                window["-BR_VID_FILTERS-"].update(visible=True)
                window["-BR_MOM_FILTERS-"].update(visible=False)
            else:
                window["-BR_VID_FILTERS-"].update(visible=False)
                window["-BR_MOM_FILTERS-"].update(visible=True)

        # Browse: load videos
        if event == "-BR_VID_LOAD-":
            if values.get("-BR_VIEW-") != "Videos":
                continue
            season = values.get("-BR_VID_F_SEASON-") or ""
            ride_type = values.get("-BR_VID_F_RIDETYPE-") or ""
            borough = values.get("-BR_VID_F_BOROUGH-") or ""
            sort_by = values.get("-BR_VID_SORT-") or "File Name"
            descending = bool(values.get("-BR_VID_DESC-"))

            headings, data = fetch_videos_filtered(
                season=season or None,
                ride_type=ride_type or None,
                borough=borough or None,
                sort_by=sort_by,
                ascending=not descending,
            )
            window["-BR_TABLE-"].update(values=data, headings=headings)

        # Browse: load moments
        if event == "-BR_MOM_LOAD-":
            view = values.get("-BR_VIEW-")
            if view != "Moments":
                continue
            event_type = values.get("-BR_MOM_F_EVENT-") or ""
            video_id = values.get("-BR_MOM_F_VIDEO-") or ""
            sort_by = values.get("-BR_MOM_SORT-") or "Time"
            descending = bool(values.get("-BR_MOM_DESC-"))

            headings, data = fetch_moments_filtered(
                event_type=event_type or None,
                video_id=video_id or None,
                sort_by=sort_by,
                ascending=not descending,
            )
            window["-BR_TABLE-"].update(values=data, headings=headings)

        # Handle switching between Videos/Moments view in browse tab
        if event in ("-BR_VIEW-",):
            view = values.get("-BR_VIEW-")
            if view == "Videos":
                window["-BR_VID_FILTERS-"].update(visible=True)
                window["-BR_MOM_FILTERS-"].update(visible=False)
            else:
                window["-BR_VID_FILTERS-"].update(visible=False)
                window["-BR_MOM_FILTERS-"].update(visible=True)

    window.close()


if __name__ == "__main__":
    main()
