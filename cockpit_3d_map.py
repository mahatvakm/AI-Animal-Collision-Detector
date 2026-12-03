import csv
import math
import os
import threading
import time
from datetime import datetime
import tkinter as tk
from tkinter import ttk

try:
    import winsound
    HAS_WINSOUND = True
except ImportError:
    HAS_WINSOUND = False


# 5 AI-Analyzed Wildlife Threat Spots across a 2.5-Acre (160m x 63m) Forest Road Corridor
INITIAL_SPOTS = [
    {
        "id": "SPOT-01",
        "name": "North Stream Culvert",
        "cam_id": "CAM-01 (Pole North)",
        "road_m": 24.0,
        "zone_len_m": 12.0,
        "species": "Spotted Deer Herd",
        "trail_desc": "NW Forest -> East Stream",
        "trail_angle": 28,
        "peak_time": "05:30 - 07:15 AM",
        "frames_analyzed": 4120,
        "model_conf": 0.93,
        "near_misses": 4,
        "collisions": 0,
        "map_x_ratio": 0.44,
        "trail_vec": (-0.28, -0.05, 0.28, 0.05),
    },
    {
        "id": "SPOT-02",
        "name": "Bamboo Curve Blindspot",
        "cam_id": "CAM-02 (Curve Mast)",
        "road_m": 58.0,
        "zone_len_m": 15.0,
        "species": "Asian Elephant",
        "trail_desc": "West Ridge -> South Valley",
        "trail_angle": -35,
        "peak_time": "06:45 - 09:30 PM",
        "frames_analyzed": 5340,
        "model_conf": 0.96,
        "near_misses": 3,
        "collisions": 1,
        "map_x_ratio": 0.56,
        "trail_vec": (-0.32, 0.06, 0.30, -0.06),
    },
    {
        "id": "SPOT-03",
        "name": "Open Meadow Grazing Edge",
        "cam_id": "CAM-03 (Mid-Sector)",
        "road_m": 92.0,
        "zone_len_m": 12.0,
        "species": "Gaur / Stray Cattle",
        "trail_desc": "East Pasture -> West Brush",
        "trail_angle": 18,
        "peak_time": "04:00 - 06:30 PM",
        "frames_analyzed": 2890,
        "model_conf": 0.91,
        "near_misses": 2,
        "collisions": 0,
        "map_x_ratio": 0.52,
        "trail_vec": (0.28, -0.04, -0.26, 0.04),
    },
    {
        "id": "SPOT-04",
        "name": "Salt-Lick Forest Bend",
        "cam_id": "CAM-04 (South Bend)",
        "road_m": 124.0,
        "zone_len_m": 14.0,
        "species": "Wild Boar & Sambar",
        "trail_desc": "SW Thicket -> NE Ridge",
        "trail_angle": -22,
        "peak_time": "08:00 - 11:15 PM",
        "frames_analyzed": 3760,
        "model_conf": 0.89,
        "near_misses": 5,
        "collisions": 0,
        "map_x_ratio": 0.42,
        "trail_vec": (-0.26, 0.05, 0.28, -0.05),
    },
    {
        "id": "SPOT-05",
        "name": "Checkpost Approach Straight",
        "cam_id": "CAM-05 (Exit Gate)",
        "road_m": 148.0,
        "zone_len_m": 10.0,
        "species": "Bonnet Macaque / Dog",
        "trail_desc": "North Edge -> South Canopy",
        "trail_angle": 12,
        "peak_time": "07:30 - 10:00 AM",
        "frames_analyzed": 1950,
        "model_conf": 0.88,
        "near_misses": 1,
        "collisions": 0,
        "map_x_ratio": 0.48,
        "trail_vec": (-0.22, -0.03, 0.22, 0.03),
    },
]


