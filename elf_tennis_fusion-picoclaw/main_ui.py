#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ELF Fusion UI — Home | Vision YOLO | LLM Chat | Sports AI | IMU Fusion | Settings"""
import json, sys, os, time
from pathlib import Path
from PyQt5.QtCore import Qt, QProcess, QTimer, QDateTime, QThread, pyqtSignal
from PyQt5.QtGui import QFont, QFontDatabase, QKeySequence, QTextCursor
from PyQt5.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QMainWindow, QMessageBox, QProgressBar, QPushButton,
    QPlainTextEdit, QShortcut, QStackedWidget, QVBoxLayout, QWidget,
    QFileDialog, QGroupBox, QSpinBox
)

APP_VERSION = "ELF Fusion V5 — IMU + Vision"
APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR / "imu"))
sys.path.insert(0, str(APP_DIR / "vision"))
CONFIG_PATH = APP_DIR / "config.json"
UPLOAD_DIR = APP_DIR / "uploads"; OUTPUT_DIR = APP_DIR / "outputs"
for d in [UPLOAD_DIR, OUTPUT_DIR]: d.mkdir(parents=True, exist_ok=True)

DEFAULT_CONFIG = {
    "theme":"dark_teal.xml","camera":"/dev/video11","demo_dir":"/home/elf/demo",
    "vision_script":"/home/elf/demo/main_camera_pose_official_graph_fps_v8.py",
    "model":"/home/elf/demo/rknnModel/best.rknn","display":":0",
    "llm_workdir":"/home/elf","llm_exe":"./llm_demo",
    "llm_model":"Qwen2-VL-2B-Instruct_W8A8_RK3588.rkllm",
    "llm_max_new_tokens":"1024","llm_context_len":"4096",
    "rkllm_server_url":"http://127.0.0.1:8080/rkllm_chat",
    "spjury_server_url":"http://127.0.0.1:5001",
    "sport":"tennis","record_duration":10,"record_width":1280,"record_height":720,
}

def load_config():
    if not CONFIG_PATH.exists():
        save_config(DEFAULT_CONFIG)
        return dict(DEFAULT_CONFIG)
    try:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        return cfg
    except Exception: return dict(DEFAULT_CONFIG)

def save_config(cfg):
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")

def short_path(text, keep=54):
    text=str(text)
    if len(text)<=keep: return text
    return text[:18]+"..."+text[-(keep-21):]

class SidebarButton(QPushButton):
    def __init__(self, text):
        super().__init__(text)
        self.setCheckable(True)
        self.setMinimumHeight(42)
        self.setCursor(Qt.PointingHandCursor)

class HeaderBar(QFrame):
    def __init__(self, pw):
        super().__init__()
        self.setObjectName("HeaderBar"); self.setFixedHeight(42)
        lo=QHBoxLayout(self); lo.setContentsMargins(14,0,8,0); lo.setSpacing(8)
        self.title=QLabel(APP_VERSION); self.title.setObjectName("HeaderTitle")
        self.time_label=QLabel(""); self.time_label.setObjectName("HeaderTime")
        self.min_btn=QPushButton("Min"); self.min_btn.setFixedWidth(76)
        self.close_btn=QPushButton("Exit"); self.close_btn.setFixedWidth(66)
        self.close_btn.setObjectName("CloseButton")
        lo.addWidget(self.title); lo.addStretch(1); lo.addWidget(self.time_label)
        lo.addWidget(self.min_btn); lo.addWidget(self.close_btn)
        self.min_btn.clicked.connect(pw.showMinimized)
        self.close_btn.clicked.connect(pw.close)
        self.timer=QTimer(self); self.timer.timeout.connect(self.update_time)
        self.timer.start(1000); self.update_time()
    def update_time(self):
        self.time_label.setText(QDateTime.currentDateTime().toString("MM-dd hh:mm:ss"))
class HomePage(QWidget):
    def __init__(self, cfg):
        super().__init__()
        lo=QVBoxLayout(self); lo.setContentsMargins(20,18,20,18); lo.setSpacing(12)
        title=QLabel("ELF AI Assistant - Sports Edition")
        title.setObjectName("PageTitle"); title.setFont(QFont("Arial",20,QFont.Bold))
        sub=QLabel("Record sports videos, analyze biomechanics, get AI coaching - all on-device with RK3588 NPU.")
        sub.setObjectName("SubTitle"); sub.setWordWrap(True)
        card=QFrame(); card.setObjectName("Card")
        cl=QVBoxLayout(card); cl.setSpacing(7)
        cl.addWidget(QLabel(f"Version:        {APP_VERSION}"))
        cl.addWidget(QLabel(f"Camera:         {cfg.get('camera')}"))
        cl.addWidget(QLabel(f"LLM Model:      {cfg.get('llm_model')}"))
        cl.addWidget(QLabel(f"Spjury Server:  {cfg.get('spjury_server_url')}"))
        cl.addWidget(QLabel(""))
        cl.addWidget(QLabel("Quick Start:"))
        cl.addWidget(QLabel("  1. Go to 'Sports AI' tab"))
        cl.addWidget(QLabel("  2. Select a sport"))
        cl.addWidget(QLabel("  3. Record or upload a video"))
        cl.addWidget(QLabel("  4. View analysis and chat with AI Coach"))
        lo.addWidget(title); lo.addWidget(sub); lo.addWidget(card); lo.addStretch(1)


# --- Workers ---

class RecordWorker(QThread):
    progress=pyqtSignal(int); finished=pyqtSignal(str); error=pyqtSignal(str)
    def __init__(self,device,output_path,duration,width,height,fps=30):
        super().__init__()
        self.device=device;self.output_path=output_path;self.duration=duration
        self.width=width;self.height=height;self.fps=fps
    def run(self):
        import subprocess,signal as sig,os as _os
        p=(f"v4l2src device={self.device} num-buffers={self.duration*self.fps} ! video/x-raw,format=NV12,width={self.width},height={self.height},framerate={self.fps}/1 ! videoconvert ! mpph264enc ! h264parse ! mp4mux ! filesink location={self.output_path}")
        proc=subprocess.Popen(["gst-launch-1.0","-e"]+p.split(),stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True)
        for i in range(self.duration):time.sleep(1);self.progress.emit(int((i+1)/self.duration*100))
        try:proc.wait(timeout=self.duration+15)
        except subprocess.TimeoutExpired:proc.send_signal(sig.SIGINT);proc.wait()
        if _os.path.exists(self.output_path) and _os.path.getsize(self.output_path)>1000:self.finished.emit(self.output_path)
        else:self.error.emit("Recording failed - check camera connection")


