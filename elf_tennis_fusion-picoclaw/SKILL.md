---
name: tennis-coach
description: 网球AI教练 + 通用AI对话。唤醒后说网球词汇进入训练模式，说"聊天"进入自由对话。
entrypoint: "python3 /home/elf/elf_tennis_fusion/mcp_server.py"
auto_start: false
---

# ELF AI 语音助手

## 使用方式

```
"小智"                    → 唤醒 PicoClaw

情况1: 网球训练模式
  "开始记录" 或 "录制训练视频"     → 摄像头录制
  "分析视频" 或 "看看动作"        → 姿态分析+受伤风险
  "我的肩膀怎么样"               → AI网球教练 (带分析上下文)
  "启动IMU"                     → 蓝牙连接传感器
  "传感器状态怎么样"              → 实时数据

情况2: 通用AI对话
  "你好，我们来聊天吧"            → 进入自由对话
  "写首诗"                      → 通用LLM
  "今天天气怎么样"               → 通用LLM
  "帮我解释一下量子力学"          → 通用LLM
```

## 路由逻辑

所有语音文本 → `tennis_voice_route` → 自动判断意图：
- 含"录制/记录/录像" → tennis_record
- 含"分析/看看动作" → tennis_analyze
- 含"IMU/传感器" → tennis_imu_start/stop
- 含"肩膀/膝盖/受伤/动作" → tennis_chat (带生物力学上下文)
- 含"聊天/聊聊/hello" 或其他 → tennis_general_chat (直接LLM)

## 依赖

- Flask 后端: `bash /home/elf/elf_tennis_fusion/start.sh --mcp`
- RKLLM 服务: 自动启动 (端口8080)
