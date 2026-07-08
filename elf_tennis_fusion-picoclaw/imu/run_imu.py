#!/usr/bin/env python3
# run_imu.py — ELF 2 Dual-IMU Tennis Motion Analysis System
#
# Modes:
#   python3 run_imu.py --csv session.csv    Post-process existing CSV
#   python3 run_imu.py --ble                BLE real-time acquisition + analysis
#   python3 run_imu.py --simulate           Synthetic data test
#
# Usage (on RK3588):
#   python3 run_imu.py --csv session.csv --elite
#   python3 run_imu.py --ble --duration 120 --csv out.csv

import argparse, sys, time, os, math, random, csv
from collections import deque
from typing import Optional

from wit_protocol import IMUFrame
from sg_filter import SGMultiChannel
from imu_pipeline import MadgwickAHRS, CSVLogger
from classifier import StrokeClassifier, StrokeType, StrokeEvent
from scorer import ReferenceScorer, StrokeScore, SessionSummary
from timing_align import DualSensorAligner

SENSOR_ELBOW = 1; SENSOR_WRIST = 2


def main():
    p = argparse.ArgumentParser(description="ELF 2 Dual-IMU Tennis Motion Analysis")
    p.add_argument("--csv", type=str, default=None, help="CSV output path or input path (with --csv-input)")
    p.add_argument("--csv-input", type=str, default=None, help="Process existing CSV file (post-processing mode)")
    p.add_argument("--duration", type=float, default=0, help="Record duration (s, 0=unlimited)")
    p.add_argument("--elite", action="store_true", help="Score against elite benchmarks")
    p.add_argument("--simulate", action="store_true", help="Simulated dual-IMU (PC dev)")
    p.add_argument("--sg-window", type=int, default=11)  
    p.add_argument("--sg-order", type=int, default=3)
    p.add_argument("--scoring-interval", type=float, default=5.0)
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--ble", action="store_true", help="BLE mode (WitMotion sensors)")
    args = p.parse_args()

    # Post-processing mode: use process_session.py
    if args.csv_input:
        from process_session import load_csv, process, write_output_csv
        import json
        input_path = args.csv_input
        output_path = args.csv or input_path.replace(".csv", "_processed.csv")
        summary_path = output_path.replace(".csv", "_summary.json")

        print("=" * 55)
        print("  IMU Session Post-Processor")
        print(f"  Input:  {input_path}")
        print(f"  Output: {output_path}")
        print(f"  Mode:   {'Elite' if args.elite else 'Amateur'}")
        print("=" * 55)

        frames = load_csv(input_path)
        print(f"[INFO] Loaded {len(frames)} frames")

        scored, frame_types, frame_scores, summary_data = process(frames, elite=args.elite)
        write_output_csv(input_path, output_path, frames, frame_types, frame_scores)

        with open(summary_path, "w") as f:
            json.dump(summary_data, f, indent=2)

        print(f"\n{'='*40}")
        print(f"  SESSION SUMMARY")
        print(f"{'='*40}")
        print(f"  Total: {summary_data['total_strokes']} strokes, Avg: {summary_data['overall_avg']}")
        for st_name, st_data in summary_data.get("by_type", {}).items():
            print(f"  {st_name:>12s}: {st_data['count']} avg={st_data['avg_score']} best={st_data['best']}")
        return

    if args.simulate:
        run_simulation(args)
    else:
        run_ble_mode(args)


