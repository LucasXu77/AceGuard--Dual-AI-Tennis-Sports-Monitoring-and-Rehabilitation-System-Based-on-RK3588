#!/usr/bin/env python3
"""analyze_video.py — Direct Tennis Video Analysis Pipeline
Usage:  python3 analyze_video.py video.mp4 [--sport tennis] [--chat]
Output: annotated video, charts, JSON, text summary + optional LLM chat
"""
import sys, os, json, time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
sys.path.insert(0, os.path.join(SCRIPT_DIR, "vision"))
sys.path.insert(0, os.path.join(SCRIPT_DIR, "imu"))

from vision.analyzers.tennis_module import TennisBiomechanicsAnalyzer


def analyze(video_path, output_dir=None):
    if output_dir is None:
        base = os.path.splitext(os.path.basename(video_path))[0]
        output_dir = os.path.join(SCRIPT_DIR, "outputs", base)
    os.makedirs(output_dir, exist_ok=True)
    print(f"[Analyze] Video: {video_path}")
    print(f"[Analyze] Output: {output_dir}")
    print("[Analyze] Running MediaPipe pose estimation...")
    t0 = time.time()
    analyzer = TennisBiomechanicsAnalyzer()
    def progress(pct):
        if pct - progress.last >= 20:
            print(f"  ... {pct}%")
            progress.last = pct
    progress.last = 0
    results = analyzer.analyze_video(video_path, output_dir, progress_callback=progress)
    print(f"[Analyze] Done in {time.time()-t0:.0f}s")
    return results, output_dir


def print_summary(results):
    s = results.get("summary", {})
    suggestions = results.get("suggestions", [])
    print()
    print("=" * 55)
    print("  TENNIS BIOMECHANICS ANALYSIS")
    print("=" * 55)
    print(f"  Frames analyzed:  {s.get('total_frames', '?')}")
    print(f"  Average risk:     {s.get('average_risk', '?')}/100")
    print(f"  Peak risk:        {s.get('max_risk', '?')}/100")
    print(f"  Overall risk:     {s.get('overall_risk', '?')}")
    print()
    if suggestions:
        print(f"  Risk factors detected: {len(suggestions)}")
        for sug in suggestions:
            print(f"    [{sug.get('severity','?')}] {sug.get('injury','?')} — {sug.get('factor','?')}")
            for rec in sug.get("suggestions", [])[:3]:
                print(f"       • {rec}")
            print()
    else:
        print("  No significant risk factors detected.")
        print()
    print("  Outputs:")
    print(f"    Video:  {results.get('video_path', '?')}")
    for g in results.get("graphs", []):
        print(f"    Chart:  {g.get('name', '?')} → {g.get('url', '?')}")
    print()


def build_llm_prompt(results):
    s = results.get("summary", {})
    suggestions = results.get("suggestions", [])

    parts = [
        "你是专业网球生物力学教练和运动医学顾问。请用中文分析以下数据，给出完整评估。",
        "",
        "一、基本数据",
        f"  帧数：{s.get('total_frames','?')}  均险：{s.get('average_risk','?')}/100  峰险：{s.get('max_risk','?')}/100  等级：{s.get('overall_risk','?')}",
    ]

    if suggestions:
        parts.append("")
        parts.append(f"二、风险因素（共{len(suggestions)}项）")
        for i, sug in enumerate(suggestions[:5], 1):
            sev = sug.get('severity','?')
            inj = sug.get('injury','?')
            fac = sug.get('factor','?')
            freq = sug.get('occurrences','?')
            recs = sug.get('suggestions',[])[:2]
            parts.append(f"  [{sev}] {fac} ({freq}帧)")
            for r in recs:
                parts.append(f"    ·{r}")

    parts.append("")
    parts.append("三、请从以下维度回复（中文）：")
    parts.append("1. 整体技术评估：当前动作模式的主要问题和优势")
    parts.append("2. 受伤风险分析：最需关注的部位和风险等级")
    parts.append("3. 优先级排序：按紧急程度排列需纠正的动作问题")
    parts.append("4. 训练建议：针对性技术改进和体能康复方案（至少5条，具体可操作）")
    parts.append("5. 进阶指导：短期(1-2周)和中期(1-3月)阶段性目标")

    return "\n".join(parts)


def send_to_llm(prompt, llm_url="http://127.0.0.1:8080/rkllm_chat"):
    import urllib.request
    payload = json.dumps({
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 600,
        "temperature": 0.7
    }).encode("utf-8")
    print("[LLM] Sending analysis to AI coach...")
    req = urllib.request.Request(llm_url, data=payload,
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            result = json.loads(r.read().decode("utf-8"))
        answer = result.get("choices", [{}])[-1].get("message", {}).get("content", "")
        return answer.strip()
    except Exception as e:
        return f"[LLM unavailable: {e}]"


def main():
    import argparse
    p = argparse.ArgumentParser(description="Tennis Video Biomechanics Analyzer")
    p.add_argument("video", help="Path to video file")
    p.add_argument("--output", "-o", help="Output directory")
    p.add_argument("--sport", default="tennis")
    p.add_argument("--chat", action="store_true", help="Send results to LLM coach")
    p.add_argument("--llm-url", default="http://127.0.0.1:8080/rkllm_chat")
    p.add_argument("--json", action="store_true", help="Output JSON only")
    args = p.parse_args()

    if not os.path.exists(args.video):
        print(f"ERROR: Video not found: {args.video}")
        sys.exit(1)

    results, out_dir = analyze(args.video, args.output)
    json_path = os.path.join(out_dir, "analysis.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        print_summary(results)

    if args.chat:
        prompt = build_llm_prompt(results)
        print("-" * 55)
        print("[Prompt to LLM]:")
        print(prompt[:500] + "..." if len(prompt) > 500 else prompt)
        print("-" * 55)
        answer = send_to_llm(prompt, args.llm_url)
        print()
        print("=" * 55)
        print("  AI COACH FEEDBACK")
        print("=" * 55)
        print(answer)
        print()


if __name__ == "__main__":
    main()