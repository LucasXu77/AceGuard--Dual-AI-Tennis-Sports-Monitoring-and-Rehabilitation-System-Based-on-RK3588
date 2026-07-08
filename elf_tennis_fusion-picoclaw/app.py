#!/usr/bin/env python3
# app.py — ELF Tennis Fusion Backend
# Unified Flask server: IMU + Vision + LLM Coach
# Port 5001

import sys, os, json, uuid, threading, time, csv, io
from pathlib import Path

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Add project root and subpackages to path
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.join(BASE_DIR, 'imu'))
sys.path.insert(0, os.path.join(BASE_DIR, 'vision'))

from flask import Flask, request, jsonify, send_from_directory, Response

app = Flask(__name__,
            template_folder="web",
            static_folder="web")
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024 * 1024

UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
OUTPUT_DIR = os.path.join(BASE_DIR, "outputs")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ── Config ────────────────────────────────────────
CONFIG = {}
config_path = os.path.join(BASE_DIR, "config.json")
if os.path.exists(config_path):
    with open(config_path, encoding='utf-8-sig') as f: CONFIG = json.load(f)

# ── MQTT Cloud Upload ──────────────────────────────────────────────────────────
MQTT_ENABLED = os.environ.get("MQTT_ENABLED", CONFIG.get("mqtt_enabled", True))
MQTT_BROKER = os.environ.get("MQTT_BROKER", CONFIG.get("mqtt_broker", "localhost"))
MQTT_PORT = int(os.environ.get("MQTT_PORT", CONFIG.get("mqtt_port", 1883)))
MQTT_TOPIC_DATA = "aceguard/training/data"
MQTT_TOPIC_EVENTS = "aceguard/training/events"
MQTT_TOPIC_RESULTS = "aceguard/analysis/results"
mqtt_client = None
if MQTT_ENABLED:
    try:
        import paho.mqtt.client as mqtt_mod
        mqtt_client = mqtt_mod.Client(client_id="aceguard_rk3588")
        mqtt_client.connect_async(MQTT_BROKER, MQTT_PORT, 60)
        mqtt_client.loop_start()
        print(f"[MQTT] Connected to {MQTT_BROKER}:{MQTT_PORT}")
    except ImportError:
        print("[MQTT] paho-mqtt not installed, cloud upload disabled")
        MQTT_ENABLED = False
    except Exception as e:
        print(f"[MQTT] Connection failed: {e}")
        MQTT_ENABLED = False

def mqtt_publish(topic, payload):
    """Publish message to MQTT broker if enabled."""
    if MQTT_ENABLED and mqtt_client:
        try:
            import json as _json
            mqtt_client.publish(topic, _json.dumps(payload, ensure_ascii=False), qos=1)
        except Exception:
            pass

def mqtt_publish_event(event_data):
    """Publish IMU stroke event to cloud."""
    payload = {
        "timestamp": time.time(),
        "device": "aceguard_rk3588",
        "event": event_data
    }
    mqtt_publish(MQTT_TOPIC_EVENTS, payload)

def mqtt_publish_results(task_id, results):
    """Publish analysis results to cloud."""
    payload = {
        "timestamp": time.time(),
        "device": "aceguard_rk3588",
        "task_id": task_id,
        "results": results
    }
    mqtt_publish(MQTT_TOPIC_RESULTS, payload)

# ── IMU state ─────────────────────────────────────
imu_state = {"running": False, "receiver": None, "classifier": None,
             "scorer": None, "session": None, "events": [],
             "latest_elbow": None, "latest_wrist": None,
             "frames_since_start": 0, "start_time": 0}

# ── LLM Config ────────────────────────────────────
LLM_BACKEND = os.environ.get("LLM_BACKEND", CONFIG.get("llm_backend", "auto"))
LOCAL_LLM_URL = os.environ.get("LOCAL_LLM_URL", CONFIG.get("rkllm_server_url", "http://127.0.0.1:8080/rkllm_chat"))
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")

# ── Routes: Web UI ────────────────────────────────
@app.route("/")
def index():
    return send_from_directory(os.path.join(BASE_DIR, "web"), "index.html")

@app.route("/web/<path:filename>")
def serve_web(filename):
    return send_from_directory(os.path.join(BASE_DIR, "web"), filename)

