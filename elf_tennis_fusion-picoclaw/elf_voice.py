#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import subprocess, sys, os, io, json, threading, time, queue

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", write_through=True)
import builtins as _bi
_orig_print = _bi.print
def _flush_print(*a, **kw):
    kw.setdefault("flush", True)
    _orig_print(*a, **kw)
_bi.print = _flush_print

PICOCLAW = "/usr/bin/picoclaw"
SCRIPT_DIR = "/home/elf/elf_tennis_fusion"
MODEL_PATH = "/home/elf/vosk-model/vosk-model-small-cn-0.22"

QUIT_WORDS = {"quit", "exit", "退出", "再见", "停止", "拜拜"}
UI_TRIGGERS = ["打开网页", "打开界面", "显示界面", "图形界面", "桌面", "打开"]

SKIP_KEYWORDS = [
    "DBG ", "INF ", "WRN ", "ERR ", "Registered", "Created implicit",
    "System prompt", "configured streaming", "TZ environment", "Time zone",
    "ZONEINFO", "Type: function", "Description:", "Parameters:",
    "required:", "properties:", "Debug mode",
]

def mute_stderr():
    old = os.dup(2)
    os.dup2(os.open(os.devnull, os.O_WRONLY), 2)
    return old

def unmute_stderr(old):
    os.dup2(old, 2)
    os.close(old)

def find_mic_index():
    old = mute_stderr()
    try:
        import pyaudio
        p = pyaudio.PyAudio()
        for i in range(p.get_device_count()):
            info = p.get_device_info_by_index(i)
            if info.get("maxInputChannels", 0) > 0:
                if "nau8822" in info.get("name", ""):
                    p.terminate()
                    return i
        p.terminate()
        return 1
    finally:
        unmute_stderr(old)

def parse_response(output):
    for line in output.split("\n"):
        s = line.strip()
        if any(k in s for k in SKIP_KEYWORDS): continue
        if len(s) < 4: continue
        if s.startswith("[") or "ZONEINFO" in s: continue
        if "Interactive mode" in s or "Goodbye" in s or "Closing" in s: continue
        if s.startswith("\U0001f99e") or s.startswith(":"):
            txt = s
            if txt.startswith("\U0001f99e"): txt = txt[1:].strip()
            if txt.startswith(":"): txt = txt[1:].strip()
            if txt: return txt
    return None


def ensure_services():
    import urllib.request, time, socket
    # 1. RKLLM on :8080
    try:
        urllib.request.urlopen("http://127.0.0.1:8080/rkllm_chat", timeout=2)
    except:
        print("  [Starting RKLLM NPU...]")
        rkllm_dir = "/home/elf/qwen2_vl/rknn-llm-main/examples/rkllm_server_demo"
        env = os.environ.copy()
        env["LD_LIBRARY_PATH"] = rkllm_dir + "/lib:/usr/lib:" + env.get("LD_LIBRARY_PATH", "")
        subprocess.Popen(["python3", rkllm_dir + "/rkllm_server/flask_server.py",
            "--rkllm_model_path", "/home/elf/models/Qwen2-VL-2B-Instruct.rkllm",
            "--target_platform", "rk3588"],
            cwd=rkllm_dir, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True)
        for _ in range(15):
            time.sleep(2)
            try:
                urllib.request.urlopen("http://127.0.0.1:8080/rkllm_chat", timeout=2)
                print("  [RKLLM ready]")
                break
            except:
                pass
    # 2. llm_proxy on :8081
    try:
        urllib.request.urlopen("http://127.0.0.1:8081/v1/models", timeout=2)
    except:
        print("  [Starting LLM proxy...]")
        subprocess.Popen(["python3", SCRIPT_DIR + "/llm_proxy.py"],
            cwd=SCRIPT_DIR, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2)
    # SSL proxy not needed (direct llm_proxy)

