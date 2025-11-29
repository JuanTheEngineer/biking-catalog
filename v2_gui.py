from __future__ import annotations

import json
from pathlib import Path
from typing import List, Dict, Optional

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import v2_db
from v2_service import (
    init_db,
    scan_dir,
    list_videos,
    set_ingestion_status,
    add_annotation,
    list_annotations,
    format_timecode,
)


CONFIG_PATH = (Path(__file__).parent / "biking_catalog_v2_config.json").resolve()


class AppConfig:
    """
    Simple JSON-backed config:
      - db_path: path to the v2 SQLite DB
      - sync_dirs: list of {root: str, camera: str}
    """

    def __init__(self, db_path: Optional[str] = None, sync_dirs: Optional[List[Dict]] = None):
        self.db_path = db_path
        self.sync_dirs: List[Dict] = sync_dirs or []

    @classmethod
    def load(cls) -> "AppConfig":
        if CONFIG_PATH.exists():
            try:
                data = json.loads(CONFIG_PATH.read_text())
                return cls(
                    db_path=data.get("db_path"),
                    sync_dirs=data.get("sync_dirs") or [],
                )
            except Exception:
                # If config is corrupted, start fresh
                return cls()
        return cls()

    def save(self) -> None:
        data = {
            "db_path": self.db_path,
            "sync_dirs": self.sync_dirs,
        }
        CONFIG_PATH.write_text(json.dumps(data, indent=2))


