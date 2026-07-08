# wit_protocol.py — WitMotion Binary Protocol Parser
# WT901 / WT931 / HWT31 series over serial/BLE
# Frame: 0x55 | Type | Data... | Checksum(sum(type+data) & 0xFF)
import struct, time as _time
from dataclasses import dataclass
from typing import Optional

FRAME_HEADER = 0x55
TYPE_ACC=0x51; TYPE_GYRO=0x52; TYPE_ANGLE=0x53; TYPE_MAG=0x54
TYPE_PORT=0x55; TYPE_GPS=0x56; TYPE_Q_FLOAT=0x57; TYPE_TIME_ALL=0x58
TYPE_Q_INT16=0x59; TYPE_HWT31=0x61; TYPE_LEGACY=0x50

VALID_PAYLOADS = {
    TYPE_ACC: [7, 9, 10], TYPE_GYRO: [7, 9, 10], TYPE_ANGLE: [7, 9, 10],
    TYPE_MAG: [7, 9, 10], TYPE_PORT: [9], TYPE_GPS: [9],
    TYPE_Q_FLOAT: [17], TYPE_Q_INT16: [9], TYPE_TIME_ALL: [30],
    TYPE_LEGACY: [30], TYPE_HWT31: [26],
}

def _g(raw): return raw*16.0/32768.0
def _d(raw): return raw*2000.0/32768.0
def _a(raw): return raw*180.0/32768.0

@dataclass
class IMUFrame:
    timestamp_local: float
    data_type: int
    acc_x: float = 0.0; acc_y: float = 0.0; acc_z: float = 0.0
    gyro_x: float = 0.0; gyro_y: float = 0.0; gyro_z: float = 0.0
    roll: float = 0.0; pitch: float = 0.0; yaw: float = 0.0
    mag_x: float = 0.0; mag_y: float = 0.0; mag_z: float = 0.0
    q0: float = 0.0; q1: float = 0.0; q2: float = 0.0; q3: float = 0.0
    temperature: float = 0.0

    def to_dict(self):
        return {"ts":round(self.timestamp_local,6),
                "acc_x":round(self.acc_x,6),"acc_y":round(self.acc_y,6),"acc_z":round(self.acc_z,6),
                "gyro_x":round(self.gyro_x,6),"gyro_y":round(self.gyro_y,6),"gyro_z":round(self.gyro_z,6),
                "roll":round(self.roll,4),"pitch":round(self.pitch,4),"yaw":round(self.yaw,4),
                "q0":round(self.q0,6),"q1":round(self.q1,6),"q2":round(self.q2,6),"q3":round(self.q3,6),
                "temp":round(self.temperature,2)}

    @staticmethod
    def csv_header(): return "ts,sensor_id,acc_x,acc_y,acc_z,gyro_x,gyro_y,gyro_z,roll,pitch,yaw,q0,q1,q2,q3,stroke_type,score"

    def to_csv(self, sensor_id=0, stroke_type="", score=""):
        return f"{self.timestamp_local:.6f},{sensor_id}," \
               f"{self.acc_x:.6f},{self.acc_y:.6f},{self.acc_z:.6f}," \
               f"{self.gyro_x:.6f},{self.gyro_y:.6f},{self.gyro_z:.6f}," \
               f"{self.roll:.4f},{self.pitch:.4f},{self.yaw:.4f}," \
               f"{self.q0:.6f},{self.q1:.6f},{self.q2:.6f},{self.q3:.6f}," \
               f"{stroke_type},{score}"


