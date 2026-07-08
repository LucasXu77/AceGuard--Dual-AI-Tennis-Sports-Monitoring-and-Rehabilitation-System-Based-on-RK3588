# ble_receiver.py ? WitMotion BLE Dual-Sensor Receiver for RK3588
# Matches exactly: WTSDCL (elbow=sensor 1) + WTSDCL_ra (wrist=sensor 2)
import asyncio, time, threading
from collections import deque
from typing import Dict, Callable, List
from wit_protocol import WitProtocolParser, IMUFrame

# Only these two sensors allowed
TARGET_SENSORS = {
    "WTSDCL": 1,       # elbow
    "WTSDCL_ra": 2,    # wrist
}

# WitMotion BLE GATT UUIDs
WIT_SERVICE_UUID = "0000ffe5-0000-1000-8000-00805f9a34fb"
WIT_NOTIFY_UUID  = "0000ffe4-0000-1000-8000-00805f9a34fb"

class WitMotionBLEReceiver:
    def __init__(self):
        self._sensor_ids = [1, 2]
        self._parsers = {1: WitProtocolParser(), 2: WitProtocolParser()}
        self._frame_queues = {1: deque(maxlen=5000), 2: deque(maxlen=5000)}
        self._lock = threading.Lock()
        self._running = False
        self._on_frame = None
        self._stats = {"notifications": 0, "parse_errors": 0}
        self._discovered: List[dict] = []

    @property
    def stats(self): return dict(self._stats)
    @property
    def discovered_sensors(self): return list(self._discovered)
    def set_callback(self, cb): self._on_frame = cb

    def start(self) -> bool:
        try:
            import bleak
        except ImportError:
            print("[BLE] bleak not installed ? pip3 install bleak")
            return False
        self._running = True
        self._thread = threading.Thread(target=self._run_ble, daemon=True)
        self._thread.start()
        return True

    def _run_ble(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._ble_main())
        except Exception as e:
            print(f"[BLE] Fatal: {e}")

    async def _ble_main(self):
        from bleak import BleakScanner, BleakClient

        print("[BLE] Scanning for WTSDCL sensors (5s)...")
        devices = await BleakScanner.discover(timeout=5.0)

        # Match ONLY target sensors by name
        matched = []
        for d in devices:
            if not d.name:
                continue
            sid = TARGET_SENSORS.get(d.name)
            if sid is None:
                continue
            matched.append({"name": d.name, "address": d.address, "sensor_id": sid})
            print(f"  [{sid}] {d.name} ({d.address})")

        if not matched:
            print("[BLE] No target sensors found (need: WTSDCL + WTSDCL_ra)")
            print("[BLE] Check: both powered ON? Blue LED blinking?")
            return

        # Deduplicate by sensor_id
        seen = set()
        unique = []
        for dev in matched:
            if dev["sensor_id"] not in seen:
                seen.add(dev["sensor_id"])
                unique.append(dev)

        self._discovered = unique
        if len(unique) < 2:
            print(f"[BLE] Single-sensor mode ({len(unique)} found)")

        print(f"[BLE] Connecting to {len(unique)} sensor(s)...")

        async def connect_sensor(dev):
            sid = dev["sensor_id"]
            addr = dev["address"]
            name = dev["name"]

            def make_cb(_sid):
                def cb(_char, data):
                    self._stats["notifications"] += 1
                    try:
                        parser = self._parsers[_sid]
                        frames = parser.feed_ble(bytes(data))
                        with self._lock:
                            for f in frames:
                                self._frame_queues[_sid].append(f)
                        if self._on_frame and frames:
                            self._on_frame(_sid, frames[-1])
                    except Exception:
                        self._stats["parse_errors"] += 1
                return cb

            try:
                async with BleakClient(addr, timeout=10.0) as client:
                    print(f"[BLE] Sensor {sid} ({name}): connected")
                    await client.start_notify(WIT_NOTIFY_UUID, make_cb(sid))
                    print(f"[BLE] Sensor {sid}: streaming data")
                    while self._running and client.is_connected:
                        await asyncio.sleep(0.5)
                    print(f"[BLE] Sensor {sid}: disconnected")
            except Exception as e:
                print(f"[BLE] Sensor {sid} ({name}): error ? {e}")

        tasks = [asyncio.create_task(connect_sensor(dev)) for dev in unique]
        try:
            await asyncio.gather(*tasks)
        except asyncio.CancelledError:
            pass

    def stop(self):
        self._running = False

    def get_frames(self, sensor_id: int) -> list:
        with self._lock:
            frames = list(self._frame_queues[sensor_id])
            self._frame_queues[sensor_id].clear()
            return frames

    def get_all_frames(self) -> Dict[int, list]:
        with self._lock:
            result = {}
            for sid in self._sensor_ids:
                result[sid] = list(self._frame_queues[sid])
                self._frame_queues[sid].clear()
            return result

    @property
    def parser_stats(self) -> dict:
        return {sid: p.stats for sid, p in self._parsers.items()}