class AnalysisWorker(QThread):
    progress=pyqtSignal(str);finished=pyqtSignal(dict);error=pyqtSignal(str)
    def __init__(self,spjury_url,video_path,sport):
        super().__init__()
        self.spjury_url=spjury_url;self.video_path=video_path;self.sport=sport
    def run(self):
        import requests,os as _os
        sp=self.spjury_url.rstrip("/")
        self.progress.emit("Uploading video...")
        with open(self.video_path,"rb") as f:
            resp=requests.post(f"{sp}/api/analyze",files={"video":(_os.path.basename(self.video_path),f,"video/mp4")},data={"sport":self.sport},timeout=30)
        if resp.status_code!=200:self.error.emit(f"Upload failed");return
        tid=resp.json()["task_id"];self.progress.emit(f"Analyzing...")
        for i in range(180):
            st=requests.get(f"{sp}/api/status/{tid}",timeout=5).json()
            self.progress.emit(f"Progress: {st.get('progress',0)}%")
            if st.get("status")=="complete":
                r=requests.get(f"{sp}/api/results/{tid}",timeout=10).json();r["task_id"]=tid;self.finished.emit(r);return
            if st.get("status")=="error":self.error.emit(st.get("error","Unknown error"));return
            time.sleep(1)
        self.error.emit("Analysis timed out")


# --- VisionPage ---

class VisionPage(QWidget):
    def __init__(self, cfg):
        super().__init__()
        self.cfg=cfg;self.process=QProcess(self)
        lo=QVBoxLayout(self);lo.setContentsMargins(8,4,8,4);lo.setSpacing(4)
        top=QHBoxLayout();title=QLabel("Vision YOLO Pose Detection")
        title.setObjectName("PageTitle");title.setFont(QFont("Arial",17,QFont.Bold))
        self.status=QLabel("Stopped");self.status.setObjectName("StatusLabel")
        self.start_btn=QPushButton(" Start");self.start_btn.setObjectName("PrimaryButton")
        self.stop_btn=QPushButton(" Stop");self.stop_btn.setObjectName("DangerButton")
        top.addWidget(title);top.addStretch(1);top.addWidget(QLabel("Status:"))
        top.addWidget(self.status);top.addWidget(self.start_btn);top.addWidget(self.stop_btn)
        form=QGroupBox("Camera Config");gf=QGridLayout(form)
        self.camera_edit=QLineEdit(cfg.get("camera","/dev/video11"))
        self.script_edit=QLineEdit(cfg.get("vision_script",""))
        self.model_edit=QLineEdit(cfg.get("model",""))
        self.display_edit=QLineEdit(cfg.get("display",":0"))
        gf.addWidget(QLabel("Camera:"),0,0);gf.addWidget(self.camera_edit,0,1)
        gf.addWidget(QLabel("Script:"),1,0);gf.addWidget(self.script_edit,1,1)
        gf.addWidget(QLabel("Model:"),2,0);gf.addWidget(self.model_edit,2,1)
        gf.addWidget(QLabel("Display:"),3,0);gf.addWidget(self.display_edit,3,1)
        self.log=QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumBlockCount(2000)
        self.log.setObjectName("ChatBox");self.log.setPlaceholderText("Vision module output...")
        lo.addLayout(top);lo.addWidget(form);lo.addWidget(self.log,1)
        self.start_btn.clicked.connect(self.start_vision)
        self.stop_btn.clicked.connect(self.stop_vision)
        self.process.readyReadStandardOutput.connect(lambda:self.log.appendPlainText(bytes(self.process.readAllStandardOutput()).decode(errors="ignore")))
        self.process.readyReadStandardError.connect(lambda:self.log.appendPlainText(bytes(self.process.readAllStandardError()).decode(errors="ignore")))
        self.process.started.connect(lambda:self.status.setText("Running"))
        self.process.finished.connect(lambda c,s:self.status.setText(f"Exited ({c})"))
    def start_vision(self):
        self.cfg["camera"]=self.camera_edit.text().strip();self.cfg["vision_script"]=self.script_edit.text().strip()
        self.cfg["model"]=self.model_edit.text().strip();self.cfg["display"]=self.display_edit.text().strip();save_config(self.cfg)
        s=self.cfg["vision_script"]
        if not Path(s).exists():QMessageBox.warning(self,"Error",f"Script not found:{s}");return
        if self.process.state()!=QProcess.NotRunning:return
        env=self.process.processEnvironment();env.insert("DISPLAY",self.cfg.get("display",":0"))
        env.insert("QT_PLUGIN_PATH","/usr/local/lib/python3.10/dist-packages/cv2/qt_hidden/plugins");env.insert("QT_PLUGIN_PATH","/usr/lib/aarch64-linux-gnu/qt5/plugins");self.process.setProcessEnvironment(env);self.process.setWorkingDirectory(self.cfg.get("demo_dir","/home/elf/demo"))
        self.process.start("python3",[s,"--camera",self.cfg["camera"]])
    def stop_vision(self):
        if self.process.state()!=QProcess.NotRunning:self.process.terminate();QTimer.singleShot(2000,lambda:self.process.kill() if self.process.state()!=QProcess.NotRunning else None)

# --- ChatWorker + LLMPage ---

