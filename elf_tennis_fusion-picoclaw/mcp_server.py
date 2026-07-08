#!/usr/bin/env python3
"""
mcp_server.py -- MCP Server for ELF Tennis Fusion
Protocol: JSON-RPC 2.0 over stdio (stdin/stdout)
Zero dependencies -- pure Python stdlib.

Exposes 7 tools for PicoClaw:
  tennis_analyze    -- Analyze tennis video (pose estimation + injury risk)
  tennis_chat       -- Chat with AI coach (LLM on RK3588 NPU)
  tennis_status     -- Check analysis/IMU/system status
  tennis_results    -- Get latest analysis results
  tennis_record     -- Record video from camera
  tennis_imu_start  -- Start IMU BLE acquisition
  tennis_imu_stop   -- Stop IMU acquisition

Usage:
  python3 mcp_server.py
  (PicoClaw spawns this as a subprocess, communicates via stdin/stdout)
"""

import sys, os, json, uuid, time, threading, urllib.request, urllib.error

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
sys.path.insert(0, os.path.join(SCRIPT_DIR, "vision"))
sys.path.insert(0, os.path.join(SCRIPT_DIR, "imu"))

FLASK_BASE = os.environ.get("SPJURY_URL", "http://127.0.0.1:5001")
LLM_URL    = os.environ.get("RKLLM_URL", "http://127.0.0.1:8080/rkllm_chat")
OUTPUT_DIR = os.path.join(SCRIPT_DIR, "outputs")
UPLOAD_DIR = os.path.join(SCRIPT_DIR, "uploads")
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)

# ---- MCP JSON-RPC helpers ----
def _read_msg():
    """Read a single JSON-RPC message from stdin (line-delimited)."""
    while True:
        line = sys.stdin.readline()
        if not line:
            sys.exit(0)
        line = line.strip()
        if line:
            return json.loads(line)

def _write_msg(obj):
    """Write a JSON-RPC response to stdout."""
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()

def _ok(_id, result):
    _write_msg({"jsonrpc": "2.0", "id": _id, "result": result})

def _err(_id, code, message):
    _write_msg({"jsonrpc": "2.0", "id": _id, "error": {"code": code, "message": message}})

# ---- HTTP helper ----
def _http(method, path, body=None, timeout=120):
    """Call the Flask backend."""
    url = f"{FLASK_BASE}{path}"
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method=method,
        headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return {"error": f"HTTP {e.code}: {e.reason}"}
    except Exception as e:
        return {"error": str(e)}

# ---- Tool implementations ----

def tool_analyze(args):
    """Analyze a tennis video file. args: {video_path, sport?}"""
    video_path = args.get("video_path", "")
    sport = args.get("sport", "tennis")

    if not video_path or not os.path.exists(video_path):
        return {"error": f"Video not found: {video_path}"}

    task_id = uuid.uuid4().hex[:12]
    out_dir = os.path.join(OUTPUT_DIR, task_id)

    try:
        from analyze_video import analyze
        results, out = analyze(video_path, out_dir)

        summary = results.get("summary", {})
        suggestions = results.get("suggestions", [])
        risk_factors = []
        for s in suggestions[:5]:
            risk_factors.append({
                "injury": s.get("injury", "?"),
                "severity": s.get("severity", "?"),
                "factor": s.get("factor", "?"),
                "recommendations": s.get("suggestions", [])[:3],
            })

        return {
            "task_id": task_id,
            "total_frames": summary.get("total_frames", 0),
            "average_risk": summary.get("average_risk", 0),
            "max_risk": summary.get("max_risk", 0),
            "overall_risk": summary.get("overall_risk", "?"),
            "risk_factors": risk_factors,
            "output_dir": out,
            "video": results.get("video_path", ""),
            "graphs": [g.get("url", "") for g in results.get("graphs", [])],
        }
    except Exception as e:
        return {"error": str(e)}

