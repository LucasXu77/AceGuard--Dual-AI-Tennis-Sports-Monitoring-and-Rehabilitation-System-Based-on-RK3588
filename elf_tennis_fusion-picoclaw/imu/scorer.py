# scorer.py — Reference-Based Tennis Stroke Scoring Engine
import math
from typing import Dict, List
from dataclasses import dataclass
from classifier import StrokeType, StrokeEvent

@dataclass
class MetricRef:
    name: str; unit: str; elite: float; amateur: float; weight: float; higher_better: bool = True

REFERENCE_DB: Dict[StrokeType, List[MetricRef]] = {
    StrokeType.SERVE: [
        MetricRef("Peak Angular Velocity","deg/s",2420,1200,25),
        MetricRef("Impact Acceleration","g",15,8,20),
        MetricRef("Pitch Range of Motion","deg",130,90,15),
        MetricRef("Motion Duration","s",0.8,1.0,10,False),
        MetricRef("Wrist Peak Speed","deg/s",1100,600,15),
        MetricRef("Elbow Extension ROM","deg",80,50,15),
    ],
    StrokeType.FOREHAND: [
        MetricRef("Peak Angular Velocity","deg/s",1400,700,25),
        MetricRef("Impact Acceleration","g",12,6,20),
        MetricRef("Yaw Range of Motion","deg",110,70,15),
        MetricRef("Motion Duration","s",0.35,0.45,10,False),
        MetricRef("Wrist Peak Speed","deg/s",800,400,15),
        MetricRef("Shoulder Rotation ROM","deg",120,70,15),
    ],
    StrokeType.BACKHAND: [
        MetricRef("Peak Angular Velocity","deg/s",1200,600,25),
        MetricRef("Impact Acceleration","g",10,5,20),
        MetricRef("Yaw Range of Motion","deg",95,60,15),
        MetricRef("Motion Duration","s",0.35,0.45,10,False),
        MetricRef("Wrist Peak Speed","deg/s",700,350,15),
        MetricRef("Trunk Rotation ROM","deg",100,60,15),
    ],
    StrokeType.VOLLEY: [
        MetricRef("Peak Angular Velocity","deg/s",600,300,30),
        MetricRef("Impact Acceleration","g",8,4,25),
        MetricRef("Motion Duration","s",0.2,0.3,25,False),
        MetricRef("Wrist Stability","deg",15,25,20,False),
    ],
    StrokeType.SLICE: [
        MetricRef("Peak Angular Velocity","deg/s",1100,500,25),
        MetricRef("Impact Acceleration","g",10,5,20),
        MetricRef("Roll Range of Motion","deg",80,50,20),
        MetricRef("Motion Duration","s",0.3,0.4,15,False),
        MetricRef("Wrist Peak Speed","deg/s",650,300,20),
    ],
    StrokeType.UNKNOWN: [
        MetricRef("Peak Angular Velocity","deg/s",800,400,40),
        MetricRef("Impact Acceleration","g",10,5,40),
        MetricRef("Motion Duration","s",0.4,0.5,20,False),
    ],
}

@dataclass
class ScoreDetail:
    metric_name: str; unit: str; actual: float; reference: float; score: float; weight: float; weighted: float

@dataclass
class StrokeScore:
    stroke_type: StrokeType; composite: float; details: List[ScoreDetail]
    timestamp: float; label: str

class ReferenceScorer:
    def __init__(self, use_elite: bool = False): self.use_elite = use_elite
    def score_stroke(self, event: StrokeEvent) -> StrokeScore:
        refs = REFERENCE_DB.get(event.stroke_type, REFERENCE_DB[StrokeType.UNKNOWN])
        actuals = self._extract_actuals(event); details = []
        total_weight = 0; weighted_sum = 0
        for ref in refs:
            actual = actuals.get(ref.name, 0)
            benchmark = ref.elite if self.use_elite else ref.amateur
            if benchmark == 0:
                s = 50; w = 0
            elif ref.higher_better:
                s = 100.0 if actual >= benchmark else max(0, 100 - (benchmark-actual)/benchmark*100)
            else:
                s = 100.0 if actual <= benchmark else max(0, 100 - (actual-benchmark)/benchmark*100)
            weighted = s * ref.weight / 100.0
            total_weight += ref.weight; weighted_sum += weighted
            details.append(ScoreDetail(ref.name, ref.unit, round(actual,1), round(benchmark,1), round(s,1), ref.weight, round(weighted,1)))
        composite = weighted_sum / total_weight * 100 if total_weight > 0 else 50
        label = "Excellent" if composite>=85 else "Good" if composite>=70 else "Fair" if composite>=50 else "Needs Work"
        return StrokeScore(event.stroke_type, round(composite,1), details, event.start_time, label)
    def _extract_actuals(self, event: StrokeEvent) -> Dict[str, float]:
        return {
            "Peak Angular Velocity": event.peak_gyro, "Impact Acceleration": event.peak_acc,
            "Pitch Range of Motion": event.wrist_rom[1], "Yaw Range of Motion": event.wrist_rom[2],
            "Roll Range of Motion": event.wrist_rom[0], "Motion Duration": event.duration,
            "Elbow Extension ROM": event.elbow_rom[1],
            "Shoulder Rotation ROM": max(event.wrist_rom[2], event.elbow_rom[2]),
            "Trunk Rotation ROM": event.elbow_rom[2],
            "Wrist Peak Speed": event.peak_gyro, "Wrist Stability": event.wrist_rom[0],
        }

class SessionSummary:
    def __init__(self):
        self.scores: List[StrokeScore] = []; self._by_type: Dict[StrokeType, List[StrokeScore]] = {}
    def add(self, score: StrokeScore):
        self.scores.append(score)
        st = score.stroke_type
        if st not in self._by_type: self._by_type[st] = []
        self._by_type[st].append(score)
    def summary(self) -> dict:
        result = {"total_strokes":len(self.scores),
                  "overall_avg":round(sum(s.composite for s in self.scores)/max(len(self.scores),1),1),
                  "by_type":{}}
        for st, scores in self._by_type.items():
            avg = sum(s.composite for s in scores)/max(len(scores),1)
            result["by_type"][st.name] = {"count":len(scores),"avg_score":round(avg,1),
                                           "best":round(max(s.composite for s in scores),1)}
        return result
    def clear(self): self.scores.clear(); self._by_type.clear()