# ── BLE Mode ───────────────────────────────────────────────
def run_ble_mode(args):
    print("=" * 55)
    print("ELF 2 Dual-IMU Tennis Motion Analysis — BLE Mode")
    print("=" * 55)

    try:
        from ble_receiver import WitMotionBLEReceiver
    except ImportError:
        print("[FAIL] bleak not installed. Run: pip3 install bleak")
        return

    print("[BLE] Starting BLE receiver...")
    receiver = WitMotionBLEReceiver()
    if not receiver.start():
        print("[FAIL] Cannot start BLE receiver.")
        return

    print("[BLE] Discovering sensors (8s)...")
    time.sleep(8.0)

    ps = receiver.parser_stats
    online = [sid for sid in [SENSOR_ELBOW, SENSOR_WRIST]
              if sid in ps and ps[sid].get("parsed", 0) > 0]
    if not online:
        print("[FAIL] No sensor data received.")
        receiver.stop()
        return

    single_sensor = len(online) <= 1
    active_sid = online[0] if single_sensor else None
    if single_sensor:
        print(f"[BLE] Single-sensor mode (sensor {active_sid}) — duplicating for elbow+wrist")
    else:
        print(f"[BLE] Dual-sensor mode ({len(online)} sensors)")

    # Pipeline
    sg_acc_elbow = SGMultiChannel(3, args.sg_window, args.sg_order)
    sg_gyro_elbow = SGMultiChannel(3, args.sg_window, args.sg_order)
    sg_acc_wrist = SGMultiChannel(3, args.sg_window, args.sg_order)
    sg_gyro_wrist = SGMultiChannel(3, args.sg_window, args.sg_order)
    ahrs_elbow = MadgwickAHRS(beta=0.1, sample_freq=100)
    ahrs_wrist = MadgwickAHRS(beta=0.1, sample_freq=100)
    aligner = DualSensorAligner()
    classifier = StrokeClassifier(sample_rate=100)
    scorer = ReferenceScorer(use_elite=args.elite)
    session = SessionSummary()

    # Setup CSV logger
    logger = None
    if args.csv:
        logger = open(args.csv, "w", newline="")
        w = csv.writer(logger)
        w.writerow(["ts","sensor_id","acc_x","acc_y","acc_z","gyro_x","gyro_y","gyro_z",
                     "roll","pitch","yaw","q0","q1","q2","q3","stroke_type","score"])

    t_start = time.monotonic()
    last_report = t_start
    scored_events = {}  # ts_range → (stroke_type, score)

    print("[BLE] Running... Press Ctrl+C to stop.")
    try:
        while True:
            if args.duration > 0 and time.monotonic() - t_start >= args.duration:
                break

            all_frames = receiver.get_all_frames()
            has_data = False

            for sid in [SENSOR_ELBOW, SENSOR_WRIST]:
                frames = all_frames.get(sid, [])
                if not frames:
                    continue
                has_data = True

                for f in frames:
                    if sid == SENSOR_ELBOW or (single_sensor and sid == active_sid):
                        sg_acc_elbow.update([f.acc_x, f.acc_y, f.acc_z])
                        sg_gyro_elbow.update([f.gyro_x, f.gyro_y, f.gyro_z])
                        q = ahrs_elbow.update(f.gyro_x, f.gyro_y, f.gyro_z, f.acc_x, f.acc_y, f.acc_z)
                        f.q0, f.q1, f.q2, f.q3 = q
                        f.roll, f.pitch, f.yaw = ahrs_elbow.quaternion_to_euler()

                    if single_sensor:
                        # Create wrist copy with 1.0 scale (elbow was 0.7)
                        w_f = IMUFrame(f.timestamp_local + 0.002, 0x50,
                            acc_x=f.acc_x, acc_y=f.acc_y, acc_z=f.acc_z,
                            gyro_x=f.gyro_x, gyro_y=f.gyro_y, gyro_z=f.gyro_z,
                            roll=f.roll, pitch=f.pitch, yaw=f.yaw,
                            q0=f.q0, q1=f.q1, q2=f.q2, q3=f.q3)
                        aligner.feed(SENSOR_ELBOW, f)
                        aligner.feed(SENSOR_WRIST, w_f)
                    elif sid == SENSOR_WRIST:
                        sg_acc_wrist.update([f.acc_x, f.acc_y, f.acc_z])
                        sg_gyro_wrist.update([f.gyro_x, f.gyro_y, f.gyro_z])
                        q = ahrs_wrist.update(f.gyro_x, f.gyro_y, f.gyro_z, f.acc_x, f.acc_y, f.acc_z)
                        f.q0, f.q1, f.q2, f.q3 = q
                        f.roll, f.pitch, f.yaw = ahrs_wrist.quaternion_to_euler()
                        aligner.feed(sid, f)
                    else:
                        aligner.feed(sid, f)

            # Process pairs
            pairs = aligner.get_pairs()
            for ef, wf in pairs:
                classifier.feed(wf, ef)

            # Periodic scoring report
            now = time.monotonic()
            if now - last_report >= args.scoring_interval:
                events = classifier.get_events()
                for ev in events:
                    ss = scorer.score_stroke(ev)
                    session.add(ss)
                    scored_events[(ev.start_time, ev.end_time)] = (ev.stroke_type.name, str(ss.composite))
                    if not args.quiet:
                        print(f"[{now - t_start:5.1f}s] {ev.stroke_type.name:>10s} Score={ss.composite:5.1f} "
                              f"{ss.label:>12s} Peak={ev.peak_gyro:.0f}deg/s Dur={ev.duration:.2f}s")
                last_report = now

            # CSV logging
            if logger:
                w = csv.writer(logger)
                for sid in [SENSOR_ELBOW, SENSOR_WRIST]:
                    frames = all_frames.get(sid, [])
                    for f in frames:
                        ft_ts = f.timestamp_local
                        stype = ""; sscore = ""
                        for (st, et), (stn, sc) in scored_events.items():
                            if st <= ft_ts <= et:
                                stype = stn; sscore = sc
                                break
                        w.writerow([
                            f"{ft_ts:.6f}", str(sid),
                            f"{f.acc_x:.6f}", f"{f.acc_y:.6f}", f"{f.acc_z:.6f}",
                            f"{f.gyro_x:.6f}", f"{f.gyro_y:.6f}", f"{f.gyro_z:.6f}",
                            f"{f.roll:.4f}", f"{f.pitch:.4f}", f"{f.yaw:.4f}",
                            f"{f.q0:.6f}", f"{f.q1:.6f}", f"{f.q2:.6f}", f"{f.q3:.6f}",
                            stype, sscore
                        ])

            if not has_data:
                time.sleep(0.01)

    except KeyboardInterrupt:
        print("\n[STOP]")

    finally:
        receiver.stop()

        # Final report
        events = classifier.get_events()
        for ev in events:
            ss = scorer.score_stroke(ev)
            session.add(ss)

        if session.scores:
            summ = session.summary()
            print(f"\n{'='*40}")
            print(f"  SESSION SUMMARY")
            print(f"{'='*40}")
            print(f"  Total: {summ['total_strokes']} strokes, Avg: {summ['overall_avg']}")
            for st_name, st_data in summ.get("by_type", {}).items():
                print(f"  {st_name:>12s}: {st_data['count']} avg={st_data['avg_score']} best={st_data['best']}")

        if logger:
            logger.close()
            print(f"[DONE] CSV: {args.csv}")


