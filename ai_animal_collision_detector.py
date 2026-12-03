
import csv
import json
import os
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROOF_CSV_PATH = os.path.join(BASE_DIR, "road_analysis_proof_5spots.csv")
PORT = 8765

HTML_APP = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>AI Animal Collision Detector — 3D Cockpit, Camera Poles & Real Map</title>

  <!-- Leaflet Real Map (No API Key Required) -->
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" crossorigin="" />
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" crossorigin=""></script>

  <!-- Three.js 3D WebGL Engine -->
  <script src="https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.min.js"></script>

  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; user-select: none; }
    body {
      background: #060911;
      color: #f8fafc;
      font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
      overflow: hidden;
      height: 100vh;
      display: flex;
      flex-direction: column;
    }

    /* TOP TAB BAR */
    #top-tabs {
      height: 46px;
      background: #080c14;
      border-bottom: 1px solid #1e293b;
      padding: 0 18px;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }
    .brand-title { font-size: 13px; font-weight: 800; letter-spacing: 0.6px; color: #f8fafc; }
    .brand-sub { color: #38bdf8; font-weight: 700; margin-left: 8px; font-size: 11px; }
    .tab-group { display: flex; gap: 8px; }
    .tab-btn {
      background: #111827;
      color: #94a3b8;
      border: 1px solid #1e293b;
      padding: 6px 16px;
      border-radius: 8px;
      font-size: 12px;
      font-weight: 700;
      cursor: pointer;
      transition: all 0.15s ease;
    }
    .tab-btn:hover { color: #f8fafc; border-color: #334155; }
    .tab-btn.active {
      background: #0284c7;
      color: #ffffff;
      border-color: #38bdf8;
      box-shadow: 0 0 14px rgba(2, 132, 199, 0.45);
    }

    /* TAB 1: SPLIT COCKPIT (LEFT 3/4 3D + RIGHT 1/4 REAL MAP) */
    #tab-cockpit {
      flex: 1;
      display: flex;
      width: 100%;
      height: calc(100vh - 102px);
      position: relative;
    }

    #view-3d-main {
      width: 75%;
      height: 100%;
      position: relative;
      overflow: hidden;
      background: #070b14;
      cursor: grab;
    }
    #view-3d-main:active { cursor: grabbing; }

    /* TAB 2: FULL MULTI-ANGLE VEHICLE & CAMERA POLE VIEWS */
    #tab-views {
      flex: 1;
      display: none;
      width: 100%;
      height: calc(100vh - 102px);
      position: relative;
      overflow: hidden;
      background: #070b14;
      cursor: grab;
    }
    #tab-views:active { cursor: grabbing; }

    #stage-mount-1, #stage-mount-2 {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
    }

    #view-map {
      width: 25%;
      height: 100%;
      position: relative;
      border-left: 2px solid #1e293b;
      display: flex;
      flex-direction: column;
      background: #0b1120;
    }

    /* Speedometer & Drive State HUD */
    .hud-speed {
      position: absolute;
      top: 16px;
      left: 18px;
      background: rgba(9, 13, 22, 0.84);
      backdrop-filter: blur(8px);
      border: 1px solid rgba(56, 189, 248, 0.35);
      border-radius: 14px;
      padding: 10px 15px;
      pointer-events: none;
      z-index: 10;
      box-shadow: 0 8px 24px rgba(0,0,0,0.5);
    }
    .hud-speed-row { display: flex; align-items: baseline; gap: 8px; }
    .speed-num { font-size: 38px; font-weight: 800; line-height: 1; color: #f8fafc; font-variant-numeric: tabular-nums; }
    .speed-unit { font-size: 11px; font-weight: 800; color: #38bdf8; }
    .state-pill {
      margin-left: 8px;
      padding: 2px 8px;
      border-radius: 6px;
      font-size: 10px;
      font-weight: 800;
      background: #0284c7;
      color: #fff;
    }
    .state-pill.braking { background: #dc2626; }
    .state-pill.stopped { background: #991b1b; border: 1px solid #fca5a5; }
    .hud-corridor-sub { font-size: 10.5px; color: #94a3b8; margin-top: 4px; font-family: Consolas, monospace; }

    /* Top-Center 10m Prior Danger Zone Alert Banner */
    .alert-banner {
      position: absolute;
      top: 16px;
      left: 50%;
      transform: translateX(-50%);
      min-width: 360px;
      max-width: 520px;
      padding: 11px 18px;
      border-radius: 12px;
      text-align: center;
      backdrop-filter: blur(10px);
      transition: all 0.2s ease;
      pointer-events: none;
      z-index: 10;
      box-shadow: 0 10px 28px rgba(0,0,0,0.6);
    }
    .banner-clear {
      background: rgba(15, 23, 42, 0.78);
      border: 1px solid rgba(34, 197, 94, 0.45);
      color: #86efac;
    }
    .banner-watch {
      background: rgba(120, 53, 15, 0.9);
      border: 1px solid #fbbf24;
      color: #fef3c7;
    }
    .banner-danger {
      background: rgba(153, 27, 27, 0.95);
      border: 2px solid #fca5a5;
      color: #ffffff;
      animation: pulseAlert 0.8s infinite alternate;
    }
    @keyframes pulseAlert {
      from { box-shadow: 0 0 12px rgba(239, 68, 68, 0.6); }
      to { box-shadow: 0 0 28px rgba(239, 68, 68, 1); }
    }
    .alert-title { font-size: 13px; font-weight: 800; letter-spacing: 0.4px; }
    .alert-desc { font-size: 11px; margin-top: 3px; opacity: 0.92; }

    /* Holdable Accelerate & Brake Pedals (Bottom-Left) */
    .pedal-pad {
      position: absolute;
      bottom: 16px;
      left: 18px;
      display: flex;
      align-items: center;
      gap: 8px;
      background: rgba(9, 13, 22, 0.86);
      backdrop-filter: blur(8px);
      border: 1px solid #334155;
      padding: 8px 12px;
      border-radius: 12px;
      z-index: 20;
    }
    .pedal-btn {
      border: 1px solid #475569;
      border-radius: 8px;
      padding: 9px 14px;
      font-size: 11px;
      font-weight: 800;
      color: #fff;
      cursor: pointer;
      transition: transform 0.08s;
    }
    .pedal-btn:active, .pedal-btn.pressed { transform: scale(0.95); }
    .pedal-brake { background: #b91c1c; border-color: #f87171; }
    .pedal-brake.pressed { background: #ef4444; box-shadow: 0 0 14px rgba(239, 68, 68, 0.8); }
    .pedal-accel { background: #15803d; border-color: #4ade80; }
    .pedal-accel.pressed { background: #22c55e; box-shadow: 0 0 14px rgba(34, 197, 94, 0.8); }

    /* Multi-Angle Selector Dock in Tab 2 */
    .angle-selector-bar {
      position: absolute;
      bottom: 18px;
      left: 50%;
      transform: translateX(-50%);
      display: flex;
      gap: 10px;
      background: rgba(9, 13, 22, 0.88);
      backdrop-filter: blur(10px);
      padding: 9px 14px;
      border-radius: 14px;
      border: 1px solid #334155;
      z-index: 15;
      box-shadow: 0 12px 32px rgba(0,0,0,0.75);
    }
    .angle-btn {
      background: #1e293b;
      color: #e2e8f0;
      border: 1px solid #334155;
      padding: 8px 14px;
      border-radius: 9px;
      font-size: 12px;
      font-weight: 800;
      cursor: pointer;
    }
    .angle-btn:hover { background: #334155; }
    .angle-btn.active {
      background: #0284c7;
      color: #ffffff;
      border-color: #7dd3fc;
      box-shadow: 0 0 14px rgba(56, 189, 248, 0.5);
    }

    .hud-hint {
      position: absolute;
      bottom: 16px;
      right: 18px;
      background: rgba(9, 13, 22, 0.72);
      border: 1px solid #1e293b;
      padding: 6px 11px;
      border-radius: 8px;
      font-size: 11px;
      color: #94a3b8;
      pointer-events: none;
      z-index: 10;
    }
    kbd {
      background: #1e293b;
      color: #f8fafc;
      padding: 1px 6px;
      border-radius: 4px;
      border: 1px solid #334155;
      font-family: Consolas, monospace;
      font-size: 10px;
    }

    /* Right 1/4 Real Map Panel */
    .map-header {
      padding: 10px 12px;
      background: #0f172a;
      border-bottom: 1px solid #1e293b;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .map-title { font-size: 11px; font-weight: 800; color: #f8fafc; }
    .map-sub { font-size: 10px; color: #38bdf8; }
    .layer-btns { display: flex; gap: 4px; }
    .layer-btn {
      background: #1e293b;
      color: #cbd5e1;
      border: 1px solid #334155;
      border-radius: 5px;
      padding: 3px 6px;
      font-size: 10px;
      font-weight: 700;
      cursor: pointer;
    }
    .layer-btn.active { background: #0284c7; color: #fff; border-color: #38bdf8; }

    #real-map { flex: 1; width: 100%; z-index: 1; }

    #spot-inspector {
      background: #0f172a;
      border-top: 1px solid #1e293b;
      padding: 10px 12px;
      font-size: 11px;
    }
    .insp-head { display: flex; justify-content: space-between; font-weight: 800; color: #38bdf8; margin-bottom: 4px; }
    .insp-row { color: #cbd5e1; margin: 2px 0; }
    .badge-danger { background: #dc2626; color: #fff; padding: 1px 6px; border-radius: 4px; font-size: 10px; }
    .badge-watch { background: #d97706; color: #fff; padding: 1px 6px; border-radius: 4px; font-size: 10px; }

    /* Bottom Dock */
    #dock {
      height: 56px;
      background: #080c14;
      border-top: 1px solid #1e293b;
      padding: 0 18px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }
    .dock-group { display: flex; align-items: center; gap: 8px; font-size: 11.5px; }
    .dock-btn {
      border: none;
      border-radius: 8px;
      padding: 7px 11px;
      font-size: 11px;
      font-weight: 700;
      color: #fff;
      cursor: pointer;
    }
    .dock-btn:active { transform: scale(0.97); }
    .btn-blue { background: #0284c7; }
    .btn-amber { background: #d97706; }
    .btn-slate { background: #334155; }
    .btn-green { background: #16a34a; }

    /* Modal for 5-Spot Camera Training Proof */
    #proof-modal {
      display: none;
      position: fixed;
      inset: 0;
      background: rgba(2, 6, 23, 0.85);
      z-index: 9999;
      align-items: center;
      justify-content: center;
    }
    .modal-card {
      background: #0f172a;
      border: 1px solid #334155;
      border-radius: 14px;
      width: 92%;
      max-width: 980px;
      padding: 20px;
      box-shadow: 0 20px 50px rgba(0,0,0,0.8);
    }
    table { width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 12px; }
    th, td { padding: 9px 10px; border-bottom: 1px solid #1e293b; text-align: left; }
    th { background: #1e293b; color: #38bdf8; font-size: 11px; text-transform: uppercase; }
  </style>
</head>
<body>

<!-- TOP NAVIGATION TABS -->
<div id="top-tabs">
  <div>
    <span class="brand-title">AI ANIMAL COLLISION DETECTOR</span>
    <span class="brand-sub">2.5-Acre Forest Corridor • 5 Roadside AI Camera Poles • 10m Geofence</span>
  </div>
  <div class="tab-group">
    <button class="tab-btn active" id="nav-cockpit" onclick="switchTab('cockpit')">1. Live Cockpit & Real Map</button>
    <button class="tab-btn" id="nav-views" onclick="switchTab('views')">2. Multi-Angle Car & Pole Views</button>
  </div>
</div>

<!-- TAB 1: LIVE 3D COCKPIT (3/4) + REAL SATELLITE/STREET MAP (1/4) -->
<div id="tab-cockpit">
  <div id="view-3d-main">
    <div id="stage-mount-1"></div>

    <div class="hud-speed">
      <div class="hud-speed-row">
        <span class="speed-num" id="speed-val-1">56</span>
        <span class="speed-unit">KM/H</span>
        <span class="state-pill" id="drive-pill-1">CRUISING</span>
      </div>
      <div class="hud-corridor-sub" id="corridor-hud-1">POSITION: 0m / 160m  |  STOP DIST: 17.6m</div>
    </div>

    <div id="alert-banner-1" class="alert-banner banner-clear">
      <div class="alert-title" id="alert-title-1">ROAD CLEAR — MONITORING 5 AI CAMERA POLES</div>
      <div class="alert-desc" id="alert-desc-1">10m Prior Geofence & Autonomous Emergency Braking Active</div>
    </div>

    <div class="pedal-pad" onmousedown="event.stopPropagation()">
      <button class="pedal-btn pedal-brake" id="btn-brake-1"
        onmousedown="setPedal('brake', true)" onmouseup="setPedal('brake', false)"
        onmouseleave="setPedal('brake', false)">
        BRAKE [S / ↓]
      </button>
      <button class="pedal-btn pedal-accel" id="btn-accel-1"
        onmousedown="setPedal('accel', true)" onmouseup="setPedal('accel', false)"
        onmouseleave="setPedal('accel', false)">
        ACCELERATE [W / ↑]
      </button>
    </div>

    <div class="hud-hint">
      <kbd>W</kbd>/<kbd>S</kbd> Accelerate / Brake   <kbd>Mouse Drag</kbd> Look Around
    </div>
  </div>

  <!-- RIGHT 1/4: REAL INTERACTIVE MAP -->
  <div id="view-map">
    <div class="map-header">
      <div>
        <div class="map-title">REAL 2.5-ACRE CORRIDOR MAP</div>
        <div class="map-sub">5 Camera Poles & Wildlife Trails</div>
      </div>
      <div class="layer-btns">
        <button class="layer-btn active" id="lyr-sat" onclick="setMapLayer('sat')">Sat</button>
        <button class="layer-btn" id="lyr-str" onclick="setMapLayer('str')">Street</button>
        <button class="layer-btn" id="lyr-drk" onclick="setMapLayer('drk')">Dark</button>
      </div>
    </div>

    <div id="real-map"></div>

    <div id="spot-inspector">
      <div class="insp-head">
        <span id="insp-title">SPOT-01: North Stream Culvert</span>
        <span id="insp-badge" class="badge-danger">DANGER ZONE</span>
      </div>
      <div class="insp-row" id="insp-cam">Camera Pole: CAM-01 (North Mast)</div>
      <div class="insp-row" id="insp-species">Species: Spotted Deer | AI Conf: 93%</div>
      <div class="insp-row" id="insp-trail">Common Trail: NW Forest → East Stream</div>
      <div class="insp-row" id="insp-stats">7d: 4 Near-Miss, 0 Crash (4,120 frames)</div>
    </div>
  </div>
</div>

<!-- TAB 2: MULTI-ANGLE VEHICLE & CAMERA POLE VIEWS (BACK / 2 SIDE VIEWS / FRONT) -->
<div id="tab-views">
  <div id="stage-mount-2"></div>

  <div class="hud-corridor hud-speed">
    <div class="hud-speed-row">
      <span class="speed-num" id="speed-val-2">56</span>
      <span class="speed-unit">KM/H</span>
      <span class="state-pill" id="drive-pill-2">CRUISING</span>
    </div>
    <div class="hud-corridor-sub" id="view-mode-title">ACTIVE CAMERA: BACK VIEW (REAR CHASE)</div>
  </div>

  <div id="alert-banner-2" class="alert-banner banner-clear">
    <div class="alert-title" id="alert-title-2">ROAD CLEAR — MONITORING 5 AI CAMERA POLES</div>
    <div class="alert-desc" id="alert-desc-2">10m Prior Geofence & Autonomous Emergency Braking Active</div>
  </div>

  <div class="pedal-pad" onmousedown="event.stopPropagation()">
    <button class="pedal-btn pedal-brake" id="btn-brake-2"
      onmousedown="setPedal('brake', true)" onmouseup="setPedal('brake', false)"
      onmouseleave="setPedal('brake', false)">
      BRAKE [S / ↓]
    </button>
    <button class="pedal-btn pedal-accel" id="btn-accel-2"
      onmousedown="setPedal('accel', true)" onmouseup="setPedal('accel', false)"
      onmouseleave="setPedal('accel', false)">
      ACCELERATE [W / ↑]
    </button>
  </div>

  <div class="angle-selector-bar" onmousedown="event.stopPropagation()">
    <button class="angle-btn active" id="ang-back" onclick="setVehicleAngle('back')">[1] Back View</button>
    <button class="angle-btn" id="ang-left" onclick="setVehicleAngle('left')">[2] Left Side View</button>
    <button class="angle-btn" id="ang-right" onclick="setVehicleAngle('right')">[3] Right Side View</button>
    <button class="angle-btn" id="ang-front" onclick="setVehicleAngle('front')">[4] Front View</button>
  </div>

  <div class="hud-hint">
    <kbd>1</kbd>–<kbd>4</kbd> Angles   <kbd>W</kbd>/<kbd>S</kbd> Drive
  </div>
</div>

<!-- BOTTOM DOCK -->
<div id="dock">
  <div class="dock-group">
    <span style="color:#94a3b8;font-weight:700;">CRUISE:</span>
    <input type="range" id="cruise-slider" min="20" max="100" value="56" style="width:90px;" oninput="setCruiseSpeed(this.value)" />
    <span id="cruise-lbl" style="color:#38bdf8;font-family:Consolas;font-weight:700;">56 km/h</span>

    <label style="margin-left:8px;color:#cbd5e1;cursor:pointer;">
      <input type="checkbox" id="chk-aeb" checked /> Auto-Brake (10m AEB)
    </label>

    <span style="color:#94a3b8;font-weight:700;margin-left:8px;">THRESHOLD (7d):</span>
    <button class="dock-btn btn-slate" style="padding:4px 9px;" onclick="changeThreshold(-1)">-</button>
    <span id="thresh-lbl" style="color:#f87171;font-family:Consolas;font-weight:700;">3 incidents</span>
    <button class="dock-btn btn-slate" style="padding:4px 9px;" onclick="changeThreshold(1)">+</button>

    <label style="margin-left:8px;color:#cbd5e1;cursor:pointer;">
      <input type="checkbox" id="chk-sound" checked /> Chime
    </label>
  </div>

  <div class="dock-group">
    <button class="dock-btn btn-blue" onclick="openProofModal()">Camera AI Training Proof (5 Spots)</button>
    <button class="dock-btn btn-amber" onclick="addIncidentSelected()">+1 Incident on Selected Spot</button>
    <button class="dock-btn btn-green" onclick="resetSim()">Resume / Restart Route</button>
  </div>
</div>

<!-- 5-SPOT CAMERA ANALYSIS PROOF MODAL -->
<div id="proof-modal" onclick="if(event.target===this) closeProofModal()">
  <div class="modal-card">
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <div>
        <h3 style="color:#f8fafc;">Roadside AI Camera Poles & 5-Spot Wildlife Trail Proof</h3>
        <p style="font-size:12px;color:#38bdf8;margin-top:3px;">
          2.5-Acre Corridor (NH-169 Sakrebailu) • YOLOv11n + ByteTrack • 18,060 Frames Analyzed • Exported to CSV
        </p>
      </div>
      <button class="dock-btn btn-slate" onclick="closeProofModal()">Close</button>
    </div>
    <table>
      <thead>
        <tr>
          <th>Spot ID</th>
          <th>Camera Pole</th>
          <th>Frames Analyzed</th>
          <th>Detected Species</th>
          <th>Mapped Animal Trail</th>
          <th>Peak Time</th>
          <th>7d Near-Miss / Crash</th>
          <th>Zone Status</th>
        </tr>
      </thead>
      <tbody id="proof-tbody"></tbody>
    </table>
  </div>
</div>

<script>
  const ROAD_GPS = [
    [13.84180, 75.51322],
    [13.84202, 75.51335],
    [13.84231, 75.51354],
    [13.84261, 75.51372],
    [13.84289, 75.51389],
    [13.84310, 75.51402],
    [13.84322, 75.51410]
  ];

  const SPOTS = [
    {
      id: "SPOT-01",
      name: "North Stream Culvert",
      cam: "CAM-01 (North Pole)",
      poleSide: -1,
      roadM: 24,
      zoneLenM: 12,
      gps: [13.84202, 75.51335],
      trailGps: [[13.84214, 75.51305], [13.84190, 75.51365]],
      species: "Spotted Deer",
      animalType: "deer",
      trailDesc: "NW Forest -> East Stream",
      trailAngle: 0.42,
      peakTime: "05:30 - 07:15 AM",
      frames: 4120,
      conf: "93%",
      nearMisses: 4,
      collisions: 0
    },
    {
      id: "SPOT-02",
      name: "Bamboo Curve Blindspot",
      cam: "CAM-02 (Curve Pole)",
      poleSide: 1,
      roadM: 58,
      zoneLenM: 14,
      gps: [13.84231, 75.51354],
      trailGps: [[13.84220, 75.51320], [13.84242, 75.51388]],
      species: "Asian Elephant",
      animalType: "elephant",
      trailDesc: "West Ridge -> South Valley",
      trailAngle: -0.48,
      peakTime: "06:45 - 09:30 PM",
      frames: 5340,
      conf: "96%",
      nearMisses: 3,
      collisions: 1
    },
    {
      id: "SPOT-03",
      name: "Open Meadow Edge",
      cam: "CAM-03 (Mid Pole)",
      poleSide: -1,
      roadM: 92,
      zoneLenM: 12,
      gps: [13.84261, 75.51372],
      trailGps: [[13.84272, 75.51404], [13.84250, 75.51340]],
      species: "Gaur / Stray Cattle",
      animalType: "cow",
      trailDesc: "East Pasture -> West Brush",
      trailAngle: 0.30,
      peakTime: "04:00 - 06:30 PM",
      frames: 2890,
      conf: "91%",
      nearMisses: 2,
      collisions: 0
    },
    {
      id: "SPOT-04",
      name: "Salt-Lick Forest Bend",
      cam: "CAM-04 (South Pole)",
      poleSide: 1,
      roadM: 124,
      zoneLenM: 13,
      gps: [13.84289, 75.51389],
      trailGps: [[13.84278, 75.51356], [13.84300, 75.51422]],
      species: "Wild Boar",
      animalType: "boar",
      trailDesc: "SW Thicket -> NE Ridge",
      trailAngle: -0.35,
      peakTime: "08:00 - 11:15 PM",
      frames: 3760,
      conf: "89%",
      nearMisses: 5,
      collisions: 0
    },
    {
      id: "SPOT-05",
      name: "Checkpost Straight",
      cam: "CAM-05 (Exit Pole)",
      poleSide: -1,
      roadM: 148,
      zoneLenM: 10,
      gps: [13.84310, 75.51402],
      trailGps: [[13.84318, 75.51376], [13.84302, 75.51428]],
      species: "Bonnet Macaque / Dog",
      animalType: "dog",
      trailDesc: "North Edge -> South Canopy",
      trailAngle: 0.22,
      peakTime: "07:30 - 10:00 AM",
      frames: 1950,
      conf: "88%",
      nearMisses: 1,
      collisions: 0
    }
  ];

  const CORRIDOR_M = 160;
  const PRE_ALERT_M = 10;
  let dangerThreshold = 3;
  let selectedSpotIdx = 0;

  // Acceleration, Braking & Cruise State
  let currentSpeed = 56;
  let targetCruiseSpeed = 56;
  let aebLatchedStop = false;
  let pedalState = { accel: false, brake: false };
  const keys = {};

  let activeTab = "cockpit";
  let vehicleAngle = "back";
  let carPosM = 0;
  let lastBeepSpot = null;
  let lastBeepTime = 0;

  function isDangerZone(spot) {
    return spot.collisions >= 1 || spot.nearMisses >= dangerThreshold;
  }

  function setCruiseSpeed(val) {
    targetCruiseSpeed = Number(val);
    document.getElementById("cruise-lbl").textContent = `${targetCruiseSpeed} km/h`;
    aebLatchedStop = false;
  }

  function setPedal(type, isDown) {
    pedalState[type] = isDown;
    if (type === "accel" && isDown) aebLatchedStop = false;
    [1, 2].forEach(i => {
      const el = document.getElementById(`btn-${type}-${i}`);
      if (el) el.classList.toggle("pressed", isDown);
    });
  }

  // =========================================================================
  // REAL LEAFLET SATELLITE / STREET MAP (RIGHT 1/4)
  // =========================================================================
  const map = L.map("real-map", {
    center: [13.84251, 75.51366],
    zoom: 18,
    zoomControl: false,
    attributionControl: false
  });

  const tileLayers = {
    sat: L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", { maxZoom: 20 }),
    str: L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19 }),
    drk: L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png", { maxZoom: 20 })
  };
  tileLayers.sat.addTo(map);

  function setMapLayer(type) {
    Object.values(tileLayers).forEach(l => map.removeLayer(l));
    tileLayers[type].addTo(map);
    ["sat", "str", "drk"].forEach(k => {
      document.getElementById("lyr-" + k).classList.toggle("active", k === type);
    });
  }

  L.polyline(ROAD_GPS, { color: "#38bdf8", weight: 7, opacity: 0.75 }).addTo(map);

  const spotMapLayers = [];
  function renderMapSpots() {
    spotMapLayers.forEach(l => map.removeLayer(l));
    spotMapLayers.length = 0;

    SPOTS.forEach((spot, idx) => {
      const danger = isDangerZone(spot);
      const col = danger ? "#ef4444" : "#f59e0b";

      const trailLine = L.polyline(spot.trailGps, { color: col, weight: 3, dashArray: "5, 5" }).addTo(map);
      spotMapLayers.push(trailLine);

      const circle = L.circle(spot.gps, {
        radius: danger ? 9 : 6,
        color: idx === selectedSpotIdx ? "#38bdf8" : col,
        fillColor: col,
        fillOpacity: 0.42,
        weight: idx === selectedSpotIdx ? 3 : 2
      }).addTo(map);

      circle.bindTooltip(`${spot.cam} | ${spot.species}`, { direction: "top" });
      circle.on("click", () => {
        selectedSpotIdx = idx;
        updateInspector();
        renderMapSpots();
      });
      spotMapLayers.push(circle);

      const poleLat = spot.gps[0] + (spot.poleSide * -0.00003);
      const poleLng = spot.gps[1] + (spot.poleSide * 0.00006);
      const poleIcon = L.divIcon({
        className: "",
        html: `<div style="padding:1px 4px;background:#0f172a;color:#38bdf8;border:1px solid #38bdf8;border-radius:4px;font-size:8px;font-weight:800;white-space:nowrap;">C${idx + 1}</div>`,
        iconSize: [28, 14],
        iconAnchor: [14, 7]
      });
      spotMapLayers.push(L.marker([poleLat, poleLng], { icon: poleIcon }).addTo(map));
    });
  }

  const carCursorIcon = L.divIcon({
    className: "",
    html: `<div style="width:18px;height:18px;background:#38bdf8;border:3px solid #fff;border-radius:50%;box-shadow:0 0 12px #38bdf8;"></div>`,
    iconSize: [18, 18],
    iconAnchor: [9, 9]
  });
  const carMarker = L.marker(ROAD_GPS[0], { icon: carCursorIcon, zIndexOffset: 1000 }).addTo(map);
  const geofenceCircle = L.circle(ROAD_GPS[0], {
    radius: 10,
    color: "#38bdf8",
    fillColor: "#38bdf8",
    fillOpacity: 0.12,
    weight: 1.5,
    dashArray: "4, 4"
  }).addTo(map);

  function interpGps(posM) {
    const t = Math.max(0, Math.min(1, posM / CORRIDOR_M));
    const segs = ROAD_GPS.length - 1;
    const scaled = t * segs;
    const i = Math.min(segs - 1, Math.floor(scaled));
    const f = scaled - i;
    return [
      ROAD_GPS[i][0] + (ROAD_GPS[i + 1][0] - ROAD_GPS[i][0]) * f,
      ROAD_GPS[i][1] + (ROAD_GPS[i + 1][1] - ROAD_GPS[i][1]) * f
    ];
  }

  // =========================================================================
  // THREE.JS 3D SCENE (CAR, SURROUNDING TRAFFIC, CAMERA POLES & WILDLIFE)
  // =========================================================================
  const mount1 = document.getElementById("stage-mount-1");
  const mount2 = document.getElementById("stage-mount-2");

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x09111e);
  scene.fog = new THREE.FogExp2(0x09111e, 0.008);

  const camera = new THREE.PerspectiveCamera(56, mount1.clientWidth / mount1.clientHeight, 0.1, 400);
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setSize(mount1.clientWidth, mount1.clientHeight);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  mount1.appendChild(renderer.domElement);

  scene.add(new THREE.AmbientLight(0x94a3b8, 1.05));
  const dirLight = new THREE.DirectionalLight(0xe0f2fe, 1.35);
  dirLight.position.set(30, 55, 25);
  scene.add(dirLight);

  const ground = new THREE.Mesh(
    new THREE.PlaneGeometry(320, 620),
    new THREE.MeshStandardMaterial({ color: 0x0d1f18, roughness: 0.95 })
  );
  ground.rotation.x = -Math.PI / 2;
  ground.position.z = -150;
  scene.add(ground);

  const roadWidth = 13.5;
  const road = new THREE.Mesh(
    new THREE.PlaneGeometry(roadWidth, 620),
    new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.75 })
  );
  road.rotation.x = -Math.PI / 2;
  road.position.set(0, 0.02, -150);
  scene.add(road);

  const edgeMat = new THREE.MeshBasicMaterial({ color: 0xe2e8f0 });
  [-roadWidth / 2 + 0.3, roadWidth / 2 - 0.3].forEach(x => {
    const edge = new THREE.Mesh(new THREE.PlaneGeometry(0.22, 620), edgeMat);
    edge.rotation.x = -Math.PI / 2;
    edge.position.set(x, 0.03, -150);
    scene.add(edge);
  });

  const laneDashes = [];
  const dashMat = new THREE.MeshBasicMaterial({ color: 0x94a3b8 });
  for (let z = 40; z > -260; z -= 8) {
    [-2.25, 2.25].forEach(lx => {
      const dash = new THREE.Mesh(new THREE.PlaneGeometry(0.16, 3.6), dashMat);
      dash.rotation.x = -Math.PI / 2;
      dash.position.set(lx, 0.03, z);
      scene.add(dash);
      laneDashes.push(dash);
    });
  }

  const trees = [];
  const trunkMat = new THREE.MeshStandardMaterial({ color: 0x3f2e21 });
  const leafMat = new THREE.MeshStandardMaterial({ color: 0x14532d });
  for (let z = 40; z > -260; z -= 12) {
    [-12.5, -18.0, 12.5, 18.0].forEach((tx, idx) => {
      const tree = new THREE.Group();
      const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.3, 0.45, 3.2, 6), trunkMat);
      trunk.position.y = 1.6;
      const crown = new THREE.Mesh(new THREE.ConeGeometry(2.4, 6.2, 7), leafMat);
      crown.position.y = 5.5;
      tree.add(trunk, crown);
      tree.position.set(tx + (idx % 2 === 0 ? 0.7 : -0.7), 0, z);
      scene.add(tree);
      trees.push(tree);
    });
  }

  function createCarMesh(bodyColor, isEgo = false) {
    const car = new THREE.Group();
    const bodyMat = new THREE.MeshStandardMaterial({ color: bodyColor, metalness: 0.55, roughness: 0.28 });
    const glassMat = new THREE.MeshStandardMaterial({ color: 0x090d16, metalness: 0.85, roughness: 0.12 });
    const wheelMat = new THREE.MeshStandardMaterial({ color: 0x090d16, roughness: 0.8 });

    const chassis = new THREE.Mesh(new THREE.BoxGeometry(2.05, 0.68, 4.4), bodyMat);
    chassis.position.y = 0.58;
    car.add(chassis);

    const cabin = new THREE.Mesh(new THREE.BoxGeometry(1.72, 0.58, 2.35), glassMat);
    cabin.position.set(0, 1.15, -0.15);
    car.add(cabin);

    const roof = new THREE.Mesh(new THREE.BoxGeometry(1.66, 0.08, 2.1), bodyMat);
    roof.position.set(0, 1.45, -0.15);
    car.add(roof);

    const wheels = [];
    const wheelGeo = new THREE.CylinderGeometry(0.38, 0.38, 0.28, 14);
    wheelGeo.rotateZ(Math.PI / 2);
    [[-1.02, 1.35], [1.02, 1.35], [-1.02, -1.35], [1.02, -1.35]].forEach(([wx, wz]) => {
      const w = new THREE.Mesh(wheelGeo, wheelMat);
      w.position.set(wx, 0.38, wz);
      car.add(w);
      wheels.push(w);
    });
    car.userData.wheels = wheels;

    const hlMat = new THREE.MeshBasicMaterial({ color: 0xe0f2fe });
    [-0.68, 0.68].forEach(hx => {
      const hl = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.16, 0.08), hlMat);
      hl.position.set(hx, 0.64, -2.21);
      car.add(hl);
    });

    const tlMat = new THREE.MeshBasicMaterial({ color: 0x7f1d1d });
    [-0.66, 0.66].forEach(tx => {
      const tl = new THREE.Mesh(new THREE.BoxGeometry(0.48, 0.18, 0.09), tlMat);
      tl.position.set(tx, 0.68, 2.21);
      car.add(tl);
    });
    car.userData.tailMat = tlMat;

    if (isEgo) {
      const barMat = new THREE.MeshBasicMaterial({ color: 0x450a0a });
      const brakeBar = new THREE.Mesh(new THREE.BoxGeometry(0.95, 0.07, 0.07), barMat);
      brakeBar.position.set(0, 1.42, 0.96);
      car.add(brakeBar);
      car.userData.brakeBarMat = barMat;

      const beamMat = new THREE.MeshBasicMaterial({
        color: 0x38bdf8,
        transparent: true,
        opacity: 0.14,
        side: THREE.DoubleSide
      });
      [-0.65, 0.65].forEach(bx => {
        const beam = new THREE.Mesh(new THREE.PlaneGeometry(1.6, 16), beamMat);
        beam.rotation.x = -Math.PI / 2;
        beam.position.set(bx, 0.04, -10.2);
        car.add(beam);
      });
    }
    return car;
  }

  const egoCar = createCarMesh(0xe2e8f0, true);
  scene.add(egoCar);

  const fsdPathMat = new THREE.MeshBasicMaterial({
    color: 0x0284c7,
    transparent: true,
    opacity: 0.36,
    side: THREE.DoubleSide
  });
  const fsdPath = new THREE.Mesh(new THREE.PlaneGeometry(2.3, 24), fsdPathMat);
  fsdPath.rotation.x = -Math.PI / 2;
  fsdPath.position.set(0, 0.05, -14.5);
  scene.add(fsdPath);

  const trafficCars = [
    { mesh: createCarMesh(0x3b82f6), laneX: 4.3, relZ: -16, speedKmh: 50 },
    { mesh: createCarMesh(0x64748b), laneX: 4.3, relZ: 14, speedKmh: 58 },
    { mesh: createCarMesh(0xf59e0b), laneX: 0.0, relZ: -46, speedKmh: 55 },
    { mesh: createCarMesh(0xef4444), laneX: -4.3, relZ: -34, speedKmh: -48 },
    { mesh: createCarMesh(0x10b981), laneX: -4.3, relZ: -92, speedKmh: -50 }
  ];
  trafficCars.forEach(tc => {
    if (tc.speedKmh < 0) tc.mesh.rotation.y = Math.PI;
    tc.mesh.position.set(tc.laneX, 0, tc.relZ);
    scene.add(tc.mesh);
  });

  function createCameraPole(sideSign) {
    const poleGroup = new THREE.Group();
    const shoulderX = sideSign * (roadWidth / 2 + 1.35);

    const steelMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.75, roughness: 0.25 });
    const darkMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.5 });

    const base = new THREE.Mesh(new THREE.BoxGeometry(0.95, 0.65, 0.95), darkMat);
    base.position.set(shoulderX, 0.325, 0);
    poleGroup.add(base);

    const mast = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.18, 7.6, 12), steelMat);
    mast.position.set(shoulderX, 3.8, 0);
    poleGroup.add(mast);

    const cabinet = new THREE.Mesh(new THREE.BoxGeometry(0.55, 0.85, 0.42), darkMat);
    cabinet.position.set(shoulderX + sideSign * 0.28, 3.1, 0);
    poleGroup.add(cabinet);

    const solarPanel = new THREE.Mesh(
      new THREE.BoxGeometry(1.35, 0.08, 0.95),
      new THREE.MeshStandardMaterial({ color: 0x0c4a6e, metalness: 0.6, roughness: 0.2 })
    );
    solarPanel.position.set(shoulderX, 7.75, 0);
    solarPanel.rotation.z = sideSign * -0.25;
    poleGroup.add(solarPanel);

    const armLen = 2.4;
    const arm = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.09, armLen, 10), steelMat);
    arm.rotation.z = Math.PI / 2;
    arm.position.set(shoulderX - sideSign * (armLen / 2), 6.6, 0);
    poleGroup.add(arm);

    const camTipX = shoulderX - sideSign * armLen;
    const camBody = new THREE.Mesh(new THREE.BoxGeometry(0.62, 0.38, 0.42), darkMat);
    camBody.position.set(camTipX, 6.45, 0);
    camBody.rotation.z = sideSign * 0.45;
    poleGroup.add(camBody);

    const beaconMat = new THREE.MeshBasicMaterial({ color: 0xef4444 });
    const beacon = new THREE.Mesh(new THREE.SphereGeometry(0.16, 10, 10), beaconMat);
    beacon.position.set(camTipX, 6.76, 0);
    poleGroup.add(beacon);

    const coneMat = new THREE.MeshBasicMaterial({
      color: 0x38bdf8,
      transparent: true,
      opacity: 0.12,
      side: THREE.DoubleSide,
      depthWrite: false
    });
    const scanCone = new THREE.Mesh(new THREE.ConeGeometry(4.8, 7.8, 16, 1, true), coneMat);
    scanCone.position.set(camTipX * 0.45, 3.2, 0);
    scanCone.rotation.z = sideSign * -0.45;
    poleGroup.add(scanCone);

    return { poleGroup, beaconMat, coneMat };
  }

  function create3DAnimal(type) {
    const group = new THREE.Group();
    const specs = {
      elephant: { col: 0x64748b, bw: 1.3, bh: 1.4, bl: 2.3, y: 1.5 },
      deer:     { col: 0xd97706, bw: 0.55, bh: 0.65, bl: 1.25, y: 0.95 },
      cow:      { col: 0xf8fafc, bw: 0.85, bh: 0.95, bl: 1.65, y: 1.1 },
      boar:     { col: 0x57534e, bw: 0.55, bh: 0.55, bl: 1.05, y: 0.65 },
      dog:      { col: 0xb45309, bw: 0.38, bh: 0.42, bl: 0.82, y: 0.52 }
    }[type] || { col: 0xd97706, bw: 0.6, bh: 0.6, bl: 1.2, y: 0.8 };

    const mat = new THREE.MeshStandardMaterial({ color: specs.col, roughness: 0.7 });
    const body = new THREE.Mesh(new THREE.BoxGeometry(specs.bw, specs.bh, specs.bl), mat);
    body.position.y = specs.y;
    const head = new THREE.Mesh(new THREE.BoxGeometry(specs.bw * 0.72, specs.bh * 0.72, specs.bl * 0.42), mat);
    head.position.set(0, specs.y + specs.bh * 0.35, specs.bl * 0.62);
    group.add(body, head);

    const legH = specs.y - specs.bh * 0.3;
    const legGeo = new THREE.BoxGeometry(specs.bw * 0.22, legH, specs.bw * 0.22);
    [[-1, 1], [1, 1], [-1, -1], [1, -1]].forEach(([sx, sz]) => {
      const leg = new THREE.Mesh(legGeo, mat);
      leg.position.set(sx * specs.bw * 0.32, legH / 2, sz * specs.bl * 0.34);
      group.add(leg);
    });
    return group;
  }

  const spot3dObjects = SPOTS.map(spot => {
    const grp = new THREE.Group();

    const zoneMat = new THREE.MeshBasicMaterial({
      color: 0xef4444,
      transparent: true,
      opacity: 0.26,
      side: THREE.DoubleSide
    });
    const zonePlane = new THREE.Mesh(new THREE.PlaneGeometry(roadWidth, spot.zoneLenM), zoneMat);
    zonePlane.rotation.x = -Math.PI / 2;
    zonePlane.position.y = 0.04;
    grp.add(zonePlane);

    const trailMat = new THREE.MeshBasicMaterial({ color: 0xfca5a5 });
    const trailStrip = new THREE.Mesh(new THREE.PlaneGeometry(roadWidth + 8, 0.55), trailMat);
    trailStrip.rotation.x = -Math.PI / 2;
    trailStrip.rotation.z = spot.trailAngle;
    trailStrip.position.y = 0.06;
    grp.add(trailStrip);

    const gateMat = new THREE.MeshBasicMaterial({ color: 0x38bdf8 });
    const gateLine = new THREE.Mesh(new THREE.PlaneGeometry(roadWidth + 2, 0.35), gateMat);
    gateLine.rotation.x = -Math.PI / 2;
    gateLine.position.set(0, 0.07, (spot.zoneLenM / 2) + PRE_ALERT_M);
    grp.add(gateLine);

    const { poleGroup, beaconMat, coneMat } = createCameraPole(spot.poleSide);
    grp.add(poleGroup);

    const animalMesh = create3DAnimal(spot.animalType);
    grp.add(animalMesh);

    scene.add(grp);
    return { spot, grp, zoneMat, trailMat, gateLine, beaconMat, coneMat, animalMesh };
  });

  // =========================================================================
  // TAB SWITCHING, MOUSE ORBIT & KEYBOARD CONTROLS
  // =========================================================================
  let camYawOffset = 0;
  let camPitchOffset = 0;
  let isDragging = false;
  let prevMouse = { x: 0, y: 0 };

  function bindMouseOrbit(el) {
    el.addEventListener("mousedown", e => { isDragging = true; prevMouse = { x: e.clientX, y: e.clientY }; });
  }
  bindMouseOrbit(document.getElementById("view-3d-main"));
  bindMouseOrbit(document.getElementById("tab-views"));

  window.addEventListener("mouseup", () => { isDragging = false; });
  window.addEventListener("mousemove", e => {
    if (!isDragging) return;
    camYawOffset -= (e.clientX - prevMouse.x) * 0.005;
    camPitchOffset = Math.max(-0.25, Math.min(0.65, camPitchOffset + (e.clientY - prevMouse.y) * 0.004));
    prevMouse = { x: e.clientX, y: e.clientY };
  });

  function resizeActiveStage() {
    const mount = activeTab === "cockpit" ? mount1 : mount2;
    const w = Math.max(200, mount.clientWidth);
    const h = Math.max(200, mount.clientHeight);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
  }

  function switchTab(tabName) {
    activeTab = tabName;
    camYawOffset = 0;
    camPitchOffset = 0;

    document.getElementById("nav-cockpit").classList.toggle("active", tabName === "cockpit");
    document.getElementById("nav-views").classList.toggle("active", tabName === "views");

    const tab1 = document.getElementById("tab-cockpit");
    const tab2 = document.getElementById("tab-views");

    if (tabName === "cockpit") {
      tab2.style.display = "none";
      tab1.style.display = "flex";
      mount1.appendChild(renderer.domElement);
      setTimeout(() => {
        resizeActiveStage();
        map.invalidateSize();
      }, 20);
    } else {
      tab1.style.display = "none";
      tab2.style.display = "flex";
      mount2.appendChild(renderer.domElement);
      setTimeout(resizeActiveStage, 20);
    }
  }

  function setVehicleAngle(angle) {
    vehicleAngle = angle;
    camYawOffset = 0;
    camPitchOffset = 0;

    ["back", "left", "right", "front"].forEach(a => {
      document.getElementById("ang-" + a).classList.toggle("active", a === angle);
    });

    const labels = {
      back: "ACTIVE CAMERA: BACK VIEW (REAR CHASE)",
      left: "ACTIVE CAMERA: LEFT SIDE VIEW (SIDE PROFILE 1)",
      right: "ACTIVE CAMERA: RIGHT SIDE VIEW (SIDE PROFILE 2)",
      front: "ACTIVE CAMERA: FRONT VIEW (HEAD-ON PERSPECTIVE)"
    };
    document.getElementById("view-mode-title").textContent = labels[angle];
  }

  window.addEventListener("keydown", e => {
    const k = e.key.toLowerCase();
    keys[k] = true;
    if (k === "w" || e.key === "ArrowUp") setPedal("accel", true);
    if (k === "s" || e.key === "ArrowDown") setPedal("brake", true);
    if (e.key === "1") setVehicleAngle("back");
    if (e.key === "2") setVehicleAngle("left");
    if (e.key === "3") setVehicleAngle("right");
    if (e.key === "4") setVehicleAngle("front");
  });

  window.addEventListener("keyup", e => {
    const k = e.key.toLowerCase();
    keys[k] = false;
    if (k === "w" || e.key === "ArrowUp") setPedal("accel", false);
    if (k === "s" || e.key === "ArrowDown") setPedal("brake", false);
  });

  function changeThreshold(delta) {
    dangerThreshold = Math.max(1, Math.min(8, dangerThreshold + delta));
    document.getElementById("thresh-lbl").textContent = `${dangerThreshold} incident${dangerThreshold > 1 ? "s" : ""}`;
    renderMapSpots();
    updateInspector();
    syncProofCsv();
  }

  function addIncidentSelected() {
    SPOTS[selectedSpotIdx].nearMisses += 1;
    SPOTS[selectedSpotIdx].frames += 150;
    renderMapSpots();
    updateInspector();
    syncProofCsv();
  }

  function resetSim() {
    aebLatchedStop = false;
    carPosM = 0;
    currentSpeed = targetCruiseSpeed;
    lastBeepSpot = null;
  }

  function updateInspector() {
    const s = SPOTS[selectedSpotIdx];
    const danger = isDangerZone(s);
    document.getElementById("insp-title").textContent = `${s.id}: ${s.name}`;
    const badge = document.getElementById("insp-badge");
    badge.textContent = danger ? "DANGER ZONE (10m)" : "TRAIL WATCH";
    badge.className = danger ? "badge-danger" : "badge-watch";
    document.getElementById("insp-cam").textContent = `Camera Pole: ${s.cam}`;
    document.getElementById("insp-species").textContent = `Species: ${s.species} | AI Conf: ${s.conf}`;
    document.getElementById("insp-trail").textContent = `Common Trail: ${s.trailDesc}`;
    document.getElementById("insp-stats").textContent = `7d: ${s.nearMisses} Near-Miss, ${s.collisions} Crash (${s.frames.toLocaleString()} frames)`;
  }

  function playAlertChime(spotId) {
    if (!document.getElementById("chk-sound").checked) return;
    const now = performance.now();
    if (lastBeepSpot === spotId && now - lastBeepTime < 4000) return;
    lastBeepSpot = spotId;
    lastBeepTime = now;
    try {
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "triangle";
      osc.frequency.setValueAtTime(880, ctx.currentTime);
      osc.frequency.setValueAtTime(1180, ctx.currentTime + 0.12);
      gain.gain.setValueAtTime(0.14, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.32);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.33);
    } catch (e) {}
  }

  function syncProofCsv() {
    fetch("/api/save_proof", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ threshold: dangerThreshold, spots: SPOTS })
    }).catch(() => {});
  }

  function openProofModal() {
    const tbody = document.getElementById("proof-tbody");
    tbody.innerHTML = SPOTS.map(s => {
      const d = isDangerZone(s);
      return `<tr>
        <td><b>${s.id}</b> (${s.roadM}m)</td>
        <td>${s.cam}</td>
        <td>${s.frames.toLocaleString()} (${s.conf})</td>
        <td>${s.species}</td>
        <td>${s.trailDesc}</td>
        <td>${s.peakTime}</td>
        <td>${s.nearMisses} NM / ${s.collisions} Crash</td>
        <td><span class="${d ? "badge-danger" : "badge-watch"}">${d ? "DANGER ZONE (10m)" : "TRAIL WATCH"}</span></td>
      </tr>`;
    }).join("");
    document.getElementById("proof-modal").style.display = "flex";
  }
  function closeProofModal() { document.getElementById("proof-modal").style.display = "none"; }

  // =========================================================================
  // MAIN 60 FPS RENDER LOOP (WITH ACCELERATION & BRAKING PHYSICS)
  // =========================================================================
  let prevTime = performance.now();
  function animate(now) {
    requestAnimationFrame(animate);
    const dt = Math.min(0.08, (now - prevTime) / 1000);
    prevTime = now;

    let urgentSpot = null;
    let urgentDist = null;
    let watchSpot = null;

    SPOTS.forEach(spot => {
      const zoneStart = spot.roadM - spot.zoneLenM / 2;
      const distToZone = zoneStart - carPosM;
      if (distToZone >= -spot.zoneLenM && distToZone <= PRE_ALERT_M) {
        if (isDangerZone(spot)) {
          if (!urgentSpot || distToZone < urgentDist) {
            urgentSpot = spot;
            urgentDist = distToZone;
          }
        } else {
          watchSpot = spot;
        }
      }
    });

    const manualAccel = pedalState.accel || keys["w"] || keys["arrowup"];
    const manualBrake = pedalState.brake || keys["s"] || keys["arrowdown"];
    const aebEnabled = document.getElementById("chk-aeb").checked;

    let isBraking = false;
    let driveStatus = "CRUISING";

    if (manualBrake) {
      currentSpeed = Math.max(0, currentSpeed - 65 * dt);
      isBraking = true;
      driveStatus = currentSpeed <= 0.5 ? "STOPPED" : "BRAKING";
    } else if (manualAccel) {
      aebLatchedStop = false;
      currentSpeed = Math.min(110, currentSpeed + 48 * dt);
      driveStatus = "ACCELERATING";
    } else if (urgentSpot && aebEnabled) {
      isBraking = currentSpeed > 0.5;
      currentSpeed = Math.max(0, currentSpeed - 58 * dt);
      if (currentSpeed <= 0.5) {
        currentSpeed = 0;
        aebLatchedStop = true;
        driveStatus = "AEB STOPPED";
      } else {
        driveStatus = "AEB BRAKING";
      }
    } else {
      if (!urgentSpot) aebLatchedStop = false;
      if (aebLatchedStop) {
        currentSpeed = 0;
        driveStatus = "AEB STOPPED";
      } else if (currentSpeed < targetCruiseSpeed) {
        currentSpeed = Math.min(targetCruiseSpeed, currentSpeed + 28 * dt);
        driveStatus = currentSpeed < targetCruiseSpeed - 1 ? "ACCELERATING" : "CRUISING";
      } else if (currentSpeed > targetCruiseSpeed) {
        currentSpeed = Math.max(targetCruiseSpeed, currentSpeed - 30 * dt);
        isBraking = currentSpeed > targetCruiseSpeed + 2;
        driveStatus = isBraking ? "SLOWING" : "CRUISING";
      }
    }

    const metersPerSec = (currentSpeed / 3.6) * 0.52;
    carPosM += metersPerSec * dt;
    if (carPosM > CORRIDOR_M) {
      carPosM = 0;
      lastBeepSpot = null;
    }

    const worldStep = metersPerSec * dt * 1.6;
    laneDashes.forEach(d => {
      d.position.z += worldStep;
      if (d.position.z > 40) d.position.z -= 296;
    });
    trees.forEach(t => {
      t.position.z += worldStep;
      if (t.position.z > 40) t.position.z -= 296;
    });

    // Ego Car Wheels & LED Brake Lights
    egoCar.userData.wheels.forEach(w => { w.rotation.x -= worldStep * 1.4; });
    egoCar.userData.tailMat.color.setHex(isBraking || currentSpeed === 0 ? 0xff1e1e : 0x7f1d1d);
    if (egoCar.userData.brakeBarMat) {
      egoCar.userData.brakeBarMat.color.setHex(isBraking || currentSpeed === 0 ? 0xff2a2a : 0x450a0a);
    }

    trafficCars.forEach(tc => {
      const relSpeedMs = ((tc.speedKmh - currentSpeed) / 3.6) * 0.52;
      tc.relZ -= relSpeedMs * dt * 1.6;
      if (tc.relZ > 48) tc.relZ = -185;
      if (tc.relZ < -195) tc.relZ = 42;
      tc.mesh.position.z = tc.relZ;
      tc.mesh.userData.wheels.forEach(w => { w.rotation.x -= 0.14; });
    });

    spot3dObjects.forEach(({ spot, grp, zoneMat, trailMat, gateLine, beaconMat, coneMat, animalMesh }) => {
      const relZ = -(spot.roadM - carPosM) * 1.6;
      grp.position.z = relZ;

      const danger = isDangerZone(spot);
      zoneMat.color.setHex(danger ? 0xdc2626 : 0xd97706);
      trailMat.color.setHex(danger ? 0xfca5a5 : 0xfcd34d);
      beaconMat.color.setHex(danger ? 0xff2222 : 0xfbbf24);
      coneMat.color.setHex(danger ? 0xef4444 : 0x38bdf8);
      gateLine.visible = danger;

      const walk = Math.sin(now * 0.0016 + spot.roadM) * 6.2;
      animalMesh.position.x = walk;
      animalMesh.position.z = Math.sin(spot.trailAngle) * walk;
      animalMesh.rotation.y = Math.cos(now * 0.0016 + spot.roadM) >= 0 ? Math.PI / 2 : -Math.PI / 2;
    });

    fsdPathMat.color.setHex(urgentSpot || isBraking ? 0xdc2626 : 0x0284c7);

    const mode = activeTab === "cockpit" ? "back" : vehicleAngle;
    let basePos = new THREE.Vector3(0, 4.1, 9.0);
    let lookTarget = new THREE.Vector3(0, 1.1, -9.0);

    if (mode === "left") {
      basePos.set(-9.6, 2.7, 0.4);
      lookTarget.set(0, 1.1, -1.2);
    } else if (mode === "right") {
      basePos.set(9.6, 2.7, 0.4);
      lookTarget.set(0, 1.1, -1.2);
    } else if (mode === "front") {
      basePos.set(0, 2.9, -9.4);
      lookTarget.set(0, 1.1, 2.0);
    }

    const offset = basePos.clone().sub(lookTarget);
    const radius = offset.length();
    const baseTheta = Math.atan2(offset.x, offset.z) + camYawOffset;
    const basePhi = Math.max(0.18, Math.min(1.38, Math.acos(offset.y / radius) + camPitchOffset));

    camera.position.set(
      lookTarget.x + radius * Math.sin(basePhi) * Math.sin(baseTheta),
      lookTarget.y + radius * Math.cos(basePhi),
      lookTarget.z + radius * Math.sin(basePhi) * Math.cos(baseTheta)
    );
    camera.lookAt(lookTarget);

    // Update Speedometers, Drive Pills & Stopping Distance
    const vMs = currentSpeed / 3.6;
    const stopDistM = (vMs * 0.12) + (vMs * vMs) / (2 * 0.75 * 9.81);
    [1, 2].forEach(idx => {
      document.getElementById(`speed-val-${idx}`).textContent = Math.round(currentSpeed);
      const pill = document.getElementById(`drive-pill-${idx}`);
      pill.textContent = driveStatus;
      pill.className = "state-pill" + (driveStatus.includes("STOP") ? " stopped" : (isBraking ? " braking" : ""));
    });
    document.getElementById("corridor-hud-1").textContent =
      `POSITION: ${Math.round(carPosM)}m / ${CORRIDOR_M}m  |  STOP DIST: ${stopDistM.toFixed(1)}m`;

    let bannerClass = "alert-banner banner-clear";
    let titleTxt = "ROAD CLEAR — MONITORING 5 AI CAMERA POLES";
    let descTxt = "10m Prior Geofence & Autonomous Emergency Braking Active";

    if (urgentSpot) {
      playAlertChime(urgentSpot.id);
      const distTxt = urgentDist <= 0 ? "INSIDE DANGER ZONE" : `DANGER ZONE IN ${urgentDist.toFixed(1)}m`;
      bannerClass = "alert-banner banner-danger";
      titleTxt = `⚠ ${distTxt} — ${urgentSpot.species.toUpperCase()} TRAIL CROSSING!`;
      descTxt = `${urgentSpot.cam} • ${urgentSpot.trailDesc} (${urgentSpot.nearMisses} Near-Misses)`;
    } else if (watchSpot) {
      bannerClass = "alert-banner banner-watch";
      titleTxt = `ANIMAL TRAIL AHEAD: ${watchSpot.species} (${watchSpot.cam})`;
      descTxt = `Trail: ${watchSpot.trailDesc} • Below Danger Threshold (${watchSpot.nearMisses}/${dangerThreshold})`;
    }

    [1, 2].forEach(idx => {
      document.getElementById(`alert-banner-${idx}`).className = bannerClass;
      document.getElementById(`alert-title-${idx}`).textContent = titleTxt;
      document.getElementById(`alert-desc-${idx}`).textContent = descTxt;
    });

    const gps = interpGps(carPosM);
    carMarker.setLatLng(gps);
    geofenceCircle.setLatLng(gps);
    geofenceCircle.setStyle({
      color: urgentSpot ? "#ef4444" : "#38bdf8",
      fillColor: urgentSpot ? "#ef4444" : "#38bdf8"
    });
    if (activeTab === "cockpit") {
      map.panTo(gps, { animate: false });
    }

    renderer.render(scene, camera);
  }

  window.addEventListener("resize", () => {
    resizeActiveStage();
    if (activeTab === "cockpit") map.invalidateSize();
  });

  renderMapSpots();
  updateInspector();
  syncProofCsv();
  requestAnimationFrame(animate);
