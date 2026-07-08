# classifier.py — Tennis Stroke Classifier (sample-rate adaptive)
from collections import deque
from enum import Enum, auto
import math
from typing import Optional, Tuple, List
from dataclasses import dataclass
from wit_protocol import IMUFrame

class StrokeType(Enum):
    UNKNOWN=auto(); SERVE=auto(); FOREHAND=auto(); BACKHAND=auto()
    VOLLEY=auto(); SLICE=auto()

@dataclass
class StrokeEvent:
    stroke_type: StrokeType; start_time: float; end_time: float
    peak_gyro: float; peak_acc: float; duration: float; confidence: float
    wrist_rom: Tuple[float,float,float]; elbow_rom: Tuple[float,float,float]
    dominant_axis: str

class StrokeClassifier:
    # Time-based thresholds (not frame-based)
    MOTION_THRESHOLD_GYRO = 150.0    # deg/s — gyro above this = in motion
    IMPACT_THRESHOLD_ACC = 2.5        # g — acc above this = impact
    MIN_STROKE_DURATION = 0.15        # seconds — minimum stroke length
    MAX_STROKE_DURATION = 3.0         # seconds — maximum stroke length
    QUIET_DURATION_TO_END = 0.3       # seconds — quiet before stroke ends
    MIN_PEAK_GYRO = 100.0             # deg/s — below this = not a real stroke

    def __init__(self, sample_rate: float = 100.0):
        self.sample_rate = max(sample_rate, 5.0)
        self._min_frames = max(3, int(self.MIN_STROKE_DURATION * self.sample_rate))
        self._max_frames = int(self.MAX_STROKE_DURATION * self.sample_rate)
        self._quiet_frames = max(2, int(self.QUIET_DURATION_TO_END * self.sample_rate))
        self._wrist_buf: List[IMUFrame] = []
        self._elbow_buf: List[IMUFrame] = []
        self._max_buf = max(500, int(5 * self.sample_rate))
        self._in_motion = False; self._motion_start_idx = 0
        self._quiet_count = 0; self._impact_detected = False
        self._events: List[StrokeEvent] = []

    def feed(self, wrist: IMUFrame, elbow: IMUFrame):
        self._wrist_buf.append(wrist); self._elbow_buf.append(elbow)
        if len(self._wrist_buf) > self._max_buf:
            cutoff = len(self._wrist_buf) - self._max_buf
            self._wrist_buf = self._wrist_buf[cutoff:]; self._elbow_buf = self._elbow_buf[cutoff:]
            self._motion_start_idx = max(0, self._motion_start_idx - cutoff)

        gyro_mag = max(
            math.sqrt(wrist.gyro_x**2+wrist.gyro_y**2+wrist.gyro_z**2),
            math.sqrt(elbow.gyro_x**2+elbow.gyro_y**2+elbow.gyro_z**2))
        acc_mag = max(
            math.sqrt(wrist.acc_x**2+wrist.acc_y**2+wrist.acc_z**2),
            math.sqrt(elbow.acc_x**2+elbow.acc_y**2+elbow.acc_z**2))
        is_impact = acc_mag > (self.IMPACT_THRESHOLD_ACC + 1.0)

        if not self._in_motion:
            if gyro_mag > self.MOTION_THRESHOLD_GYRO:
                self._in_motion = True
                self._motion_start_idx = len(self._wrist_buf) - 1
                self._impact_detected = False; self._quiet_count = 0
        else:
            if is_impact: self._impact_detected = True
            if gyro_mag < self.MOTION_THRESHOLD_GYRO * 0.4:
                self._quiet_count += 1
            else:
                self._quiet_count = 0
            n_frames = len(self._wrist_buf) - self._motion_start_idx
            motion_ended = ((self._quiet_count >= self._quiet_frames and n_frames >= self._min_frames)
                            or n_frames >= self._max_frames)
            if motion_ended:
                end_idx = len(self._wrist_buf) - self._quiet_count
                ev = self._extract_stroke(self._motion_start_idx, end_idx)
                if ev: self._events.append(ev)
                self._in_motion = False; self._quiet_count = 0; self._impact_detected = False

    def _extract_stroke(self, start_idx: int, end_idx: int) -> Optional[StrokeEvent]:
        n = end_idx - start_idx
        if n < self._min_frames: return None
        w_seg = self._wrist_buf[start_idx:end_idx]; e_seg = self._elbow_buf[start_idx:end_idx]

        gyro_w = [math.sqrt(f.gyro_x**2+f.gyro_y**2+f.gyro_z**2) for f in w_seg]
        gyro_e = [math.sqrt(f.gyro_x**2+f.gyro_y**2+f.gyro_z**2) for f in e_seg]
        peak_gyro = max(max(gyro_w), max(gyro_e))
        if peak_gyro < self.MIN_PEAK_GYRO: return None

        acc_w = [math.sqrt(f.acc_x**2+f.acc_y**2+f.acc_z**2) for f in w_seg]
        acc_e = [math.sqrt(f.acc_x**2+f.acc_y**2+f.acc_z**2) for f in e_seg]
        peak_acc = max(max(acc_w), max(acc_e))
        duration = n / self.sample_rate if self.sample_rate > 0 else n * 0.01

        wrist_rom = (max(f.roll for f in w_seg)-min(f.roll for f in w_seg),
                     max(f.pitch for f in w_seg)-min(f.pitch for f in w_seg),
                     max(f.yaw for f in w_seg)-min(f.yaw for f in w_seg))
        elbow_rom = (max(f.roll for f in e_seg)-min(f.roll for f in e_seg),
                     max(f.pitch for f in e_seg)-min(f.pitch for f in e_seg),
                     max(f.yaw for f in e_seg)-min(f.yaw for f in e_seg))

        axes = [max(abs(f.gyro_x) for f in w_seg), max(abs(f.gyro_y) for f in w_seg), max(abs(f.gyro_z) for f in w_seg)]
        dom_idx = max(range(3), key=lambda i: axes[i])
        dominant_axis = ["x","y","z"][dom_idx]
        stype, conf = self._classify(axes, duration, peak_gyro, wrist_rom, dom_idx)
        return StrokeEvent(stroke_type=stype, start_time=w_seg[0].timestamp_local,
                           end_time=w_seg[-1].timestamp_local, peak_gyro=peak_gyro,
                           peak_acc=peak_acc, duration=duration, confidence=conf,
                           wrist_rom=wrist_rom, elbow_rom=elbow_rom, dominant_axis=dominant_axis)

    def _classify(self, axes, duration, peak_gyro, wrist_rom, dom_idx):
        pitch_rom = wrist_rom[1]
        # Z-dominant + high gyro + large pitch ROM → serve
        if dom_idx == 2 and peak_gyro > 500 and pitch_rom > 50: return StrokeType.SERVE, 0.75
        # Short motion → volley
        if duration < 0.25 and peak_gyro > 200: return StrokeType.VOLLEY, 0.6
        # Strong Y-dominant → forehand
        if peak_gyro > 300 and dom_idx == 1: return StrokeType.FOREHAND, 0.65
        # X-dominant → backhand
        if peak_gyro > 300 and dom_idx == 0: return StrokeType.BACKHAND, 0.55
        if duration > 0.2 and peak_gyro > 150:
            if axes[1] > axes[0]*1.2 and axes[1] > axes[2]*1.2: return StrokeType.FOREHAND, 0.55
            if axes[0] > axes[1]*1.2: return StrokeType.BACKHAND, 0.50
            if axes[1] >= axes[0]: return StrokeType.FOREHAND, 0.45
            return StrokeType.BACKHAND, 0.45
        return StrokeType.UNKNOWN, 0.3

    def get_events(self) -> List[StrokeEvent]:
        events = self._events; self._events = []; return events

    @property
    def in_motion(self) -> bool: return self._in_motion

    def reset(self):
        self._wrist_buf.clear(); self._elbow_buf.clear(); self._events.clear()
        self._in_motion = False; self._quiet_count = 0