# ── Routes: IMU ───────────────────────────────────
@app.route("/api/imu/status")
def imu_status():
    return jsonify({
        "running": imu_state["running"],
        "frames": imu_state["frames_since_start"],
        "elapsed": round(time.time() - imu_state["start_time"], 1) if imu_state["start_time"] else 0,
        "elbow": imu_state["latest_elbow"],
        "wrist": imu_state["latest_wrist"],
        "events": len(imu_state["events"]),
    })

@app.route("/api/imu/start", methods=["POST"])
def imu_start():
    if imu_state["running"]:
        return jsonify({"error": "IMU already running"}), 400

    try:
        from imu.ble_receiver import WitMotionBLEReceiver
        from imu.classifier import StrokeClassifier, StrokeType
        from imu.scorer import ReferenceScorer, SessionSummary
        from imu.timing_align import DualSensorAligner
        from imu.sg_filter import SGMultiChannel
        from imu.imu_pipeline import MadgwickAHRS
        from imu.wit_protocol import IMUFrame
    except ImportError as e:
        return jsonify({"error": f"Import error: {e}"}), 500

    elite = request.json.get("elite", False) if request.is_json else False

    receiver = WitMotionBLEReceiver()
    if not receiver.start():
        return jsonify({"error": "BLE not available"}), 500

    time.sleep(8.0)  # Wait for BLE scan (5s) + connect + first frames

    # Retry loop: wait for first parsed frames (up to 10s)
    online = []
    for _ in range(20):
        ps = receiver.parser_stats
        online = [sid for sid in [1, 2] if sid in ps and ps[sid].get("parsed", 0) > 0]
        if online:
            break
        time.sleep(0.5)
    if not online:
        receiver.stop()
        return jsonify({"error": "No sensors found. Check: powered ON? Blue LED?"}), 500

    single_sensor = len(online) <= 1

    imu_state["running"] = True
    imu_state["receiver"] = receiver
    imu_state["classifier"] = StrokeClassifier(sample_rate=100)
    imu_state["scorer"] = ReferenceScorer(use_elite=elite)
    imu_state["session"] = SessionSummary()
    imu_state["events"] = []
    imu_state["frames_since_start"] = 0
    imu_state["start_time"] = time.time()
    imu_state["single_sensor"] = single_sensor
    imu_state["online_sensors"] = online

    # Start processing thread
    t = threading.Thread(target=_imu_loop, daemon=True)
    t.start()

    return jsonify({
        "status": "started",
        "sensors": online,
        "single_sensor": single_sensor,
        "elite": elite,
    })

@app.route("/api/imu/stop", methods=["POST"])
def imu_stop():
    if not imu_state["running"]:
        return jsonify({"error": "IMU not running"}), 400

    imu_state["running"] = False
    if imu_state["receiver"]:
        imu_state["receiver"].stop()

    # Final scoring
    if imu_state["classifier"]:
        events = imu_state["classifier"].get_events()
        for ev in events:
            ss = imu_state["scorer"].score_stroke(ev)
            imu_state["session"].add(ss)

    summary = {}
    if imu_state["session"] and imu_state["session"].scores:
        summary = imu_state["session"].summary()

    return jsonify({
        "status": "stopped",
        "total_strokes": summary.get("total_strokes", 0),
        "overall_avg": summary.get("overall_avg", 0),
        "by_type": summary.get("by_type", {}),
    })

@app.route("/api/imu/events")
def imu_events():
    events = list(imu_state["events"])
    imu_state["events"] = []
    return jsonify({"events": events})

