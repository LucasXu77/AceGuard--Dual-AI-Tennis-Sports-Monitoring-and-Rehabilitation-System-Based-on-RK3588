# imu_pipeline.py — IMU Processing Pipeline (Madgwick AHRS + CSV Logger)
import time, csv, math
from collections import deque
from typing import Optional
from wit_protocol import IMUFrame

class MadgwickAHRS:
    def __init__(self, beta: float = 0.1, sample_freq: float = 100.0):
        self.beta = beta; self.sample_freq = sample_freq
        self.q = [1.0, 0.0, 0.0, 0.0]
    def update(self, gx: float, gy: float, gz: float, ax: float, ay: float, az: float, dt: Optional[float] = None) -> tuple:
        if dt is None: dt = 1.0 / self.sample_freq
        gx_r, gy_r, gz_r = math.radians(gx), math.radians(gy), math.radians(gz)
        q1, q2, q3, q4 = self.q
        _2q1, _2q2, _2q3 = 2.0*q1, 2.0*q2, 2.0*q3
        _4q1, _4q2, _4q3 = 4.0*q1, 4.0*q2, 4.0*q3
        q1q1, q2q2, q3q3 = q1*q1, q2*q2, q3*q3
        norm = math.sqrt(ax*ax + ay*ay + az*az)
        if norm == 0: return tuple(self.q)
        ax/=norm; ay/=norm; az/=norm
        s1 = _4q1*q3q3 + _2q3*ax + _4q1*q2q2 - _2q2*ay
        s2 = _4q2*q1q1 - _2q1*ax + _4q2*q3q3 - _2q3*az
        s3 = _4q3*q1q1 - _2q1*ay + _4q3*q2q2 - _2q2*az
        s4 = _4q1*q3q3 + _2q3*ax + _4q1*q2q2 - _2q2*ay
        norm = math.sqrt(s1*s1+s2*s2+s3*s3+s4*s4)
        if norm == 0: return tuple(self.q)
        s1/=norm; s2/=norm; s3/=norm; s4/=norm
        q_dot1 = 0.5*(-q2*gx_r-q3*gy_r-q4*gz_r)-self.beta*s1
        q_dot2 = 0.5*( q1*gx_r+q3*gz_r-q4*gy_r)-self.beta*s2
        q_dot3 = 0.5*( q1*gy_r-q2*gz_r+q4*gx_r)-self.beta*s3
        q_dot4 = 0.5*( q1*gz_r+q2*gy_r-q3*gx_r)-self.beta*s4
        q1+=q_dot1*dt; q2+=q_dot2*dt; q3+=q_dot3*dt; q4+=q_dot4*dt
        norm = math.sqrt(q1*q1+q2*q2+q3*q3+q4*q4)
        self.q = [q1/norm, q2/norm, q3/norm, q4/norm]
        return tuple(self.q)
    def quaternion_to_euler(self) -> tuple:
        w,x,y,z = self.q
        sinr_cosp=2*(w*x+y*z); cosr_cosp=1-2*(x*x+y*y)
        roll=math.degrees(math.atan2(sinr_cosp,cosr_cosp))
        sinp=2*(w*y-z*x)
        pitch=math.degrees(math.asin(max(-1,min(1,sinp))))
        siny_cosp=2*(w*z+x*y); cosy_cosp=1-2*(y*y+z*z)
        yaw=math.degrees(math.atan2(siny_cosp,cosy_cosp))
        return roll, pitch, yaw

class CSVLogger:
    def __init__(self, filepath: str):
        self._file = open(filepath, "w", newline="")
        self._writer = csv.writer(self._file)
        self._writer.writerow(IMUFrame.csv_header().split(","))
        self._count = 0
    def write(self, frame: IMUFrame, sensor_id=0, stroke_type="", score=""):
        self._writer.writerow(frame.to_csv(sensor_id, stroke_type, score).split(","))
        self._count += 1
        if self._count % 100 == 0: self._file.flush()
    def close(self): self._file.flush(); self._file.close()
