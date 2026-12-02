"""离线 OCR：RapidOCR（ONNX Runtime），中英文混排识别。"""

from __future__ import annotations

import io
import threading

_engine = None
_lock = threading.Lock()


def _get_engine():
    global _engine
    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR
        _engine = RapidOCR()
    return _engine


def _sort_key(item):
    box = item[0]
    ys = [p[1] for p in box]
    xs = [p[0] for p in box]
    return (round(min(ys) / 12), min(xs))


def recognize(image_bytes: bytes) -> str:
    """识别图片中的文字，按阅读顺序返回。"""
    from PIL import Image
    import numpy as np

    image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    # 小图放大有助于识别；常见截图本身足够清晰，不再二次放大，避免检测阶段过度缩放导致串行
    if max(image.size) < 900:
        scale = 1200 / max(image.size)
        image = image.resize((int(image.width * scale), int(image.height * scale)), Image.LANCZOS)

    array = np.array(image)[:, :, ::-1]  # RGB -> BGR，与 OpenCV 读图一致
    with _lock:
        engine = _get_engine()
        result, _ = engine(array)

    if not result:
        return ""

    lines = []
    for item in sorted(result, key=_sort_key):
        text = (item[1] or "").strip()
        if text:
            lines.append(text)
    return "\n".join(lines)