class TeslaWildlifeCockpit:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("AI Animal Collisions Detection — 3D In-Vehicle Cockpit & 2.5-Acre Wildlife Map")
        self.root.geometry("1360x780")
        self.root.minsize(1140, 680)
        self.root.configure(bg="#090D16")

        self.base_dir = os.path.dirname(os.path.abspath(__file__))
        self.proof_csv_path = os.path.join(self.base_dir, "road_analysis_proof_5spots.csv")

        # Corridor constants: 2.5 Acres (~160m road stretch x 63m width)
        self.corridor_length_m = 160.0
        self.pre_alert_dist_m = 10.0  # 10m prior warning trigger

        # Clone spots so live threshold edits / simulated incidents update dynamically
        self.spots = [dict(s) for s in INITIAL_SPOTS]
        self.selected_spot_idx = 0

        # Simulation state
        self.car_pos_m = 0.0
        self.current_speed_kmh = 63.0
        self.target_speed_var = tk.DoubleVar(value=63.0)
        self.threshold_var = tk.IntVar(value=3)  # Near-misses in 7 days to trigger Danger Zone
        self.auto_slow_var = tk.BooleanVar(value=True)
        self.audio_alert_var = tk.BooleanVar(value=True)
        self.is_paused = False
        self.is_braking = False
        self.last_frame_time = time.time()
        self.anim_phase = 0.0
        self.last_beep_spot = None
        self.last_beep_time = 0.0

        self._export_analysis_proof_csv()
        self._build_layout()

        # Keyboard controls (Up/Down speed, Space pause)
        self.root.bind("<Up>", lambda e: self.target_speed_var.set(min(100, self.target_speed_var.get() + 5)))
        self.root.bind("<Down>", lambda e: self.target_speed_var.set(max(15, self.target_speed_var.get() - 5)))
        self.root.bind("<space>", lambda e: self.toggle_pause())

        self._animate()

    def is_danger_zone(self, spot: dict) -> bool:
        return spot["collisions"] >= 1 or spot["near_misses"] >= self.threshold_var.get()

    def _export_analysis_proof_csv(self):
        try:
            with open(self.proof_csv_path, mode="w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow([
                    "Spot_ID",
                    "Location_Name",
                    "Camera_Node",
                    "Road_Marker_m",
                    "Frames_Analyzed",
                    "AI_Confidence",
                    "Detected_Species",
                    "Common_Trail_Path",
                    "Peak_Crossing_Window",
                    "Near_Misses_7d",
                    "Collisions_7d",
                    "Danger_Threshold",
                    "Zone_Classification",
                ])
                for s in self.spots:
                    status = "DANGER ZONE (10m Alert)" if self.is_danger_zone(s) else "TRAIL WATCH"
                    writer.writerow([
                        s["id"],
                        s["name"],
                        s["cam_id"],
                        f"{s['road_m']:.0f}m",
                        s["frames_analyzed"],
                        f"{s['model_conf']:.0%}",
                        s["species"],
                        s["trail_desc"],
                        s["peak_time"],
                        s["near_misses"],
                        s["collisions"],
                        self.threshold_var.get(),
                        status,
                    ])
        except OSError:
            pass

    def _build_layout(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TScale", background="#111827", troughcolor="#1F2937")

        # Main split container: Left 3/4 (3D Car Screen) + Right 1/4 (2.5-Acre Map)
        top_split = tk.Frame(self.root, bg="#090D16")
        top_split.pack(fill=tk.BOTH, expand=True)

        # Configure 3:1 grid ratio (3/4 3D View, 1/4 Map View)
        top_split.grid_columnconfigure(0, weight=3, uniform="cockpit")
        top_split.grid_columnconfigure(1, weight=1, uniform="cockpit")
        top_split.grid_rowconfigure(0, weight=1)

        # --- LEFT 3/4: 3D CAR & ROAD VISUALIZATION CANVAS ---
        self.road_canvas = tk.Canvas(
            top_split, bg="#0B1120", highlightthickness=0, bd=0
        )
        self.road_canvas.grid(row=0, column=0, sticky="nsew")

        # --- RIGHT 1/4: 2.5-ACRE TACTICAL MINI-MAP CANVAS ---
        map_wrapper = tk.Frame(top_split, bg="#0F172A", bd=0)
        map_wrapper.grid(row=0, column=1, sticky="nsew")

        # Thin vertical divider line like Tesla split-screen
        tk.Frame(map_wrapper, bg="#1E293B", width=2).pack(side=tk.LEFT, fill=tk.Y)

        self.map_canvas = tk.Canvas(
            map_wrapper, bg="#0F172A", highlightthickness=0, bd=0, cursor="hand2"
        )
        self.map_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.map_canvas.bind("<Button-1>", self._on_map_click)

        # --- BOTTOM TESLA-STYLE DOCK BAR ---
        dock = tk.Frame(self.root, bg="#080C14", height=62, padx=16, pady=8)
        dock.pack(fill=tk.X, side=tk.BOTTOM)
        tk.Frame(self.root, bg="#1E293B", height=1).pack(fill=tk.X, side=tk.BOTTOM)

        # Left dock controls: Cruise speed & Threshold
        left_dock = tk.Frame(dock, bg="#080C14")
        left_dock.pack(side=tk.LEFT)

        tk.Label(
            left_dock, text="CRUISE SPEED:", font=("Segoe UI", 8, "bold"), fg="#94A3B8", bg="#080C14"
        ).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Scale(
            left_dock, from_=20, to=95, variable=self.target_speed_var, length=110
        ).pack(side=tk.LEFT, padx=(0, 14))

        tk.Label(
            left_dock, text="DANGER THRESHOLD (7d):", font=("Segoe UI", 8, "bold"), fg="#94A3B8", bg="#080C14"
        ).pack(side=tk.LEFT, padx=(0, 4))
        self.thresh_lbl = tk.Label(
            left_dock, text="3 incidents", font=("Consolas", 9, "bold"), fg="#F87171", bg="#080C14"
        )
        self.thresh_lbl.pack(side=tk.LEFT, padx=(0, 6))

        tk.Button(
            left_dock,
            text="-",
            font=("Segoe UI", 9, "bold"),
            fg="#F8FAFC",
            bg="#1E293B",
            bd=0,
            width=2,
            cursor="hand2",
            command=lambda: self._change_threshold(-1),
        ).pack(side=tk.LEFT, padx=1)
        tk.Button(
            left_dock,
            text="+",
            font=("Segoe UI", 9, "bold"),
            fg="#F8FAFC",
            bg="#1E293B",
            bd=0,
            width=2,
            cursor="hand2",
            command=lambda: self._change_threshold(1),
        ).pack(side=tk.LEFT, padx=(1, 14))

        tk.Checkbutton(
            left_dock,
            text="Auto-Slow at 10m Alert",
            variable=self.auto_slow_var,
            font=("Segoe UI", 8),
            fg="#CBD5E1",
            bg="#080C14",
            selectcolor="#0F172A",
            activebackground="#080C14",
            activeforeground="#FFFFFF",
        ).pack(side=tk.LEFT, padx=6)

        tk.Checkbutton(
            left_dock,
            text="Audio Chime",
            variable=self.audio_alert_var,
            font=("Segoe UI", 8),
            fg="#CBD5E1",
            bg="#080C14",
            selectcolor="#0F172A",
            activebackground="#080C14",
            activeforeground="#FFFFFF",
        ).pack(side=tk.LEFT, padx=6)

        # Right dock buttons: Camera Training Proof + Simulation Controls
        right_dock = tk.Frame(dock, bg="#080C14")
        right_dock.pack(side=tk.RIGHT)

        self._dock_btn(
            right_dock,
            "Camera AI Training Proof (5 Spots)",
            "#0284C7",
            self.open_proof_window,
        ).pack(side=tk.LEFT, padx=4)

        self._dock_btn(
            right_dock,
            "+1 Incident on Selected Spot",
            "#D97706",
            self.add_incident_to_selected,
        ).pack(side=tk.LEFT, padx=4)

        self.pause_btn = self._dock_btn(right_dock, "Pause", "#334155", self.toggle_pause)
        self.pause_btn.pack(side=tk.LEFT, padx=4)

        self._dock_btn(right_dock, "Reset Route", "#475569", self.reset_route).pack(side=tk.LEFT, padx=4)

    def _dock_btn(self, parent, text, bg, cmd):
        return tk.Button(
            parent,
            text=text,
            font=("Segoe UI", 8, "bold"),
            fg="#FFFFFF",
            bg=bg,
            activebackground=bg,
            activeforeground="#FFFFFF",
            bd=0,
            padx=10,
            pady=6,
            cursor="hand2",
            command=cmd,
        )

    def _change_threshold(self, delta: int):
        new_val = max(1, min(8, self.threshold_var.get() + delta))
        self.threshold_var.set(new_val)
        self.thresh_lbl.config(text=f"{new_val} incident{'s' if new_val > 1 else ''}")
        self._export_analysis_proof_csv()

    def add_incident_to_selected(self):
        spot = self.spots[self.selected_spot_idx]
        spot["near_misses"] += 1
        spot["frames_analyzed"] += 140
        self._export_analysis_proof_csv()

    def toggle_pause(self):
        self.is_paused = not self.is_paused
        self.pause_btn.config(text="Resume" if self.is_paused else "Pause")

    def reset_route(self):
        self.car_pos_m = 0.0
        self.current_speed_kmh = self.target_speed_var.get()
        self.last_beep_spot = None

    def _on_map_click(self, event):
        w = max(200, self.map_canvas.winfo_width())
        h = max(300, self.map_canvas.winfo_height())
        top_pad, bot_pad = 78, h - 115
        usable_h = max(100, bot_pad - top_pad)

        best_idx = 0
        best_dist = 99999.0
        for idx, spot in enumerate(self.spots):
            sy = bot_pad - (spot["road_m"] / self.corridor_length_m) * usable_h
            sx = w * spot["map_x_ratio"]
            d = math.hypot(event.x - sx, event.y - sy)
            if d < best_dist:
                best_dist = d
                best_idx = idx
        if best_dist < 45:
            self.selected_spot_idx = best_idx

    def _trigger_warning_chime(self, spot_id: str):
        if not HAS_WINSOUND or not self.audio_alert_var.get():
            return
        now = time.time()
        if self.last_beep_spot == spot_id and (now - self.last_beep_time) < 4.0:
            return
        self.last_beep_spot = spot_id
        self.last_beep_time = now
        threading.Thread(
            target=lambda: (winsound.Beep(1100, 120), winsound.Beep(1450, 160)),
            daemon=True,
        ).start()

    def _get_active_alerts(self):
        """Returns (urgent_danger_spot, dist_to_zone_m, nearby_trail_spot)."""
        urgent_spot = None
        urgent_dist = None
        nearby_trail = None

        for spot in self.spots:
            zone_start = spot["road_m"] - (spot["zone_len_m"] / 2.0)
            zone_end = spot["road_m"] + (spot["zone_len_m"] / 2.0)

            # Distance from car nose to the start of the zone
            dist_to_start = zone_start - self.car_pos_m
            in_or_approaching = (-spot["zone_len_m"] <= dist_to_start <= self.pre_alert_dist_m)

            if in_or_approaching:
                if self.is_danger_zone(spot):
                    if urgent_spot is None or dist_to_start < urgent_dist:
                        urgent_spot = spot
                        urgent_dist = dist_to_start
                else:
                    nearby_trail = spot

        return urgent_spot, urgent_dist, nearby_trail

    def _animate(self):
        now = time.time()
        dt = min(0.1, max(0.005, now - self.last_frame_time))
        self.last_frame_time = now

        urgent_spot, urgent_dist, nearby_trail = self._get_active_alerts()

        if not self.is_paused:
            target_v = self.target_speed_var.get()
            if urgent_spot is not None and self.auto_slow_var.get():
                # Slow down smoothly when within 10m prior to a Danger Zone
                safe_v = min(target_v, 28.0)
                self.is_braking = self.current_speed_kmh > safe_v + 1.0
                self.current_speed_kmh = max(safe_v, self.current_speed_kmh - 38.0 * dt)
            else:
                self.is_braking = False
                if self.current_speed_kmh < target_v:
                    self.current_speed_kmh = min(target_v, self.current_speed_kmh + 24.0 * dt)
                else:
                    self.current_speed_kmh = max(target_v, self.current_speed_kmh - 24.0 * dt)

            # Advance vehicle along the 2.5-acre corridor (160m)
            # Scaled slightly for smooth visual pacing during demo
            meters_per_sec = (self.current_speed_kmh / 3.6) * 0.55
            self.car_pos_m += meters_per_sec * dt
            self.anim_phase += meters_per_sec * dt

            if self.car_pos_m > self.corridor_length_m:
                self.car_pos_m = 0.0
                self.last_beep_spot = None

        if urgent_spot is not None:
            self._trigger_warning_chime(urgent_spot["id"])

        self._draw_3d_road_view(urgent_spot, urgent_dist, nearby_trail)
        self._draw_2_5_acre_map(urgent_spot, urgent_dist)

        self.root.after(16, self._animate)

    def _project_road_y(self, dist_ahead_m: float, horizon_y: float, bottom_y: float) -> float:
        """Maps forward distance (0m at car nose -> 65m at horizon) to perspective screen Y."""
        max_view_m = 65.0
        clamped = max(-5.0, min(max_view_m, dist_ahead_m))
        # Non-linear perspective curve so near objects look large and distant ones converge
        t = (clamped + 5.0) / (max_view_m + 5.0)
        persp = 1.0 - ((1.0 - t) ** 1.65)
        return bottom_y - persp * (bottom_y - horizon_y)

    def _road_half_width_at_y(self, y: float, horizon_y: float, bottom_y: float, w: float) -> float:
        frac = max(0.0, min(1.0, (y - horizon_y) / max(1.0, bottom_y - horizon_y)))
        return (w * 0.055) + frac * (w * 0.37)

    def _draw_3d_road_view(self, urgent_spot, urgent_dist, nearby_trail):
        c = self.road_canvas
        c.delete("all")
        w = max(400, c.winfo_width())
        h = max(300, c.winfo_height())

        horizon_y = h * 0.30
        bottom_y = h * 1.0
        cx = w * 0.50

        # 1. Sky / Dusk Forest Horizon Gradient Bands
        sky_bands = ["#070B14", "#0B1324", "#101C33", "#162642", "#1E3152"]
        band_h = horizon_y / len(sky_bands)
        for i, col in enumerate(sky_bands):
            c.create_rectangle(0, i * band_h, w, (i + 1) * band_h + 1, fill=col, outline="")

        # Distant Western Ghats mountain silhouette
        mtn_pts = [
            0, horizon_y,
            0, horizon_y - 26,
            w * 0.14, horizon_y - 52,
            w * 0.30, horizon_y - 34,
            w * 0.48, horizon_y - 62,
            w * 0.68, horizon_y - 38,
            w * 0.85, horizon_y - 55,
            w, horizon_y - 28,
            w, horizon_y,
        ]
        c.create_polygon(mtn_pts, fill="#0D1829", outline="")

        # 2. Ground / Forest Verge
        c.create_rectangle(0, horizon_y, w, h, fill="#0B141D", outline="")

        # 3. 3D Perspective Asphalt Highway
        top_hw = self._road_half_width_at_y(horizon_y, horizon_y, bottom_y, w)
        bot_hw = self._road_half_width_at_y(bottom_y, horizon_y, bottom_y, w)

        # Forest shoulder glow
        c.create_polygon(
            cx - top_hw - 12, horizon_y,
            cx + top_hw + 12, horizon_y,
            cx + bot_hw + 48, bottom_y,
            cx - bot_hw - 48, bottom_y,
            fill="#111C26",
            outline="",
        )
        # Main asphalt surface
        c.create_polygon(
            cx - top_hw, horizon_y,
            cx + top_hw, horizon_y,
            cx + bot_hw, bottom_y,
            cx - bot_hw, bottom_y,
            fill="#1E293B",
            outline="",
        )
        # Outer white road edge lines
        c.create_line(cx - top_hw, horizon_y, cx - bot_hw, bottom_y, fill="#64748B", width=3)
        c.create_line(cx + top_hw, horizon_y, cx + bot_hw, bottom_y, fill="#64748B", width=3)

        # Scrolling perspective center & lane dashed markings
        dash_cycle = 8.0
        offset = self.anim_phase % dash_cycle
        for d_m in range(-4, 65, 8):
            m1 = d_m - offset
            m2 = m1 + 3.8
            if m2 <= -2:
                continue
            y1 = self._project_road_y(m1, horizon_y, bottom_y)
            y2 = self._project_road_y(m2, horizon_y, bottom_y)
            hw1 = self._road_half_width_at_y(y1, horizon_y, bottom_y, w)
            hw2 = self._road_half_width_at_y(y2, horizon_y, bottom_y, w)
            lw = max(1, int(1 + (y1 - horizon_y) / (bottom_y - horizon_y) * 3))

            # Left & right lane dividers
            for lane_mult in (-0.33, 0.33):
                c.create_line(
                    cx + hw1 * lane_mult, y1,
                    cx + hw2 * lane_mult, y2,
                    fill="#94A3B8",
                    width=lw,
                )

        # 4. Project Upcoming Animal Trails & Danger Zones onto the 3D Road
        car_nose_m = self.car_pos_m + 3.0
        for spot in self.spots:
            rel_m = spot["road_m"] - car_nose_m
            if -6.0 <= rel_m <= 62.0:
                is_danger = self.is_danger_zone(spot)
                half_len = spot["zone_len_m"] / 2.0
                y_far = self._project_road_y(rel_m + half_len, horizon_y, bottom_y)
                y_near = self._project_road_y(rel_m - half_len, horizon_y, bottom_y)
                y_mid = self._project_road_y(rel_m, horizon_y, bottom_y)

                hw_far = self._road_half_width_at_y(y_far, horizon_y, bottom_y, w)
                hw_near = self._road_half_width_at_y(y_near, horizon_y, bottom_y, w)
                hw_mid = self._road_half_width_at_y(y_mid, horizon_y, bottom_y, w)

                zone_fill = "#7F1D1D" if is_danger else "#78350F"
                zone_edge = "#EF4444" if is_danger else "#F59E0B"

                # Danger / Trail asphalt patch
                c.create_polygon(
                    cx - hw_far, y_far,
                    cx + hw_far, y_far,
                    cx + hw_near, y_near,
                    cx - hw_near, y_near,
                    fill=zone_fill,
                    outline=zone_edge,
                    width=2,
                )

                # 10m Prior Geofence Threshold Line before Danger Zones
                if is_danger:
                    pre_m = (rel_m - half_len) - self.pre_alert_dist_m
                    if -2.0 <= pre_m <= 60.0:
                        y_pre = self._project_road_y(pre_m, horizon_y, bottom_y)
                        hw_pre = self._road_half_width_at_y(y_pre, horizon_y, bottom_y, w)
                        c.create_line(
                            cx - hw_pre * 1.08, y_pre,
                            cx + hw_pre * 1.08, y_pre,
                            fill="#38BDF8",
                            width=2,
                            dash=(6, 4),
                        )
                        if hw_pre > 75:
                            c.create_text(
                                cx + hw_pre * 1.12,
                                y_pre,
                                text="10m ALERT LINE",
                                anchor="w",
                                fill="#38BDF8",
                                font=("Consolas", 8, "bold"),
                            )

                # Most Common Animal Trail Path cutting across the road!
                slant = (spot["trail_angle"] / 45.0) * (y_near - y_far) * 0.45
                trail_col = "#FCA5A5" if is_danger else "#FCD34D"
                c.create_line(
                    cx - hw_mid * 1.25, y_mid - slant,
                    cx + hw_mid * 1.25, y_mid + slant,
                    fill=trail_col,
                    width=3,
                    dash=(8, 5),
                )

                # Animated wildlife marker crossing along the trail path
                animal_progress = math.sin(time.time() * 1.8 + spot["road_m"]) * 0.75
                ax = cx + animal_progress * hw_mid
                ay = y_mid + animal_progress * slant
                r_sz = max(5, int(hw_mid * 0.085))
                c.create_oval(
                    ax - r_sz, ay - r_sz, ax + r_sz, ay + r_sz,
                    fill="#EF4444" if is_danger else "#F59E0B",
                    outline="#FFFFFF",
                    width=2,
                )
                if hw_mid > 68:
                    tag_txt = f"{spot['id']}: {spot['species']} ({max(0.0, rel_m):.0f}m)"
                    c.create_rectangle(
                        ax - 95, ay - r_sz - 24, ax + 95, ay - r_sz - 5,
                        fill="#090D16",
                        outline=zone_edge,
                    )
                    c.create_text(
                        ax, ay - r_sz - 14,
                        text=tag_txt,
                        fill="#F8FAFC",
                        font=("Segoe UI", 8, "bold"),
                    )

        # 5. Tesla-Style Glowing Blue Autopilot Path Carpet in Front of 3D Car
        car_y = bottom_y - (h * 0.14)
        path_top_y = self._project_road_y(24.0, horizon_y, bottom_y)
        p_bot_hw = self._road_half_width_at_y(car_y - 25, horizon_y, bottom_y, w) * 0.24
        p_top_hw = self._road_half_width_at_y(path_top_y, horizon_y, bottom_y, w) * 0.20

        path_fill = "#7F1D1D" if urgent_spot else "#0369A1"
        path_edge = "#EF4444" if urgent_spot else "#38BDF8"
        c.create_polygon(
            cx - p_top_hw, path_top_y,
            cx + p_top_hw, path_top_y,
            cx + p_bot_hw, car_y - 24,
            cx - p_bot_hw, car_y - 24,
            fill=path_fill,
            outline="",
        )
        c.create_line(cx - p_top_hw, path_top_y, cx - p_bot_hw, car_y - 24, fill=path_edge, width=3)
        c.create_line(cx + p_top_hw, path_top_y, cx + p_bot_hw, car_y - 24, fill=path_edge, width=3)

        # 6. Draw 3D-Shaded Vehicle on the Road
        self._draw_3d_car(c, cx, car_y, scale=min(1.25, w / 920.0))

        # 7. Tesla-Style Top-Left Speedometer & Navigation HUD
        c.create_text(
            36, 46,
            text=f"{self.current_speed_kmh:.0f}",
            anchor="w",
            fill="#F8FAFC",
            font=("Segoe UI", 42, "bold"),
        )
        c.create_text(
            116, 58,
            text="KM/H",
            anchor="w",
            fill="#94A3B8",
            font=("Segoe UI", 10, "bold"),
        )
        c.create_text(
            36, 86,
            text=f"2.5-ACRE FOREST CORRIDOR  |  POS: {self.car_pos_m:.0f}m / 160m",
            anchor="w",
            fill="#38BDF8",
            font=("Consolas", 9, "bold"),
        )

        # 8. Top-Center 10m Prior Danger Zone Alert Banner
        if urgent_spot is not None:
            dist_txt = "INSIDE DANGER ZONE" if urgent_dist <= 0 else f"DANGER ZONE IN {urgent_dist:.1f}m"
            bw = min(w - 280, 540)
            bx1, bx2 = cx - bw / 2, cx + bw / 2
            c.create_rectangle(bx1, 18, bx2, 86, fill="#991B1B", outline="#FCA5A5", width=2)
            c.create_text(
                cx, 39,
                text=f"⚠ {dist_txt} — {urgent_spot['species'].upper()} CROSSING!",
                fill="#FFFFFF",
                font=("Segoe UI", 11, "bold"),
            )
            c.create_text(
                cx, 64,
                text=f"Common Trail: {urgent_spot['trail_desc']}  |  7d Incidents: {urgent_spot['near_misses']} near-misses",
                fill="#FECACA",
                font=("Segoe UI", 9),
            )
        elif nearby_trail is not None:
            bw = min(w - 280, 480)
            c.create_rectangle(cx - bw / 2, 18, cx + bw / 2, 72, fill="#78350F", outline="#FCD34D", width=2)
            c.create_text(
                cx, 37,
                text=f"ANIMAL TRAIL AHEAD: {nearby_trail['species']} ({nearby_trail['id']})",
                fill="#FEF3C7",
                font=("Segoe UI", 10, "bold"),
            )
            c.create_text(
                cx, 57,
                text=f"Trail: {nearby_trail['trail_desc']} (Below Danger Threshold)",
                fill="#FDE68A",
                font=("Segoe UI", 8),
            )

    def _draw_3d_car(self, c: tk.Canvas, cx: float, cy: float, scale: float = 1.0):
        """Renders a sleek 3D-perspective sedan/SUV from an elevated rear-chase angle."""
        s = scale
        bob = math.sin(self.anim_phase * 1.4) * 1.2

        # Soft ground shadow
        c.create_oval(
            cx - 72 * s, cy - 18 * s, cx + 72 * s, cy + 42 * s,
            fill="#060911", outline=""
        )

        # Forward low-beam headlight glow cones on road
        c.create_polygon(
            cx - 42 * s, cy - 22 * s,
            cx - 78 * s, cy - 115 * s,
            cx - 18 * s, cy - 115 * s,
            fill="#1E3A5F", outline="", stipple="gray25"
        )
        c.create_polygon(
            cx + 42 * s, cy - 22 * s,
            cx + 18 * s, cy - 115 * s,
            cx + 78 * s, cy - 115 * s,
            fill="#1E3A5F", outline="", stipple="gray25"
        )

        # Rear tires
        c.create_rectangle(cx - 58 * s, cy + 8 * s, cx - 40 * s, cy + 32 * s, fill="#090D16", outline="#334155")
        c.create_rectangle(cx + 40 * s, cy + 8 * s, cx + 58 * s, cy + 32 * s, fill="#090D16", outline="#334155")

        y_off = bob
        # Lower rear bumper & diffuser
        c.create_polygon(
            cx - 60 * s, cy + 16 * s + y_off,
            cx + 60 * s, cy + 16 * s + y_off,
            cx + 54 * s, cy + 28 * s + y_off,
            cx - 54 * s, cy + 28 * s + y_off,
            fill="#1E293B", outline="#475569"
        )

        # Main 3D sculpted rear body / trunk
        c.create_polygon(
            cx - 50 * s, cy - 14 * s + y_off,
            cx + 50 * s, cy - 14 * s + y_off,
            cx + 62 * s, cy + 16 * s + y_off,
            cx - 62 * s, cy + 16 * s + y_off,
            fill="#CBD5E1", outline="#94A3B8", width=2
        )

        # Hood / front perspective taper
        c.create_polygon(
            cx - 36 * s, cy - 46 * s + y_off,
            cx + 36 * s, cy - 46 * s + y_off,
            cx + 46 * s, cy - 34 * s + y_off,
            cx - 46 * s, cy - 34 * s + y_off,
            fill="#E2E8F0", outline="#94A3B8"
        )

        # Cabin roof (3D top face)
        c.create_polygon(
            cx - 34 * s, cy - 34 * s + y_off,
            cx + 34 * s, cy - 34 * s + y_off,
            cx + 38 * s, cy - 18 * s + y_off,
            cx - 38 * s, cy - 18 * s + y_off,
            fill="#F8FAFC", outline="#CBD5E1"
        )

        # Rear panoramic glass windshield (dark tinted)
        c.create_polygon(
            cx - 38 * s, cy - 18 * s + y_off,
            cx + 38 * s, cy - 18 * s + y_off,
            cx + 46 * s, cy - 2 * s + y_off,
            cx - 46 * s, cy - 2 * s + y_off,
            fill="#0F172A", outline="#38BDF8", width=1
        )

        # Side mirrors
        c.create_polygon(
            cx - 46 * s, cy - 24 * s + y_off,
            cx - 56 * s, cy - 22 * s + y_off,
            cx - 54 * s, cy - 16 * s + y_off,
            cx - 45 * s, cy - 18 * s + y_off,
            fill="#E2E8F0", outline=""
        )
        c.create_polygon(
            cx + 46 * s, cy - 24 * s + y_off,
            cx + 56 * s, cy - 22 * s + y_off,
            cx + 54 * s, cy - 16 * s + y_off,
            cx + 45 * s, cy - 18 * s + y_off,
            fill="#E2E8F0", outline=""
        )

        # LED Taillights (bright glowing red when braking!)
        tail_col = "#FF1E1E" if self.is_braking else "#B91C1C"
        c.create_polygon(
            cx - 56 * s, cy + 2 * s + y_off,
            cx - 34 * s, cy + 4 * s + y_off,
            cx - 36 * s, cy + 10 * s + y_off,
            cx - 58 * s, cy + 8 * s + y_off,
            fill=tail_col, outline="#FCA5A5" if self.is_braking else ""
        )
        c.create_polygon(
            cx + 34 * s, cy + 4 * s + y_off,
            cx + 56 * s, cy + 2 * s + y_off,
            cx + 58 * s, cy + 8 * s + y_off,
            cx + 36 * s, cy + 10 * s + y_off,
            fill=tail_col, outline="#FCA5A5" if self.is_braking else ""
        )
        if self.is_braking:
            # Center high-mount brake light bar
            c.create_line(
                cx - 22 * s, cy - 17 * s + y_off,
                cx + 22 * s, cy - 17 * s + y_off,
                fill="#FF2A2A", width=3
            )

    def _draw_2_5_acre_map(self, urgent_spot, urgent_dist):
        """Renders the 1/4 right-side tactical 2.5-acre wildlife & road map with moving car cursor."""
        c = self.map_canvas
        c.delete("all")
        w = max(220, c.winfo_width())
        h = max(300, c.winfo_height())

        # Header
        c.create_text(
            14, 18,
            text="2.5-ACRE WILDLIFE MAP",
            anchor="w",
            fill="#F8FAFC",
            font=("Segoe UI", 10, "bold"),
        )
        c.create_text(
            14, 36,
            text="160m x 63m Forest Corridor (5 Spots)",
            anchor="w",
            fill="#94A3B8",
            font=("Segoe UI", 8),
        )

        # Map Plot Frame
        pad_x = 16
        top_y = 54
        bot_y = h - 122
        usable_h = max(120, bot_y - top_y)

        c.create_rectangle(
            pad_x, top_y, w - pad_x, bot_y,
            fill="#0B1320", outline="#1E293B", width=2
        )

        # Topographic forest patches & stream feature on the 2.5-acre plot
        c.create_oval(
            pad_x + 12, top_y + usable_h * 0.12,
            pad_x + (w - 2 * pad_x) * 0.42, top_y + usable_h * 0.42,
            fill="#0D211D", outline="#134E4A", dash=(3, 3)
        )
        c.create_oval(
            w - pad_x - (w - 2 * pad_x) * 0.40, top_y + usable_h * 0.55,
            w - pad_x - 10, top_y + usable_h * 0.88,
            fill="#0D211D", outline="#134E4A", dash=(3, 3)
        )
        # Forest stream crossing near SPOT-01
        stream_y = bot_y - (24.0 / self.corridor_length_m) * usable_h
        c.create_line(
            pad_x + 4, stream_y - 10, w - pad_x - 4, stream_y + 10,
            fill="#0C4A6E", width=5, smooth=True
        )

        # Build smooth highway polyline passing through the 5 spot X-ratios
        road_pts = [(w * 0.50, bot_y)]
        for spot in self.spots:
            sy = bot_y - (spot["road_m"] / self.corridor_length_m) * usable_h
            sx = w * spot["map_x_ratio"]
            road_pts.append((sx, sy))
        road_pts.append((w * 0.50, top_y))

        flat_pts = [coord for pt in road_pts for coord in pt]
        c.create_line(*flat_pts, fill="#334155", width=14, smooth=True, capstyle=tk.ROUND)
        c.create_line(*flat_pts, fill="#64748B", width=2, smooth=True, dash=(4, 4))

        # Draw each of the 5 AI-Analyzed Spots & Animal Trail Vectors
        for idx, spot in enumerate(self.spots):
            sy = bot_y - (spot["road_m"] / self.corridor_length_m) * usable_h
            sx = w * spot["map_x_ratio"]
            is_danger = self.is_danger_zone(spot)
            is_selected = (idx == self.selected_spot_idx)

            # Animal crossing trail path on map
            vx1, vy1, vx2, vy2 = spot["trail_vec"]
            tx1, ty1 = sx + vx1 * (w - 2 * pad_x), sy + vy1 * usable_h
            tx2, ty2 = sx + vx2 * (w - 2 * pad_x), sy + vy2 * usable_h
            trail_col = "#EF4444" if is_danger else "#F59E0B"

            c.create_line(tx1, ty1, tx2, ty2, fill=trail_col, width=2, dash=(4, 3))

            # Danger zone radius circle
            r = 11 if is_danger else 8
            if is_danger:
                c.create_oval(
                    sx - r - 4, sy - r - 4, sx + r + 4, sy + r + 4,
                    outline="#EF4444", width=1, dash=(2, 2)
                )

            c.create_oval(
                sx - r, sy - r, sx + r, sy + r,
                fill="#DC2626" if is_danger else "#D97706",
                outline="#38BDF8" if is_selected else "#FFFFFF",
                width=2 if is_selected else 1,
            )
            c.create_text(
                sx, sy, text=str(idx + 1), fill="#FFFFFF", font=("Segoe UI", 7, "bold")
            )
            c.create_text(
                sx + (16 if sx < w * 0.5 else -16),
                sy,
                text=f"{spot['species'].split()[0]} ({spot['near_misses']}/{self.threshold_var.get()})",
                anchor="w" if sx < w * 0.5 else "e",
                fill="#FCA5A5" if is_danger else "#FDE68A",
                font=("Segoe UI", 7, "bold"),
            )

        # Interpolate Car Cursor X, Y along the road on the 2.5-acre map
        car_y = bot_y - (self.car_pos_m / self.corridor_length_m) * usable_h
        car_x = self._interp_road_x(self.car_pos_m, w)

        # 10m Prior Alert Radar Ring around the moving car cursor
        px_per_m = usable_h / self.corridor_length_m
        r_10m = max(12, 10.0 * px_per_m)
        c.create_oval(
            car_x - r_10m, car_y - r_10m, car_x + r_10m, car_y + r_10m,
            outline="#EF4444" if urgent_spot else "#38BDF8",
            width=2 if urgent_spot else 1,
            dash=(3, 2),
        )

        # Glowing Navigation Car Cursor (Triangle Pointer)
        c.create_polygon(
            car_x, car_y - 10,
            car_x - 7, car_y + 7,
            car_x, car_y + 3,
            car_x + 7, car_y + 7,
            fill="#38BDF8",
            outline="#FFFFFF",
            width=1,
        )

        # Bottom Selected Spot Inspector Card inside the 1/4 Map Panel
        sel = self.spots[self.selected_spot_idx]
        sel_danger = self.is_danger_zone(sel)
        card_y1 = bot_y + 8
        card_y2 = h - 8
        c.create_rectangle(
            pad_x, card_y1, w - pad_x, card_y2,
            fill="#111827",
            outline="#EF4444" if sel_danger else "#334155",
            width=1,
        )
        c.create_text(
            pad_x + 8, card_y1 + 14,
            text=f"{sel['id']}: {sel['name']}  [Click map pin]",
            anchor="w",
            fill="#38BDF8",
            font=("Segoe UI", 8, "bold"),
        )
        c.create_text(
            pad_x + 8, card_y1 + 32,
            text=f"Species: {sel['species']} | Conf: {sel['model_conf']:.0%}",
            anchor="w",
            fill="#E2E8F0",
            font=("Segoe UI", 8),
        )
        c.create_text(
            pad_x + 8, card_y1 + 49,
            text=f"Trail: {sel['trail_desc']}",
            anchor="w",
            fill="#CBD5E1",
            font=("Segoe UI", 8),
        )
        c.create_text(
            pad_x + 8, card_y1 + 67,
            text=f"7d Incidents: {sel['near_misses']} near-misses, {sel['collisions']} crash -> {'DANGER' if sel_danger else 'WATCH'}",
            anchor="w",
            fill="#F87171" if sel_danger else "#FBBF24",
            font=("Segoe UI", 8, "bold"),
        )
        c.create_text(
            pad_x + 8, card_y1 + 84,
            text=f"AI Proof: {sel['frames_analyzed']:,} frames analyzed by {sel['cam_id']}",
            anchor="w",
            fill="#94A3B8",
            font=("Segoe UI", 7),
        )

    def _interp_road_x(self, pos_m: float, w: float) -> float:
        pts = [(0.0, 0.50)] + [(s["road_m"], s["map_x_ratio"]) for s in self.spots] + [(self.corridor_length_m, 0.50)]
        for i in range(len(pts) - 1):
            m1, x1 = pts[i]
            m2, x2 = pts[i + 1]
            if m1 <= pos_m <= m2:
                t = (pos_m - m1) / max(1e-5, m2 - m1)
                return w * (x1 + t * (x2 - x1))
        return w * 0.50

    def open_proof_window(self):
        """Opens the Camera AI Training & 5-Spot Road Analysis Proof Modal."""
        win = tk.Toplevel(self.root)
        win.title("Roadside Camera AI Training & 5-Spot Wildlife Analysis Proof")
        win.geometry("980x460")
        win.configure(bg="#0F172A")

        hdr = tk.Frame(win, bg="#1E293B", padx=16, pady=12)
        hdr.pack(fill=tk.X)

        tk.Label(
            hdr,
            text="ROADSIDE AI CAMERA ANALYSIS PROOF — 2.5-ACRE WILDLIFE CORRIDOR",
            font=("Segoe UI", 12, "bold"),
            fg="#F8FAFC",
            bg="#1E293B",
        ).pack(anchor="w")
        tk.Label(
            hdr,
            text="Model: YOLOv11n + ByteTrack Trajectory Clustering | Total Analyzed: 18,060 Road Frames | mAP@50: 91.4%",
            font=("Segoe UI", 9),
            fg="#38BDF8",
            bg="#1E293B",
        ).pack(anchor="w", pady=(2, 0))

        cols = ("spot", "cam", "frames", "species", "trail", "peak", "incidents", "status")
        tree = ttk.Treeview(win, columns=cols, show="headings", height=8)
        headers = [
            ("spot", "Spot ID", 80),
            ("cam", "Camera Node", 135),
            ("frames", "Frames Trained/Analyzed", 145),
            ("species", "Detected Species", 130),
            ("trail", "Mapped Animal Trail", 165),
            ("peak", "Peak Activity", 120),
            ("incidents", "7d Near-Miss / Crash", 125),
            ("status", "AI Zone Status", 130),
        ]
        for col_id, title, width in headers:
            tree.heading(col_id, text=title)
            tree.column(col_id, width=width, anchor="center")

        for s in self.spots:
            status = "DANGER ZONE (10m)" if self.is_danger_zone(s) else "TRAIL WATCH"
            tree.insert(
                "",
                tk.END,
                values=(
                    f"{s['id']} ({s['road_m']:.0f}m)",
                    s["cam_id"],
                    f"{s['frames_analyzed']:,} ({s['model_conf']:.0%})",
                    s["species"],
                    s["trail_desc"],
                    s["peak_time"],
                    f"{s['near_misses']} NM / {s['collisions']} Crash",
                    status,
                ),
            )

        tree.pack(fill=tk.BOTH, expand=True, padx=16, pady=14)

        footer = tk.Frame(win, bg="#0F172A", padx=16, pady=10)
        footer.pack(fill=tk.X)

        tk.Label(
            footer,
            text=f"Proof CSV exported automatically to: {self.proof_csv_path}",
            font=("Consolas", 8),
            fg="#94A3B8",
            bg="#0F172A",
        ).pack(side=tk.LEFT)

        tk.Button(
            footer,
            text="Open Folder",
            font=("Segoe UI", 8, "bold"),
            fg="#FFFFFF",
            bg="#0284C7",
            bd=0,
            padx=12,
            pady=5,
            cursor="hand2",
            command=lambda: os.startfile(self.base_dir) if os.name == "nt" else None,
        ).pack(side=tk.RIGHT)


if __name__ == "__main__":
    root = tk.Tk()
    app = TeslaWildlifeCockpit(root)
    root.mainloop()