class ChatWorker(QThread):
    response_ready=pyqtSignal(str);error_occurred=pyqtSignal(str)
    def __init__(self,server_url,messages,fallback_url=None):
        super().__init__()
        self.server_url=server_url
        self.messages=messages
        self.fallback_url=fallback_url
    def _try_post(self,url,timeout):
        import requests
        return requests.post(url,json={"messages":self.messages},headers={"Content-Type":"application/json"},timeout=timeout)
    def run(self):
        import requests, time
        urls=[self.server_url]
        if self.fallback_url:
            urls.append(self.fallback_url)
        last_err=""
        for url in urls:
            for attempt in range(2):
                try:
                    r=self._try_post(url,timeout=90)
                    if r.status_code==200:
                        data=r.json()
                        ans=data.get("answer") or data.get("choices",[{}])[-1].get("message",{}).get("content","")
                        if ans:
                            self.response_ready.emit(ans.strip())
                            return
                    last_err=f"HTTP {r.status_code}"
                except Exception as e:
                    last_err=str(e)
                    if attempt==0:
                        time.sleep(2)
                        continue
                break
        self.error_occurred.emit(f"LLM unreachable({last_err}). Try: curl http://127.0.0.1:8080/rkllm_chat")

class LLMPage(QWidget):
    def __init__(self,cfg):
        super().__init__();self.cfg=cfg;self.chat_history=[];self.worker=None
        lo=QVBoxLayout(self);lo.setContentsMargins(8,4,8,4);lo.setSpacing(4)
        top=QHBoxLayout();title=QLabel("Qwen2-VL AI Chat")
        title.setObjectName("PageTitle");title.setFont(QFont("Arial",14,QFont.Bold))
        self.status=QLabel("Ready");self.status.setObjectName("StatusLabel")
        self.clear_btn=QPushButton("Clear");top.addWidget(title);top.addStretch(1)
        top.addWidget(QLabel("Status:"));top.addWidget(self.status);top.addWidget(self.clear_btn)
        self.chat=QPlainTextEdit();self.chat.setReadOnly(True);self.chat.setMaximumBlockCount(3000)
        self.chat.setObjectName("ChatBox");self.chat.setPlaceholderText("AI responses appear here.")
        ir=QHBoxLayout();self.input=QLineEdit();self.input.setPlaceholderText("Type here, Enter to send...")
        self.send_btn=QPushButton("Send");self.send_btn.setObjectName("PrimaryButton");self.send_btn.setFixedWidth(82)
        ir.addWidget(self.input,1);ir.addWidget(self.send_btn)
        lo.addLayout(top);lo.addWidget(self.chat,1);lo.addLayout(ir)
        self.clear_btn.clicked.connect(self.clear_chat);self.send_btn.clicked.connect(self.send_message);self.input.returnPressed.connect(self.send_message)
    def _ab(self,text):
        tc=self.chat.textCursor();tc.movePosition(QTextCursor.End);self.chat.setTextCursor(tc)
        if self.chat.toPlainText() and not self.chat.toPlainText().endswith("\n"):self.chat.insertPlainText("\n")
        self.chat.insertPlainText(text+"\n");self.chat.verticalScrollBar().setValue(self.chat.verticalScrollBar().maximum())
    def clear_chat(self):self.chat.clear();self.chat_history=[]
    def send_message(self):
        t=self.input.text().strip()
        if not t:return
        self.input.clear();self._ab(f">> You: {t}");self.chat_history.append({"role":"user","content":t})
        ms=[{"role":"system","content":"You are a helpful AI assistant on RK3588 NPU."}]+self.chat_history
        self.status.setText("Thinking...");self.send_btn.setEnabled(False);self.input.setEnabled(False)
        flask_url=self.cfg.get("spjury_server_url","http://127.0.0.1:5001")+"/api/chat"; rkllm_url=self.cfg.get("rkllm_server_url","http://127.0.0.1:8080/rkllm_chat"); self.worker=ChatWorker(flask_url,ms,fallback_url=rkllm_url)
        self.worker.response_ready.connect(self._on_r);self.worker.error_occurred.connect(self._on_e);self.worker.start()
    def _on_r(self,a):self._ab(f"AI: {a}");self.chat_history.append({"role":"assistant","content":a});self.status.setText("Ready");self.send_btn.setEnabled(True);self.input.setEnabled(True);self.input.setFocus()
    def _on_e(self,e):self._ab(f"[Error] {e}");self.chat_history.pop();self.status.setText("Error");self.send_btn.setEnabled(True);self.input.setEnabled(True)


# --- SportsAIPage ---