def tool_chat(args):
    """Chat with AI coach. args: {message, context?}"""
    message = args.get("message", "").strip()
    if not message:
        return {"error": "Empty message"}

    # Build system prompt from context
    context = args.get("context", "")
    sys_prompt = (
        "你是专业网球生物力学教练和运动医学顾问。请用中文回复，简洁实用，给出具体可操作的改进建议。"
    )
    if context:
        sys_prompt += f"\n\n分析数据:\n{context}"

    messages = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": message},
    ]

    # Try Flask proxy first, then direct LLM
    resp = _http("POST", "/api/chat", {"messages": messages})
    if "error" in resp:
        # Fallback: direct LLM call
        try:
            payload = json.dumps({"messages": messages, "max_tokens": 600, "temperature": 0.7}).encode()
            req = urllib.request.Request(LLM_URL, data=payload,
                headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=120) as r:
                result = json.loads(r.read().decode())
            choices = result.get("choices", [])
            if choices:
                return {"answer": choices[-1].get("message", {}).get("content", "").strip()}
        except Exception as e:
            return {"error": f"LLM unavailable: {e}"}
    return {"answer": resp.get("answer", resp.get("error", "no response"))}

def tool_status(args):
    """Get system status. args: {task_id?}"""
    task_id = args.get("task_id", "")
    status = {
        "flask": "unknown",
        "llm": "unknown",
        "imu_running": False,
        "camera": os.path.exists("/dev/video11"),
    }

    # Check Flask
    try:
        resp = _http("GET", "/api/config")
        if "error" not in resp:
            status["flask"] = "ok"
            status["imu_running"] = resp.get("imu_available", False)
    except:
        status["flask"] = "unreachable"

    # Check LLM
    try:
        payload = json.dumps({"messages":[{"role":"user","content":"ping"}],"max_tokens":1}).encode()
        req = urllib.request.Request(LLM_URL, data=payload, method="POST",
            headers={"Content-Type":"application/json"})
        urllib.request.urlopen(req, timeout=5)
        status["llm"] = "ok"
    except:
        status["llm"] = "unreachable"

    # Task status
    if task_id:
        resp = _http("GET", f"/api/status/{task_id}")
        status["task"] = resp
    else:
        resp = _http("GET", "/api/imu/status")
        if "error" not in resp:
            status["imu"] = resp

    return status

def tool_results(args):
    """Get latest analysis results. args: {task_id}"""
    task_id = args.get("task_id", "")
    if not task_id:
        return {"error": "task_id required"}

    resp = _http("GET", f"/api/results/{task_id}")
    return resp

def tool_record(args):
    """Record video from camera. args: {duration?, width?, height?}"""
    duration = args.get("duration", 10)
    width = args.get("width", 1280)
    height = args.get("height", 720)

    task_id = uuid.uuid4().hex[:12]
    output_path = os.path.join(UPLOAD_DIR, f"record_{task_id}.mp4")

    try:
        from vision.camera_recorder import CameraRecorder
        rec = CameraRecorder(device="/dev/video11", width=width, height=height, fps=15)
        rec.start(output_path, duration_sec=duration)
        return {
            "task_id": task_id,
            "video_path": output_path,
            "duration": duration,
            "size_mb": round(os.path.getsize(output_path) / 1024 / 1024, 1) if os.path.exists(output_path) else 0,
        }
    except Exception as e:
        return {"error": str(e)}

def tool_imu_start(args):
    """Start IMU BLE acquisition. args: {elite?}"""
    resp = _http("POST", "/api/imu/start", {"elite": args.get("elite", False)})
    return resp

def tool_imu_stop(args):
    """Stop IMU acquisition."""
    resp = _http("POST", "/api/imu/stop")
    return resp