class BikingCatalogV2GUI(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Biking Catalog v2")
        self.geometry("1100x700")

        self.config_mgr = AppConfig.load()

        # Status variables
        self.db_status_var = tk.StringVar()
        self.sync_status_var = tk.StringVar()

        # Attach DB if configured
        self._configure_db_path(self.config_mgr.db_path)

        # Build main layout
        self._build_top_bar()
        self._build_notebook()

        # Initial data load
        self.refresh_videos()

    # ---------- DB + Config handling ----------

    def _configure_db_path(self, db_path: Optional[str]) -> None:
        """Set the v2_db.DB_PATH and init DB if a path is provided."""
        if db_path:
            p = Path(db_path).expanduser().resolve()
            v2_db.DB_PATH = p
            try:
                init_db()
                self.db_status_var.set(f"DB: {p}")
            except Exception as e:
                self.db_status_var.set(f"DB error: {e}")
        else:
            self.db_status_var.set("DB: not set")

    def choose_existing_db(self) -> None:
        path = filedialog.askopenfilename(
            title="Select existing biking_catalog_v2.db",
            filetypes=[("SQLite DB", "*.db"), ("All files", "*.*")],
        )
        if not path:
            return
        self.config_mgr.db_path = path
        self.config_mgr.save()
        self._configure_db_path(path)
        self.refresh_videos()

    def create_new_db(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Create new biking_catalog_v2.db",
            defaultextension=".db",
            initialfile="biking_catalog_v2.db",
            filetypes=[("SQLite DB", "*.db"), ("All files", "*.*")],
        )
        if not path:
            return
        # Overwrite DB_PATH and init
        self.config_mgr.db_path = path
        self.config_mgr.save()
        self._configure_db_path(path)
        self.refresh_videos()
        messagebox.showinfo("DB created", f"New DB created at:\n{path}")

    # ---------- UI Layout ----------

    def _build_top_bar(self) -> None:
        top = ttk.Frame(self)
        top.pack(side="top", fill="x", padx=8, pady=6)

        # DB controls
        db_frame = ttk.LabelFrame(top, text="Database")
        db_frame.pack(side="left", fill="x", expand=True, padx=(0, 8))

        ttk.Label(db_frame, textvariable=self.db_status_var).pack(
            side="left", padx=4
        )
        ttk.Button(db_frame, text="Open Existing…", command=self.choose_existing_db).pack(
            side="left", padx=4
        )
        ttk.Button(db_frame, text="New DB…", command=self.create_new_db).pack(
            side="left", padx=4
        )

        # Sync controls
        sync_frame = ttk.LabelFrame(top, text="Sync")
        sync_frame.pack(side="right", fill="x", expand=True)

        ttk.Button(sync_frame, text="Manage Sync Dirs…", command=self.open_sync_dirs_window).pack(
            side="left", padx=4
        )
        ttk.Button(sync_frame, text="Sync Now", command=self.sync_now).pack(
            side="left", padx=4
        )
        ttk.Label(sync_frame, textvariable=self.sync_status_var).pack(
            side="left", padx=4
        )

    def _build_notebook(self) -> None:
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        # Videos tab
        self.videos_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.videos_tab, text="Videos")

        self._build_videos_tab()

        # Annotations overview tab (simple global view)
        self.annotations_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.annotations_tab, text="Annotations Overview")

        self._build_annotations_tab()

    # ---------- Sync Directories Window ----------

    def open_sync_dirs_window(self) -> None:
        win = tk.Toplevel(self)
        win.title("Sync Directories")
        win.geometry("600x300")

        frame = ttk.Frame(win)
        frame.pack(fill="both", expand=True, padx=8, pady=8)

        cols = ("root", "camera")
        tree = ttk.Treeview(frame, columns=cols, show="headings", height=6)
        tree.heading("root", text="Root Directory")
        tree.heading("camera", text="Camera")
        tree.column("root", width=380)
        tree.column("camera", width=120)
        tree.pack(side="top", fill="both", expand=True)

        for sd in self.config_mgr.sync_dirs:
            tree.insert("", "end", values=(sd.get("root", ""), sd.get("camera", "")))

        controls = ttk.Frame(frame)
        controls.pack(side="bottom", fill="x", pady=4)

        root_var = tk.StringVar()
        camera_var = tk.StringVar()

        ttk.Label(controls, text="Root:").grid(row=0, column=0, sticky="w", padx=2)
        root_entry = ttk.Entry(controls, textvariable=root_var, width=40)
        root_entry.grid(row=0, column=1, sticky="we", padx=2)

        def browse_root() -> None:
            path = filedialog.askdirectory(title="Select raw footage root")
            if path:
                root_var.set(path)

        ttk.Button(controls, text="Browse…", command=browse_root).grid(
            row=0, column=2, padx=2
        )

        ttk.Label(controls, text="Camera:").grid(row=1, column=0, sticky="w", padx=2)
        ttk.Entry(controls, textvariable=camera_var, width=20).grid(
            row=1, column=1, sticky="w", padx=2
        )

        def add_sync_dir() -> None:
            r = root_var.get().strip()
            c = camera_var.get().strip()
            if not r:
                messagebox.showerror("Error", "Root directory is required.")
                return
            sd = {"root": r, "camera": c or None}
            self.config_mgr.sync_dirs.append(sd)
            self.config_mgr.save()
            tree.insert("", "end", values=(sd["root"], sd["camera"] or ""))

        def remove_selected() -> None:
            sel = tree.selection()
            if not sel:
                return
            indices = []
            for item in sel:
                vals = tree.item(item, "values")
                root_val = vals[0]
                camera_val = vals[1] or None
                # find matching in list
                for idx, sd in enumerate(self.config_mgr.sync_dirs):
                    if sd.get("root") == root_val and (sd.get("camera") or "") == (camera_val or ""):
                        indices.append(idx)
                        break
                tree.delete(item)
            # remove in reverse order to avoid index shift
            for idx in sorted(indices, reverse=True):
                self.config_mgr.sync_dirs.pop(idx)
            self.config_mgr.save()

        ttk.Button(controls, text="Add", command=add_sync_dir).grid(
            row=2, column=0, pady=4
        )
        ttk.Button(controls, text="Remove Selected", command=remove_selected).grid(
            row=2, column=1, pady=4, sticky="w"
        )

        controls.columnconfigure(1, weight=1)

    def sync_now(self) -> None:
        if not self.config_mgr.db_path:
            messagebox.showerror("No DB", "Set or create a DB first.")
            return
        if not self.config_mgr.sync_dirs:
            messagebox.showinfo("No sync dirs", "No sync directories configured yet.")
            return

        total_inserted = 0
        for sd in self.config_mgr.sync_dirs:
            root = Path(sd["root"])
            camera = sd.get("camera")
            try:
                inserted = scan_dir(root, camera=camera, compute_hash=False)
                total_inserted += inserted
            except Exception as e:
                messagebox.showerror("Sync error", f"Error scanning {root}:\n{e}")
                return

        self.sync_status_var.set(f"Synced. New videos: {total_inserted}")
        self.refresh_videos()

    # ---------- Videos Tab ----------

    def _build_videos_tab(self) -> None:
        frame = self.videos_tab

        top_bar = ttk.Frame(frame)
        top_bar.pack(side="top", fill="x", pady=4)

        ttk.Label(top_bar, text="Filter by status:").pack(side="left", padx=4)
        self.video_status_filter = tk.StringVar(value="")
        status_combo = ttk.Combobox(
            top_bar,
            textvariable=self.video_status_filter,
            values=["", "unreviewed", "in_progress", "done"],
            width=15,
        )
        status_combo.pack(side="left")
        status_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh_videos())

        ttk.Button(top_bar, text="Refresh", command=self.refresh_videos).pack(
            side="left", padx=4
        )

        ttk.Button(top_bar, text="Annotate Selected", command=self.open_selected_annotation_window).pack(
            side="right", padx=4
        )

        # Treeview
        cols = (
            "id",
            "video_key",
            "camera",
            "file_name",
            "status",
            "last_reviewed",
            "created_at",
        )
        self.videos_tree = ttk.Treeview(frame, columns=cols, show="headings")
        for col, text in [
            ("id", "ID"),
            ("video_key", "Video Key"),
            ("camera", "Camera"),
            ("file_name", "File Name"),
            ("status", "Status"),
            ("last_reviewed", "Last Reviewed"),
            ("created_at", "Created At"),
        ]:
            self.videos_tree.heading(col, text=text)
        self.videos_tree.column("id", width=40, anchor="e")
        self.videos_tree.column("video_key", width=100)
        self.videos_tree.column("camera", width=100)
        self.videos_tree.column("file_name", width=260)
        self.videos_tree.column("status", width=90)
        self.videos_tree.column("last_reviewed", width=110)
        self.videos_tree.column("created_at", width=140)

        self.videos_tree.pack(fill="both", expand=True, padx=4, pady=4)

        # Double-click to open annotation
        self.videos_tree.bind("<Double-1>", self._on_video_double_click)

    def refresh_videos(self) -> None:
        if not self.config_mgr.db_path:
            # No DB set yet
            for i in self.videos_tree.get_children():
                self.videos_tree.delete(i)
            return

        status_filter = self.video_status_filter.get().strip() or None

        try:
            rows = list_videos(status=status_filter)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to list videos:\n{e}")
            return

        self.videos_tree.delete(*self.videos_tree.get_children())
        for r in rows:
            self.videos_tree.insert(
                "",
                "end",
                values=(
                    r["id"],
                    r["video_key"],
                    r.get("camera") or "",
                    r["file_name"],
                    r["ingestion_status"],
                    format_timecode(r.get("last_reviewed_second")),
                    r["created_at"],
                ),
            )

    def _get_selected_video_ref(self) -> Optional[str]:
        sel = self.videos_tree.selection()
        if not sel:
            return None
        item = sel[0]
        vals = self.videos_tree.item(item, "values")
        # video_key is column index 1
        return vals[1]

    def _on_video_double_click(self, event) -> None:
        video_ref = self._get_selected_video_ref()
        if video_ref:
            self.open_annotation_window(video_ref)

    def open_selected_annotation_window(self) -> None:
        video_ref = self._get_selected_video_ref()
        if not video_ref:
            messagebox.showinfo("No selection", "Select a video first.")
            return
        self.open_annotation_window(video_ref)

    def open_annotation_window(self, video_ref: str) -> None:
        AnnotationWindow(self, video_ref)


    # ---------- Annotations Overview Tab ----------

    def _build_annotations_tab(self) -> None:
        frame = self.annotations_tab

        info = ttk.Label(
            frame,
            text=(
                "Annotations Overview\n\n"
                "This tab gives a simple global view of annotations across videos.\n"
                "Select a video in the Videos tab and open Annotation Mode for detailed work.\n"
            ),
            justify="left",
        )
        info.pack(side="top", anchor="w", padx=8, pady=8)

        # Simple button to show how many annotations exist in total
        stats_frame = ttk.Frame(frame)
        stats_frame.pack(side="top", anchor="w", padx=8, pady=4)

        self.annotations_stats_var = tk.StringVar(value="Total annotations: (click refresh)")

        ttk.Button(stats_frame, text="Refresh Annotation Count", command=self.refresh_annotations_stats).pack(
            side="left"
        )
        ttk.Label(stats_frame, textvariable=self.annotations_stats_var).pack(
            side="left", padx=8
        )

    def refresh_annotations_stats(self) -> None:
        if not self.config_mgr.db_path:
            self.annotations_stats_var.set("No DB configured.")
            return
        try:
            conn = v2_db.get_connection()
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) AS c FROM annotations;")
            row = cur.fetchone()
            count = row["c"] if row else 0
            conn.close()
            self.annotations_stats_var.set(f"Total annotations in DB: {count}")
        except Exception as e:
            self.annotations_stats_var.set(f"Error: {e}")