class SportsAIPage(QWidget):
    def __init__(self,cfg):
        super().__init__();self.cfg=cfg;self.record_worker=None;self.analysis_worker=None
        self.chat_worker=None;self.current_results=None;self.current_sport=cfg.get("sport","tennis")
        self.chat_history=[];self.recorded_path=None
        lo=QVBoxLayout(self);lo.setContentsMargins(8,4,8,4);lo.setSpacing(4)
        top=QHBoxLayout();title=QLabel("Sports AI Analysis");title.setObjectName("PageTitle")
        title.setFont(QFont("Arial",14,QFont.Bold));top.addWidget(title);top.addStretch(1)
        self.sport_combo=QComboBox();self.sport_combo.addItems(["tennis","bowling","batting"])
        self.sport_combo.setCurrentText(self.current_sport)
        self.sport_combo.currentTextChanged.connect(lambda t:setattr(self,'current_sport',t))
        top.addWidget(QLabel("Sport:"));top.addWidget(self.sport_combo)
        ctrl=QGroupBox("Video Source");cl=QHBoxLayout(ctrl)
        self.record_btn=QPushButton(" Record (10s)");self.record_btn.setObjectName("PrimaryButton");self.record_btn.setMinimumHeight(40)
        self.duration_spin=QSpinBox();self.duration_spin.setRange(3,60);self.duration_spin.setValue(cfg.get("record_duration",10));self.duration_spin.setSuffix(" sec")
        self.record_progress=QProgressBar();self.record_progress.setVisible(False);self.record_progress.setMaximumWidth(180)
        self.upload_btn=QPushButton(" Upload Video");self.upload_btn.setMinimumHeight(40)
        self.status_label=QLabel("Ready");self.status_label.setObjectName("StatusLabel")
        cl.addWidget(QLabel("Record:"));cl.addWidget(self.duration_spin);cl.addWidget(self.record_btn)
        cl.addWidget(self.record_progress);cl.addWidget(QLabel("  or  "));cl.addWidget(self.upload_btn)
        cl.addStretch(1);cl.addWidget(QLabel("Status:"));cl.addWidget(self.status_label)
        self.results_area=QPlainTextEdit();self.results_area.setReadOnly(True);self.results_area.setMaximumBlockCount(2000)
        self.results_area.setObjectName("ChatBox");self.results_area.setPlaceholderText("Analysis results appear here...")
        cg=QGroupBox("AI Coach Chat");co=QVBoxLayout(cg)
        self.chat_box=QPlainTextEdit();self.chat_box.setReadOnly(True);self.chat_box.setMaximumBlockCount(2000)
        self.chat_box.setMaximumHeight(120);self.chat_box.setObjectName("ChatBox")
        self.chat_box.setPlaceholderText("Ask the AI Coach about your analysis...")
        cir=QHBoxLayout();self.chat_input=QLineEdit()
        self.chat_input.setPlaceholderText("e.g. What is my biggest injury risk?")
        self.chat_send=QPushButton("Ask AI");self.chat_send.setObjectName("PrimaryButton");self.chat_send.setFixedWidth(90)
        cir.addWidget(self.chat_input,1);cir.addWidget(self.chat_send)
        co.addWidget(self.chat_box);co.addLayout(cir)
        lo.addLayout(top);lo.addWidget(ctrl);lo.addWidget(QLabel("Analysis Results:"))
        lo.addWidget(self.results_area,1);lo.addWidget(cg)
        self.record_btn.clicked.connect(self.start_record);self.upload_btn.clicked.connect(self.upload_video)
        self.chat_send.clicked.connect(self.send_chat);self.chat_input.returnPressed.connect(self.send_chat)
    def start_record(self):
        d=self.duration_spin.value();ts=time.strftime("%Y%m%d_%H%M%S");p=str(UPLOAD_DIR/f"record_{ts}.mp4")
        self.status_label.setText("Recording...");self.record_btn.setEnabled(False);self.upload_btn.setEnabled(False)
        self.record_progress.setVisible(True);self.record_progress.setValue(0)
        self.record_worker=RecordWorker(self.cfg.get("camera","/dev/video11"),p,d,self.cfg.get("record_width",1280),self.cfg.get("record_height",720))
        self.record_worker.progress.connect(lambda v:self.record_progress.setValue(v))
        self.record_worker.finished.connect(self._on_rec_ok);self.record_worker.error.connect(self._on_rec_err);self.record_worker.start()
    def _on_rec_ok(self,p):self.recorded_path=p;self.record_progress.setVisible(False);self.record_btn.setEnabled(True);self.upload_btn.setEnabled(True);self.status_label.setText("Analyzing...");self.results_area.appendPlainText(f"Recorded: {os.path.basename(p)}");self._analyze(p)
    def _on_rec_err(self,e):self.record_progress.setVisible(False);self.record_btn.setEnabled(True);self.upload_btn.setEnabled(True);self.status_label.setText("Error");self.results_area.appendPlainText(f"[Error] {e}")

    def upload_video(self):
        p,_=QFileDialog.getOpenFileName(self,"Select Video",str(Path.home()),"Videos (*.mp4 *.avi *.mov);;All (*)")
        if not p:return
        self.recorded_path=p;self.status_label.setText("Analyzing...");self.results_area.appendPlainText(f"Uploading: {os.path.basename(p)}");self._analyze(p)
    def _analyze(self,vp):
        self.record_btn.setEnabled(False);self.upload_btn.setEnabled(False);self.cfg["sport"]=self.current_sport;save_config(self.cfg)
        self.analysis_worker=AnalysisWorker(self.cfg.get("spjury_server_url","http://127.0.0.1:5001"),vp,self.current_sport)
        self.analysis_worker.progress.connect(lambda m:self.status_label.setText(m))
        self.analysis_worker.finished.connect(self._on_ana_ok);self.analysis_worker.error.connect(self._on_ana_err);self.analysis_worker.start()
    def _on_ana_ok(self,r):
        self.current_results=r;self.status_label.setText("Complete!");self.record_btn.setEnabled(True);self.upload_btn.setEnabled(True);self.chat_history=[]
        self.results_area.clear();self.results_area.appendPlainText("="*50);self.results_area.appendPlainText(f"  {self.current_sport.upper()} ANALYSIS");self.results_area.appendPlainText("="*50)
        sp=self.current_sport
        if sp=="tennis":
            s=r.get("summary",{});self.results_area.appendPlainText(f"Avg Risk:{s.get('average_risk','?')}/100 Peak:{s.get('max_risk','?')}/100 Overall:{s.get('overall_risk','?')}")
            for g in r.get("suggestions",[]):self.results_area.appendPlainText(f"  {g.get('factor')}:{g.get('injury')} [{g.get('severity')}]")
        elif sp=="bowling":
            ir=r.get("injury_report",{});self.results_area.appendPlainText(f"Risk:{ir.get('overall_score','?')}/100 ({ir.get('risk_level','?')})")
            for d in r.get("deliveries",[]):self.results_area.appendPlainText(f"  {d.get('action_type')}|{d.get('bowling_type')}|elbow={d.get('max_elbow',0):.1f}deg|{d.get('legality')}")
        elif sp=="batting":
            rep=r.get("report",{});self.results_area.appendPlainText(f"Activity:{r.get('activity_type')} Weight:F{rep.get('weight_front','?')}% B{rep.get('weight_back','?')}% Knee:{rep.get('avg_knee_angle','?')}deg Hip:{rep.get('avg_hip_angle','?')}deg")
        self.results_area.appendPlainText("\nAI Coach analyzing...")
        self._auto_chat()
    def _on_ana_err(self,e):self.status_label.setText("Error");self.record_btn.setEnabled(True);self.upload_btn.setEnabled(True);self.results_area.appendPlainText(f"[Error] {e}")
    def _summary(self):
        r=self.current_results or {};sp=self.current_sport
        ls=[f"运动类型：{sp}"]
        if sp=="tennis":
            s=r.get("summary",{})
            ls.append(f"帧数{s.get('total_frames','?')} 均险{s.get('average_risk','?')}/100 峰险{s.get('max_risk','?')}/100 等级{s.get('overall_risk','?')}")
            suggestions=r.get("suggestions",[])
            if suggestions:
                ls.append(f"风险({len(suggestions)}项)：")
                for sug in suggestions[:5]:
                    sev=sug.get('severity','?')
                    inj=sug.get('injury','?')
                    fac=sug.get('factor','?')
                    freq=sug.get('occurrences','?')
                    recs=sug.get('suggestions',[])[:2]
                    ls.append(f" [{sev}] {fac}({freq}帧)")
                    for r2 in recs:
                        ls.append(f"   ·{r2}")
        elif sp=="bowling":
            ir=r.get("injury_report",{});ls.append(f"Risk:{ir.get('overall_score')}/100 ({ir.get('risk_level')})")
            for d in r.get("deliveries",[]):ls.append(f"D:{d.get('action_type')},{d.get('bowling_type')},elbow={d.get('max_elbow',0):.1f},{d.get('legality')}")
        elif sp=="batting":
            rep=r.get("report",{});ls.append(f"A:{r.get('activity_type')} WF:{rep.get('weight_front')}% WB:{rep.get('weight_back')}% K:{rep.get('avg_knee_angle')} H:{rep.get('avg_hip_angle')}")
        return "\n".join(ls)
    
    def _on_auto_chat(self, a):
        self.chat_box.appendPlainText(f"AI Coach: {a}")
        self.chat_history.append({"role":"assistant","content":a})
        self.chat_send.setEnabled(True)
        self.chat_input.setEnabled(True)
        self.chat_input.setFocus()

    def _auto_chat(self):
        sm = self._summary()
        prompt = "Analyze these tennis biomechanics data and give detailed coaching advice in Chinese:\n\n" + sm
        self.chat_history = [{"role":"user","content":prompt}]
        fu = self.cfg.get("spjury_server_url","http://127.0.0.1:5001")+"/api/chat"
        ru = self.cfg.get("rkllm_server_url","http://127.0.0.1:8080/rkllm_chat")
        self.chat_worker = ChatWorker(fu, [{"role":"user","content":prompt}], fallback_url=ru)
        self.chat_worker.response_ready.connect(self._on_auto_chat)
        self.chat_worker.error_occurred.connect(self._on_chat_err)
        self.chat_send.setEnabled(False); self.chat_input.setEnabled(False)
        self.chat_worker.start()

    def _on_auto_chat(self, a):
        self.chat_box.appendPlainText("AI Coach: " + a)
        self.chat_history.append({"role":"assistant","content":a})
        self.chat_send.setEnabled(True); self.chat_input.setEnabled(True)
        self.chat_input.setFocus()

    def send_chat(self):
        t=self.chat_input.text().strip()
        if not t:return
        self.chat_input.clear()
        if not self.current_results:self.chat_box.appendPlainText("[Run analysis first!]");return
        self.chat_box.appendPlainText(f">> You: {t}");self.chat_history.append({"role":"user","content":t})
        sm=self._summary()
        ms=[{"role":"system","content":f"你是专业网球生物力学教练和运动医学顾问。请用中文分析以下数据，给出完整评估。\n\n数据：\n{sm}\n\n请从以下维度回复（中文）：\n1. 整体技术评估：当前动作模式的主要问题和优势\n2. 受伤风险分析：最需关注的部位和风险等级判定\n3. 优先级排序：按紧急程度排列需纠正的动作问题\n4. 训练建议：针对性技术改进和体能康复方案（至少5条，具体可操作）\n5. 进阶指导：短期(1-2周)和中期(1-3月)阶段性目标"}]+self.chat_history
        self.chat_send.setEnabled(False);self.chat_input.setEnabled(False)
        flask_url=self.cfg.get("spjury_server_url","http://127.0.0.1:5001")+"/api/chat"; rkllm_url=self.cfg.get("rkllm_server_url","http://127.0.0.1:8080/rkllm_chat"); self.chat_worker=ChatWorker(flask_url,ms,fallback_url=rkllm_url)
        self.chat_worker.response_ready.connect(self._on_chat_ok);self.chat_worker.error_occurred.connect(self._on_chat_err);self.chat_worker.start()
    def _on_chat_ok(self,a):self.chat_box.appendPlainText(f"AI: {a}");self.chat_history.append({"role":"assistant","content":a});self.chat_send.setEnabled(True);self.chat_input.setEnabled(True);self.chat_input.setFocus();self.chat_box.verticalScrollBar().setValue(self.chat_box.verticalScrollBar().maximum())
    def _on_chat_err(self,e):self.chat_box.appendPlainText(f"[Error] {e}");self.chat_history.pop();self.chat_send.setEnabled(True);self.chat_input.setEnabled(True)