# ---- Tool registry
def tool_general_chat(args):
    """General-purpose chat with the LLM (poems, questions, casual conversation)."""
    message = args.get("message", "").strip()
    if not message:
        return {"error": "Empty message"}

    messages = [{"role": "user", "content": message}]

    try:
        payload = json.dumps({"messages": messages, "max_tokens": 600, "temperature": 0.7}).encode()
        req = urllib.request.Request(LLM_URL, data=payload,
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=120) as r:
            result = json.loads(r.read().decode())
        choices = result.get("choices", [])
        if choices:
            return {"answer": choices[-1].get("message", {}).get("content", "").strip()}
    except Exception as e:
        return {"error": f"LLM unavailable: {e}"}
    return {"error": "No response from LLM"}


# ---- Smart Voice Router ----
TENNIS_KEYWORDS = {
    "record": ["录制", "记录", "录像", "拍摄", "录视频", "record"],
    "analyze": ["分析", "analyze", "看看", "检查动作"],
    "chat":    ["聊天", "聊聊", "说话", "对话", "chat", "hello", "你好呀"],
    "imu_start": ["启动IMU", "开始传感器", "连接传感器", "imu start"],
    "imu_stop":  ["停止IMU", "关闭传感器", "imu stop"],
    "status": ["状态", "怎么样", "多少", "status"],
}

def tool_voice_route(args):
    """Smart voice router: tennis keywords -> tennis tools, rest -> general LLM chat."""
    text = args.get("text", "").strip()
    if not text:
        return {"mode": "chat", "answer": "您好，请问需要什么帮助？"}

    text_lower = text.lower()

    # Check each keyword group (priority order)
    # 1. Tennis record
    for kw in TENNIS_KEYWORDS["record"]:
        if kw in text_lower or kw in text:
            dur = args.get("duration", 10)
            return tool_record({"duration": dur})

    # 2. Tennis analyze
    for kw in TENNIS_KEYWORDS["analyze"]:
        if kw in text_lower or kw in text:
            # Try to find a video path
            video_path = args.get("video_path", "")
            if not video_path:
                # Look for most recent recording
                import glob
                files = sorted(glob.glob(os.path.join(UPLOAD_DIR, "record_*.mp4")), key=os.path.getmtime, reverse=True)
                if files:
                    video_path = files[0]
            if video_path and os.path.exists(video_path):
                return tool_analyze({"video_path": video_path})
            else:
                return {"mode": "analyze", "error": "没有找到视频文件，请先说'录制训练视频'"}

    # 3. IMU start
    for kw in TENNIS_KEYWORDS["imu_start"]:
        if kw in text_lower:
            return tool_imu_start({})

    # 4. IMU stop
    for kw in TENNIS_KEYWORDS["imu_stop"]:
        if kw in text_lower:
            return tool_imu_stop({})

    # 5. Status
    for kw in TENNIS_KEYWORDS["status"]:
        if kw in text_lower:
            return tool_status({})

    # 6. Tennis coach chat (biomechanics context)
    tennis_clues = ["肩膀", "膝盖", "手肘", "受伤", "风险", "改进", "动作", "姿势",
                    "发球", "正手", "反手", "挥拍", "网球", "training", "injury",
                    "forehand", "backhand", "serve", "shoulder", "knee", "elbow"]
    for clue in tennis_clues:
        if clue in text_lower or clue in text:
            # Try to get last analysis results as context
            context = ""
            last = _http("GET", "/api/results/latest")
            if isinstance(last, dict) and "summary" in last:
                s = last.get("summary", {})
                context = f"AvgRisk:{s.get('average_risk','?')}/100 Peak:{s.get('max_risk','?')}/100 Level:{s.get('overall_risk','?')}"
            return tool_chat({"message": text, "context": context})

    # 7. DEFAULT: general LLM chat (poems, questions, casual)
    return tool_general_chat({"message": text})