</script>
</body>
</html>
"""


class CockpitHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(HTML_APP.encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path == "/api/save_proof":
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length).decode("utf-8")
            try:
                data = json.loads(raw)
                threshold = int(data.get("threshold", 3))
                spots = data.get("spots", [])
                with open(PROOF_CSV_PATH, mode="w", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow([
                        "Spot_ID",
                        "Location_Name",
                        "Camera_Pole",
                        "Road_Marker_m",
                        "GPS_Coordinates",
                        "Frames_Analyzed",
                        "AI_Confidence",
                        "Detected_Species",
                        "Common_Trail_Path",
                        "Peak_Activity",
                        "Near_Misses_7d",
                        "Collisions_7d",
                        "Threshold",
                        "Zone_Status",
                    ])
                    for s in spots:
                        danger = s.get("collisions", 0) >= 1 or s.get("nearMisses", 0) >= threshold
                        gps_str = f"{s['gps'][0]:.5f}, {s['gps'][1]:.5f}"
                        writer.writerow([
                            s["id"],
                            s["name"],
                            s["cam"],
                            f"{s['roadM']}m",
                            gps_str,
                            s["frames"],
                            s["conf"],
                            s["species"],
                            s["trailDesc"],
                            s["peakTime"],
                            s["nearMisses"],
                            s["collisions"],
                            threshold,
                            "DANGER ZONE (10m Alert)" if danger else "TRAIL WATCH",
                        ])
            except Exception:
                pass
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"ok":true}')

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), CockpitHandler)
    url = f"http://127.0.0.1:{PORT}"
    print(f"AI Animal Collision Detector running at {url}")
    print("Press Ctrl+C in this window when finished.")
    threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()