# --- SettingsPage ---

class SettingsPage(QWidget):
    def __init__(self,cfg):
        super().__init__();self.cfg=cfg
        lo=QVBoxLayout(self);lo.setContentsMargins(16,12,16,12);lo.setSpacing(10)
        t=QLabel("Settings");t.setObjectName("PageTitle");t.setFont(QFont("Arial",17,QFont.Bold));lo.addWidget(t)
        lg=QGroupBox("RKLLM Server");g1=QGridLayout(lg)
        self.rkllm_url=QLineEdit(cfg.get("rkllm_server_url","http://127.0.0.1:8080/rkllm_chat"))
        self.llm_m=QLineEdit(cfg.get("llm_model",""))
        g1.addWidget(QLabel("URL:"),0,0);g1.addWidget(self.rkllm_url,0,1)
        g1.addWidget(QLabel("Model:"),1,0);g1.addWidget(self.llm_m,1,1)
        sg=QGroupBox("Spjury");g2=QGridLayout(sg)
        self.sp_url=QLineEdit(cfg.get("spjury_server_url","http://127.0.0.1:5001"))
        g2.addWidget(QLabel("URL:"),0,0);g2.addWidget(self.sp_url,0,1)
        cg=QGroupBox("Camera");g3=QGridLayout(cg)
        self.cam=QLineEdit(cfg.get("camera","/dev/video11"))
        self.ws=QSpinBox();self.ws.setRange(320,1920);self.ws.setValue(cfg.get("record_width",1280))
        self.hs=QSpinBox();self.hs.setRange(240,1080);self.hs.setValue(cfg.get("record_height",720))
        g3.addWidget(QLabel("Device:"),0,0);g3.addWidget(self.cam,0,1)
        g3.addWidget(QLabel("Res:"),1,0)
        rr=QHBoxLayout();rr.addWidget(self.ws);rr.addWidget(QLabel("x"));rr.addWidget(self.hs);rr.addStretch(1);g3.addLayout(rr,1,1)
        sb=QPushButton("Save All");sb.setObjectName("PrimaryButton");sb.setMinimumHeight(40);sb.clicked.connect(self._save)
        lo.addWidget(lg);lo.addWidget(sg);lo.addWidget(cg);lo.addWidget(sb);lo.addStretch(1)
    def _save(self):
        self.cfg["rkllm_server_url"]=self.rkllm_url.text().strip()
        self.cfg["llm_model"]=self.llm_m.text().strip()
        self.cfg["spjury_server_url"]=self.sp_url.text().strip()
        self.cfg["camera"]=self.cam.text().strip()
        self.cfg["record_width"]=self.ws.value();self.cfg["record_height"]=self.hs.value()
        save_config(self.cfg);QMessageBox.information(self,"OK","Saved!")

