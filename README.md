# AceGuard--Dual-AI-Tennis-Sports-Monitoring-and-Rehabilitation-System-Based-on-RK3588
本系统提出基于端边云协同架构的专业网球运动监测康复解决方案，以RK3588为主控核心，面向运动员、教练及医学团队，实现高精度动作捕捉、实时生物力学分析与损伤即时预警。端侧采用轻量化IMU模块化部署于腕部、肘部等，通过副控RK3506滤波预处理后回传ELF2，同时支持语音唤醒RK3506全过程记录；边缘侧集成经过RAG处理的Qwen大语言模型医学知识库、PaAno网络异常检测，联合YOLOv8-pose和自行训练的YOLOv26-tennis、轻量级U-Net架构的TrackNet网球场视觉模型实现本地多模态推理，即时评估动作规范性并进行预警语音播报、生成损伤风险图，通过PyQt设计了用户友好型的交互界面；云端通过MQTT发送训练数据及分析结果，并开发UI展现运动轨迹，辅助动作纠正。
# AceGuard--Dual-AI-Tennis-Sports-Monitoring-and-Rehabilitation-System-Based-on-RK3588

> **ELF Tennis Fusion · PicoClaw 封装**
> 端-边-云协同架构 | 双模IMU + 视觉融合 | RK3588 NPU 本地推理 | 语音 AI 教练

---

## 目录

