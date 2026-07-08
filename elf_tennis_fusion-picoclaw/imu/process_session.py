#!/usr/bin/env python3
# process_session.py — Post-process raw IMU CSV through classifier + scorer
# Reads:  ts,sensor_id,acc_x..z,gyro_x..z,roll,pitch,yaw,q0..3,stroke_type,score
# Writes: same columns with stroke_type and score filled in
# Also outputs: session_summary.json with per-stroke details

import csv, time, math, json, sys, os
from collections import defaultdict
from wit_protocol import IMUFrame
from timing_align import DualSensorAligner
from classifier import StrokeClassifier, StrokeType, StrokeEvent
from scorer import ReferenceScorer, StrokeScore, SessionSummary


def load_csv(filepath):
    """Load raw CSV, return list of (sensor_id, IMUFrame) tuples."""
    frames = []
    with open(filepath, "r") as f:
        reader = csv.DictReader(f)
        for row in reader:
            sid = int(row.get("sensor_id", 1))
            frm = IMUFrame(
                timestamp_local=float(row["ts"]), data_type=0x50,
                acc_x=float(row["acc_x"]), acc_y=float(row["acc_y"]), acc_z=float(row["acc_z"]),
                gyro_x=float(row["gyro_x"]), gyro_y=float(row["gyro_y"]), gyro_z=float(row["gyro_z"]),
                roll=float(row["roll"]), pitch=float(row["pitch"]), yaw=float(row["yaw"]),
                q0=float(row["q0"]), q1=float(row["q1"]), q2=float(row["q2"]), q3=float(row["q3"]),
            )
            frames.append((sid, frm))
    return frames


def process(frames, elite=False):
    """Run classifier + scorer on frame sequence. Returns (scored_events, all_frames_with_scores)."""
    # Detect available sensors
    sids = set(sid for sid, _ in frames)
    print(f"[INFO] Sensors found: {sorted(sids)}")

    single_sensor = len(sids) <= 1
    active_sid = list(sids)[0] if single_sensor else None

    if single_sensor:
        print(f"[INFO] Single-sensor mode (sensor {active_sid}): duplicating frames for elbow+wrist")
    else:
        print(f"[INFO] Dual-sensor mode: {len(sids)} sensors")

    # Determine sample rate from first 100 frames
    timestamps = [f.timestamp_local for _, f in frames[:100]]
    if len(timestamps) >= 2:
        diffs = [timestamps[i+1] - timestamps[i] for i in range(len(timestamps)-1)]
        avg_dt = sum(diffs) / len(diffs)
        sample_rate = 1.0 / avg_dt if avg_dt > 0 else 100.0
    else:
        sample_rate = 100.0
    print(f"[INFO] Estimated sample rate: {sample_rate:.1f} Hz (dt={1/sample_rate*1000:.1f}ms)")

    aligner = DualSensorAligner()
    classifier = StrokeClassifier(sample_rate=sample_rate)
    scorer = ReferenceScorer(use_elite=elite)

    # Feed frames to pipeline
    for sid, frame in frames:
        if single_sensor:
            # Duplicate as both elbow (1) and wrist (2)
            frame_elbow = IMUFrame(frame.timestamp_local, 0x50,
                acc_x=frame.acc_x, acc_y=frame.acc_y, acc_z=frame.acc_z,
                gyro_x=frame.gyro_x*0.7, gyro_y=frame.gyro_y*0.7, gyro_z=frame.gyro_z*0.7,
                roll=frame.roll, pitch=frame.pitch, yaw=frame.yaw,
                q0=frame.q0, q1=frame.q1, q2=frame.q2, q3=frame.q3)
            frame_wrist = frame  # wrist gets full values
            aligner.feed(1, frame_elbow)
            aligner.feed(2, frame_wrist)
        else:
            aligner.feed(sid, frame)

        pairs = aligner.get_pairs()
        for elbow_f, wrist_f in pairs:
            classifier.feed(wrist_f, elbow_f)

    # Flush remaining pairs
    remaining = aligner.get_pairs()
    for elbow_f, wrist_f in remaining:
        classifier.feed(wrist_f, elbow_f)

    # Get all stroke events
    events = classifier.get_events()
    print(f"[INFO] Strokes detected: {len(events)}")

    # Score each event
    session = SessionSummary()
    scored = []
    for ev in events:
        ss = scorer.score_stroke(ev)
        session.add(ss)
        scored.append((ev, ss))
        print(f"  {ev.stroke_type.name:>10s} | Score={ss.composite:5.1f} {ss.label:>12s} | "
              f"Peak={ev.peak_gyro:.0f}deg/s Dur={ev.duration:.2f}s Conf={ev.confidence:.2f}")

    # Map scored events back to frame timestamps
    # For each frame, find which stroke event it belongs to (if any)
    frame_scores = [""] * len(frames)
    frame_types = [""] * len(frames)

    for ev, ss in scored:
        for i, (sid, frm) in enumerate(frames):
            if ev.start_time <= frm.timestamp_local <= ev.end_time:
                frame_types[i] = ev.stroke_type.name
                frame_scores[i] = str(ss.composite)

    # Build summary
    summary_data = session.summary()
    summary_data["strokes"] = []
    for ev, ss in scored:
        summary_data["strokes"].append({
            "type": ev.stroke_type.name,
            "start_time": round(ev.start_time, 3),
            "end_time": round(ev.end_time, 3),
            "duration": round(ev.duration, 3),
            "peak_gyro_dps": round(ev.peak_gyro, 1),
            "peak_acc_g": round(ev.peak_acc, 2),
            "confidence": round(ev.confidence, 2),
            "score": ss.composite,
            "label": ss.label,
            "wrist_rom_deg": [round(v,1) for v in ev.wrist_rom],
            "elbow_rom_deg": [round(v,1) for v in ev.elbow_rom],
            "dominant_axis": ev.dominant_axis,
            "details": [{"metric": d.metric_name, "unit": d.unit, "actual": d.actual,
                         "reference": d.reference, "score": d.score, "weight": d.weight}
                        for d in ss.details],
        })

    return scored, frame_types, frame_scores, summary_data


