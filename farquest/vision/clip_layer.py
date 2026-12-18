"""Farquest 视觉识别层 — CLIP 判别式实时 domain 判定（V10 / M2）

架构定位（见 docs/v10_vision_layer_plan.md §7.3）：
- 视觉实时层用判别式（非生成式）CLIP，单次前向完成 domain 分类，CPU ~80ms。
- 标签文案直接采用网关权威 domain 集（code/analysis/creation/tool/conversation/
  multimodal），即"方案 A"：CLIP 直接输出网关 domain，无需二次映射。
- 置信度兜底：CLIP 无处决性类别（无法对图像任务域高置信）时归入 multimodal，
  由权威映射 rules.resolve_target_model 派发到云端 glm-5.3-flash，链路不卡死。

M2 只保证"接入 + 输出对齐"；判定准确率留待 M3 双轨评估。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# 方案 A：CLIP 候选标签 = 网关 domain 集，每类一段描述性文案（英文，CLIP 对英文更稳）
GATEWAY_DOMAIN_LABELS: Dict[str, str] = {
    "code": "computer programming source code, IDE editor with code, debugging logs, terminal",
    "analysis": "data charts, graphs, statistics, dashboards, spreadsheet with numbers",
    "creation": "artwork, design, drawing, painting, creative illustration, logo",
    "tool": "software application user interface, control panel, settings window, tool dashboard",
    "conversation": "chat message window, text conversation, messaging interface, people talking",
    "multimodal": "document with mixed images and text, presentation slide, mixed media layout",
}

# 默认置信度阈值：低于此值认为 CLIP 无处决性类别 → 归 multimodal 云端兜底
DEFAULT_THRESHOLD = 0.30
VALID_DOMAINS = set(GATEWAY_DOMAIN_LABELS)


class CLIPRecognizer:
    """CLIP 判别式 domain 判定器。模型权重加载见 __init__，CPU 友好。"""

    def __init__(
        self,
        model_dir: Optional[str] = None,
        threshold: float = DEFAULT_THRESHOLD,
        omp_threads: int = 8,
        model=None,
        processor=None,
    ):
        self.threshold = threshold
        self.model = model
        self.processor = processor
        if model_dir and model is None:
            import os

            os.environ.setdefault("OMP_NUM_THREADS", str(omp_threads))
            os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
            from transformers import CLIPModel, CLIPProcessor

            self.model = CLIPModel.from_pretrained(model_dir)
            self.processor = CLIPProcessor.from_pretrained(model_dir)
            self.model.eval()

    # ---- 核心判定 ----
    def classify_image(
        self, image_path: str, labels: Optional[Dict[str, str]] = None
    ) -> Dict[str, Any]:
        """对单张图片判定网关 domain，返回对齐 V9 的 JSON 片段 + CLIP 附加信息。"""
        if self.model is None or self.processor is None:
            return self._fallback("model_unavailable")
        import torch
        from PIL import Image

        lbl = labels or GATEWAY_DOMAIN_LABELS
        img = Image.open(image_path).convert("RGB")
        inputs = self.processor(
            text=list(lbl.values()), images=img, return_tensors="pt", padding=True
        )
        with torch.no_grad():
            out = self.model(**inputs)
        probs = out.logits_per_image.softmax(dim=1)[0]
        keys = list(lbl.keys())
        order = sorted(range(len(probs)), key=lambda i: -probs[i].item())
        top = [(keys[i], round(probs[i].item(), 4)) for i in order]
        domain, conf = top[0]
        if conf < self.threshold or domain not in VALID_DOMAINS:
            domain, conf = "multimodal", round(probs[list(lbl.keys()).index("multimodal")].item(), 4)
        return {
            "domain": domain,
            "complexity": None,  # CLIP 不定复杂度，由下游/文本路由补
            "confidence": float(conf),
            "clip_top": top,
            "vision_source": "clip",
        }

    def classify_video(
        self, video_path: str, num_frames: int = 4, labels: Optional[Dict[str, str]] = None
    ) -> Dict[str, Any]:
        """对短视频抽帧，逐帧 CLIP 判定并取 domain 众数。帧级置信取众数域均值。"""
        import torch

        try:
            import cv2
        except Exception:  # 无 opencv 时不抽帧，回退
            return self._fallback("cv2_unavailable")

        lbl = labels or GATEWAY_DOMAIN_LABELS
        cap = cv2.VideoCapture(video_path)
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if n <= 0:
            cap.release()
            return self._fallback("no_frames")
        import numpy as np

        idxs = np.linspace(0, n - 1, min(num_frames, n)).astype(int)
        votes: List[Tuple[str, float]] = []
        for i in idxs:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
            ok, fr = cap.read()
            if not ok:
                continue
            tmp = Path(video_path).parent / f"_clip_frame_{i}.png"
            cv2.imwrite(str(tmp), fr)
            r = self.classify_image(str(tmp), lbl)
            tmp.unlink(missing_ok=True)
            votes.append((r["domain"], r["confidence"]))
        cap.release()
        if not votes:
            return self._fallback("no_frames")
        from collections import Counter

        cnt = Counter(d for d, _ in votes)
        domain = cnt.most_common(1)[0][0]
        confs = [c for d, c in votes if d == domain]
        return {
            "domain": domain,
            "complexity": None,
            "confidence": round(sum(confs) / len(confs), 4),
            "clip_frames": {d: c for d, c in cnt.items()},
            "clips_seen": len(votes),
            "vision_source": "clip",
        }

    @staticmethod
    def _fallback(reason: str) -> Dict[str, Any]:
        return {
            "domain": "multimodal",
            "complexity": None,
            "confidence": 0.0,
            "reason": reason,
            "vision_source": "clip",
        }


def visual_l0_hit(query: str) -> bool:
    """L0 规则守卫：文本是否含视觉线索，命中才进入 CLIP 判定层。"""
    markers = [
        "图片", "截图", "视频", "ocr", "看图", "图中", "这张图", "这个视频",
        "screen", "image", "screenshot", "video", "picture", "photo",
    ]
    q = (query or "").lower()
    return any(m in q for m in markers)