- [系统概述](#系统概述)
- [硬件架构](#硬件架构)
- [软件架构](#软件架构)
- [快速开始](#快速开始)
- [模块说明](#模块说明)
  - [IMU 采集管线](#imu-采集管线)
  - [视觉分析管线](#视觉分析管线)
  - [AI 教练对话](#ai-教练对话)
  - [PicoClaw MCP 服务](#picoclaw-mcp-服务)
  - [PyQt5 桌面界面](#pyqt5-桌面界面)
- [RK3506 副控固件](#rk3506-副控固件)
- [配置说明](#配置说明)
- [API 接口](#api-接口)
- [依赖清单](#依赖清单)
- [目录结构](#目录结构)

---

## 系统概述

AceGuard 是一套面向网球运动的嵌入式智能监测康复系统。系统以 **RK3588** 为主控核心，**RK3506** 为副控预处理单元，集成双路 IMU 惯性传感与多网络视觉分析，实现高精度动作捕捉、实时生物力学评估与 AI 辅助训练。

### 核心能力

| 层面 | 功能 | 技术实现 |
|------|------|----------|
| **传感采集** | 8路 9 轴 IMU @100Hz | BLE 5.0 / RK3506 串口转发 |
| **姿态解算** | 四元数 + 欧拉角输出 | SG 滤波 → Madgwick AHRS |
| **击球分类** | 发球/正手/反手/截击/削球 | StrokeClassifier（自适应采样率） |
| **六维评分** | 对照精英/业余基准打分 | ReferenceScorer |
| **视觉姿态** | 33 个人体关键点 | YOLOv8-pose → MediaPipe Pose |
| **球轨迹追踪** | 网球小目标检测 + 热力图回归 | YOLOv26 + TrackNet v3.7 |
| **生物力学** | 7 项关节指标 | 肘屈角/肩外展角/膝屈角/躯干侧倾/髋肩分离角 + 角速度 |
| **损伤预警** | 5 类高风险动作识别 | 肩峰撞击/网球肘/肩袖损伤/膝关节劳损/下背部拉伤 |
| **AI 教练** | 离线语音对话 + 个性化建议 | Vosk STT → Qwen2-VL-2B (RK3588 NPU) |
| **云端同步** | 训练数据 + 分析结果上传 | MQTT (paho-mqtt) |

---

## 硬件架构

```
┌─────────────────────────────────────────────────────┐
│  端侧 (End)                                          │
│  ┌──────────┐   ┌──────────┐   ┌──────────────────┐ │
│  │ 腕部 IMU  │   │ 肘部 IMU  │   │  OV13855 摄像头   │ │
│  │ BLE/WiFi  │   │ BLE/WiFi  │   │  1280×720 @15fps │ │
│  └────┬─────┘   └────┬─────┘   └────────┬─────────┘ │
│       └───────┬──────┘                  │           │
│               │                         │           │
│  ┌────────────▼─────────────────────────▼─────────┐ │
│  │         RK3506 副控 (语音唤醒 + 预处理)          │ │
│  │  CI1302 语音芯片 ←→ MPU6050 8路采集 + 滤波     │ │
│  └──────────────────────┬─────────────────────────┘ │
└─────────────────────────┼───────────────────────────┘
                          │ UART 转发
┌─────────────────────────▼───────────────────────────┐
│  边缘侧 (Edge) - RK3588                              │
│  ┌────────────────────────────────────────────────┐ │
│  │  NPU: YOLO 系列 + TrackNet + Qwen2-VL (W8A8)  │ │
│  │  CPU: MediaPipe Pose + Madgwick AHRS + SG 滤波 │ │
│  │  RAM: 4-8 GB LPDDR4x                           │ │
│  └────────────────────────────────────────────────┘ │
└──────────────────────┬──────────────────────────────┘
                       │ MQTT (可选)
┌──────────────────────▼──────────────────────────────┐
│  云端 (Cloud)                                        │
│  时序数据库 + 训练数据追溯 + 三维轨迹可视化          │
└─────────────────────────────────────────────────────┘
```

---

## 软件架构

```
┌──────────────────────────────────────────────────────┐
│                   PyQt5 桌面界面 (6 标签页)             │
│   Home | Vision YOLO | LLM Chat | Sports AI |        │
│   IMU Fusion | Settings                              │
└────────┬──────────────────────────────┬──────────────┘
         │                              │
    ┌────▼────┐                    ┌────▼────────────┐
    │ Flask   │ ←─── HTTP ───→    │ PicoClaw MCP    │
    │ :5001   │                    │ (JSON-RPC/stdio)│
    │ app.py  │                    │ mcp_server.py   │
    └────┬────┘                    └────┬────────────┘
         │                              │
    ┌────▼──────────────────────────────▼────────────┐
    │                elf_voice.py                     │
    │        Vosk 离线语音 → PicoClaw 路由             │
    └──────────────────────┬─────────────────────────┘
                           │
    ┌──────────────────────┼─────────────────────────┐
    │                      │                         │
    ▼                      ▼                         ▼
┌────────┐   ┌─────────────────────┐   ┌─────────────┐
│  IMU   │   │      Vision         │   │  LLM Proxy  │
│ Pipeline│   │  realtime_tennis.py │   │  :8081→:8080│
│ (imu/) │   │  tennis_analysis/   │   │  Qwen2-VL   │
└────────┘   └─────────────────────┘   └─────────────┘
```

---

## 快速开始

### 环境要求

- **RK3588** 开发板（Linux, Python 3.10+）
- **RK3506** 副控板（可选，语音唤醒 + IMU 转发）
- WitMotion WTxSDCL 系列 BLE IMU 传感器 ×2
- OV13855 / USB 摄像头
- CI1302 语音模块（可选）

### 安装

```bash
# 1. 克隆仓库
cd /home/elf
git clone <repo-url> elf_tennis_fusion

# 2. 安装 Python 依赖
cd elf_tennis_fusion/elf_tennis_fusion-picoclaw
pip install -r requirements.txt

# 3. 安装系统依赖
# RKLLM Server (Qwen2-VL NPU 推理)
cd /home/elf/qwen2_vl/rknn-llm-main/examples/rkllm_server_demo
pip install -r requirements.txt

# Vosk 离线语音模型
cd /home/elf
wget https://alphacephei.com/vosk/models/vosk-model-small-cn-0.22.zip
unzip vosk-model-small-cn-0.22.zip

# 4. PicoClaw (MCP 客户端)
# 确保 /usr/bin/picoclaw 可用
```

### 启动

```bash
# === 一键启动所有服务 ===
cd /home/elf/elf_tennis_fusion/elf_tennis_fusion-picoclaw
bash start.sh

# === 或分步启动 ===

# 1. RKLLM NPU 推理服务 (:8080)
python3 /home/elf/qwen2_vl/rknn-llm-main/examples/rkllm_server_demo/rkllm_server/flask_server.py \
    --rkllm_model_path /home/elf/models/Qwen2-VL-2B-Instruct.rkllm \
    --target_platform rk3588 &

# 2. LLM 代理 (:8081，上下文管理)
python3 llm_proxy.py &

# 3. Flask 后端 (:5001)
python3 app.py &

# 4. 语音助手 (Vosk STT → PicoClaw MCP)
python3 elf_voice.py &

# 5. MCP Server (PicoClaw JSON-RPC/stdio)
# 由 PicoClaw 自动拉起，无需手动启动
```

### 访问

- **桌面界面**：`python3 main_ui.py`
- **Web 界面**：浏览器打开 `http://localhost:5001`
- **语音交互**：说出"你好小镜"唤醒，然后说出指令

---

## 模块说明

### IMU 采集管线

```
imu/
├── ble_receiver.py    # BLE 双传感器接收 (WitMotion 协议)
├── wit_protocol.py    # WitMotion BLE 数据帧解析
├── sg_filter.py       # Savitzky-Golay 多通道滤波器 (window=11, order=3)
├── imu_pipeline.py    # Madgwick AHRS 姿态融合 (beta=0.1, 100Hz)
├── timing_align.py    # 双传感器时间对齐
├── classifier.py      # 击球动作分类 (发球/正手/反手/截击/削球)
├── scorer.py          # 六维参考评分引擎 (精英 vs 业余基准)
├── process_session.py # CSV 离线批量处理
├── run_imu.py         # 仿真/回放测试
├── wifi_receiver.py   # WiFi 接收器 (备选)
└── serial_reader.py   # 串口读取器 (RK3506 转发数据)
```

**数据流**：BLE/WiFi/串口 → 协议解析 → SG 滤波 → Madgwick AHRS → 四元数+欧拉角 → 分类+评分

**评分维度**（每类击球 6 项）：
- Peak Angular Velocity, Impact Acceleration, ROM (Pitch/Yaw/Roll)
- Motion Duration, Wrist Peak Speed, Elbow/Shoulder/Trunk Extension

### 视觉分析管线

```
vision/
├── realtime_tennis.py    # 实时网球分析 (OpenCV + MediaPipe)
├── camera_recorder.py    # OV13855/GStreamer 摄像头录制
├── analyzers/
│   ├── tennis_module.py  # 网球生物力学分析器 (33 关键点 → 7 指标)
│   ├── batting_module.py # 棒球挥棒分析 (扩展)
│   └── bowling_module.py # 投球分析 (扩展)

tennis_analysis/
├── system.py             # 离线视频分析主控
├── detection/
│   ├── yolo_pose.py      # YOLOv8-pose (初步骨骼)
│   ├── yolo_person.py    # YOLO 人物检测
│   ├── rtmpose.py        # RTMPose (备选姿态)
│   └── tennis_ball.py    # YOLOv26 网球追踪 + TrackNet 热力图
├── court/
│   ├── auto_detector.py  # 球场自动检测
│   └── mapper.py         # 球场坐标映射
├── tracking/
│   └── player.py         # 球员定位追踪
└── visualization/
    ├── player_pose.py    # 骨架可视化
    ├── court_trajectory.py# 球场轨迹
    └── minimap.py        # 小地图
```

**7 项生物力学指标**：

| 指标 | 计算方式 | 损伤关联 |
|------|---------|----------|
| 肘屈角 | 肩-肘-腕三点夹角 | 网球肘 |
| 肩外展角 | 躯干-肩-肘夹角 | 肩峰撞击 |
| 膝屈角 | 髋-膝-踝三点夹角 | 膝关节劳损 |
| 躯干侧倾 | 肩中点 vs 髋中点连线 | 下背部拉伤 |
| 髋肩分离角 | 肩线 vs 髋线夹角 | 躯干旋转过载 |
| 肘角速度 | 相邻帧肘角差分×帧率 | 网球肘（速度） |
| 肩角速度 | 相邻帧肩角差分×帧率 | 肩袖损伤（速度） |

**5 类损伤风险**：肩峰撞击 / 网球肘 / 肩袖损伤 / 膝关节劳损 / 下背部拉伤

### AI 教练对话

```
elf_voice.py    # Vosk 离线语音识别 → PicoClaw MCP
llm_proxy.py    # HTTP 代理 :8081 → RKLLM :8080 (上下文截断+重试)
mcp_server.py   # PicoClaw MCP 9 工具服务 (JSON-RPC/stdio)
```

**语音指令路由**（tool_voice_route）：

| 关键词 | 路由目标 | 示例 |
|--------|---------|------|
| 录制/录像/开始记录 | tennis_record | "开始录制10秒" |
| 分析/看看动作 | tennis_analyze | "分析刚才的视频" |
| IMU/传感器/启动 | tennis_imu_start | "启动IMU传感器" |
| 肩膀/膝盖/手肘/受伤/姿势 | tennis_chat | "我的肩膀怎么样" |
| 状态/检查 | tennis_status | "检查系统状态" |
| 其他 | tennis_general_chat | "你好" |

### PicoClaw MCP 服务

暴露 **9 个标准工具**，通过 JSON-RPC 2.0 over stdio 与 PicoClaw 通信：

| 工具名 | 功能 |
|--------|------|
| `tennis_voice_route` | 智能语音路由入口（核心） |
| `tennis_analyze` | 分析网球视频 |
| `tennis_chat` | AI 教练对话 |
| `tennis_status` | 系统状态查询 |
| `tennis_results` | 获取分析结果 |
| `tennis_record` | 录制训练视频 |
| `tennis_imu_start` | 启动 IMU 采集 |
| `tennis_imu_stop` | 停止 IMU 采集 |
| `tennis_general_chat` | 通用 AI 对话 |

### PyQt5 桌面界面

6 个标签页：
1. **Home** — 系统概览与快速开始
2. **Vision YOLO** — 实时摄像头 + YOLO 推理
3. **LLM Chat** — Qwen2-VL AI 教练对话
4. **Sports AI** — 视频上传/录制 + 运动分析
5. **IMU Fusion** — 实时 IMU 数据 + 击球检测 + 评分
6. **Settings** — 模型路径/阈值/网络配置

---

## RK3506 副控固件

位于 `tennis_detect_RK3506/`，C 语言编写，目标平台 RK3506 (ARM Linux)。

### 功能

- 双路 MPU6050 采集（腕部 I2C-1:0x68 + 肘部 I2C-2:0x69）
- 5 点移动平均滤波
- 100Hz 数据转发至 RK3588 (UART ttyS3)
- CI1302 语音芯片控制（"开始记录"/"停止"）
- 温度/加速度异常告警（语音播报 + 日志）

### 编译

```bash
cd tennis_detect_RK3506
make                          # 交叉编译
make install                  # 安装到 /usr/local/bin
```

### 数据转发协议

```
帧格式: AA 55 <sensor_id> <acc_x_h><acc_x_l> ... <chk>
长度:   18 字节/帧
频率:   100Hz (每传感器 1800 bytes/s)
编码:   acc × 1000 (int16), gyro × 10 (int16), temp × 100 (int16)
```

---

## 配置说明

`config.json` 主要配置项：

```json
{
  "sport": "tennis",
  "camera": "/dev/video11",
  "fps": 15,
  "record_duration": 10,
  "record_width": 1280,
  "record_height": 720,

  "llm_model": "Qwen2-VL-2B-Instruct_W8A8_RK3588.rkllm",
  "llm_backend": "auto",
  "rkllm_server_url": "http://127.0.0.1:8080/rkllm_chat",
  "spjury_server_url": "http://127.0.0.1:5001",

  "imu_sg_window": 11,
  "imu_sg_order": 3,
  "imu_scoring_interval": 5,

  "mqtt_enabled": true,
  "mqtt_broker": "localhost",
  "mqtt_port": 1883,

  "rk3506_relay_enabled": true,
  "rk3506_relay_port": "/dev/ttyS3"
}
```

### 环境变量覆盖

| 变量 | 对应配置 | 默认值 |
|------|---------|--------|
| `LLM_BACKEND` | `llm_backend` | `auto` |
| `LOCAL_LLM_URL` | `rkllm_server_url` | `http://127.0.0.1:8080/rkllm_chat` |
| `MQTT_ENABLED` | `mqtt_enabled` | `true` |
| `MQTT_BROKER` | `mqtt_broker` | `localhost` |
| `SPJURY_URL` | `spjury_server_url` | `http://127.0.0.1:5001` |

---

## API 接口

Flask 后端 (`:5001`) 提供的 REST API：

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/` | Web UI |
| GET | `/api/imu/status` | IMU 采集状态 |
| POST | `/api/imu/start` | 启动 IMU 采集 |
| POST | `/api/imu/stop` | 停止 IMU 采集 |
| GET | `/api/imu/events` | 获取击球事件列表 |
| GET | `/api/imu/session_summary` | 训练会话摘要 |
| POST | `/api/analyze` | 提交视频分析任务 |
| GET | `/api/status/<task_id>` | 查询分析进度 |
| GET | `/api/results/<task_id>` | 获取分析结果 |
| POST | `/api/chat` | AI 教练对话 |
| POST | `/api/record` | 录制视频 |
| GET | `/api/config` | 系统配置 |
| GET | `/outputs/<filename>` | 分析产物（视频/图表/JSON） |

---

## 依赖清单

### Python (requirements.txt)

```
flask
numpy
opencv-python
mediapipe
ultralytics
paho-mqtt
pyqt5
qt-material
bleak
pyserial
matplotlib
pandas
torch
scikit-learn
rtmlib
```

### 系统

- **RKLLM Server** — Qwen2-VL NPU 推理
- **Vosk** (`vosk-model-small-cn-0.22`) — 离线中文语音识别
- **PicoClaw** — MCP 客户端（`/usr/bin/picoclaw`）
- **ffmpeg** — 视频音频处理
- **RKNN Toolkit** — NPU 模型转换与部署

### 模型权重 (`weights/`)

| 文件 | 用途 | 平台 |
|------|------|------|
| `yolo11s-pose.pt` | 人体姿态检测 (COCO 17点) | CPU |
| `yolov26-tennis.pt` | 网球小目标检测 (无NMS) | NPU |
| `yolo26s.pt` | 人物检测 | CPU |
| `tracknet_v37.rknn` | 球轨迹热力图回归 | NPU |
| `court.rknn` | 球场检测 | NPU |
| `Qwen2-VL-2B-Instruct_W8A8_RK3588.rkllm` | 大语言模型 (W8A8量化) | NPU |

---

## 目录结构

```
elf_tennis_fusion-picoclaw/
├── app.py                  # Flask 后端主入口 (:5001)
├── main_ui.py              # PyQt5 桌面界面
├── analyze_video.py        # 离线视频分析 CLI
├── elf_voice.py            # Vosk 语音 → PicoClaw MCP
├── llm_proxy.py            # LLM 代理 (:8081 → RKLLM :8080)
├── mcp_server.py           # PicoClaw MCP 9 工具服务
├── config.json             # 全局配置
├── requirements.txt        # Python 依赖
├── start.sh                # 一键启动脚本
├── SKILL.md                # Codex Agent 技能定义
├── README.md               # 本文档
│
├── imu/                    # IMU 采集管线
│   ├── ble_receiver.py     #   BLE 接收
│   ├── wit_protocol.py     #   协议解析
│   ├── sg_filter.py        #   SG 滤波
│   ├── imu_pipeline.py     #   Madgwick AHRS
│   ├── timing_align.py     #   双传感器对齐
│   ├── classifier.py       #   击球分类
│   ├── scorer.py           #   六维评分
│   ├── process_session.py  #   CSV 批处理
│   ├── run_imu.py          #   仿真测试
│   ├── wifi_receiver.py    #   WiFi 接收 (备选)
│   └── serial_reader.py    #   串口读取
│
├── vision/                 # 视觉分析管线
│   ├── realtime_tennis.py  #   实时分析 (7指标 + 5风险)
│   ├── camera_recorder.py  #   摄像头录制
│   └── analyzers/
│       ├── tennis_module.py    # 网球分析
│       ├── batting_module.py   # 棒球 (扩展)
│       └── bowling_module.py   # 投球 (扩展)
│
├── tennis_analysis/        # 离线视频深度分析
│   ├── system.py           #   主控调度
│   ├── detection/          #   检测器 (YOLO/RTMPose/TrackNet)
│   ├── court/              #   球场检测与映射
│   ├── tracking/           #   球员追踪
│   ├── analysis/           #   弹跳检测
│   ├── visualization/      #   可视化 (骨架/轨迹/小地图)
│   ├── data/               #   数据写入
│   └── media/              #   音视频处理
│
├── web/                    # Web 前端
│   └── index.html
│
├── weights/                # 模型权重
│   ├── yolo11s-pose.pt
│   ├── yolo26s.pt
│   ├── yolov26-tennis.pt
│   ├── tracknet_v37.rknn
│   └── court.rknn
│
├── uploads/                # 上传视频
└── outputs/                # 分析产物 (视频/图表/JSON/CSV)
```

### 关联子项目

```
../
├── tennis_detect_RK3506/   # RK3506 副控固件 (C)
│   ├── main.c              #   主循环 (双IMU+滤波+转发)
│   ├── mpu6050.c           #   双路 MPU6050 驱动
│   ├── uart.c              #   CI1302 语音 + RK3588 转发
│   ├── tennis_detect.h     #   头文件
│   ├── Makefile            #   交叉编译
│   ├── S99tennis           #   开机自启脚本
│   └── readme.txt          #   CI1302 语音指令表
│
└── PaAno-time-Series/      # 时间序列异常检测
    ├── model.py            #   PatchEncoder (1D CNN + RevIN)
    ├── train.py            #   训练脚本
    ├── main.py             #   推理入口
    └── utils/              #   工具函数
```

---

## 语音指令速查

唤醒词：**"你好小镜"**

| 指令 | 功能 |
|------|------|
| "开始记录" / "录制训练视频" | 启动摄像头录制 |
| "分析视频" / "看看动作" | 分析最近录制的视频 |
| "启动IMU传感器" | 启动蓝牙 IMU 采集 |
| "停止IMU传感器" | 停止 IMU 采集 |
| "我的肩膀怎么样" / "手肘有问题吗" | AI 教练生物力学分析 |
| "检查系统状态" | 查询各模块运行状态 |
| "聊天" / "hello" | 通用 AI 对话 |

---

## 许可证

本项目为嵌入式竞赛作品，仅供学习与研究使用。
作品简介可通过百度网盘访问，永久有效：
通过网盘分享的文件：产品简介.mp4
链接: https://pan.baidu.com/s/1AxmdFTpZu8wxTad2jlAo8w?pwd=9178 提取码: 9178 
--来自百度网盘超级会员v4的分享