# --- MainWindow ---

# === IMU Worker ===
class IMUWorker(QThread):
    data_updated = pyqtSignal(dict)
    event_detected = pyqtSignal(dict)
    def __init__(self, elite=False):
        super().__init__()
        self.elite = elite
        self._running = False
    def stop(self):
        self._running = False
    def run(self):
        from wit_protocol import IMUFrame
        from ble_receiver import WitMotionBLEReceiver
        from classifier import StrokeClassifier
        from scorer import ReferenceScorer, SessionSummary
        from timing_align import DualSensorAligner
        from sg_filter import SGMultiChannel
        from imu_pipeline import MadgwickAHRS

        receiver = WitMotionBLEReceiver()
        if not receiver.start():
            self.data_updated.emit({"error": "BLE not available"})
            return
        time.sleep(8)
        ps = receiver.parser_stats
        online = [s for s in [1, 2] if s in ps and ps[s].get("parsed", 0) > 0]
        if not online:
            receiver.stop()
            self.data_updated.emit({"error": "No sensors found"})
            return

        single = len(online) <= 1
        clf = StrokeClassifier(sample_rate=100)
        scr = ReferenceScorer(use_elite=self.elite)
        sess = SessionSummary()
        aln = DualSensorAligner()
        sg_e = SGMultiChannel(3, 11, 3)
        sg_ge = SGMultiChannel(3, 11, 3)
        ahrs = MadgwickAHRS(beta=0.1, sample_freq=100)
        self.data_updated.emit({"status": "connected", "sensors": len(online), "single": single})
        self._running = True
        while self._running:
            all_f = receiver.get_all_frames()
            for sid in [1, 2]:
                for f in all_f.get(sid, []):
                    if sid == 1 or single:
                        sg_e.update([f.acc_x, f.acc_y, f.acc_z])
                        sg_ge.update([f.gyro_x, f.gyro_y, f.gyro_z])
                        q = ahrs.update(f.gyro_x, f.gyro_y, f.gyro_z, f.acc_x, f.acc_y, f.acc_z)
                        f.q0, f.q1, f.q2, f.q3 = q
                        f.roll, f.pitch, f.yaw = ahrs.quaternion_to_euler()
                        self.data_updated.emit({"elbow": f.to_dict()})
                    if single:
                        wf = IMUFrame(f.timestamp_local + 0.002, 0x50,
                            acc_x=f.acc_x, acc_y=f.acc_y, acc_z=f.acc_z,
                            gyro_x=f.gyro_x, gyro_y=f.gyro_y, gyro_z=f.gyro_z,
                            roll=f.roll, pitch=f.pitch, yaw=f.yaw,
                            q0=f.q0, q1=f.q1, q2=f.q2, q3=f.q3)
                        self.data_updated.emit({"wrist": wf.to_dict()})
                        aln.feed(1, f)
                        aln.feed(2, wf)
                    elif sid == 2:
                        self.data_updated.emit({"wrist": f.to_dict()})
                        aln.feed(sid, f)
                    else:
                        aln.feed(sid, f)
            for ef, wf in aln.get_pairs():
                clf.feed(wf, ef)
            for ev in clf.get_events():
                ss = scr.score_stroke(ev)
                sess.add(ss)
                self.event_detected.emit({
                    "type": ev.stroke_type.name,
                    "score": ss.composite,
                    "label": ss.label,
                    "peak_gyro": round(ev.peak_gyro, 1),
                    "duration": round(ev.duration, 2),
                    "confidence": round(ev.confidence, 2),
                })
            time.sleep(0.05)
        receiver.stop()