@app.route("/api/imu/process_csv", methods=["POST"])
def imu_process_csv():
    if "file" not in request.files:
        return jsonify({"error": "No file"}), 400
    file = request.files["file"]
    if not file.filename:
        return jsonify({"error": "No filename"}), 400

    temp_path = os.path.join(UPLOAD_DIR, f"imu_{uuid.uuid4().hex[:8]}.csv")
    file.save(temp_path)

    try:
        from imu.process_session import load_csv, process, write_output_csv
        elite = request.form.get("elite", "false").lower() == "true"
        frames = load_csv(temp_path)
        scored, frame_types, frame_scores, summary = process(frames, elite=elite)

        # Write output
        task_id = uuid.uuid4().hex[:12]
        out_dir = os.path.join(OUTPUT_DIR, task_id)
        os.makedirs(out_dir, exist_ok=True)
        out_csv = os.path.join(out_dir, "processed.csv")
        out_json = os.path.join(out_dir, "summary.json")
        write_output_csv(temp_path, out_csv, frames, frame_types, frame_scores)
        with open(out_json, "w") as f:
            json.dump(summary, f, indent=2)

        return jsonify({
            "task_id": task_id,
            "summary": summary,
            "csv_url": f"/outputs/{task_id}/processed.csv",
            "json_url": f"/outputs/{task_id}/summary.json",
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ── Routes: Vision ────────────────────────────────
@app.route("/api/vision/analyze", methods=["POST"])
def vision_analyze():
    sport = request.form.get("sport", "tennis").lower()
    if "video" not in request.files:
        return jsonify({"error": "No video"}), 400

    file = request.files["video"]
    task_id = uuid.uuid4().hex[:12]
    ext = os.path.splitext(file.filename)[1] or ".mp4"
    video_path = os.path.join(UPLOAD_DIR, f"{task_id}{ext}")
    file.save(video_path)

    out_dir = os.path.join(OUTPUT_DIR, task_id)
    os.makedirs(out_dir, exist_ok=True)

    try:
        if sport == "tennis":
            from vision.analyzers.tennis_module import TennisAnalysisModule
            analyzer = TennisAnalysisModule()
            results = analyzer.analyze(video_path, out_dir)
        else:
            return jsonify({"error": f"Sport {sport} not supported yet"}), 400

        return jsonify({
            "task_id": task_id,
            "status": "complete",
            "results": results,
            "video_url": f"/outputs/{task_id}/annotated_tennis.mp4",
            "summary_url": f"/outputs/{task_id}/tennis_analysis_summary.png",
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/vision/camera_status")
def camera_status():
    dev = CONFIG.get("camera", "/dev/video11")
    exists = os.path.exists(dev)
    return jsonify({"device": dev, "available": exists})

# ── Routes: Fusion ─────────────────────────────────
@app.route("/api/fusion/report")
def fusion_report():
    """Generate combined IMU+Vision session report"""
    return jsonify({
        "imu": {
            "running": imu_state["running"],
            "frames": imu_state["frames_since_start"],
            "events": len(imu_state["events"]),
        },
        "vision": {"status": "idle"},
        "fusion_available": imu_state["running"],
    })

# ── Routes: Chat ───────────────────────────────────
@app.route("/api/chat", methods=["POST"])
def chat():
    body = request.get_json(force=True, silent=True) or {}
    messages = body.get("messages", [])

    # Truncate long system prompts to fit RKLLM 508-token context
    MAX_PROMPT_CHARS = 1500  # ~400 tokens for Chinese, leaves room for response
    truncated = []
    total = 0
    for m in messages:
        content = m.get("content", "")
        if total + len(content) > MAX_PROMPT_CHARS:
            remaining = MAX_PROMPT_CHARS - total
            if remaining > 50:
                truncated.append({**m, "content": content[:remaining] + "?"})
            break
        truncated.append(m)
        total += len(content)
    if truncated:
        messages = truncated

    if LLM_BACKEND in ("local", "auto"):
        try:
            import urllib.request as ur
            payload = json.dumps({"messages": messages, "max_tokens": 200, "temperature": 0.7}).encode()
            req = ur.Request(LOCAL_LLM_URL, data=payload, headers={"Content-Type": "application/json"}, method="POST")
            with ur.urlopen(req, timeout=60) as r:
                result = json.loads(r.read())
            answer = result["choices"][-1]["message"]["content"].strip()
            return jsonify({"answer": answer, "backend": "local"})
        except Exception as e:
            if LLM_BACKEND == "local":
                return jsonify({
                "error": f"Local LLM unavailable: {e}",
                "hint": "Make sure the RKLLM server is running on port 8080 (python3 rkllm_server/flask_server.py). Or set LLM_BACKEND=groq and GROQ_API_KEY.",
                "rkllm_url": LOCAL_LLM_URL
            }), 503

    if GROQ_API_KEY:
        try:
            import urllib.request as ur
            payload = json.dumps({"model": "llama-3.1-8b-instant", "messages": messages, "max_tokens": 200, "temperature": 0.7}).encode()
            req = ur.Request("https://api.groq.com/openai/v1/chat/completions", data=payload,
                             headers={"Content-Type": "application/json", "Authorization": f"Bearer {GROQ_API_KEY}"}, method="POST")
            with ur.urlopen(req, timeout=30) as r:
                result = json.loads(r.read())
            return jsonify({"answer": result["choices"][0]["message"]["content"].strip(), "backend": "groq"})
        except Exception as e:
            return jsonify({"error": str(e)}), 502

    return jsonify({
        "error": "No LLM backend available.",
        "hint": "Start the RKLLM server on :8080 (python3 rkllm_server/flask_server.py) or set GROQ_API_KEY env var for cloud fallback.",
        "rkllm_url": LOCAL_LLM_URL
    }), 503


@app.route("/api/analyze", methods=["POST"])
def analyze_compat():
    """Compatibility endpoint for sports_ai client ? runs analysis in background."""
    sport = request.form.get("sport", "tennis").lower()
    if sport not in ("tennis", "bowling", "batting"):
        return jsonify({"error": f"Unknown sport: {sport}"}), 400
    if "video" not in request.files:
        return jsonify({"error": "No video file"}), 400

    file = request.files["video"]
    task_id = uuid.uuid4().hex[:12]
    ext = os.path.splitext(file.filename)[1] or ".mp4"
    video_path = os.path.join(UPLOAD_DIR, f"{task_id}{ext}")
    file.save(video_path)

    out_dir = os.path.join(OUTPUT_DIR, task_id)
    os.makedirs(out_dir, exist_ok=True)

    # Set initial processing state immediately
    imu_state["_last_analysis"] = {"task_id": task_id, "status": "processing", "progress": 0}

    def run():
        try:
            if sport == "tennis":
                from vision.analyzers.tennis_module import TennisBiomechanicsAnalyzer
                analyzer = TennisBiomechanicsAnalyzer()
                results = analyzer.analyze_video(video_path, out_dir)
            elif sport == "bowling":
                from vision.analyzers.bowling_module import BowlingAnalysisModule
                analyzer = BowlingAnalysisModule()
                results = analyzer.analyze(video_path, out_dir)
            elif sport == "batting":
                from vision.analyzers.batting_module import BattingAnalysisModule
                analyzer = BattingAnalysisModule()
                results = analyzer.analyze(video_path, out_dir)
            else:
                imu_state["_last_analysis"] = {"task_id": task_id, "error": f"Unknown sport: {sport}", "status": "error"}
                return
            imu_state["_last_analysis"] = {"task_id": task_id, "results": results, "status": "complete"}
            mqtt_publish_results(task_id, results)
        except Exception as e:
            import traceback
            traceback.print_exc()
            imu_state["_last_analysis"] = {"task_id": task_id, "error": str(e), "status": "error"}

    t = threading.Thread(target=run, daemon=True)
    t.start()

    return jsonify({"task_id": task_id, "status": "processing"})

@app.route("/api/status/<task_id>")
def get_status(task_id):
    """Poll analysis status (compat with sports_ai client)."""
    last = imu_state.get("_last_analysis", {})
    if last.get("task_id") != task_id:
        return jsonify({"status": "processing", "progress": 0})
    if last.get("status") == "complete":
        return jsonify({"status": "complete", "progress": 100})
    if last.get("status") == "error":
        return jsonify({"status": "error", "error": last.get("error")})
    return jsonify({"status": "processing", "progress": 50})

@app.route("/api/results/<task_id>")
def get_results(task_id):
    """Poll analysis results (compat with original sports_ai)."""
    last = imu_state.get("_last_analysis", {})
    if last.get("task_id") != task_id:
        return jsonify({"status": "not_found"}), 404
    if last.get("status") == "complete":
        return jsonify(last["results"])
    if last.get("status") == "error":
        return jsonify({"error": last.get("error")}), 500
    return jsonify({"status": "processing"})

@app.route("/api/config")
def api_config():
    return jsonify({
        "imu_available": True,
        "camera_device": CONFIG.get("camera", "/dev/video11"),
        "camera_exists": os.path.exists(CONFIG.get("camera", "/dev/video11")),
        "llm_backend": LLM_BACKEND,
    })

# ── Static files ───────────────────────────────────
@app.route("/outputs/<path:filename>")
def serve_output(filename):
    return send_from_directory(OUTPUT_DIR, filename)
# ── IMU background loop ────────────────────────────────────────────────────────
def _imu_loop():
    from imu.wit_protocol import IMUFrame
    from imu.timing_align import DualSensorAligner
    from imu.sg_filter import SGMultiChannel
    from imu.imu_pipeline import MadgwickAHRS

    receiver = imu_state["receiver"]
    classifier = imu_state["classifier"]
    scorer = imu_state["scorer"]
    single = imu_state.get("single_sensor", True)

    # Dual-path SG+AHRS: independent filtering for elbow (sid=1) and wrist (sid=2)
    sg_acc_elbow = SGMultiChannel(3, 11, 3)
    sg_gyro_elbow = SGMultiChannel(3, 11, 3)
    ahrs_elbow = MadgwickAHRS(beta=0.1, sample_freq=100)

    sg_acc_wrist = SGMultiChannel(3, 11, 3)
    sg_gyro_wrist = SGMultiChannel(3, 11, 3)
    ahrs_wrist = MadgwickAHRS(beta=0.1, sample_freq=100)

    aligner = DualSensorAligner()
    last_report = time.time()

    while imu_state["running"]:
        all_frames = receiver.get_all_frames()
        for sid in [1, 2]:
            frames = all_frames.get(sid, [])
            for f in frames:
                imu_state["frames_since_start"] += 1

                if sid == 1:
                    # Elbow: SG filter + AHRS attitude fusion
                    ea = sg_acc_elbow.update([f.acc_x, f.acc_y, f.acc_z])
                    eg = sg_gyro_elbow.update([f.gyro_x, f.gyro_y, f.gyro_z])
                    f.acc_x, f.acc_y, f.acc_z = ea
                    f.gyro_x, f.gyro_y, f.gyro_z = eg
                    q = ahrs_elbow.update(f.gyro_x, f.gyro_y, f.gyro_z, f.acc_x, f.acc_y, f.acc_z)
                    f.q0, f.q1, f.q2, f.q3 = q
                    f.roll, f.pitch, f.yaw = ahrs_elbow.quaternion_to_euler()
                    imu_state["latest_elbow"] = f.to_dict()

                elif sid == 2 and not single:
                    # Wrist: SG filter + AHRS attitude fusion (independent path)
                    wa = sg_acc_wrist.update([f.acc_x, f.acc_y, f.acc_z])
                    wg = sg_gyro_wrist.update([f.gyro_x, f.gyro_y, f.gyro_z])
                    f.acc_x, f.acc_y, f.acc_z = wa
                    f.gyro_x, f.gyro_y, f.gyro_z = wg
                    q = ahrs_wrist.update(f.gyro_x, f.gyro_y, f.gyro_z, f.acc_x, f.acc_y, f.acc_z)
                    f.q0, f.q1, f.q2, f.q3 = q
                    f.roll, f.pitch, f.yaw = ahrs_wrist.quaternion_to_euler()
                    imu_state["latest_wrist"] = f.to_dict()

                if single:
                    # Single-sensor fallback: replicate elbow as wrist with 3ms offset
                    sf = IMUFrame(f.timestamp_local + 0.003, 0x50,
                        acc_x=f.acc_x, acc_y=f.acc_y, acc_z=f.acc_z,
                        gyro_x=f.gyro_x, gyro_y=f.gyro_y, gyro_z=f.gyro_z,
                        roll=f.roll, pitch=f.pitch, yaw=f.yaw,
                        q0=f.q0, q1=f.q1, q2=f.q2, q3=f.q3)
                    imu_state["latest_wrist"] = sf.to_dict()
                    aligner.feed(1, f)
                    aligner.feed(2, sf)
                else:
                    aligner.feed(sid, f)

        pairs = aligner.get_pairs()
        for ef, wf in pairs:
            classifier.feed(wf, ef)

        now = time.time()
        if now - last_report >= 5.0:
            events = classifier.get_events()
            for ev in events:
                ss = scorer.score_stroke(ev)
                imu_state["session"].add(ss)
                imu_state["events"].append({
                    "type": ev.stroke_type.name,
                    "score": ss.composite,
                    "label": ss.label,
                    "peak_gyro": round(ev.peak_gyro, 1),
                    "duration": round(ev.duration, 2),
                    "confidence": round(ev.confidence, 2),
                    "time": round(now - imu_state["start_time"], 1),
                })
                    mqtt_publish_event(imu_state["events"][-1])
            last_report = now

        time.sleep(0.05)


# ── Main ───────────────────────────────────────────
if __name__ == "__main__":
    print("=" * 55)
    print("  ELF Tennis Fusion Server")
    print(f"  Open: http://localhost:5001")
    print(f"  LLM:  {LLM_BACKEND}")
    print("=" * 55)
    app.run(debug=False, host="0.0.0.0", port=5001, threaded=True)