# ---------- Annotation Window ----------


class AnnotationWindow(tk.Toplevel):
    """
    One-video annotation mode.

    Shows:
      - video metadata
      - annotation count
      - text box for annotation text
      - scope radio buttons: video / instant / span
      - time sliders (instant: one slider, span: two sliders)
      - existing annotations table
    """

    def __init__(self, parent: BikingCatalogV2GUI, video_ref: str) -> None:
        super().__init__(parent)
        self.title(f"Annotate Video: {video_ref}")
        self.geometry("900x600")
        self.parent = parent
        self.video_ref = video_ref

        # State
        self.scope_var = tk.StringVar(value="video")
        self.instant_pos = tk.DoubleVar(value=0.0)
        self.span_start = tk.DoubleVar(value=0.0)
        self.span_end = tk.DoubleVar(value=10.0)  # default small span
        self.annotation_count_var = tk.StringVar()

        # For now, assume max duration 3600s (1 hour)
        self.max_duration = 3600.0

        self._build_ui()
        self._load_video_header_and_annotations()

    def _build_ui(self) -> None:
        # Top metadata frame
        meta_frame = ttk.Frame(self)
        meta_frame.pack(side="top", fill="x", padx=8, pady=8)

        self.meta_label = ttk.Label(meta_frame, text="Loading video info...")
        self.meta_label.pack(side="left", anchor="w")

        ttk.Label(meta_frame, textvariable=self.annotation_count_var).pack(
            side="right", anchor="e"
        )

        # Annotation input frame
        input_frame = ttk.LabelFrame(self, text="Create Annotation")
        input_frame.pack(side="top", fill="x", padx=8, pady=4)

        # Text box
        text_label = ttk.Label(input_frame, text="Annotation text:")
        text_label.grid(row=0, column=0, sticky="nw", padx=4, pady=4)

        self.text_widget = tk.Text(input_frame, height=4, wrap="word")
        self.text_widget.grid(row=0, column=1, sticky="nsew", padx=4, pady=4)

        # Note: OS-level dictation (e.g. macOS fn+fn) can be used inside this text box.

        # Scope + time controls
        scope_frame = ttk.Frame(input_frame)
        scope_frame.grid(row=1, column=0, columnspan=2, sticky="we", padx=4, pady=4)

        ttk.Label(scope_frame, text="Scope:").grid(row=0, column=0, sticky="w")

        ttk.Radiobutton(
            scope_frame,
            text="Video",
            variable=self.scope_var,
            value="video",
            command=self._on_scope_change,
        ).grid(row=0, column=1, sticky="w", padx=4)

        ttk.Radiobutton(
            scope_frame,
            text="Instant",
            variable=self.scope_var,
            value="instant",
            command=self._on_scope_change,
        ).grid(row=0, column=2, sticky="w", padx=4)

        ttk.Radiobutton(
            scope_frame,
            text="Span",
            variable=self.scope_var,
            value="span",
            command=self._on_scope_change,
        ).grid(row=0, column=3, sticky="w", padx=4)

        # Instant slider
        instant_frame = ttk.Frame(input_frame)
        instant_frame.grid(row=2, column=0, columnspan=2, sticky="we", padx=4, pady=2)

        ttk.Label(instant_frame, text="Instant time:").grid(row=0, column=0, sticky="w")
        self.instant_label = ttk.Label(instant_frame, text="00:00:00")
        self.instant_label.grid(row=0, column=2, sticky="e", padx=4)

        self.instant_scale = ttk.Scale(
            instant_frame,
            from_=0.0,
            to=self.max_duration,
            variable=self.instant_pos,
            command=lambda v: self._update_instant_label(),
        )
        self.instant_scale.grid(row=0, column=1, sticky="we", padx=4)
        instant_frame.columnconfigure(1, weight=1)

        # Span sliders
        span_frame = ttk.Frame(input_frame)
        span_frame.grid(row=3, column=0, columnspan=2, sticky="we", padx=4, pady=2)

        ttk.Label(span_frame, text="Span start:").grid(row=0, column=0, sticky="w")
        self.span_start_label = ttk.Label(span_frame, text="00:00:00")
        self.span_start_label.grid(row=0, column=2, sticky="e", padx=4)
        self.span_start_scale = ttk.Scale(
            span_frame,
            from_=0.0,
            to=self.max_duration,
            variable=self.span_start,
            command=lambda v: self._on_span_change("start"),
        )
        self.span_start_scale.grid(row=0, column=1, sticky="we", padx=4)

        ttk.Label(span_frame, text="Span end:").grid(row=1, column=0, sticky="w")
        self.span_end_label = ttk.Label(span_frame, text="00:00:10")
        self.span_end_label.grid(row=1, column=2, sticky="e", padx=4)
        self.span_end_scale = ttk.Scale(
            span_frame,
            from_=0.0,
            to=self.max_duration,
            variable=self.span_end,
            command=lambda v: self._on_span_change("end"),
        )
        self.span_end_scale.grid(row=1, column=1, sticky="we", padx=4)

        span_frame.columnconfigure(1, weight=1)

        # Submit button
        button_frame = ttk.Frame(input_frame)
        button_frame.grid(row=4, column=0, columnspan=2, sticky="e", padx=4, pady=4)

        ttk.Button(button_frame, text="Submit Annotation", command=self.submit_annotation).pack(
            side="right", padx=4
        )
        ttk.Button(button_frame, text="Clear Text", command=self.clear_text).pack(
            side="right", padx=4
        )

        input_frame.columnconfigure(1, weight=1)

        # Existing annotations table
        table_frame = ttk.LabelFrame(self, text="Existing Annotations")
        table_frame.pack(side="top", fill="both", expand=True, padx=8, pady=4)

        cols = ("id", "scope", "start", "end", "text", "source", "created_at")
        self.ann_tree = ttk.Treeview(table_frame, columns=cols, show="headings")
        self.ann_tree.heading("id", text="ID")
        self.ann_tree.heading("scope", text="Scope")
        self.ann_tree.heading("start", text="Start")
        self.ann_tree.heading("end", text="End")
        self.ann_tree.heading("text", text="Text")
        self.ann_tree.heading("source", text="Source")
        self.ann_tree.heading("created_at", text="Created At")

        self.ann_tree.column("id", width=40, anchor="e")
        self.ann_tree.column("scope", width=70)
        self.ann_tree.column("start", width=80)
        self.ann_tree.column("end", width=80)
        self.ann_tree.column("text", width=360)
        self.ann_tree.column("source", width=80)
        self.ann_tree.column("created_at", width=140)

        self.ann_tree.pack(fill="both", expand=True, padx=4, pady=4)

        # Initial scope state
        self._on_scope_change()
        self._update_instant_label()
        self._on_span_change("start")
        self._on_span_change("end")

    def _load_video_header_and_annotations(self) -> None:
        try:
            header, annotations = list_annotations(self.video_ref)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load annotations:\n{e}")
            self.destroy()
            return

        meta_text = f"Video {header['id']} — {header['video_key']} — {header['file_name']}"
        self.meta_label.config(text=meta_text)

        self._populate_annotations_table(annotations)

    def _populate_annotations_table(self, annotations: List[Dict]) -> None:
        self.ann_tree.delete(*self.ann_tree.get_children())
        for r in annotations:
            self.ann_tree.insert(
                "",
                "end",
                values=(
                    r["id"],
                    r["scope"],
                    format_timecode(r.get("start_sec")),
                    format_timecode(r.get("end_sec")),
                    (r["text"][:80] + "…") if len(r["text"]) > 80 else r["text"],
                    r["source"],
                    r["created_at"],
                ),
            )
        self.annotation_count_var.set(f"Annotations: {len(annotations)}")

    # ----- Scope + sliders -----

    def _on_scope_change(self) -> None:
        scope = self.scope_var.get()
        if scope == "video":
            self.instant_scale.state(["disabled"])
            self.span_start_scale.state(["disabled"])
            self.span_end_scale.state(["disabled"])
        elif scope == "instant":
            self.instant_scale.state(["!disabled"])
            self.span_start_scale.state(["disabled"])
            self.span_end_scale.state(["disabled"])
        elif scope == "span":
            self.instant_scale.state(["disabled"])
            self.span_start_scale.state(["!disabled"])
            self.span_end_scale.state(["!disabled"])

    def _update_instant_label(self) -> None:
        sec = int(self.instant_pos.get())
        self.instant_label.config(text=format_timecode(sec))

    def _on_span_change(self, which: str) -> None:
        # Ensure start <= end
        if which == "start":
            if self.span_start.get() > self.span_end.get():
                self.span_end.set(self.span_start.get())
        else:
            if self.span_end.get() < self.span_start.get():
                self.span_start.set(self.span_end.get())

        self.span_start_label.config(text=format_timecode(int(self.span_start.get())))
        self.span_end_label.config(text=format_timecode(int(self.span_end.get())))

    # ----- Actions -----

    def clear_text(self) -> None:
        self.text_widget.delåete("1.0", "end")

    def submit_annotation(self) -> None:
        text = self.text_widget.get("1.0", "end").strip()
        if not text:
            messagebox.showerror("Error", "Annotation text cannot be empty.")
            return

        scope = self.scope_var.get()
        start_str = None
        end_str = None

        if scope == "instant":
            sec = int(self.instant_pos.get())
            start_str = str(sec)
        elif scope == "span":
            start_sec = int(self.span_start.get())
            end_sec = int(self.span_end.get())
            start_str = str(start_sec)
            end_str = str(end_sec)

        try:
            result = add_annotation(
                video_ref=self.video_ref,
                text=text,
                start=start_str,
                end=end_str,
                source="manual",
                update_last_reviewed=True,
            )
        except Exception as e:
            messagebox.showerror("Error", f"Failed to add annotation:\n{e}")
            return

        # Clear text and refresh annotations
        self.clear_text()
        _, annotations = list_annotations(self.video_ref)
        self._populate_annotations_table(annotations)

        messagebox.showinfo(
            "Annotation added",
            f"Added annotation ({result['scope']}):\n{result['text'][:80]}",
        )


if __name__ == "__main__":
    app = BikingCatalogV2GUI()
    app.mainloop()
