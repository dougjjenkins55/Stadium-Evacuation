"""Tkinter entry point for the Stadium Evacuation simulator."""

from __future__ import annotations

import copy
from datetime import date
import math
import os
from pathlib import Path
import platform
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Any

from simulation import (
    CELL_M,
    M_PER_FOOT,
    Exit,
    FloorPlan,
    Rect,
    Simulation,
    Wall,
    door_only_time_minutes,
    exit_capacity_people_per_min,
)
from scenario_store import load_scenarios, write_scenarios


APP_NAME = "Stadium Evacuation"
SAMPLE_PLAN = FloorPlan(
    width_m=40.0,
    height_m=25.0,
    obstacles=[Rect(13.0, 10.0, 19.0, 12.0)],
    exits=[Exit("E1", "south", 20.0, 1.8)],
)


def user_data_directory() -> Path:
    system = platform.system()
    if system == "Darwin":
        base = Path.home() / "Library" / "Application Support"
    elif system == "Windows":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "StadiumEvacuation"


def _format_duration(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    whole_seconds = max(0, round(seconds))
    minutes, seconds_left = divmod(whole_seconds, 60)
    return f"{minutes}:{seconds_left:02d}"


class EvacuationApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_NAME)
        self.geometry("1380x900")
        self.minsize(1000, 680)
        self.configure(background="#f3f5f7")
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.plan = copy.deepcopy(SAMPLE_PLAN)
        self.seed_var = tk.StringVar(value="42")
        self.people_var = tk.StringVar(value="500")
        self.speed_var = tk.StringVar(value="1.2")
        self.width_var = tk.StringVar(value="40")
        self.height_var = tk.StringVar(value="25")
        self.units_var = tk.StringVar(value="m")
        self.exit_width_var = tk.StringVar(value="1.8")
        self.placement_var = tk.StringVar(value="Random")
        self.tool_var = tk.StringVar(value="Select")
        self.status_var = tk.StringVar(value="Edit the plan, then run an evacuation.")
        self.elapsed_var = tk.StringVar(value="0:00")
        self.out_var = tk.StringVar(value="0 / 500")
        self.remaining_var = tk.StringVar(value="500 (100%)")
        self.total_var = tk.StringVar(value="—")
        self.t50_var = tk.StringVar(value="—")
        self.t90_var = tk.StringVar(value="—")
        self.lower_var = tk.StringVar(value="—")

        self.canvas: tk.Canvas
        self.plot_canvas: tk.Canvas
        self.exit_tree: ttk.Treeview
        self._scale = 1.0
        self._origin_x = 0.0
        self._origin_y = 0.0
        self._zoom_factor = 1.0
        self._pan_offset = [0.0, 0.0]
        self._drag_start: tuple[float, float] | None = None
        self._preview_id: int | None = None
        self._edit_origin: Any = None
        self._edit_action: str | None = None
        self._selected: tuple[str, int] | None = None
        self._selected_exit: int | None = 0
        self._region: Rect | None = None
        self._sim: Simulation | None = None
        self._run_after_id: str | None = None
        self._running = False
        self._paused = False
        self._last_run_snapshot: dict[str, Any] | None = None
        self._plot_history: list[tuple[float, int]] = []
        self._scenario_records: list[dict[str, Any]] = []

        self._build_ui()
        self._load_scenarios()
        self._update_exit_width_field()
        self._refresh_canvas()
        self._refresh_results()
        self.canvas.bind("<Configure>", lambda _event: self._refresh_canvas())
        self.plot_canvas.bind("<Configure>", lambda _event: self._draw_plot())
        self.bind("<Delete>", self._delete_selected)
        self.bind("<BackSpace>", self._delete_selected)
        self.canvas.bind("<Button-1>", self._canvas_press)
        self.canvas.bind("<B1-Motion>", self._canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self._canvas_release)
        self.canvas.bind("<MouseWheel>", self._mouse_wheel)
        self.canvas.bind("<Button-4>", lambda _event: self._zoom(1.1))
        self.canvas.bind("<Button-5>", lambda _event: self._zoom(1 / 1.1))
        self.canvas.bind("<Button-3>", self._start_pan)
        self.canvas.bind("<B3-Motion>", self._pan)
        self.after(100, self._create_preview_simulation)

    def _build_ui(self) -> None:
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("TFrame", background="#f3f5f7")
        style.configure("Card.TFrame", background="#ffffff")
        style.configure("Title.TLabel", font=("TkDefaultFont", 18, "bold"), background="#f3f5f7")
        style.configure("CardTitle.TLabel", font=("TkDefaultFont", 11, "bold"), background="#ffffff")
        style.configure("Metric.TLabel", font=("TkDefaultFont", 13, "bold"), background="#ffffff")
        style.configure("Hint.TLabel", foreground="#56616d", background="#ffffff")
        style.configure("TButton", padding=(8, 5))

        header = ttk.Frame(self, padding=(18, 12))
        header.pack(fill="x")
        ttk.Label(header, text="Stadium Evacuation", style="Title.TLabel").pack(side="left")
        ttk.Label(
            header,
            text="A simplified planning model — not a life-safety certification",
            foreground="#58616b",
            background="#f3f5f7",
        ).pack(side="right", padx=8)

        body = ttk.Frame(self, padding=(12, 0, 12, 12))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        left = ttk.Frame(body, style="Card.TFrame", padding=8)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(1, weight=1)

        toolbar = ttk.Frame(left, style="Card.TFrame")
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Button(toolbar, text="Run evacuation", command=self._run).pack(side="left", padx=(0, 4))
        self.pause_button = ttk.Button(toolbar, text="Pause", command=self._toggle_pause, state="disabled")
        self.pause_button.pack(side="left", padx=4)
        ttk.Button(toolbar, text="Reset", command=self._reset_run).pack(side="left", padx=4)
        ttk.Button(toolbar, text="New placement", command=self._new_placement).pack(side="left", padx=4)
        ttk.Label(toolbar, text="Tool").pack(side="left", padx=(16, 5))
        tool_box = ttk.Combobox(
            toolbar,
            textvariable=self.tool_var,
            values=("Select", "Obstacle", "Wall", "Exit", "Region"),
            width=10,
            state="readonly",
        )
        tool_box.pack(side="left")
        tool_box.bind("<<ComboboxSelected>>", self._tool_changed)
        ttk.Label(toolbar, text="Drag to draw; right-drag to pan; scroll to zoom", style="Hint.TLabel").pack(
            side="right", padx=4
        )

        self.canvas = tk.Canvas(left, background="#e8edf1", highlightthickness=0, cursor="crosshair")
        self.canvas.grid(row=1, column=0, sticky="nsew")
        legend = ttk.Frame(left, style="Card.TFrame", padding=(5, 6, 5, 0))
        legend.grid(row=2, column=0, sticky="ew")
        ttk.Label(legend, text="● Moving", foreground="#157a5a", background="#ffffff").pack(side="left", padx=7)
        ttk.Label(legend, text="■ Queuing", foreground="#d48120", background="#ffffff").pack(side="left", padx=7)
        ttk.Label(legend, text="■ Seats / obstacles", foreground="#495564", background="#ffffff").pack(side="left", padx=7)
        ttk.Label(legend, text="━ Exit", foreground="#1876b7", background="#ffffff").pack(side="left", padx=7)

        right = ttk.Frame(body, width=390)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_propagate(False)
        right.columnconfigure(0, weight=1)
        right.rowconfigure(4, weight=1)

        inputs = ttk.Frame(right, style="Card.TFrame", padding=12)
        inputs.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(inputs, text="Plan and crowd", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(inputs, text="Floor width", background="#ffffff").grid(row=1, column=0, sticky="w", pady=(8, 2))
        self.width_entry = ttk.Entry(inputs, textvariable=self.width_var, width=8)
        self.width_entry.grid(row=1, column=1, sticky="w", padx=(5, 2), pady=(8, 2))
        ttk.Label(inputs, text="Height", background="#ffffff").grid(row=1, column=2, sticky="w", padx=(6, 0), pady=(8, 2))
        self.height_entry = ttk.Entry(inputs, textvariable=self.height_var, width=8)
        self.height_entry.grid(row=1, column=3, sticky="w", padx=5, pady=(8, 2))
        self.dimension_unit_label = ttk.Label(inputs, text="m", background="#ffffff")
        self.dimension_unit_label.grid(row=2, column=0, sticky="w")
        ttk.Button(inputs, text="Apply size", command=self._apply_size).grid(row=2, column=1, sticky="w", padx=5)
        ttk.Label(inputs, text="Units", background="#ffffff").grid(row=2, column=2, sticky="e")
        units = ttk.Combobox(inputs, textvariable=self.units_var, values=("m", "ft"), width=5, state="readonly")
        units.grid(row=2, column=3, sticky="w", padx=5)
        units.bind("<<ComboboxSelected>>", self._units_changed)

        ttk.Separator(inputs).grid(row=3, column=0, columnspan=4, sticky="ew", pady=8)
        ttk.Label(inputs, text="People", background="#ffffff").grid(row=4, column=0, sticky="w")
        ttk.Entry(inputs, textvariable=self.people_var, width=9).grid(row=4, column=1, sticky="w", padx=5)
        ttk.Label(inputs, text="Seed", background="#ffffff").grid(row=4, column=2, sticky="e")
        ttk.Entry(inputs, textvariable=self.seed_var, width=9).grid(row=4, column=3, sticky="w", padx=5)
        ttk.Label(inputs, text="Free speed (m/s)", background="#ffffff").grid(row=5, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(inputs, textvariable=self.speed_var, width=9).grid(row=5, column=1, sticky="w", padx=5, pady=(6, 0))
        ttk.Label(inputs, text="Placement", background="#ffffff").grid(row=5, column=2, sticky="e", pady=(6, 0))
        placement = ttk.Combobox(
            inputs, textvariable=self.placement_var, values=("Random", "Drawn region"), width=12, state="readonly"
        )
        placement.grid(row=5, column=3, sticky="w", padx=5, pady=(6, 0))
        placement.bind("<<ComboboxSelected>>", lambda _event: self._refresh_canvas())

        ttk.Separator(inputs).grid(row=6, column=0, columnspan=4, sticky="ew", pady=8)
        ttk.Label(inputs, text="Selected exit width", background="#ffffff").grid(row=7, column=0, columnspan=2, sticky="w")
        ttk.Entry(inputs, textvariable=self.exit_width_var, width=9).grid(row=7, column=2, sticky="w", padx=4)
        ttk.Button(inputs, text="Set width", command=self._set_exit_width).grid(row=7, column=3, sticky="w", padx=4)
        ttk.Label(inputs, textvariable=self.status_var, wraplength=310, style="Hint.TLabel").grid(
            row=8, column=0, columnspan=4, sticky="w", pady=(8, 0)
        )

        metrics = ttk.Frame(right, style="Card.TFrame", padding=12)
        metrics.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(metrics, text="Evacuation", style="CardTitle.TLabel").grid(row=0, column=0, columnspan=4, sticky="w")
        self._metric(metrics, 1, 0, "Elapsed", self.elapsed_var)
        self._metric(metrics, 1, 2, "Evacuated", self.out_var)
        self._metric(metrics, 2, 0, "Remaining", self.remaining_var)
        self._metric(metrics, 2, 2, "Total", self.total_var)
        self._metric(metrics, 3, 0, "50% out", self.t50_var)
        self._metric(metrics, 3, 2, "90% out", self.t90_var)
        self._metric(metrics, 4, 0, "Door-only lower bound", self.lower_var)

        exit_card = ttk.Frame(right, style="Card.TFrame", padding=12)
        exit_card.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(exit_card, text="Exit flow", style="CardTitle.TLabel").pack(anchor="w", pady=(0, 5))
        columns = ("width", "max", "out", "avg")
        self.exit_tree = ttk.Treeview(exit_card, columns=columns, show="headings", height=3)
        for column, heading, width in (
            ("width", "Width (m / ft)", 126), ("max", "Max/min", 75), ("out", "Out", 45), ("avg", "Avg/min", 70)
        ):
            self.exit_tree.heading(column, text=heading)
            self.exit_tree.column(column, width=width, anchor="center", stretch=False)
        self.exit_tree.pack(fill="x")

        plot_card = ttk.Frame(right, style="Card.TFrame", padding=12)
        plot_card.grid(row=3, column=0, sticky="nsew", pady=(0, 8))
        ttk.Label(plot_card, text="People remaining over time", style="CardTitle.TLabel").pack(anchor="w")
        self.plot_canvas = tk.Canvas(plot_card, height=150, background="#ffffff", highlightthickness=0)
        self.plot_canvas.pack(fill="both", expand=True, pady=(5, 0))

        actions = ttk.Frame(right, style="Card.TFrame", padding=10)
        actions.grid(row=4, column=0, sticky="nsew")
        self.save_button = ttk.Button(actions, text="Save scenario", command=self._save_scenario)
        self.save_button.pack(fill="x", pady=2)
        self.load_button = ttk.Button(actions, text="Load scenario", command=self._load_scenario_dialog)
        self.load_button.pack(fill="x", pady=2)
        self.compare_button = ttk.Button(actions, text="Compare saved runs", command=self._compare_scenarios)
        self.compare_button.pack(fill="x", pady=2)
        self.export_button = ttk.Button(actions, text="Export PDF report", command=self._export_pdf, state="disabled")
        self.export_button.pack(fill="x", pady=2)
        ttk.Label(
            actions,
            text="Door flow uses 24 people/min/ft as a rule of thumb. Reports and saved-scenario controls are optional features.",
            wraplength=300,
            style="Hint.TLabel",
        ).pack(anchor="w", pady=(7, 0))

    @staticmethod
    def _metric(parent: ttk.Frame, row: int, column: int, title: str, variable: tk.StringVar) -> None:
        ttk.Label(parent, text=title, background="#ffffff", foreground="#56616d").grid(
            row=row, column=column, sticky="w", padx=(0, 5), pady=3
        )
        ttk.Label(parent, textvariable=variable, style="Metric.TLabel").grid(
            row=row, column=column + 1, sticky="w", padx=(0, 10), pady=3
        )

    def _unit_factor(self) -> float:
        return 1.0 if self.units_var.get() == "m" else 1.0 / M_PER_FOOT

    def _units_changed(self, _event: tk.Event | None = None) -> None:
        factor = self._unit_factor()
        self.width_var.set(f"{self.plan.width_m * factor:.3g}")
        self.height_var.set(f"{self.plan.height_m * factor:.3g}")
        if self._selected_exit is not None and self._selected_exit < len(self.plan.exits):
            self.exit_width_var.set(f"{self.plan.exits[self._selected_exit].width_m * factor:.3g}")
        self.dimension_unit_label.configure(text=self.units_var.get())

    def _read_parameters(self) -> tuple[int, int, float, float, float]:
        try:
            people = int(self.people_var.get())
            seed = int(self.seed_var.get())
            speed = float(self.speed_var.get())
            width = float(self.width_var.get()) / self._unit_factor()
            height = float(self.height_var.get()) / self._unit_factor()
        except ValueError as exc:
            raise ValueError("Enter valid numbers for dimensions, crowd size, seed, and speed.") from exc
        if not 100 <= people <= 2000:
            raise ValueError("Crowd size must be from 100 to 2,000 people.")
        if not 0 <= seed <= 2_147_483_647:
            raise ValueError("Seed must be an integer from 0 to 2,147,483,647.")
        if not 5 <= width <= 200 or not 5 <= height <= 200:
            raise ValueError("Floor width and height must each be from 5 to 200 m.")
        if not 0.3 <= speed <= 2.0:
            raise ValueError("Walking speed must be from 0.3 to 2.0 m/s.")
        return people, seed, speed, width, height

    def _apply_size(self) -> None:
        try:
            _people, _seed, _speed, width, height = self._read_parameters()
        except ValueError as exc:
            messagebox.showerror("Invalid floor size", str(exc), parent=self)
            return
        old_width, old_height = self.plan.width_m, self.plan.height_m
        if width != old_width or height != old_height:
            sx, sy = width / old_width, height / old_height
            for rect in self.plan.obstacles:
                rect.x0 *= sx
                rect.x1 *= sx
                rect.y0 *= sy
                rect.y1 *= sy
            for wall in self.plan.walls:
                wall.x0 *= sx
                wall.x1 *= sx
                wall.y0 *= sy
                wall.y1 *= sy
            for exit_item in self.plan.exits:
                exit_item.position_m *= sx if exit_item.side in ("north", "south") else sy
            if self._region:
                self._region.x0 *= sx
                self._region.x1 *= sx
                self._region.y0 *= sy
                self._region.y1 *= sy
            self.plan.width_m = width
            self.plan.height_m = height
            self._invalidate_run()
            self._refresh_canvas()
            self.status_var.set("Floor resized; review element positions and run again.")

    def _set_exit_width(self) -> None:
        if self._selected_exit is None or self._selected_exit >= len(self.plan.exits):
            messagebox.showinfo("Select an exit", "Choose an exit on the plan first.", parent=self)
            return
        try:
            width = float(self.exit_width_var.get()) / self._unit_factor()
        except ValueError:
            messagebox.showerror("Invalid width", "Enter a numeric exit width.", parent=self)
            return
        if not 0.6 <= width <= 6.0:
            messagebox.showerror("Invalid width", "Exit width must be from 0.6 to 6 m.", parent=self)
            return
        self.plan.exits[self._selected_exit].width_m = width
        self._invalidate_run()
        self._refresh_canvas()
        self._refresh_results()
        self.status_var.set("Exit width updated.")

    def _create_preview_simulation(self) -> None:
        try:
            people, seed, speed, _width, _height = self._read_parameters()
            self._sim = Simulation(self.plan, people, seed, speed)
            self._plot_history = self._sim.remaining_over_time()
        except ValueError as exc:
            self._sim = None
            self.status_var.set(str(exc))
        self._refresh_canvas()
        self._refresh_results()

    def _new_placement(self) -> None:
        self._create_preview_simulation()
        if self._sim:
            self.status_var.set(f"Generated a repeatable placement with seed {self._sim.seed}.")

    def _tool_changed(self, _event: tk.Event | None = None) -> None:
        self.canvas.configure(cursor="crosshair" if self.tool_var.get() != "Select" else "arrow")
        self.status_var.set(
            {
                "Obstacle": "Drag a rectangle to add a seat block or other obstacle.",
                "Wall": "Drag to add a straight wall segment.",
                "Exit": "Click near a floor boundary to add an exit.",
                "Region": "Drag a rectangle to define the crowd placement region.",
                "Select": "Select an element; press Delete to remove it.",
            }.get(self.tool_var.get(), "")
        )

    def _world_to_canvas(self, x: float, y: float) -> tuple[float, float]:
        return self._origin_x + x * self._scale, self._origin_y + y * self._scale

    def _canvas_to_world(self, x: float, y: float) -> tuple[float, float]:
        return (x - self._origin_x) / self._scale, (y - self._origin_y) / self._scale

    def _update_transform(self) -> None:
        width = max(200, self.canvas.winfo_width())
        height = max(200, self.canvas.winfo_height())
        margin = 30
        self._scale = min(
            (width - 2 * margin) / self.plan.width_m,
            (height - 2 * margin) / self.plan.height_m,
        ) * self._zoom_factor
        self._origin_x = (width - self.plan.width_m * self._scale) / 2 + self._pan_offset[0]
        self._origin_y = (height - self.plan.height_m * self._scale) / 2 + self._pan_offset[1]

    def _refresh_canvas(self) -> None:
        if not hasattr(self, "canvas"):
            return
        self._update_transform()
        self.canvas.delete("all")
        x0, y0 = self._world_to_canvas(0, 0)
        x1, y1 = self._world_to_canvas(self.plan.width_m, self.plan.height_m)
        self.canvas.create_rectangle(x0, y0, x1, y1, fill="#ffffff", outline="#263643", width=2)
        for index, obstacle in enumerate(self.plan.obstacles):
            rect = obstacle.normalized()
            ax, ay = self._world_to_canvas(rect.x0, rect.y0)
            bx, by = self._world_to_canvas(rect.x1, rect.y1)
            outline = "#dc7731" if self._selected == ("obstacle", index) else "#3d4854"
            self.canvas.create_rectangle(ax, ay, bx, by, fill="#b9c3cc", outline=outline, width=2)
            for row in range(1, max(2, int((by - ay) / 14))):
                yy = ay + row * (by - ay) / max(2, int((by - ay) / 14))
                self.canvas.create_line(ax + 4, yy, bx - 4, yy, fill="#8b98a4", dash=(3, 3))
        for index, wall in enumerate(self.plan.walls):
            ax, ay = self._world_to_canvas(wall.x0, wall.y0)
            bx, by = self._world_to_canvas(wall.x1, wall.y1)
            color = "#dc7731" if self._selected == ("wall", index) else "#37424d"
            self.canvas.create_line(ax, ay, bx, by, fill=color, width=max(4, self._scale * CELL_M))
        for index, exit_item in enumerate(self.plan.exits):
            start, end = self._exit_canvas_segment(exit_item)
            color = "#dc7731" if self._selected == ("exit", index) else "#1681bd"
            self.canvas.create_line(*start, *end, fill="#ffffff", width=7, capstyle="round")
            self.canvas.create_line(*start, *end, fill=color, width=4, capstyle="round")
            self.canvas.create_text(
                (start[0] + end[0]) / 2,
                (start[1] + end[1]) / 2 - 12,
                text=f"{exit_item.identifier} {exit_item.width_m:.2f} m",
                fill=color,
                font=("TkDefaultFont", 9, "bold"),
            )
        if self._region and self.placement_var.get() == "Drawn region":
            reg = self._region.normalized()
            ax, ay = self._world_to_canvas(reg.x0, reg.y0)
            bx, by = self._world_to_canvas(reg.x1, reg.y1)
            self.canvas.create_rectangle(ax, ay, bx, by, outline="#7057a3", dash=(5, 3), width=2)
        if self._sim:
            queued = {person.identifier for person in self._sim.people if person.queued_at_s is not None}
            for person in self._sim.people:
                x, y = self._sim._center(person.cell)
                cx, cy = self._world_to_canvas(x, y)
                radius = 2.2 if self._scale > 14 else 1.6
                color = "#d48120" if person.identifier in queued else "#157a5a"
                if person.identifier in queued:
                    self.canvas.create_rectangle(
                        cx - radius, cy - radius, cx + radius, cy + radius, fill=color, outline=""
                    )
                else:
                    self.canvas.create_oval(
                        cx - radius, cy - radius, cx + radius, cy + radius, fill=color, outline=""
                    )
        self.canvas.create_text(
            x0 + 5, y0 - 12, text=f"{self.plan.width_m:g} m × {self.plan.height_m:g} m",
            anchor="w", fill="#43515d",
        )
        if self._drag_start is not None and self._preview_id is None:
            pass

    def _exit_canvas_segment(self, item: Exit) -> tuple[tuple[float, float], tuple[float, float]]:
        half = item.width_m / 2
        if item.side == "north":
            start = self._world_to_canvas(max(0, item.position_m - half), 0)
            end = self._world_to_canvas(min(self.plan.width_m, item.position_m + half), 0)
        elif item.side == "south":
            start = self._world_to_canvas(max(0, item.position_m - half), self.plan.height_m)
            end = self._world_to_canvas(min(self.plan.width_m, item.position_m + half), self.plan.height_m)
        elif item.side == "west":
            start = self._world_to_canvas(0, max(0, item.position_m - half))
            end = self._world_to_canvas(0, min(self.plan.height_m, item.position_m + half))
        else:
            start = self._world_to_canvas(self.plan.width_m, max(0, item.position_m - half))
            end = self._world_to_canvas(self.plan.width_m, min(self.plan.height_m, item.position_m + half))
        return start, end

    def _canvas_press(self, event: tk.Event) -> None:
        self.canvas.focus_set()
        x, y = self._canvas_to_world(event.x, event.y)
        tool = self.tool_var.get()
        if tool == "Exit":
            distances = {
                "north": abs(y),
                "south": abs(self.plan.height_m - y),
                "west": abs(x),
                "east": abs(self.plan.width_m - x),
            }
            side = min(distances, key=distances.get)
            position = min(max(x if side in ("north", "south") else y, 0.0),
                           self.plan.width_m if side in ("north", "south") else self.plan.height_m)
            self.plan.exits.append(Exit(f"E{len(self.plan.exits) + 1}", side, position, 1.8))
            self._selected_exit = len(self.plan.exits) - 1
            self._selected = ("exit", self._selected_exit)
            self._update_exit_width_field()
            self._invalidate_run()
            self._refresh_canvas()
            self._refresh_results()
            self.status_var.set(f"Added exit {self.plan.exits[-1].identifier} on the {side} boundary.")
        elif tool == "Select":
            self._select_at(x, y)
            if self._selected is not None:
                self._drag_start = (x, y)
                kind, index = self._selected
                elements = {
                    "obstacle": self.plan.obstacles,
                    "wall": self.plan.walls,
                    "exit": self.plan.exits,
                }
                self._edit_origin = copy.deepcopy(elements[kind][index])
                self._edit_action = "move"
                if kind == "obstacle":
                    rect = self._edit_origin.normalized()
                    if math.hypot(rect.x1 - x, rect.y1 - y) <= 0.6:
                        self._edit_action = "resize"
        else:
            self._drag_start = (x, y)
            self._preview_id = self.canvas.create_rectangle(
                event.x, event.y, event.x, event.y, outline="#7057a3", dash=(4, 2), width=2
            )

    def _canvas_drag(self, event: tk.Event) -> None:
        if self._drag_start is None:
            return
        if self._preview_id is None and self.tool_var.get() == "Select" and self._selected is not None:
            x, y = self._canvas_to_world(event.x, event.y)
            dx, dy = x - self._drag_start[0], y - self._drag_start[1]
            kind, index = self._selected
            origin = self._edit_origin
            if kind == "obstacle":
                rect = origin.normalized()
                if self._edit_action == "resize":
                    self.plan.obstacles[index] = Rect(
                        rect.x0, rect.y0,
                        min(self.plan.width_m, max(rect.x0 + CELL_M, rect.x1 + dx)),
                        min(self.plan.height_m, max(rect.y0 + CELL_M, rect.y1 + dy)),
                    )
                else:
                    dx = min(max(dx, -rect.x0), self.plan.width_m - rect.x1)
                    dy = min(max(dy, -rect.y0), self.plan.height_m - rect.y1)
                    self.plan.obstacles[index] = Rect(
                        rect.x0 + dx, rect.y0 + dy, rect.x1 + dx, rect.y1 + dy
                    )
            elif kind == "wall":
                min_x, max_x = sorted((origin.x0, origin.x1))
                min_y, max_y = sorted((origin.y0, origin.y1))
                dx = min(max(dx, -min_x), self.plan.width_m - max_x)
                dy = min(max(dy, -min_y), self.plan.height_m - max_y)
                self.plan.walls[index] = Wall(
                    origin.x0 + dx, origin.y0 + dy, origin.x1 + dx, origin.y1 + dy
                )
            else:
                item = copy.deepcopy(origin)
                item.position_m += dx if item.side in ("north", "south") else dy
                limit = self.plan.width_m if item.side in ("north", "south") else self.plan.height_m
                item.position_m = min(max(item.position_m, 0.0), limit)
                self.plan.exits[index] = item
            self._refresh_canvas()
            return
        if self._preview_id is None:
            return
        start_x, start_y = self._world_to_canvas(*self._drag_start)
        self.canvas.coords(self._preview_id, start_x, start_y, event.x, event.y)

    def _canvas_release(self, event: tk.Event) -> None:
        if self._drag_start is None:
            return
        start = self._drag_start
        end = self._canvas_to_world(event.x, event.y)
        if self._preview_id is not None:
            self.canvas.delete(self._preview_id)
        self._preview_id = None
        self._drag_start = None
        if self.tool_var.get() == "Select" and self._selected is not None:
            self._edit_origin = None
            self._edit_action = None
            self._update_exit_width_field()
            self._invalidate_run()
            self._refresh_canvas()
            self._refresh_results()
            self.status_var.set("Plan element moved or resized.")
            return
        self._edit_origin = None
        self._edit_action = None
        start = (
            min(max(start[0], 0.0), self.plan.width_m),
            min(max(start[1], 0.0), self.plan.height_m),
        )
        end = (
            min(max(end[0], 0.0), self.plan.width_m),
            min(max(end[1], 0.0), self.plan.height_m),
        )
        x0, x1 = sorted((start[0], end[0]))
        y0, y1 = sorted((start[1], end[1]))
        tool = self.tool_var.get()
        if tool == "Obstacle":
            if x1 - x0 < CELL_M or y1 - y0 < CELL_M:
                messagebox.showwarning("Small obstacle", "Drag a rectangle at least 0.25 m in each direction.", parent=self)
                self._refresh_canvas()
                return
            self.plan.obstacles.append(Rect(x0, y0, x1, y1))
        elif tool == "Region":
            self._region = Rect(x0, y0, x1, y1)
            self.placement_var.set("Drawn region")
        elif tool == "Wall":
            if math.hypot(end[0] - start[0], end[1] - start[1]) < CELL_M:
                self._refresh_canvas()
                return
            if abs(end[0] - start[0]) >= abs(end[1] - start[1]):
                mid_y = (start[1] + end[1]) / 2
                self.plan.walls.append(Wall(x0, mid_y, x1, mid_y))
            else:
                mid_x = (start[0] + end[0]) / 2
                self.plan.walls.append(Wall(mid_x, y0, mid_x, y1))
        self._invalidate_run()
        self._refresh_canvas()
        self.status_var.set("Plan updated. Check that the crowd has a route to an exit.")

    def _select_at(self, x: float, y: float) -> None:
        self._selected = None
        self._selected_exit = None
        for index, item in enumerate(self.plan.exits):
            if item.side == "north" and abs(y) < 0.75 and abs(x - item.position_m) <= item.width_m:
                self._selected = ("exit", index)
                self._selected_exit = index
                break
            if item.side == "south" and abs(y - self.plan.height_m) < 0.75 and abs(x - item.position_m) <= item.width_m:
                self._selected = ("exit", index)
                self._selected_exit = index
                break
            if item.side == "west" and abs(x) < 0.75 and abs(y - item.position_m) <= item.width_m:
                self._selected = ("exit", index)
                self._selected_exit = index
                break
            if item.side == "east" and abs(x - self.plan.width_m) < 0.75 and abs(y - item.position_m) <= item.width_m:
                self._selected = ("exit", index)
                self._selected_exit = index
                break
        if self._selected is None:
            for index, rect in enumerate(self.plan.obstacles):
                norm = rect.normalized()
                if norm.x0 <= x <= norm.x1 and norm.y0 <= y <= norm.y1:
                    self._selected = ("obstacle", index)
                    break
        if self._selected is None:
            for index, wall in enumerate(self.plan.walls):
                distance = self._distance_to_segment(x, y, wall)
                if distance <= 0.5:
                    self._selected = ("wall", index)
                    break
        if self._selected_exit is not None:
            self._update_exit_width_field()
            self.status_var.set(f"Selected {self.plan.exits[self._selected_exit].identifier}; edit its width.")
        else:
            self.status_var.set("Press Delete to remove the selected plan element." if self._selected else "No element selected.")
        self._refresh_canvas()

    @staticmethod
    def _distance_to_segment(x: float, y: float, wall: Wall) -> float:
        dx, dy = wall.x1 - wall.x0, wall.y1 - wall.y0
        length_sq = dx * dx + dy * dy
        if length_sq == 0:
            return math.hypot(x - wall.x0, y - wall.y0)
        along = min(1.0, max(0.0, ((x - wall.x0) * dx + (y - wall.y0) * dy) / length_sq))
        return math.hypot(x - (wall.x0 + along * dx), y - (wall.y0 + along * dy))

    def _delete_selected(self, _event: tk.Event | None = None) -> str | None:
        if self._selected is None:
            return None
        kind, index = self._selected
        if kind == "obstacle":
            self.plan.obstacles.pop(index)
        elif kind == "wall":
            self.plan.walls.pop(index)
        elif kind == "exit":
            self.plan.exits.pop(index)
            self._selected_exit = None
        self._selected = None
        self._invalidate_run()
        self._refresh_canvas()
        self._refresh_results()
        self.status_var.set("Selected element removed.")
        return "break"

    def _update_exit_width_field(self) -> None:
        if not hasattr(self, "exit_width_var"):
            return
        if self._selected_exit is not None and self._selected_exit < len(self.plan.exits):
            item = self.plan.exits[self._selected_exit]
            self.exit_width_var.set(f"{item.width_m * self._unit_factor():.3g}")
        self.dimension_unit_label.configure(text=self.units_var.get())

    def _invalidate_run(self) -> None:
        self._running = False
        self._paused = False
        if self._run_after_id:
            self.after_cancel(self._run_after_id)
            self._run_after_id = None
        self.pause_button.configure(state="disabled", text="Pause")
        self.export_button.configure(state="disabled")
        self._sim = None
        self._last_run_snapshot = None
        self._plot_history = []

    def _run(self) -> None:
        if self._running:
            return
        try:
            people, seed, speed, width, height = self._read_parameters()
            if abs(width - self.plan.width_m) > 1e-6 or abs(height - self.plan.height_m) > 1e-6:
                raise ValueError("Apply the entered floor dimensions before starting.")
            region = self._region if self.placement_var.get() == "Drawn region" else None
            self._sim = Simulation(self.plan, people, seed, speed, region)
        except ValueError as exc:
            messagebox.showerror("Cannot start evacuation", str(exc), parent=self)
            self.status_var.set(str(exc))
            return
        self._plot_history = self._sim.remaining_over_time()
        self._running = True
        self._paused = False
        self._last_run_snapshot = None
        self.pause_button.configure(state="normal", text="Pause")
        self.export_button.configure(state="disabled")
        self.status_var.set("Simulation running.")
        self._animate()

    def _animate(self) -> None:
        if not self._running or self._paused or self._sim is None:
            return
        for _ in range(2):
            if self._sim.step():
                break
        self._plot_history = self._sim.remaining_over_time()
        self._refresh_canvas()
        self._refresh_results()
        if self._sim.completed:
            self._running = False
            self._last_run_snapshot = self._sim.snapshot()
            self.pause_button.configure(state="disabled", text="Pause")
            self.export_button.configure(state="normal")
            self.status_var.set("Evacuation complete.")
        else:
            self._run_after_id = self.after(20, self._animate)

    def _toggle_pause(self) -> None:
        if not self._running and not self._paused:
            return
        if self._paused:
            self._paused = False
            self.pause_button.configure(text="Pause")
            self._animate()
        else:
            self._paused = True
            self.pause_button.configure(text="Resume")
            if self._run_after_id:
                self.after_cancel(self._run_after_id)
                self._run_after_id = None

    def _reset_run(self) -> None:
        if self._running and not messagebox.askyesno("Reset run", "Stop and reset this evacuation?", parent=self):
            return
        self._invalidate_run()
        self._create_preview_simulation()
        self.status_var.set("Run reset to the same seed and crowd placement.")

    def _refresh_results(self) -> None:
        sim = self._sim
        try:
            people = int(self.people_var.get())
        except ValueError:
            people = 0
        self.elapsed_var.set(_format_duration(sim.time_s if sim else 0))
        out = sim.people_out if sim else 0
        remaining = max(0, people - out)
        self.out_var.set(f"{out} / {people}")
        percent = (100 * remaining / people) if people else 0
        self.remaining_var.set(f"{remaining} ({percent:.0f}%)")
        self.total_var.set(_format_duration(sim.time_s) if sim and sim.completed else "—")
        self.t50_var.set(_format_duration(sim.percentile_time_s(0.5)) if sim else "—")
        self.t90_var.set(_format_duration(sim.percentile_time_s(0.9)) if sim else "—")
        try:
            lower = door_only_time_minutes(people, self.plan.exits)
            self.lower_var.set(f"{lower:.3f} min")
        except ValueError:
            self.lower_var.set("—")
        for item in self.exit_tree.get_children():
            self.exit_tree.delete(item)
        summaries = sim.exit_summaries() if sim else [
            {
                "width_m": exit_item.width_m,
                "capacity_people_min": exit_capacity_people_per_min(exit_item.width_m),
                "people_out": 0,
                "average_people_min": None,
            }
            for exit_item in self.plan.exits
        ]
        for row in summaries:
            width_text = f'{row["width_m"]:.2f} m / {row["width_m"] / M_PER_FOOT:.2f} ft'
            avg = row["average_people_min"]
            avg_text = f"{avg:.1f}" if isinstance(avg, (int, float)) else "—"
            self.exit_tree.insert(
                "", "end",
                values=(width_text, f'{row["capacity_people_min"]:.1f}', row["people_out"], avg_text),
            )
        self._draw_plot()

    def _draw_plot(self) -> None:
        if not hasattr(self, "plot_canvas"):
            return
        canvas = self.plot_canvas
        canvas.delete("all")
        width = max(200, canvas.winfo_width())
        height = max(120, canvas.winfo_height())
        left, top, right, bottom = 38, 10, width - 10, height - 27
        canvas.create_line(left, top, left, bottom, fill="#73808b")
        canvas.create_line(left, bottom, right, bottom, fill="#73808b")
        history = self._plot_history
        if not history:
            try:
                people = int(self.people_var.get())
            except ValueError:
                people = 0
            history = [(0.0, people)]
        max_time = max(history[-1][0], 1.0)
        max_people = max(history[0][1], 1)
        canvas.create_text(left - 5, top, text=str(max_people), anchor="e", fill="#606c77")
        canvas.create_text(left - 5, bottom, text="0", anchor="e", fill="#606c77")
        canvas.create_text(left, height - 8, text="0", anchor="w", fill="#606c77")
        canvas.create_text(right, height - 8, text=f"{max_time / 60:.1f} min", anchor="e", fill="#606c77")
        points: list[float] = []
        stride = max(1, len(history) // 180)
        for time_s, remaining in history[::stride]:
            px = left + (right - left) * time_s / max_time
            py = bottom - (bottom - top) * remaining / max_people
            points.extend((px, py))
        if len(points) >= 4:
            canvas.create_line(*points, fill="#1779a5", width=2, smooth=False)
        elif points:
            canvas.create_oval(points[0] - 2, points[1] - 2, points[0] + 2, points[1] + 2, fill="#1779a5")
        if self._sim:
            for fraction, color, label in ((0.5, "#a84d9b", "50%"), (0.9, "#d48120", "90%")):
                marker_time = self._sim.percentile_time_s(fraction)
                if marker_time is None:
                    continue
                marker_x = left + (right - left) * marker_time / max_time
                marker_remaining = self._sim.people_count - math.ceil(fraction * self._sim.people_count)
                marker_y = bottom - (bottom - top) * marker_remaining / max_people
                canvas.create_oval(
                    marker_x - 3, marker_y - 3, marker_x + 3, marker_y + 3,
                    fill=color, outline="#ffffff",
                )
                canvas.create_text(marker_x + 3, marker_y - 8, text=label, anchor="w", fill=color, font=("TkDefaultFont", 8))
            if self._sim.completed:
                canvas.create_oval(
                    right - 4, bottom - 4, right + 2, bottom + 2,
                    fill="#37424d", outline="#ffffff",
                )

    def _zoom(self, factor: float) -> None:
        self._zoom_factor = max(0.6, min(4.0, self._zoom_factor * factor))
        self._refresh_canvas()

    def _mouse_wheel(self, event: tk.Event) -> None:
        self._zoom(1.1 if event.delta > 0 else 1 / 1.1)

    def _start_pan(self, event: tk.Event) -> None:
        self._pan_x = event.x
        self._pan_y = event.y

    def _pan(self, event: tk.Event) -> None:
        dx, dy = event.x - self._pan_x, event.y - self._pan_y
        self._pan_offset[0] += dx
        self._pan_offset[1] += dy
        self._pan_x, self._pan_y = event.x, event.y
        self._refresh_canvas()

    def _storage_path(self) -> Path:
        return user_data_directory() / "scenarios.json"

    def _load_scenarios(self) -> None:
        path = self._storage_path()
        try:
            self._scenario_records = load_scenarios(path)
        except (OSError, ValueError) as exc:
            self._scenario_records = []
            self.status_var.set(f"Could not read saved scenarios: {exc}")

    def _write_scenarios(self) -> None:
        write_scenarios(self._storage_path(), self._scenario_records)

    def _save_scenario(self) -> None:
        if self._last_run_snapshot is None:
            messagebox.showinfo("Run required", "Complete an evacuation before saving a scenario.", parent=self)
            return
        name = simpledialog.askstring("Save scenario", "Scenario name (1–40 characters):", parent=self)
        if name is None:
            return
        name = name.strip()
        if not 1 <= len(name) <= 40:
            messagebox.showerror("Invalid name", "Scenario name must contain 1–40 characters.", parent=self)
            return
        existing_index = next(
            (index for index, item in enumerate(self._scenario_records) if item.get("name", "").casefold() == name.casefold()),
            None,
        )
        if existing_index is not None and not messagebox.askyesno(
            "Replace scenario", f"Replace the saved scenario “{name}”?", parent=self
        ):
            return
        people, seed, speed, _width, _height = self._read_parameters()
        record = {
            "name": name,
            "plan": self.plan.to_dict(),
            "people": people,
            "seed": seed,
            "speed": speed,
            "region": as_rect_dict(self._region) if self._region else None,
            "run": self._last_run_snapshot,
        }
        try:
            if existing_index is None:
                self._scenario_records.append(record)
            else:
                self._scenario_records[existing_index] = record
            self._write_scenarios()
        except OSError as exc:
            messagebox.showerror(
                "Save failed", f"Could not save scenario.\n{exc}\n\nYour current run remains in the app.", parent=self
            )
            return
        self.status_var.set(f"Saved scenario “{name}”.")

    def _load_scenario_dialog(self) -> None:
        self._load_scenarios()
        if not self._scenario_records:
            messagebox.showinfo("No scenarios", "There are no saved scenarios on this computer.", parent=self)
            return
        dialog = tk.Toplevel(self)
        dialog.title("Saved scenarios")
        dialog.transient(self)
        dialog.grab_set()
        dialog.geometry("440x360")
        ttk.Label(dialog, text="Saved scenarios on this computer").pack(anchor="w", padx=12, pady=(12, 4))
        listing = tk.Listbox(dialog, exportselection=False, activestyle="dotbox")
        listing.pack(fill="both", expand=True, padx=12, pady=4)

        def refresh(selected: int = 0) -> None:
            listing.delete(0, "end")
            for record in self._scenario_records:
                status = "completed run" if record.get("run") else "settings only"
                listing.insert("end", f"{record.get('name', 'Unnamed')} — {status}")
            if self._scenario_records:
                listing.selection_set(min(selected, len(self._scenario_records) - 1))

        def selected_index() -> int | None:
            selection = listing.curselection()
            return int(selection[0]) if selection else None

        def load_selected() -> None:
            index = selected_index()
            if index is None:
                return
            record = copy.deepcopy(self._scenario_records[index])
            dialog.destroy()
            self._restore_scenario(record)

        def rename_selected() -> None:
            index = selected_index()
            if index is None:
                return
            old_name = self._scenario_records[index].get("name", "")
            new_name = simpledialog.askstring("Rename scenario", "New scenario name:", initialvalue=old_name, parent=dialog)
            if new_name is None:
                return
            new_name = new_name.strip()
            if not 1 <= len(new_name) <= 40:
                messagebox.showerror("Invalid name", "Scenario name must contain 1–40 characters.", parent=dialog)
                return
            if any(
                item.get("name", "").casefold() == new_name.casefold()
                for other_index, item in enumerate(self._scenario_records)
                if other_index != index
            ):
                messagebox.showerror("Name exists", "Choose a unique scenario name.", parent=dialog)
                return
            self._scenario_records[index]["name"] = new_name
            try:
                self._write_scenarios()
            except OSError as exc:
                self._scenario_records[index]["name"] = old_name
                messagebox.showerror("Rename failed", f"Could not save the new name:\n{exc}", parent=dialog)
                return
            refresh(index)

        def delete_selected() -> None:
            index = selected_index()
            if index is None:
                return
            name = self._scenario_records[index].get("name", "Unnamed")
            if not messagebox.askyesno("Delete scenario", f"Delete “{name}” from this computer?", parent=dialog):
                return
            removed = self._scenario_records.pop(index)
            try:
                self._write_scenarios()
            except OSError as exc:
                self._scenario_records.insert(index, removed)
                messagebox.showerror("Delete failed", f"Could not update saved scenarios:\n{exc}", parent=dialog)
                return
            refresh(max(0, index - 1))

        buttons = ttk.Frame(dialog, padding=(12, 4, 12, 12))
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Load", command=load_selected).pack(side="left")
        ttk.Button(buttons, text="Rename", command=rename_selected).pack(side="left", padx=5)
        ttk.Button(buttons, text="Delete", command=delete_selected).pack(side="left")
        ttk.Button(buttons, text="Close", command=dialog.destroy).pack(side="right")
        listing.bind("<Double-Button-1>", lambda _event: load_selected())
        refresh()

    def _restore_scenario(self, record: dict[str, Any]) -> None:
        try:
            self.plan = FloorPlan.from_dict(record["plan"])
            self.people_var.set(str(record["people"]))
            self.seed_var.set(str(record["seed"]))
            self.speed_var.set(str(record["speed"]))
            self._region = Rect(**record["region"]) if record.get("region") else None
            self.width_var.set(f"{self.plan.width_m * self._unit_factor():.3g}")
            self.height_var.set(f"{self.plan.height_m * self._unit_factor():.3g}")
            run = record.get("run")
            self._last_run_snapshot = run
            self._sim = Simulation(
                self.plan, int(record["people"]), int(record["seed"]), float(record["speed"]),
                self._region if record.get("region") else None,
            )
            if run:
                self._sim.run_to_completion(float(run.get("time_s", 300)) + 1)
                self._plot_history = [tuple(item) for item in run.get("history", [])]
            else:
                self._plot_history = self._sim.remaining_over_time()
            self._refresh_canvas()
            self._refresh_results()
            self.export_button.configure(state="normal" if run else "disabled")
            self.status_var.set(f"Loaded scenario “{record['name']}”.")
        except (ValueError, KeyError, TypeError) as exc:
            messagebox.showerror("Load failed", f"Could not restore the scenario:\n{exc}", parent=self)

    def _compare_scenarios(self) -> None:
        self._load_scenarios()
        completed = [item for item in self._scenario_records if item.get("run")]
        if len(completed) < 2:
            messagebox.showinfo("Two runs required", "Save at least two completed scenarios to compare them.", parent=self)
            return
        dialog = tk.Toplevel(self)
        dialog.title("Compare saved evacuations")
        dialog.transient(self)
        dialog.grab_set()
        dialog.geometry("760x360")
        names = [item["name"] for item in completed]
        left_var, right_var = tk.StringVar(value=names[0]), tk.StringVar(value=names[1])
        ttk.Label(dialog, text="Choose two completed scenarios").pack(anchor="w", padx=14, pady=(14, 4))
        selectors = ttk.Frame(dialog)
        selectors.pack(fill="x", padx=14)
        ttk.Combobox(selectors, textvariable=left_var, values=names, state="readonly").pack(side="left", expand=True, fill="x", padx=(0, 6))
        ttk.Combobox(selectors, textvariable=right_var, values=names, state="readonly").pack(side="left", expand=True, fill="x", padx=(6, 0))
        comparison = ttk.Treeview(dialog, columns=("metric", "first", "second"), show="headings", height=7)
        comparison.heading("metric", text="Metric")
        comparison.column("metric", width=180, anchor="w")
        comparison.column("first", width=250, anchor="center")
        comparison.column("second", width=250, anchor="center")
        comparison.pack(fill="both", expand=True, padx=14, pady=10)
        warning = ttk.Label(dialog, wraplength=700)
        warning.pack(anchor="w", padx=14, pady=(0, 10))

        def update_comparison(*_args: object) -> None:
            a = next(item for item in completed if item["name"] == left_var.get())
            b = next(item for item in completed if item["name"] == right_var.get())
            comparison.heading("first", text=a["name"])
            comparison.heading("second", text=b["name"])
            for row in comparison.get_children():
                comparison.delete(row)
            if a["name"] == b["name"]:
                warning.configure(text="Select two different saved runs to compare.")
                return
            summary_a, summary_b = a["run"], b["run"]
            warnings = []
            if a["people"] != b["people"]:
                warnings.append("crowd sizes differ")
            if a["speed"] != b["speed"]:
                warnings.append("walking speeds differ")
            if a["plan"] != b["plan"]:
                warnings.append("floor plans or exits differ")
            rows = (
                ("People", str(a["people"]), str(b["people"])),
                ("Walking speed", f"{a['speed']:.2f} m/s", f"{b['speed']:.2f} m/s"),
                ("Total evacuation", _format_duration(summary_a["time_s"]), _format_duration(summary_b["time_s"])),
                ("50% out", _format_duration(summary_a["time_50_s"]), _format_duration(summary_b["time_50_s"])),
                ("90% out", _format_duration(summary_a["time_90_s"]), _format_duration(summary_b["time_90_s"])),
                ("Door-only lower bound", f"{summary_a['door_only_time_minutes']:.3f} min",
                 f"{summary_b['door_only_time_minutes']:.3f} min"),
                ("Exit usage", self._exit_count_text(summary_a), self._exit_count_text(summary_b)),
            )
            for row in rows:
                comparison.insert("", "end", values=row)
            warning.configure(
                text=f"Settings differ: {', '.join(warnings)}." if warnings else "Crowd size, speed, and floor plan match."
            )

        left_var.trace_add("write", update_comparison)
        right_var.trace_add("write", update_comparison)
        update_comparison()

    @staticmethod
    def _exit_count_text(snapshot: dict[str, Any]) -> str:
        return ", ".join(
            f"{row['id']}: {row['people_out']}" for row in snapshot.get("exit_summaries", [])
        ) or "none"

    def _export_pdf(self) -> None:
        if self._last_run_snapshot is None:
            messagebox.showinfo("Run required", "Complete a run before exporting a report.", parent=self)
            return
        path = filedialog.asksaveasfilename(
            parent=self,
            title="Export evacuation report",
            defaultextension=".pdf",
            filetypes=(("PDF document", "*.pdf"),),
            initialfile="evacuation-report.pdf",
        )
        if not path:
            return
        try:
            self._write_pdf(Path(path), self._last_run_snapshot)
        except (OSError, ImportError, ValueError) as exc:
            messagebox.showerror(
                "Export failed", f"Could not create the PDF report:\n{exc}\n\nYour completed run remains available.",
                parent=self,
            )
            return
        self.status_var.set(f"Report exported to {path}.")

    @staticmethod
    def _write_pdf(path: Path, snapshot: dict[str, Any]) -> None:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.platypus import (
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle,
        )
        from reportlab.graphics.shapes import Drawing, Line, Rect as PDFRect, String

        doc = SimpleDocTemplate(
            str(path), pagesize=letter, rightMargin=0.55 * inch, leftMargin=0.55 * inch, pageCompression=0
        )
        styles = getSampleStyleSheet()
        story: list[Any] = [
            Paragraph("Stadium Evacuation Run Report", styles["Title"]),
            Paragraph("Educational planning estimate — not a life-safety or code-compliance certification.", styles["BodyText"]),
            Spacer(1, 10),
        ]
        minutes = snapshot["time_s"] / 60
        plan = FloorPlan.from_dict(snapshot["plan"])
        story.append(
            Paragraph(
                f"Generated: {date.today().isoformat()}<br/>"
                f"Floor: {plan.width_m:.2f} × {plan.height_m:.2f} m<br/>"
                f"People: {snapshot['people_count']} &nbsp;&nbsp; "
                f"Walking speed: {snapshot['walking_speed_m_s']:.2f} m/s &nbsp;&nbsp; "
                f"Seed: {snapshot['seed']}<br/>"
                f"Total: {minutes:.2f} min ({_format_duration(snapshot['time_s'])}) &nbsp;&nbsp; "
                f"50%: {_format_duration(snapshot['time_50_s'])} &nbsp;&nbsp; "
                f"90%: {_format_duration(snapshot['time_90_s'])}<br/>"
                f"Door-only lower bound: {snapshot['door_only_time_minutes']:.3f} min",
                styles["BodyText"],
            )
        )
        story.append(Spacer(1, 10))
        drawing = Drawing(450, 180)
        sx = 410 / plan.width_m
        sy = 145 / plan.height_m
        drawing.add(PDFRect(20, 20, plan.width_m * sx, plan.height_m * sy, fillColor=colors.white, strokeColor=colors.black))
        for obstacle in plan.obstacles:
            rect = obstacle.normalized()
            drawing.add(PDFRect(20 + rect.x0 * sx, 20 + rect.y0 * sy,
                                (rect.x1 - rect.x0) * sx, (rect.y1 - rect.y0) * sy,
                                fillColor=colors.lightgrey, strokeColor=colors.darkgrey))
        for wall in plan.walls:
            drawing.add(Line(20 + wall.x0 * sx, 20 + wall.y0 * sy,
                             20 + wall.x1 * sx, 20 + wall.y1 * sy,
                             strokeColor=colors.black, strokeWidth=3))
        for exit_item in plan.exits:
            # Report diagram is independent of the current canvas zoom.
            if exit_item.side in ("north", "south"):
                y = 20 if exit_item.side == "north" else 20 + plan.height_m * sy
                x0 = 20 + max(0, exit_item.position_m - exit_item.width_m / 2) * sx
                x1 = 20 + min(plan.width_m, exit_item.position_m + exit_item.width_m / 2) * sx
                drawing.add(Line(x0, y, x1, y, strokeColor=colors.blue, strokeWidth=5))
            else:
                x = 20 if exit_item.side == "west" else 20 + plan.width_m * sx
                y0 = 20 + max(0, exit_item.position_m - exit_item.width_m / 2) * sy
                y1 = 20 + min(plan.height_m, exit_item.position_m + exit_item.width_m / 2) * sy
                drawing.add(Line(x, y0, x, y1, strokeColor=colors.blue, strokeWidth=5))
            drawing.add(String(24, drawing.height - 12, "Plan: exits in blue; obstacles in grey", fontSize=8))
        story.extend((Paragraph("Floor plan", styles["Heading2"]), drawing, Spacer(1, 8)))

        history = snapshot.get("history", [])
        plot = Drawing(450, 160)
        left, bottom, plot_w, plot_h = 40, 25, 390, 115
        plot.add(Line(left, bottom, left, bottom + plot_h, strokeColor=colors.grey))
        plot.add(Line(left, bottom, left + plot_w, bottom, strokeColor=colors.grey))
        if history:
            max_t = max(float(item[0]) for item in history) or 1.0
            max_n = max(int(item[1]) for item in history) or 1
            points = []
            stride = max(1, len(history) // 200)
            for time_s, remaining in history[::stride]:
                points.append((left + plot_w * float(time_s) / max_t,
                               bottom + plot_h * int(remaining) / max_n))
            for p1, p2 in zip(points, points[1:]):
                plot.add(Line(*p1, *p2, strokeColor=colors.HexColor("#1779a5"), strokeWidth=1.5))
            plot.add(String(left, 6, "0", fontSize=8))
            plot.add(String(left + plot_w - 25, 6, f"{max_t / 60:.1f} min", fontSize=8))
            plot.add(String(1, bottom + plot_h - 2, str(max_n), fontSize=8))
        story.extend((Paragraph("People remaining over time", styles["Heading2"]), plot, Spacer(1, 8)))

        rows = [["Exit", "Width (m / ft)", "Max flow (people/min)", "Evacuated", "Avg flow (people/min)"]]
        for item in snapshot["exit_summaries"]:
            avg = item["average_people_min"]
            rows.append([
                str(item["id"]), f"{item['width_m']:.2f} / {item['width_m'] / M_PER_FOOT:.2f}",
                f"{item['capacity_people_min']:.1f}",
                str(item["people_out"]), f"{avg:.1f}" if avg is not None else "—",
            ])
        table = Table(rows, repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e7eef3")),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ALIGN", (1, 0), (-1, -1), "CENTER"),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.extend((Paragraph("Exit summary", styles["Heading2"]), table, Spacer(1, 10)))
        story.append(
            Paragraph(
                "Capacity reference: 24 people/minute/foot of clear door width, as cited from the "
                "SFPE Handbook of Fire Protection Engineering in the project brief. This rule of thumb "
                "is a theoretical benchmark, not a guaranteed flow rate or building-code determination.",
                styles["BodyText"],
            )
        )
        doc.build(story)

    def _on_close(self) -> None:
        if self._running and not messagebox.askyesno("Quit", "Stop the current evacuation and quit?", parent=self):
            return
        if self._run_after_id:
            self.after_cancel(self._run_after_id)
        self.destroy()


def as_rect_dict(rect: Rect) -> dict[str, float]:
    return {"x0": rect.x0, "y0": rect.y0, "x1": rect.x1, "y1": rect.y1}


def main() -> None:
    app = EvacuationApp()
    app.mainloop()


if __name__ == "__main__":
    main()
