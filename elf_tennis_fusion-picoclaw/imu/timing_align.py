# timing_align.py — Multi-Sensor Timing Alignment
import time, math
from collections import deque
from typing import Optional, Tuple, List
from wit_protocol import IMUFrame

class DualSensorAligner:
    MAX_QUEUE = 500; MAX_PAIRING_DELTA = 0.05; MAX_INTERP_GAP = 0.1
    def __init__(self):
        self._elbow_buf = deque(maxlen=self.MAX_QUEUE)
        self._wrist_buf = deque(maxlen=self.MAX_QUEUE)
        self._paired = deque(maxlen=self.MAX_QUEUE)
        self._stats = {"elbow_rx":0,"wrist_rx":0,"paired":0,"dropped":0,"interpolated":0}
    @property
    def stats(self) -> dict: return dict(self._stats)
    def feed(self, sensor_id: int, frame: IMUFrame):
        if sensor_id == 1: self._elbow_buf.append(frame); self._stats["elbow_rx"] += 1
        elif sensor_id == 2: self._wrist_buf.append(frame); self._stats["wrist_rx"] += 1
    def get_pairs(self) -> List[Tuple[IMUFrame, IMUFrame]]:
        pairs = []
        while len(self._elbow_buf) > 0 and len(self._wrist_buf) > 0:
            e_frame = self._elbow_buf[0]; w_frame = self._wrist_buf[0]
            delta = abs(e_frame.timestamp_local - w_frame.timestamp_local)
            if delta <= self.MAX_PAIRING_DELTA:
                pairs.append((e_frame, w_frame))
                self._elbow_buf.popleft(); self._wrist_buf.popleft()
                self._stats["paired"] += 1
            elif e_frame.timestamp_local < w_frame.timestamp_local:
                if len(self._wrist_buf) >= 2:
                    pairs.append((e_frame, self._interp(self._wrist_buf, e_frame.timestamp_local)))
                    self._stats["interpolated"] += 1
                else: self._stats["dropped"] += 1
                self._elbow_buf.popleft()
            else:
                if len(self._elbow_buf) >= 2:
                    pairs.append((self._interp(self._elbow_buf, w_frame.timestamp_local), w_frame))
                    self._stats["interpolated"] += 1
                else: self._stats["dropped"] += 1
                self._wrist_buf.popleft()
        return pairs
    def _interp(self, buf, target_ts):
        frames = list(buf)
        if len(frames) < 2: return frames[0] if frames else IMUFrame(target_ts, 0)
        before = after = None
        for f in frames:
            if f.timestamp_local <= target_ts: before = f
            if f.timestamp_local >= target_ts and after is None: after = f
        if before is None: return after if after else frames[0]
        if after is None: return before
        if abs(after.timestamp_local - before.timestamp_local) < 1e-9: return before
        t = (target_ts - before.timestamp_local) / (after.timestamp_local - before.timestamp_local)
        t = max(0.0, min(1.0, t))
        return IMUFrame(timestamp_local=target_ts, data_type=before.data_type,
            acc_x=before.acc_x+t*(after.acc_x-before.acc_x),
            acc_y=before.acc_y+t*(after.acc_y-before.acc_y),
            acc_z=before.acc_z+t*(after.acc_z-before.acc_z),
            gyro_x=before.gyro_x+t*(after.gyro_x-before.gyro_x),
            gyro_y=before.gyro_y+t*(after.gyro_y-before.gyro_y),
            gyro_z=before.gyro_z+t*(after.gyro_z-before.gyro_z),
            roll=before.roll+t*(after.roll-before.roll),
            pitch=before.pitch+t*(after.pitch-before.pitch),
            yaw=before.yaw+t*(after.yaw-before.yaw),
            q0=before.q0+t*(after.q0-before.q0), q1=before.q1+t*(after.q1-before.q1),
            q2=before.q2+t*(after.q2-before.q2), q3=before.q3+t*(after.q3-before.q3),
            temperature=before.temperature)
    def reset(self):
        self._elbow_buf.clear(); self._wrist_buf.clear(); self._paired.clear()
        for k in self._stats: self._stats[k] = 0