# === IMU Fusion Page ===
class IMUFusionPage(QWidget):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self._worker = None
        self._events = []
        self._frame_count = 0
        self._start_time = 0
        lo = QVBoxLayout(self)
        lo.setContentsMargins(20, 18, 20, 18)
        lo.setSpacing(10)

        title = QLabel("IMU Fusion - Dual Sensor Analysis")
        title.setObjectName("PageTitle")
        title.setFont(QFont("Arial", 17, QFont.Bold))
        lo.addWidget(title)

        ctrl = QHBoxLayout()
        self._btn_start = QPushButton("Start BLE")
        self._btn_start.setObjectName("PrimaryButton")
        self._btn_stop = QPushButton("Stop")
        self._btn_stop.setObjectName("DangerButton")
        self._btn_stop.setEnabled(False)
        self._ck_elite = QComboBox()
        self._ck_elite.addItems(["Amateur benchmarks", "Elite benchmarks"])
        self._lb_status = QLabel("Not connected")
        self._lb_status.setObjectName("StatusLabel")
        self._btn_start.clicked.connect(self._start)
        self._btn_stop.clicked.connect(self._stop)
        ctrl.addWidget(self._btn_start)
        ctrl.addWidget(self._btn_stop)
        ctrl.addWidget(QLabel("Mode:"))
        ctrl.addWidget(self._ck_elite)
        ctrl.addStretch(1)
        ctrl.addWidget(self._lb_status)
        lo.addLayout(ctrl)

        sensor_row = QHBoxLayout()
        self._elbow_t = QPlainTextEdit()
        self._elbow_t.setReadOnly(True)
        self._elbow_t.setMaximumHeight(120)
        self._wrist_t = QPlainTextEdit()
        self._wrist_t.setReadOnly(True)
        self._wrist_t.setMaximumHeight(120)
        eg = QGroupBox("Elbow (Sensor 1)")
        el_l = QVBoxLayout(eg)
        el_l.addWidget(self._elbow_t)
        sensor_row.addWidget(eg)
        wg = QGroupBox("Wrist (Sensor 2)")
        wl_l = QVBoxLayout(wg)
        wl_l.addWidget(self._wrist_t)
        sensor_row.addWidget(wg)
        lo.addLayout(sensor_row)

        grid = QGridLayout()
        self._lb_strokes = QLabel("0")
        self._lb_score = QLabel("--")
        self._lb_frames = QLabel("0")
        self._lb_session = QLabel("0s")
        for lb in [self._lb_strokes, self._lb_score, self._lb_frames, self._lb_session]:
            lb.setFont(QFont("monospace", 22))
            lb.setAlignment(Qt.AlignCenter)
            lb.setStyleSheet("color:#00e5ff")
        grid.addWidget(QLabel("Strokes"), 0, 0, Qt.AlignCenter)
        grid.addWidget(self._lb_strokes, 1, 0)
        grid.addWidget(QLabel("Avg Score"), 0, 1, Qt.AlignCenter)
        grid.addWidget(self._lb_score, 1, 1)
        grid.addWidget(QLabel("Frames"), 0, 2, Qt.AlignCenter)
        grid.addWidget(self._lb_frames, 1, 2)
        grid.addWidget(QLabel("Session"), 0, 3, Qt.AlignCenter)
        grid.addWidget(self._lb_session, 1, 3)
        lo.addLayout(grid)

        self._ev_text = QPlainTextEdit()
        self._ev_text.setReadOnly(True)
        self._ev_text.setMaximumHeight(200)
        lo.addWidget(QLabel("Stroke Events"))
        lo.addWidget(self._ev_text)

        csv_row = QHBoxLayout()
        self._csv_p = QLineEdit()
        self._csv_p.setPlaceholderText("CSV file path...")
        btn_csv = QPushButton("Process CSV")
        btn_csv.clicked.connect(self._proc_csv)
        csv_row.addWidget(self._csv_p)
        csv_row.addWidget(btn_csv)
        lo.addLayout(csv_row)
        self._lb_csv = QLabel("")
        lo.addWidget(self._lb_csv)
        lo.addStretch(1)

        self._timer = QTimer()
        self._timer.timeout.connect(self._tick)
        self._timer.start(500)

    def _tick(self):
        if self._worker and self._worker.isRunning():
            e = time.time() - self._start_time if self._start_time else 0
            self._lb_session.setText(f"{e:.0f}s")
            self._lb_frames.setText(str(self._frame_count))

    def _start(self):
        elite = self._ck_elite.currentIndex() == 1
        self._worker = IMUWorker(elite=elite)
        self._worker.data_updated.connect(self._on_data)
        self._worker.event_detected.connect(self._on_event)
        self._worker.start()
        self._btn_start.setEnabled(False)
        self._btn_stop.setEnabled(True)
        self._start_time = time.time()
        self._frame_count = 0
        self._events = []
        self._ev_text.clear()
        self._lb_status.setText("Connecting...")

    def _stop(self):
        if self._worker:
            self._worker.stop()
            self._worker.wait(3000)
        self._btn_start.setEnabled(True)
        self._btn_stop.setEnabled(False)
        self._lb_status.setText("Stopped")

    def _on_data(self, d):
        if "error" in d:
            self._lb_status.setText(f"Error: {d['error']}")
            return
        if "status" in d:
            self._lb_status.setText(f"{d['status']} ({d.get('sensors',0)} sensors)")
            return
        self._frame_count += 1
        if "elbow" in d:
            x = d["elbow"]
            self._elbow_t.setPlainText(
                f"Acc:  {x['acc_x']:.3f}  {x['acc_y']:.3f}  {x['acc_z']:.3f} g\n"
                f"Gyro: {x['gyro_x']:.0f}  {x['gyro_y']:.0f}  {x['gyro_z']:.0f} deg/s\n"
                f"Roll:{x['roll']:.1f}  Pitch:{x['pitch']:.1f}  Yaw:{x['yaw']:.1f}")
        if "wrist" in d:
            x = d["wrist"]
            self._wrist_t.setPlainText(
                f"Acc:  {x['acc_x']:.3f}  {x['acc_y']:.3f}  {x['acc_z']:.3f} g\n"
                f"Gyro: {x['gyro_x']:.0f}  {x['gyro_y']:.0f}  {x['gyro_z']:.0f} deg/s\n"
                f"Roll:{x['roll']:.1f}  Pitch:{x['pitch']:.1f}  Yaw:{x['yaw']:.1f}")

    def _on_event(self, ev):
        self._events.append(ev)
        self._lb_strokes.setText(str(len(self._events)))
        scores = [e["score"] for e in self._events if "score" in e]
        if scores:
            self._lb_score.setText(f"{sum(scores)/len(scores):.0f}")
        self._ev_text.appendPlainText(
            f"[{ev['type']}] Score={ev['score']} ({ev['label']}) "
            f"Peak={ev['peak_gyro']}deg/s Dur={ev['duration']}s "
            f"Conf={ev['confidence']:.2f}")

    def _proc_csv(self):
        p = self._csv_p.text().strip()
        if not p or not os.path.exists(p):
            self._lb_csv.setText("File not found")
            return
        try:
            from process_session import load_csv, process, write_output_csv
            frames = load_csv(p)
            elite = self._ck_elite.currentIndex() == 1
            scored, ft, fs, summary = process(frames, elite=elite)
            out = p.replace(".csv", "_processed.csv")
            write_output_csv(p, out, frames, ft, fs)
            self._lb_csv.setText(
                f"OK: {summary['total_strokes']} strokes, "
                f"Avg={summary['overall_avg']}")
        except Exception as e:
            self._lb_csv.setText(f"Error: {e}")
