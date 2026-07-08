# serial_reader.py — WitMotion Serial/USB Dongle Reader (stub)
import serial, time, threading
from collections import deque
from typing import Optional, Callable
from wit_protocol import WitProtocolParser, IMUFrame

class SerialIMUReader:
    def __init__(self, port: str, baudrate: int = 115200):
        self._port = port; self._baud = baudrate
        self._parser = WitProtocolParser(); self._queue = deque(maxlen=5000)
        self._running = False; self._ser = None

    @staticmethod
    def list_ports():
        import serial.tools.list_ports
        for p in serial.tools.list_ports.comports():
            print(f"  {p.device} — {p.description}")

    def start(self):
        self._ser = serial.Serial(self._port, self._baud, timeout=0.5)
        self._running = True
        t = threading.Thread(target=self._run, daemon=True); t.start()
        return True

    def _run(self):
        while self._running:
            try:
                data = self._ser.read(self._ser.in_waiting or 1)
                if data:
                    for f in self._parser.feed(data):
                        self._queue.append(f)
            except Exception: pass

    def stop(self):
        self._running = False
        if self._ser: self._ser.close()

    def get_frames(self):
        frames = list(self._queue); self._queue.clear(); return frames
