# wifi_receiver.py — WitMotion WiFi/UDP Receiver (stub)
# For ESP32 bridge mode: ESP32 reads WitMotion serial → sends UDP → ELF2
import socket, threading, time, struct
from collections import deque
from typing import Optional, Dict, Callable
from wit_protocol import WitProtocolParser, IMUFrame

class WitMotionWiFiReceiver:
    def __init__(self, port: int = 5001):
        self._port = port
        self._parsers = {1: WitProtocolParser(), 2: WitProtocolParser()}
        self._frame_queues = {1: deque(maxlen=5000), 2: deque(maxlen=5000)}
        self._running = False; self._on_frame = None
        self._stats = {"packets": 0, "parse_errors": 0}
    def start(self): self._running = True; t = threading.Thread(target=self._run, daemon=True); t.start(); return True
    def _run(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", self._port))
        sock.settimeout(1.0)
        while self._running:
            try:
                data, addr = sock.recvfrom(4096)
                self._stats["packets"] += 1
                sid = 1 if addr[1] % 2 == 1 else 2
                frames = self._parsers[sid].feed(data)
                for f in frames: self._frame_queues[sid].append(f)
                if self._on_frame and frames: self._on_frame(sid, frames[-1])
            except socket.timeout: pass
            except Exception: self._stats["parse_errors"] += 1
    def stop(self): self._running = False
    def get_all_frames(self): return {sid: list(q) for sid, q in self._frame_queues.items()}
    @property
    def parser_stats(self): return {sid: p.stats for sid, p in self._parsers.items()}