# ── Simulation Mode ────────────────────────────────────────
def run_simulation(args):
    print("=" * 55)
    print("ELF 2 Dual-IMU — Simulation Mode")
    print("=" * 55)

    sg_acc_elbow = SGMultiChannel(3, args.sg_window, args.sg_order)
    sg_gyro_elbow = SGMultiChannel(3, args.sg_window, args.sg_order)
    sg_acc_wrist = SGMultiChannel(3, args.sg_window, args.sg_order)
    sg_gyro_wrist = SGMultiChannel(3, args.sg_window, args.sg_order)
    ahrs_elbow = MadgwickAHRS(beta=0.1, sample_freq=100)
    ahrs_wrist = MadgwickAHRS(beta=0.1, sample_freq=100)
    aligner = DualSensorAligner()
    classifier = StrokeClassifier(sample_rate=100)
    scorer = ReferenceScorer(use_elite=args.elite)
    session = SessionSummary()

    dt = 0.01
    strokes_sim = [
        ("serve", 0.0, 1.5), ("serve", 2.0, 3.5), ("forehand", 4.0, 4.8),
        ("forehand", 5.5, 6.3), ("backhand", 7.0, 7.8), ("serve", 8.5, 9.5),
        ("forehand", 10.0, 10.7), ("backhand", 11.5, 12.3), ("serve", 13.0, 14.0),
    ]

    # Setup output CSV
    logger = None
    if args.csv:
        logger = open(args.csv, "w", newline="")
        w = csv.writer(logger)
        w.writerow(["ts","sensor_id","acc_x","acc_y","acc_z","gyro_x","gyro_y","gyro_z",
                     "roll","pitch","yaw","q0","q1","q2","q3","stroke_type","score"])

    t_sim = 0.0
    last_report = 0.0
    scored_events = {}

    try:
        while t_sim < strokes_sim[-1][2] + 0.5:
            # Find active stroke
            active = None
            for stype, start, end in strokes_sim:
                if start <= t_sim <= end:
                    active = stype
                    phase = (t_sim - start) / max(end - start, 0.01)
                    e_f, w_f = _simulate_stroke(stype, phase, t_sim, random, math)
                    break

            if active is None:
                # Idle noise
                e_f = IMUFrame(t_sim, 0x50,
                    acc_x=random.gauss(0,0.02), acc_y=random.gauss(0,0.02), acc_z=1.0+random.gauss(0,0.01),
                    gyro_x=random.gauss(0,3), gyro_y=random.gauss(0,3), gyro_z=random.gauss(0,3))
                w_f = IMUFrame(t_sim+0.003, 0x50,
                    acc_x=random.gauss(0,0.03), acc_y=random.gauss(0,0.03), acc_z=1.0+random.gauss(0,0.02),
                    gyro_x=random.gauss(0,5), gyro_y=random.gauss(0,5), gyro_z=random.gauss(0,5))

            # Process elbow
            ea = sg_acc_elbow.update([e_f.acc_x, e_f.acc_y, e_f.acc_z])
            eg = sg_gyro_elbow.update([e_f.gyro_x, e_f.gyro_y, e_f.gyro_z])
            e_f.acc_x, e_f.acc_y, e_f.acc_z = ea
            e_f.gyro_x, e_f.gyro_y, e_f.gyro_z = eg
            eq = ahrs_elbow.update(eg[0], eg[1], eg[2], ea[0], ea[1], ea[2])
            e_f.q0, e_f.q1, e_f.q2, e_f.q3 = eq
            e_f.roll, e_f.pitch, e_f.yaw = ahrs_elbow.quaternion_to_euler()

            # Process wrist
            wa = sg_acc_wrist.update([w_f.acc_x, w_f.acc_y, w_f.acc_z])
            wg = sg_gyro_wrist.update([w_f.gyro_x, w_f.gyro_y, w_f.gyro_z])
            w_f.acc_x, w_f.acc_y, w_f.acc_z = wa
            w_f.gyro_x, w_f.gyro_y, w_f.gyro_z = wg
            wq = ahrs_wrist.update(wg[0], wg[1], wg[2], wa[0], wa[1], wa[2])
            w_f.q0, w_f.q1, w_f.q2, w_f.q3 = wq
            w_f.roll, w_f.pitch, w_f.yaw = ahrs_wrist.quaternion_to_euler()

            aligner.feed(SENSOR_ELBOW, e_f)
            aligner.feed(SENSOR_WRIST, w_f)

            pairs = aligner.get_pairs()
            for ef, wf in pairs:
                classifier.feed(wf, ef)

            now = t_sim
            if now - last_report >= args.scoring_interval:
                events = classifier.get_events()
                for ev in events:
                    ss = scorer.score_stroke(ev)
                    session.add(ss)
                    scored_events[(ev.start_time, ev.end_time)] = (ev.stroke_type.name, str(ss.composite))
                    print(f"[{t_sim:5.1f}s] {ev.stroke_type.name:>10s} Score={ss.composite:5.1f} "
                          f"{ss.label:>12s} Peak={ev.peak_gyro:.0f}deg/s Dur={ev.duration:.2f}s")
                last_report = now

            # Log CSV
            if logger:
                w = csv.writer(logger)
                for sid, frm in [(1, e_f), (2, w_f)]:
                    stype = ""; sscore = ""
                    for (st, et), (stn, sc) in scored_events.items():
                        if st <= frm.timestamp_local <= et:
                            stype = stn; sscore = sc; break
                    w.writerow([
                        f"{frm.timestamp_local:.6f}", str(sid),
                        f"{frm.acc_x:.6f}", f"{frm.acc_y:.6f}", f"{frm.acc_z:.6f}",
                        f"{frm.gyro_x:.6f}", f"{frm.gyro_y:.6f}", f"{frm.gyro_z:.6f}",
                        f"{frm.roll:.4f}", f"{frm.pitch:.4f}", f"{frm.yaw:.4f}",
                        f"{frm.q0:.6f}", f"{frm.q1:.6f}", f"{frm.q2:.6f}", f"{frm.q3:.6f}",
                        stype, sscore
                    ])

            t_sim += dt
            time.sleep(dt * 0.1)  # run faster than real-time in sim

    except KeyboardInterrupt:
        print("\n[STOP]")

    # Final report
    events = classifier.get_events()
    for ev in events:
        ss = scorer.score_stroke(ev)
        session.add(ss)

    if session.scores:
        summ = session.summary()
        print(f"\n{'='*40}")
        print(f"  SIMULATION SESSION SUMMARY")
        print(f"{'='*40}")
        print(f"  Total: {summ['total_strokes']} strokes, Avg: {summ['overall_avg']}")
        for st_name, st_data in summ.get("by_type", {}).items():
            print(f"  {st_name:>12s}: {st_data['count']} avg={st_data['avg_score']} best={st_data['best']}")

    if logger:
        logger.close()
        print(f"\n[DONE] CSV: {args.csv}")