def write_output_csv(input_path, output_path, frames, frame_types, frame_scores):
    """Write output CSV with stroke_type and score filled in."""
    with open(input_path, "r") as fin, open(output_path, "w", newline="") as fout:
        reader = csv.reader(fin)
        writer = csv.writer(fout)
        header = next(reader)
        writer.writerow(header)

        # Find column indices
        try:
            type_col = header.index("stroke_type")
            score_col = header.index("score")
        except ValueError:
            type_col = len(header) - 2
            score_col = len(header) - 1

        for i, row in enumerate(reader):
            if i < len(frame_types):
                # Ensure enough columns
                while len(row) <= max(type_col, score_col):
                    row.append("")
                row[type_col] = frame_types[i]
                row[score_col] = frame_scores[i]
            writer.writerow(row)

    print(f"[SAVED] {output_path}")


def main():
    import argparse
    p = argparse.ArgumentParser(description="Post-process IMU CSV with stroke classification + scoring")
    p.add_argument("input", help="Input CSV file path")
    p.add_argument("-o", "--output", default=None, help="Output CSV path (default: input_processed.csv)")
    p.add_argument("--elite", action="store_true", help="Score against elite benchmarks")
    p.add_argument("--summary", default=None, help="JSON summary output path")
    args = p.parse_args()

    if not os.path.exists(args.input):
        print(f"[ERROR] File not found: {args.input}")
        sys.exit(1)

    output = args.output or args.input.replace(".csv", "_processed.csv")
    summary_path = args.summary or output.replace(".csv", "_summary.json")

    print("=" * 55)
    print("  IMU Session Post-Processor")
    print(f"  Input:  {args.input}")
    print(f"  Output: {output}")
    print(f"  Mode:   {'Elite' if args.elite else 'Amateur'} benchmarks")
    print("=" * 55)

    frames = load_csv(args.input)
    print(f"[INFO] Loaded {len(frames)} frames")

    scored, frame_types, frame_scores, summary_data = process(frames, elite=args.elite)

    write_output_csv(args.input, output, frames, frame_types, frame_scores)

    with open(summary_path, "w") as f:
        json.dump(summary_data, f, indent=2)
    print(f"[SAVED] {summary_path}")

    # Print summary
    print(f"\n{'='*40}")
    print(f"  SESSION SUMMARY")
    print(f"{'='*40}")
    print(f"  Total: {summary_data['total_strokes']} strokes")
    print(f"  Overall Avg: {summary_data['overall_avg']}")
    for st_name, st_data in summary_data.get("by_type", {}).items():
        print(f"  {st_name:>12s}: {st_data['count']} avg={st_data['avg_score']} best={st_data['best']}")

    return output, summary_path


if __name__ == "__main__":
    main()