# ---- Tool registry ----
TOOLS = {
    "tennis_voice_route": {
        "description": "智能语音路由入口。PicoClaw将所有用户语音文本发送到此工具，自动判断意图：录制/分析→网球工具，网球问题→AI教练，其他→通用AI对话。输入: text(用户说的话)",
        "handler": tool_voice_route,
    },
    "tennis_analyze": {
        "description": "分析网球视频，使用MediaPipe姿态估计进行生物力学评估，输出受伤风险评估和改进建议。输入: video_path(板端视频路径), sport(默认tennis)",
        "handler": tool_analyze,
    },
    "tennis_chat": {
        "description": "与AI网球教练对话。使用RK3588 NPU上的Qwen2-VL大模型进行中文回复。输入: message(用户消息), context(可选,分析结果上下文)",
        "handler": tool_chat,
    },
    "tennis_status": {
        "description": "检查系统状态：Flask后端、LLM引擎、IMU传感器、摄像头是否就绪。输入: task_id(可选,查询特定分析任务)",
        "handler": tool_status,
    },
    "tennis_results": {
        "description": "获取分析结果详情，包括风险评分、损伤类型、改进建议。输入: task_id(必填)",
        "handler": tool_results,
    },
    "tennis_record": {
        "description": "从OV13855摄像头录制视频。输入: duration(秒,默认10), width(默认1280), height(默认720)",
        "handler": tool_record,
    },
    "tennis_imu_start": {
        "description": "启动维特蓝牙IMU传感器采集(手肘+手腕)。输入: elite(可选,使用精英基准评分)",
        "handler": tool_imu_start,
    },
    "tennis_general_chat": {
        "description": "通用AI对话（写诗、问答、闲聊等），直接与RK3588 NPU上的Qwen大模型对话。输入: message(用户消息)",
        "handler": tool_general_chat,
    },
    "tennis_imu_stop": {
        "description": "停止IMU传感器采集并返回采集摘要。",
        "handler": tool_imu_stop,
    },
}

# ---- MCP Protocol Handlers ----

def handle_initialize(_id, params):
    return {
        "protocolVersion": "2024-11-05",
        "capabilities": {
            "tools": {},
        },
        "serverInfo": {
            "name": "elf-tennis-fusion",
            "version": "1.0.0",
        },
    }

def handle_tools_list(_id, params):
    tools = []
    for name, info in TOOLS.items():
        tools.append({
            "name": name,
            "description": info["description"],
            "inputSchema": {
                "type": "object",
                "properties": {
                    "video_path": {"type": "string", "description": "Path to video file on the board"},
                    "message": {"type": "string", "description": "Chat message"},
                    "context": {"type": "string", "description": "Analysis context for chat"},
                    "task_id": {"type": "string", "description": "Task ID"},
                    "duration": {"type": "integer", "description": "Recording duration in seconds"},
                    "sport": {"type": "string", "description": "Sport type"},
                    "elite": {"type": "boolean", "description": "Use elite benchmarks"},
                },
            },
        })
    return {"tools": tools}

def handle_tools_call(_id, params):
    tool_name = params.get("name", "")
    tool_args = params.get("arguments", {})
    if tool_name not in TOOLS:
        return {"content": [{"type": "text", "text": f"Unknown tool: {tool_name}"}], "isError": True}
    try:
        result = TOOLS[tool_name]["handler"](tool_args)
        return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2)}]}
    except Exception as e:
        return {"content": [{"type": "text", "text": f"Error: {e}"}], "isError": True}

METHODS = {
    "initialize": handle_initialize,
    "tools/list": handle_tools_list,
    "tools/call": handle_tools_call,
}

# ---- Main Loop ----
def main():
    while True:
        try:
            msg = _read_msg()
        except (json.JSONDecodeError, EOFError):
            continue

        _id = msg.get("id")
        method = msg.get("method", "")

        # Handle notifications (no id)
        if _id is None:
            if method == "notifications/initialized":
                continue
            continue

        if method not in METHODS:
            _err(_id, -32601, f"Method not found: {method}")
            continue

        try:
            result = METHODS[method](_id, msg.get("params", {}))
            _ok(_id, result)
        except Exception as e:
            _err(_id, -32603, str(e))

if __name__ == "__main__":
    main()