class MainWindow(QMainWindow):
    def __init__(self,cfg,kiosk=False):
        super().__init__();self.setWindowTitle(APP_VERSION);self.setMinimumSize(800,480)
        c=QWidget();self.setCentralWidget(c)
        o=QVBoxLayout(c);o.setContentsMargins(0,0,0,0);o.setSpacing(0)
        o.addWidget(HeaderBar(self))
        b=QHBoxLayout();b.setContentsMargins(0,0,0,0);b.setSpacing(0);o.addLayout(b,1)
        sb=QFrame();sb.setObjectName("Sidebar");sb.setFixedWidth(172)
        sl=QVBoxLayout(sb);sl.setContentsMargins(10,12,10,12);sl.setSpacing(8)
        lg=QLabel("ELF AI");lg.setObjectName("Logo")
        lg.setFont(QFont("Arial",18,QFont.Bold));lg.setAlignment(Qt.AlignCenter);lg.setFixedHeight(46);sl.addWidget(lg)
        self.stack=QStackedWidget()
        for p in [HomePage(cfg),VisionPage(cfg),LLMPage(cfg),SportsAIPage(cfg),IMUFusionPage(cfg),SettingsPage(cfg)]:self.stack.addWidget(p)
        self.bg=QButtonGroup(self);self.bg.setExclusive(True)
        for txt,ix in [("Home",0),("Vision YOLO",1),("LLM Chat",2),("Sports AI",3),("IMU Fusion",4),("Settings",5)]:
            btn=SidebarButton(txt);self.bg.addButton(btn,ix);sl.addWidget(btn)
        sl.addStretch(1)
        eb=QPushButton("Exit App");eb.setObjectName("DangerButton");eb.setMinimumHeight(40)
        eb.clicked.connect(self.close);sl.addWidget(eb)
        self.bg.idClicked.connect(self.stack.setCurrentIndex);self.bg.button(0).setChecked(True)
        b.addWidget(sb);b.addWidget(self.stack,1)
        QShortcut(QKeySequence("Ctrl+Q"),self,self.close);QShortcut(QKeySequence(Qt.Key_Escape),self,self.close)
        if kiosk:self.showFullScreen()
        else:self._fit()
    def _fit(self):
        s=QApplication.primaryScreen()
        if s:
            g=s.availableGeometry()
            w=min(int(g.width()*0.92),1024);h=min(int(g.height()*0.85),700)
            self.setGeometry(g.x()+(g.width()-w)//2,g.y()+(g.height()-h)//2,w,h)
        else:self.resize(1024,680)

def apply_app_style(app,cfg):
    try:
        from qt_material import apply_stylesheet
        apply_stylesheet(app,theme=cfg.get("theme","dark_teal.xml"),extra={"font_family":"Arial","font_size":"12px","density_scale":"-2","danger":"#d32f2f","success":"#00acc1","warning":"#f9a825"})
    except Exception as e:print("[UI] qt-material:",repr(e))
    app.setStyleSheet(app.styleSheet()+'''
QMainWindow{background:#0b1220}
#HeaderBar{background:#0f172a;border-bottom:1px solid #1e293b}
#HeaderTitle{color:#e0f2fe;font-size:14px;font-weight:700}
#HeaderTime{color:#93c5fd;font-size:12px}
#Sidebar{background:#0f172a;border-right:1px solid #1e293b}
#Logo{color:#00e5ff}
#PageTitle{color:#e6f7ff}
#SubTitle{color:#b0bec5;font-size:12px}
#StatusLabel{color:#67e8f9;font-weight:700;min-width:70px}
#Card{border:1px solid #253449;border-radius:10px;padding:8px;background:rgba(255,255,255,0.035)}
#ChatBox{border:1px solid #253449;border-radius:10px;padding:10px;font-size:13px;background:rgba(0,0,0,0.25)}
QPushButton{text-transform:none;font-weight:600;border-radius:7px;min-height:32px}
QLineEdit{border-radius:7px;padding:6px;min-height:28px}
QPlainTextEdit{border-radius:7px;padding:6px;font-size:12px}
QGroupBox{color:#93c5fd;border:1px solid #253449;border-radius:8px;margin-top:8px;padding-top:14px;font-weight:700}
QGroupBox::title{subcontrol-origin:margin;left:10px;padding:0 6px}
QProgressBar{border:1px solid #253449;border-radius:5px;text-align:center;color:white}
QProgressBar::chunk{background:#00acc1;border-radius:4px}
#PrimaryButton{background:#0891b2;color:white}
#DangerButton,#CloseButton{background:#dc2626;color:white}
''')

def main():
    kiosk="--kiosk" in sys.argv or "--fullscreen" in sys.argv
    cfg=load_config()
    app=QApplication(sys.argv);apply_app_style(app,cfg)
    win=MainWindow(cfg,kiosk=kiosk)
    if not kiosk:win.show()
    sys.exit(app.exec_())

if __name__=="__main__":main()