def _simulate_stroke(stype, phase, t, random, math):
    mul_elbow = 0.6; mul_wrist = 1.0
    if stype == "serve":
        gyro_z = 1400 * math.sin(phase * math.pi) * math.exp(-2.5 * abs(phase - 0.45))
        gyro_y = 300 * math.sin(phase * math.pi * 0.7)
        gyro_x = 200 * math.cos(phase * math.pi)
        impact = 10.0 * math.exp(-25 * (phase - 0.50)**2)
        acc = (0.5, -0.3, 1.0 + impact)
    elif stype == "forehand":
        gyro_y = 900 * math.sin(phase * math.pi) * math.exp(-3 * abs(phase - 0.5))
        gyro_z = 200 * math.sin(phase * math.pi * 0.8)
        gyro_x = 150 * math.cos(phase * math.pi)
        impact = 7.0 * math.exp(-25 * (phase - 0.55)**2)
        acc = (0.3, 0.2, 1.0 + impact)
    elif stype == "backhand":
        gyro_y = -750 * math.sin(phase * math.pi) * math.exp(-3 * abs(phase - 0.5))
        gyro_z = 180 * math.sin(phase * math.pi * 0.8)
        gyro_x = 120 * math.cos(phase * math.pi)
        impact = 6.0 * math.exp(-25 * (phase - 0.55)**2)
        acc = (-0.3, 0.2, 1.0 + impact)
    else:
        gyro_z = 500; gyro_y = 300; gyro_x = 100
        acc = (0.1, 0.1, 1.0)

    e = IMUFrame(t, 0x50,
        acc_x=acc[0]*mul_elbow, acc_y=acc[1]*mul_elbow, acc_z=acc[2],
        gyro_x=gyro_x*mul_elbow+random.gauss(0,5),
        gyro_y=gyro_y*mul_elbow+random.gauss(0,5),
        gyro_z=gyro_z*mul_elbow+random.gauss(0,8))
    w = IMUFrame(t+0.003, 0x50,
        acc_x=acc[0]*mul_wrist, acc_y=acc[1]*mul_wrist, acc_z=acc[2]*1.05,
        gyro_x=gyro_x*mul_wrist+random.gauss(0,8),
        gyro_y=gyro_y*mul_wrist+random.gauss(0,8),
        gyro_z=gyro_z*mul_wrist+random.gauss(0,12))
    return e, w


if __name__ == "__main__":
    main()
