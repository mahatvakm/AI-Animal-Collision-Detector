import csv
import os
import threading
import time
from datetime import datetime
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import cv2
import numpy as np
from PIL import Image, ImageTk
from ultralytics import YOLO

try:
    import winsound
    HAS_WINSOUND = True
except ImportError:
    HAS_WINSOUND = False


ANIMAL_CLASSES = {
    15: "Cat",
    16: "Dog",
    17: "Horse",
    18: "Sheep",
    19: "Cow",
    20: "Elephant",
    21: "Bear",
    22: "Zebra",
    23: "Giraffe",
}
BIRD_CLASS_ID = 14


class AnimalCollisionApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("AI Animal Collisions Detection & Autonomous Braking (AEB)")
        self.root.geometry("1320x800")
        self.root.minsize(1100, 700)
        self.root.configure(bg="#0F172A")

        # File paths
        self.base_dir = os.path.dirname(os.path.abspath(__file__))
        self.csv_path = os.path.join(self.base_dir, "detection_history.csv")
        self.snapshot_dir = os.path.join(self.base_dir, "alert_snapshots")
        os.makedirs(self.snapshot_dir, exist_ok=True)
        self._init_csv()

        # Load YOLO model
        self.model = self._load_model()

        # Threading & shared state
        self.state_lock = threading.Lock()
        self.model_lock = threading.Lock()
        self.running = True
        self.latest_packet = None
        self.last_rendered_frame = None

        # Video source state
        self.cap = None
        self.source_mode = "none"
        self.source_name = "None"
        self.is_paused = False
        self.video_ended = False
        self.total_frames = 0
        self.video_fps = 30.0
        self.logged_track_times = {}
        self.last_beep_time = 0.0
        self.last_snapshot_time = 0.0

        # Vehicle & AEB braking simulation state
        self.current_speed_kmh = 60.0
        self.aeb_engaged = False
        self.vehicle_halted = False
        self.last_physics_time = time.time()

        # UI control variables
        self.cruise_speed_var = tk.DoubleVar(value=60.0)
        self.wet_road_var = tk.BooleanVar(value=False)
        self.aeb_enabled_var = tk.BooleanVar(value=True)
        self.conf_var = tk.DoubleVar(value=0.40)
        self.zone_top_y_var = tk.DoubleVar(value=0.52)
        self.zone_width_var = tk.DoubleVar(value=0.52)
        self.audio_alert_var = tk.BooleanVar(value=True)
        self.night_mode_var = tk.BooleanVar(value=False)
        self.auto_snap_var = tk.BooleanVar(value=True)

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        # Start background AI worker thread + smooth UI render loop
        self.worker_thread = threading.Thread(target=self._processing_worker, daemon=True)
        self.worker_thread.start()

        self.start_webcam()
        self._ui_render_loop()

    def _load_model(self) -> YOLO:
        for candidate in ("yolo11n.pt", "yolov8n.pt"):
            path = os.path.join(self.base_dir, candidate)
            if os.path.exists(path):
                return YOLO(path)
        return YOLO("yolo11n.pt")

    def _init_csv(self):
        if not os.path.exists(self.csv_path):
            with open(self.csv_path, mode="w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow([
                    "Timestamp",
                    "Source",
                    "Animal",
                    "Est_Distance_m",
                    "Vehicle_Speed_kmh",
                    "Action_Taken",
                ])

    def _build_ui(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TScale", background="#1E293B", troughcolor="#334155")

        # --- TOP HEADER ---
        header = tk.Frame(self.root, bg="#1E293B", height=64, padx=18, pady=10)
        header.pack(fill=tk.X, side=tk.TOP)

        title_box = tk.Frame(header, bg="#1E293B")
        title_box.pack(side=tk.LEFT)

        tk.Label(
            title_box,
            text="AI ANIMAL COLLISIONS DETECTION & AEB BRAKING SYSTEM",
            font=("Segoe UI", 14, "bold"),
            fg="#F8FAFC",
            bg="#1E293B",
        ).pack(anchor="w")

        self.source_label = tk.Label(
            title_box,
            text="Source: Starting...",
            font=("Segoe UI", 9),
            fg="#94A3B8",
            bg="#1E293B",
        )
        self.source_label.pack(anchor="w")

        btn_box = tk.Frame(header, bg="#1E293B")
        btn_box.pack(side=tk.RIGHT)

        self._make_btn(btn_box, "Upload Video", "#0284C7", self.upload_video).pack(side=tk.LEFT, padx=4)
        self._make_btn(btn_box, "Live Webcam", "#0D9488", self.start_webcam).pack(side=tk.LEFT, padx=4)
        self.pause_btn = self._make_btn(btn_box, "Pause", "#475569", self.toggle_pause)
        self.pause_btn.pack(side=tk.LEFT, padx=4)
        self.release_btn = self._make_btn(btn_box, "Release Brake / Resume Drive", "#16A34A", self.release_brake)
        self.release_btn.pack(side=tk.LEFT, padx=4)

        # --- MAIN WORKSPACE ---
        main = tk.Frame(self.root, bg="#0F172A", padx=16, pady=12)
        main.pack(fill=tk.BOTH, expand=True)

        # Left: Alert Banner + Smooth Video Viewport + Timeline
        left_col = tk.Frame(main, bg="#0F172A")
        left_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 12))

        self.alert_banner = tk.Label(
            left_col,
            text="CRUISING — ROAD CLEAR",
            font=("Segoe UI", 13, "bold"),
            fg="#FFFFFF",
            bg="#15803D",
            pady=10,
        )
        self.alert_banner.pack(fill=tk.X, pady=(0, 8))

        video_box = tk.Frame(left_col, bg="#020617", bd=1, relief=tk.SOLID)
        video_box.pack(fill=tk.BOTH, expand=True)

        self.video_label = tk.Label(
            video_box,
            text="Loading video feed...",
            font=("Segoe UI", 12),
            fg="#64748B",
            bg="#020617",
        )
        self.video_label.pack(fill=tk.BOTH, expand=True)

        prog_bar = tk.Frame(left_col, bg="#1E293B", padx=10, pady=6)
        prog_bar.pack(fill=tk.X, pady=(8, 0))

        self.time_label = tk.Label(
            prog_bar, text="LIVE", font=("Consolas", 9, "bold"), fg="#CBD5E1", bg="#1E293B"
        )
        self.time_label.pack(side=tk.LEFT)

        self.progress_var = tk.DoubleVar(value=0.0)
        ttk.Progressbar(
            prog_bar, variable=self.progress_var, maximum=100.0, mode="determinate"
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(10, 0))

        # Right: Vehicle Telemetry + AEB Braking Controls + Event Log
        right_col = tk.Frame(main, bg="#0F172A", width=390)
        right_col.pack(side=tk.RIGHT, fill=tk.Y)
        right_col.pack_propagate(False)

        # Row 1 of Telemetry Cards: Speedometer & Brake Force
        row1 = tk.Frame(right_col, bg="#0F172A")
        row1.pack(fill=tk.X, pady=(0, 6))

        self.speed_lbl = self._make_card(row1, "VEHICLE SPEED", "60 km/h", "#38BDF8")
        self.brake_lbl = self._make_card(row1, "AEB BRAKE FORCE", "0 %", "#22C55E")

        # Row 2 of Telemetry Cards: Stopping Distance, In Zone, FPS
        row2 = tk.Frame(right_col, bg="#0F172A")
        row2.pack(fill=tk.X, pady=(0, 10))

        self.stop_dist_lbl = self._make_card(row2, "STOP DIST / OBJ", "19m / --", "#FBBF24")
        self.zone_count_lbl = self._make_card(row2, "IN RISK ZONE", "0", "#22C55E")
        self.fps_lbl = self._make_card(row2, "AI FPS", "0.0", "#A78BFA")

        # Vehicle & Detection Controls
        ctrl_card = tk.Frame(right_col, bg="#1E293B", padx=14, pady=10)
        ctrl_card.pack(fill=tk.X, pady=(0, 10))

        tk.Label(
            ctrl_card,
            text="VEHICLE & COLLISION PREVENTION CONTROLS",
            font=("Segoe UI", 9, "bold"),
            fg="#94A3B8",
            bg="#1E293B",
        ).pack(anchor="w", pady=(0, 6))

        self._make_slider(ctrl_card, "Cruising Speed (km/h)", self.cruise_speed_var, 20, 120, is_int=True)
        self._make_slider(ctrl_card, "Risk Zone Reach (Height)", self.zone_top_y_var, 0.35, 0.80)
        self._make_slider(ctrl_card, "Risk Zone Spread (Width)", self.zone_width_var, 0.20, 0.90)
        self._make_slider(ctrl_card, "AI Confidence Threshold", self.conf_var, 0.20, 0.85)

        toggles = tk.Frame(ctrl_card, bg="#1E293B")
        toggles.pack(fill=tk.X, pady=(4, 0))

        self._make_check(toggles, "Enable Autonomous Emergency Braking (AEB)", self.aeb_enabled_var).pack(anchor="w")
        self._make_check(toggles, "Wet / Slippery Forest Road (Longer Stop Dist)", self.wet_road_var).pack(anchor="w")
        self._make_check(toggles, "Audio Collision Warning Beep", self.audio_alert_var).pack(anchor="w")
        self._make_check(toggles, "Night / Low-Light CLAHE Boost", self.night_mode_var).pack(anchor="w")
        self._make_check(toggles, "Auto-Save Incident Snapshots", self.auto_snap_var).pack(anchor="w")

        # Incident Log
        log_card = tk.Frame(right_col, bg="#1E293B", padx=14, pady=10)
        log_card.pack(fill=tk.BOTH, expand=True)

        log_hdr = tk.Frame(log_card, bg="#1E293B")
        log_hdr.pack(fill=tk.X, pady=(0, 6))

        tk.Label(
            log_hdr,
            text="AEB & COLLISION INTERVENTION LOG",
            font=("Segoe UI", 9, "bold"),
            fg="#94A3B8",
            bg="#1E293B",
        ).pack(side=tk.LEFT)

        tk.Button(
            log_hdr,
            text="Open Folder",
            font=("Segoe UI", 8, "bold"),
            fg="#38BDF8",
            bg="#334155",
            bd=0,
            padx=8,
            pady=2,
            cursor="hand2",
            command=lambda: os.startfile(self.base_dir) if os.name == "nt" else None,
        ).pack(side=tk.RIGHT)

        self.log_list = tk.Listbox(
            log_card,
            bg="#0F172A",
            fg="#E2E8F0",
            font=("Consolas", 8),
            bd=0,
            highlightthickness=0,
        )
        self.log_list.pack(fill=tk.BOTH, expand=True)

    def _make_btn(self, parent, text, bg_color, cmd):
        return tk.Button(
            parent,
            text=text,
            font=("Segoe UI", 9, "bold"),
            fg="#FFFFFF",
            bg=bg_color,
            activebackground=bg_color,
            activeforeground="#FFFFFF",
            bd=0,
            padx=11,
            pady=6,
            cursor="hand2",
            command=cmd,
        )

    def _make_card(self, parent, title, val, color):
        card = tk.Frame(parent, bg="#1E293B", padx=8, pady=8)
        card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=3)
        lbl = tk.Label(card, text=val, font=("Segoe UI", 15, "bold"), fg=color, bg="#1E293B")
        lbl.pack()
        tk.Label(card, text=title, font=("Segoe UI", 7, "bold"), fg="#94A3B8", bg="#1E293B").pack()
        return lbl

    def _make_slider(self, parent, title, var, frm, to, is_int=False):
        row = tk.Frame(parent, bg="#1E293B")
        row.pack(fill=tk.X, pady=2)
        top = tk.Frame(row, bg="#1E293B")
        top.pack(fill=tk.X)
        tk.Label(top, text=title, font=("Segoe UI", 8), fg="#E2E8F0", bg="#1E293B").pack(side=tk.LEFT)
        fmt = "{:.0f}" if is_int else "{:.2f}"
        val_lbl = tk.Label(top, text=fmt.format(var.get()), font=("Consolas", 8, "bold"), fg="#38BDF8", bg="#1E293B")
        val_lbl.pack(side=tk.RIGHT)

        def on_slide(v):
            val_lbl.config(text=fmt.format(float(v)))

        ttk.Scale(row, from_=frm, to=to, variable=var, command=on_slide).pack(fill=tk.X)

    def _make_check(self, parent, text, var):
        return tk.Checkbutton(
            parent,
            text=text,
            variable=var,
            font=("Segoe UI", 8),
            fg="#E2E8F0",
            bg="#1E293B",
            selectcolor="#0F172A",
            activebackground="#1E293B",
            activeforeground="#FFFFFF",
        )

    def start_webcam(self):
        with self.state_lock:
            if self.cap is not None:
                self.cap.release()
            cap = cv2.VideoCapture(0)
            if not cap.isOpened():
                self.cap = None
                self.source_mode = "none"
                self.source_label.config(text="Source: No webcam detected — click 'Upload Video'")
                return
            self.cap = cap
            self.source_mode = "webcam"
            self.source_name = "Live Webcam"
            self.is_paused = False
            self.video_ended = False
            self.vehicle_halted = False
            self.aeb_engaged = False
            self.current_speed_kmh = self.cruise_speed_var.get()
        self.pause_btn.config(text="Pause")
        self.source_label.config(text="Source: Live Webcam (Camera 0)")

    def upload_video(self):
        file_path = filedialog.askopenfilename(
            title="Select Dashcam or Road Video",
            filetypes=[("Video Files", "*.mp4 *.avi *.mov *.mkv *.wmv"), ("All Files", "*.*")],
        )
        if not file_path:
            return
        with self.state_lock:
            if self.cap is not None:
                self.cap.release()
            cap = cv2.VideoCapture(file_path)
            if not cap.isOpened():
                messagebox.showerror("Video Error", "Unable to open selected video.")
                return
            self.cap = cap
            self.source_mode = "video"
            self.source_name = os.path.basename(file_path)
            self.total_frames = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
            fps = cap.get(cv2.CAP_PROP_FPS)
            self.video_fps = fps if (fps and 5 <= fps <= 120) else 30.0
            self.is_paused = False
            self.video_ended = False
            self.vehicle_halted = False
            self.aeb_engaged = False
            self.current_speed_kmh = self.cruise_speed_var.get()
            self.logged_track_times.clear()

        with self.model_lock:
            self.model.predictor = None  # Reset tracker IDs for new video

        self.pause_btn.config(text="Pause")
        self.source_label.config(text=f"Source: {self.source_name} ({self.video_fps:.0f} FPS)")

    def toggle_pause(self):
        with self.state_lock:
            if self.cap is None:
                return
            if self.source_mode == "video" and self.video_ended:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                self.video_ended = False
                self.is_paused = False
                self.vehicle_halted = False
                self.aeb_engaged = False
                self.current_speed_kmh = self.cruise_speed_var.get()
                self.pause_btn.config(text="Pause")
                return
            self.is_paused = not self.is_paused
            paused = self.is_paused
        self.pause_btn.config(text="Resume" if paused else "Pause")

    def release_brake(self):
        with self.state_lock:
            self.vehicle_halted = False
            self.aeb_engaged = False
            self.current_speed_kmh = max(15.0, self.cruise_speed_var.get() * 0.5)

    def _enhance_night(self, frame: np.ndarray) -> np.ndarray:
        lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
        l_ch, a_ch, b_ch = cv2.split(lab)
        l_ch = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8)).apply(l_ch)
        return cv2.cvtColor(cv2.merge((l_ch, a_ch, b_ch)), cv2.COLOR_LAB2BGR)

    def _get_trapezoid(self, w: int, h: int) -> np.ndarray:
        top_y = int(h * self.zone_top_y_var.get())
        bot_y = int(h * 0.96)
        spread = self.zone_width_var.get()
        top_hw = int(w * (spread * 0.36))
        bot_hw = int(w * min(0.48, spread * 0.85))
        cx = w // 2
        return np.array(
            [
                [cx - top_hw, top_y],
                [cx + top_hw, top_y],
                [cx + bot_hw, bot_y],
                [cx - bot_hw, bot_y],
            ],
            dtype=np.int32,
        )

    def _compute_stopping_distance(self, speed_kmh: float) -> float:
        # Physics: d = v*t_react + v^2 / (2 * mu * g)
        # AI reaction time = 0.12s (vs 1.5s human); mu = 0.75 dry, 0.42 wet
        v_ms = speed_kmh / 3.6
        mu = 0.42 if self.wet_road_var.get() else 0.75
        g = 9.81
        return (v_ms * 0.12) + (v_ms ** 2) / (2.0 * mu * g)

    def _processing_worker(self):
        prev_infer_time = time.time()
        next_frame_due = time.time()

        while self.running:
            with self.state_lock:
                cap = self.cap
                mode = self.source_mode
                paused = self.is_paused
                ended = self.video_ended
                halted = self.vehicle_halted
                fps = self.video_fps
                total_frames = self.total_frames

            if cap is None or paused or ended:
                time.sleep(0.02)
                next_frame_due = time.time()
                continue

            # If AEB brought the simulated vehicle to a complete stop, hold frame smoothly
            if halted and self.aeb_enabled_var.get() and mode == "video":
                time.sleep(0.03)
                next_frame_due = time.time()
                continue

            # Real-time pacing for uploaded video files (also slows down video as car brakes!)
            if mode == "video":
                speed_ratio = max(0.15, self.current_speed_kmh / max(1.0, self.cruise_speed_var.get()))
                effective_fps = fps * (speed_ratio if self.aeb_engaged else 1.0)
                frame_interval = 1.0 / max(1.0, effective_fps)

                now = time.time()
                if now < next_frame_due:
                    time.sleep(min(0.015, next_frame_due - now))
                    continue

                # Drop late frames if CPU fell behind so playback stays smooth & real-time
                frames_behind = int((now - next_frame_due) / frame_interval)
                if frames_behind > 1 and not self.aeb_engaged:
                    for _ in range(min(frames_behind - 1, 4)):
                        cap.grab()
                next_frame_due = time.time() + frame_interval

            ret, frame = cap.read()
            if not ret:
                if mode == "video":
                    with self.state_lock:
                        self.video_ended = True
                        self.is_paused = True
                time.sleep(0.02)
                continue

            cur_frame_idx = int(cap.get(cv2.CAP_PROP_POS_FRAMES)) if mode == "video" else 0

            if self.night_mode_var.get():
                frame = self._enhance_night(frame)

            h, w = frame.shape[:2]
            zone_pts = self._get_trapezoid(w, h)

            with self.model_lock:
                results = self.model.track(
                    frame,
                    persist=True,
                    imgsz=416,  # Fast inference size for smooth laptop performance
                    conf=self.conf_var.get(),
                    classes=list(ANIMAL_CLASSES.keys()),
                    verbose=False,
                )

            detections = []
            in_zone_count = 0
            nearest_zone_dist = None
            nearest_any_dist = None

            if results and results[0].boxes is not None:
                boxes = results[0].boxes
                for i in range(len(boxes)):
                    x1, y1, x2, y2 = map(int, boxes.xyxy[i].tolist())
                    cls_id = int(boxes.cls[i].item())
                    conf = float(boxes.conf[i].item())
                    track_id = int(boxes.id[i].item()) if boxes.id is not None else i
                    name = ANIMAL_CLASSES.get(cls_id, "Animal")

                    # Estimate distance (meters) from perspective box height & ground position
                    box_h = max(12, y2 - y1)
                    est_dist = round(max(3.0, min(85.0, (h * 0.45 / box_h) * 12.0)), 1)

                    foot_pt = (int((x1 + x2) / 2), y2)
                    center_pt = (int((x1 + x2) / 2), int((y1 + y2) / 2))
                    inside = (
                        cv2.pointPolygonTest(zone_pts, foot_pt, False) >= 0
                        or cv2.pointPolygonTest(zone_pts, center_pt, False) >= 0
                    )

                    if nearest_any_dist is None or est_dist < nearest_any_dist:
                        nearest_any_dist = est_dist
                    if inside:
                        in_zone_count += 1
                        if nearest_zone_dist is None or est_dist < nearest_zone_dist:
                            nearest_zone_dist = est_dist

                    detections.append((x1, y1, x2, y2, name, conf, track_id, inside, foot_pt, est_dist))

            scene_count = len(detections)

            # --- VEHICLE SPEED & AEB BRAKING PHYSICS ---
            now = time.time()
            dt = min(0.25, max(0.01, now - self.last_physics_time))
            self.last_physics_time = now

            target_cruise = self.cruise_speed_var.get()
            stop_dist = self._compute_stopping_distance(self.current_speed_kmh)

            brake_pct = 0
            action_state = "CLEAR"

            if in_zone_count > 0 and nearest_zone_dist is not None:
                if self.aeb_enabled_var.get() and nearest_zone_dist <= (stop_dist * 1.35 + 4.0):
                    # Emergency full braking (decelerate at ~28 km/h per second)
                    self.aeb_engaged = True
                    brake_pct = 100
                    action_state = "AEB_BRAKE"
                    self.current_speed_kmh = max(0.0, self.current_speed_kmh - 32.0 * dt)
                    if self.current_speed_kmh <= 0.5:
                        self.current_speed_kmh = 0.0
                        self.vehicle_halted = True
                        action_state = "STOPPED_SAFE"
                else:
                    # Animal in zone but still far -> pre-brake / slow down
                    self.aeb_engaged = False
                    brake_pct = 45
                    action_state = "PRE_BRAKE"
                    self.current_speed_kmh = max(25.0, self.current_speed_kmh - 14.0 * dt)
            elif scene_count > 0:
                # Animal near road edge -> ease off throttle
                self.aeb_engaged = False
                self.vehicle_halted = False
                brake_pct = 20
                action_state = "CAUTION"
                caution_cap = min(target_cruise, 45.0)
                if self.current_speed_kmh > caution_cap:
                    self.current_speed_kmh = max(caution_cap, self.current_speed_kmh - 10.0 * dt)
                else:
                    self.current_speed_kmh = min(caution_cap, self.current_speed_kmh + 10.0 * dt)
            else:
                # Road clear -> accelerate smoothly back to cruising speed
                if not self.vehicle_halted:
                    self.aeb_engaged = False
                    brake_pct = 0
                    action_state = "CLEAR"
                    if self.current_speed_kmh < target_cruise:
                        self.current_speed_kmh = min(target_cruise, self.current_speed_kmh + 15.0 * dt)
                    elif self.current_speed_kmh > target_cruise:
                        self.current_speed_kmh = max(target_cruise, self.current_speed_kmh - 12.0 * dt)

            # --- DRAW ANNOTATIONS ON FRAME ---
            if action_state in ("AEB_BRAKE", "STOPPED_SAFE"):
                zone_color = (0, 0, 255)
                zone_txt = "AEB ACTIVE — BRAKING TO STOP!" if action_state == "AEB_BRAKE" else "VEHICLE STOPPED SAFELY"
            elif scene_count > 0:
                zone_color = (0, 195, 255)
                zone_txt = "ROAD RISK ZONE — SLOWING DOWN"
            else:
                zone_color = (0, 215, 255)
                zone_txt = "ROAD RISK ZONE"

            # Fast ROI-only translucent fill (much faster than copying full 1080p frame)
            cv2.polylines(frame, [zone_pts], isClosed=True, color=zone_color, thickness=3)
            cv2.putText(
                frame,
                zone_txt,
                (zone_pts[0][0], max(26, zone_pts[0][1] - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                zone_color,
                2,
                cv2.LINE_AA,
            )

            log_events = []
            for x1, y1, x2, y2, name, conf, track_id, inside, foot_pt, est_dist in detections:
                box_col = (0, 0, 255) if inside else (0, 215, 255)
                lbl = f"{name} | {est_dist:.0f}m ({conf:.0%})"
                cv2.rectangle(frame, (x1, y1), (x2, y2), box_col, 3)
                cv2.circle(frame, foot_pt, 5, box_col, -1)

                (tw, th), _ = cv2.getTextSize(lbl, cv2.FONT_HERSHEY_SIMPLEX, 0.58, 2)
                ly = max(th + 10, y1)
                cv2.rectangle(frame, (x1, ly - th - 10), (x1 + tw + 10, ly), box_col, -1)
                cv2.putText(
                    frame,
                    lbl,
                    (x1 + 5, ly - 5),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.58,
                    (255, 255, 255) if inside else (15, 23, 42),
                    2,
                    cv2.LINE_AA,
                )

                t_key = f"{name}_{track_id}_{action_state}"
                if now - self.logged_track_times.get(t_key, 0.0) >= 2.5:
                    self.logged_track_times[t_key] = now
                    log_events.append((name, est_dist, self.current_speed_kmh, action_state))

            # HUD Speed & Braking overlay directly on video
            hud_text = f"SPEED: {self.current_speed_kmh:.0f} km/h | STOP DIST: {stop_dist:.1f}m | BRAKE: {brake_pct}%"
            cv2.rectangle(frame, (12, h - 42), (560, h - 10), (15, 23, 42), -1)
            cv2.putText(
                frame,
                hud_text,
                (20, h - 20),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (0, 255, 180) if brake_pct == 0 else (0, 120, 255),
                2,
                cv2.LINE_AA,
            )

            infer_fps = 1.0 / max(1e-5, now - prev_infer_time)
            prev_infer_time = now

            # Auto-snapshot & beep on emergency brake
            if action_state in ("AEB_BRAKE", "STOPPED_SAFE"):
                if HAS_WINSOUND and self.audio_alert_var.get() and (now - self.last_beep_time > 1.4):
                    self.last_beep_time = now
                    threading.Thread(target=lambda: winsound.Beep(1400, 160), daemon=True).start()
                if self.auto_snap_var.get() and (now - self.last_snapshot_time > 3.0):
                    self.last_snapshot_time = now
                    snap_path = os.path.join(self.snapshot_dir, f"aeb_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg")
                    cv2.imwrite(snap_path, frame)

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            packet = {
                "rgb": rgb,
                "fps": infer_fps,
                "speed": self.current_speed_kmh,
                "brake_pct": brake_pct,
                "stop_dist": stop_dist,
                "nearest_dist": nearest_zone_dist or nearest_any_dist,
                "in_zone": in_zone_count,
                "scene_count": scene_count,
                "action_state": action_state,
                "mode": mode,
                "cur_frame": cur_frame_idx,
                "total_frames": total_frames,
                "video_fps": fps,
                "ended": self.video_ended,
                "log_events": log_events,
            }

            with self.state_lock:
                self.latest_packet = packet

    def _ui_render_loop(self):
        if not self.running:
            return

        packet = None
        with self.state_lock:
            if self.latest_packet is not None:
                packet = self.latest_packet
                self.latest_packet = None

        if packet is not None:
            # Update Video Frame smoothly
            rgb = packet["rgb"]
            lbl_w = max(320, self.video_label.winfo_width())
            lbl_h = max(240, self.video_label.winfo_height())
            fh, fw = rgb.shape[:2]
            scale = min(lbl_w / fw, lbl_h / fh)
            nw, nh = max(1, int(fw * scale)), max(1, int(fh * scale))

            resized = cv2.resize(rgb, (nw, nh), interpolation=cv2.INTER_LINEAR)
            img_tk = ImageTk.PhotoImage(image=Image.fromarray(resized))
            self.video_label.imgtk = img_tk
            self.video_label.config(image=img_tk, text="")

            # Update Telemetry Cards
            spd = packet["speed"]
            brk = packet["brake_pct"]
            self.speed_lbl.config(
                text=f"{spd:.0f} km/h",
                fg="#EF4444" if brk >= 80 else ("#FBBF24" if brk > 0 else "#38BDF8"),
            )
            self.brake_lbl.config(
                text=f"{brk} %",
                fg="#EF4444" if brk >= 80 else ("#FBBF24" if brk > 0 else "#22C55E"),
            )

            near_txt = f"{packet['nearest_dist']:.0f}m" if packet["nearest_dist"] is not None else "--"
            self.stop_dist_lbl.config(text=f"{packet['stop_dist']:.0f}m / {near_txt}")
            self.zone_count_lbl.config(
                text=str(packet["in_zone"]),
                fg="#EF4444" if packet["in_zone"] > 0 else "#22C55E",
            )
            self.fps_lbl.config(text=f"{packet['fps']:.1f}")

            # Update Banner
            st = packet["action_state"]
            if st == "STOPPED_SAFE":
                self.alert_banner.config(
                    text="VEHICLE STOPPED SAFELY — COLLISION PREVENTED (Click 'Release Brake' to Continue)",
                    bg="#B91C1C",
                )
            elif st == "AEB_BRAKE":
                self.alert_banner.config(
                    text=f"EMERGENCY BRAKING (100%) — DECELERATING FROM {spd:.0f} KM/H!",
                    bg="#DC2626",
                )
            elif st == "PRE_BRAKE":
                self.alert_banner.config(
                    text="ANIMAL IN LANE — APPLYING PRE-BRAKING & REDUCING SPEED",
                    bg="#D97706",
                )
            elif st == "CAUTION":
                self.alert_banner.config(
                    text="CAUTION — ANIMAL NEAR ROADSIDE (SPEED CAPPED)",
                    bg="#B45309",
                )
            else:
                self.alert_banner.config(
                    text="CRUISING — ROAD CLEAR",
                    bg="#15803D",
                )

            # Update Timeline
            if packet["mode"] == "video":
                pct = min(100.0, (packet["cur_frame"] / max(1, packet["total_frames"])) * 100.0)
                self.progress_var.set(pct)
                cur_s = int(packet["cur_frame"] / max(1.0, packet["video_fps"]))
                tot_s = int(packet["total_frames"] / max(1.0, packet["video_fps"]))
                self.time_label.config(text=f"{cur_s // 60:02d}:{cur_s % 60:02d} / {tot_s // 60:02d}:{tot_s % 60:02d}")
                if packet["ended"]:
                    self.pause_btn.config(text="Replay")
            else:
                self.time_label.config(text="LIVE FEED")
                self.progress_var.set(0.0)

            # Append logs
            for animal, dist, speed_val, act in packet["log_events"]:
                ts_short = datetime.now().strftime("%H:%M:%S")
                self.log_list.insert(0, f"[{ts_short}] {animal} @ {dist:.0f}m | {speed_val:.0f}km/h -> {act}")
                if self.log_list.size() > 60:
                    self.log_list.delete(60, tk.END)
                try:
                    with open(self.csv_path, mode="a", newline="", encoding="utf-8") as f:
                        csv.writer(f).writerow([
                            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            self.source_name,
                            animal,
                            f"{dist:.1f}",
                            f"{speed_val:.1f}",
                            act,
                        ])
                except OSError:
                    pass

        self.root.after(16, self._ui_render_loop)

    def on_close(self):
        self.running = False
        with self.state_lock:
            if self.cap is not None:
                self.cap.release()
                self.cap = None
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = AnimalCollisionApp(root)
    root.mainloop()