def call_picoclaw(text):
    try:
        import urllib.request, json as _json
        payload = _json.dumps({
            "model": "local-qwen",
            "messages": [{"role": "user", "content": text}]
        }).encode()
        req = urllib.request.Request("http://127.0.0.1:8081/v1/chat/completions",
            data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = _json.loads(r.read())
        answer = data["choices"][-1]["message"]["content"]
        if answer.startswith(":"):
            answer = answer[1:].strip()
        return answer or "(empty)"
    except Exception as e:
        return f"[LLM error: {str(e)[:60]}]"

ai_queue = queue.Queue()

def ai_worker(text):
    ai_queue.put(call_picoclaw(text))

def matches_ui(text):
    for t in UI_TRIGGERS:
        if t in text:
            return True
    return False

def voice_mode():
    ensure_services()
    print("=" * 50)
    print("  ELF Tennis Fusion - Voice Mode (Vosk)")
    print("=" * 50)
    pa = stream = None

    try:
        import vosk, pyaudio
    except ImportError as e:
        print("  [Missing: " + str(e) + "]"); return

    if not os.path.exists(MODEL_PATH):
        print("  [Model not found]"); return

    old = mute_stderr()
    try:
        mic_idx = find_mic_index()
        model = vosk.Model(MODEL_PATH)
        rec = vosk.KaldiRecognizer(model, 16000)
        rec.SetWords(True)
        pa = pyaudio.PyAudio()
        # Small chunk = 32ms latency, non-blocking feel
        stream = pa.open(format=pyaudio.paInt16, channels=1, rate=16000,
                         input=True, frames_per_buffer=512,
                         input_device_index=mic_idx)
        stream.start_stream()
    finally:
        unmute_stderr(old)

    print("  Mic: device #" + str(mic_idx) + " (nau8822)")
    print("  >>> Ready! Speak now <<<")
    print("  (quit=exit | UIdisplay=launch desktop)")
    print()

    ai_thread = None
    cooldown_until = 0

    # Buffer for accumulating audio chunks for Vosk
    buf = b""

    try:
        while True:
            # Check for AI response
            try:
                resp = ai_queue.get_nowait()
                sys.stdout.write("\r                    \r")
                sys.stdout.flush()
                print("  [AI] " + resp)
                ai_thread = None
            except queue.Empty:
                pass

            # Small blocking read (32ms)
            try:
                data = stream.read(512, exception_on_overflow=False)
            except Exception:
                continue

            # Accumulate into Vosk (needs bigger chunks)
            buf += data
            if len(buf) < 4000:
                continue
            chunk = buf[:4000]
            buf = buf[4000:]

            # Check AI status periodically
            if ai_thread and not ai_thread.is_alive():
                try:
                    resp = ai_queue.get_nowait()
                    sys.stdout.write("\r                    \r")
                    sys.stdout.flush()
                    print("  [AI] " + resp)
                except queue.Empty:
                    pass
                ai_thread = None

            if time.time() < cooldown_until:
                if rec.AcceptWaveform(chunk):
                    rec.Reset()
                continue

            if rec.AcceptWaveform(chunk):
                result = json.loads(rec.Result())
                text = result.get("text", "").strip()
                if text:
                    if any(c >= '\u4e00' and c <= '\u9fff' for c in text):
                        text = text.replace(" ", "")
                    if len(text) < 2:
                        rec.Reset(); continue
                    print("  [Heard] " + text)

                    if text in QUIT_WORDS:
                        print("  Goodbye!"); break

                    if matches_ui(text):
                        print("  [Launching desktop UI...]")
                        subprocess.Popen(
                            ["bash", os.path.join(SCRIPT_DIR, "start.sh"), "--kiosk"],
                            cwd=SCRIPT_DIR, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        cooldown_until = time.time() + 3.0
                        rec.Reset()
                        continue

                    if ai_thread and ai_thread.is_alive():
                        print("  [AI busy, skip]")
                    else:
                        ai_thread = threading.Thread(target=ai_worker, args=(text,), daemon=True)
                        ai_thread.start()
                    print("  [Thinking...]", end="")
                    sys.stdout.flush()
                    cooldown_until = time.time() + 2.0
                    rec.Reset()
    except KeyboardInterrupt:
        print("\n  Goodbye!")
    finally:
        if stream:
            stream.stop_stream(); stream.close()
        if pa:
            pa.terminate()

def keyboard_mode():
    ensure_services()
    print("=" * 50)
    print("  ELF Tennis Fusion - Keyboard Mode")
    print("=" * 50)
    print()
    while True:
        try:
            text = input("  [You] ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n  Goodbye!"); break
        if not text: continue
        if text in QUIT_WORDS:
            print("  Goodbye!"); break
        if matches_ui(text):
            print("  [Launching desktop UI...]")
            subprocess.Popen(["bash", os.path.join(SCRIPT_DIR, "start.sh"), "--kiosk"],
                           cwd=SCRIPT_DIR, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            continue
        print("=" * 50)
        print("  [You] " + text)
        print("=" * 50)
        print("  [AI] " + call_picoclaw(text))
        print()

if __name__ == "__main__":
    if "--voice" in sys.argv:
        voice_mode()
    elif "--text" in sys.argv:
        idx = sys.argv.index("--text")
        msg = " ".join(sys.argv[idx+1:])
        ensure_services()
        print("=" * 50)
        print("  [You] " + msg)
        print("=" * 50)
        print("  [AI] " + call_picoclaw(msg))
    else:
        keyboard_mode()