class WitProtocolParser:
    def __init__(self):
        self._buf=bytearray()
        self._stats={"parsed":0,"bad_checksum":0,"unknown_type":0}

    @property
    def stats(self): return dict(self._stats)

    def feed(self, data: bytes) -> list:
        self._buf.extend(data); frames=[]
        while len(self._buf) >= 3:
            idx=self._buf.find(FRAME_HEADER)
            if idx<0: self._buf.clear(); break
            if idx>0: self._buf=self._buf[idx:]
            dtype=self._buf[1]
            sizes=VALID_PAYLOADS.get(dtype)
            if sizes is None: self._buf=self._buf[1:]; self._stats["unknown_type"]+=1; continue
            matched=False
            for ps in sorted(sizes, reverse=True):
                ft=1+ps+1
                if len(self._buf)<ft: continue
                dl=ps-1; db=self._buf[2:2+dl]
                if (dtype+sum(db))&0xFF == self._buf[1+ps]:
                    try:
                        f=self._parse(dtype,db)
                        if f: frames.append(f); self._stats["parsed"]+=1
                    except Exception: pass
                    self._buf=self._buf[ft:]; matched=True; break
            if not matched: self._buf=self._buf[1:]; self._stats["bad_checksum"]+=1
        return frames

    def feed_ble(self, data: bytes) -> list:
        if len(data) < 3: return []
        if data[0] != FRAME_HEADER: return []
        dtype = data[1]
        if dtype != TYPE_HWT31: return self.feed(data)
        if len(data) < 28: return []
        db = data[2:28]
        try:
            f = self._parse(dtype, db)
            if f: self._stats["parsed"] += 1; return [f]
        except Exception: pass
        return []

    def _parse(self, dtype: int, data: bytes):
        ts=_time.monotonic(); f=IMUFrame(ts,dtype)
        if dtype in (TYPE_TIME_ALL, TYPE_LEGACY) and len(data)>=28:
            a=struct.unpack_from("<hhh",data,7); g=struct.unpack_from("<hhh",data,13)
            an=struct.unpack_from("<hhh",data,19); t=struct.unpack_from("<h",data,25)[0]
            f.acc_x=_g(a[0]);f.acc_y=_g(a[1]);f.acc_z=_g(a[2])
            f.gyro_x=_d(g[0]);f.gyro_y=_d(g[1]);f.gyro_z=_d(g[2])
            f.roll=_a(an[0]);f.pitch=_a(an[1]);f.yaw=_a(an[2])
            f.temperature=t/100.0; return f
        if dtype==TYPE_HWT31 and len(data)>=24:
            a=struct.unpack_from("<hhh",data,0); g=struct.unpack_from("<hhh",data,6)
            an=struct.unpack_from("<hhh",data,12); m=struct.unpack_from("<hhh",data,18)
            f.acc_x=_g(a[0]);f.acc_y=_g(a[1]);f.acc_z=_g(a[2])
            f.gyro_x=_d(g[0]);f.gyro_y=_d(g[1]);f.gyro_z=_d(g[2])
            f.roll=_a(an[0]);f.pitch=_a(an[1]);f.yaw=_a(an[2])
            f.mag_x=m[0]*1.0;f.mag_y=m[1]*1.0;f.mag_z=m[2]*1.0; return f
        if dtype==TYPE_ACC and len(data)>=6:
            a=struct.unpack_from("<hhh",data,0)
            f.acc_x=_g(a[0]);f.acc_y=_g(a[1]);f.acc_z=_g(a[2])
            if len(data)>=8: f.temperature=struct.unpack_from("<h",data,6)[0]/100.0
            return f
        if dtype==TYPE_GYRO and len(data)>=6:
            g=struct.unpack_from("<hhh",data,0)
            f.gyro_x=_d(g[0]);f.gyro_y=_d(g[1]);f.gyro_z=_d(g[2])
            if len(data)>=8: f.temperature=struct.unpack_from("<h",data,6)[0]/100.0
            return f
        if dtype==TYPE_ANGLE and len(data)>=6:
            a=struct.unpack_from("<hhh",data,0)
            f.roll=_a(a[0]);f.pitch=_a(a[1]);f.yaw=_a(a[2]); return f
        if dtype==TYPE_MAG and len(data)>=6:
            m=struct.unpack_from("<hhh",data,0)
            f.mag_x=m[0]*1.0;f.mag_y=m[1]*1.0;f.mag_z=m[2]*1.0; return f
        if dtype==TYPE_Q_FLOAT and len(data)>=16:
            q=struct.unpack_from("<ffff",data,0)
            f.q0,f.q1,f.q2,f.q3=q; return f
        if dtype==TYPE_Q_INT16 and len(data)>=8:
            q=struct.unpack_from("<hhhh",data,0)
            f.q0=q[0]/32768.0;f.q1=q[1]/32768.0;f.q2=q[2]/32768.0;f.q3=q[3]/32768.0
            return f
        return f
