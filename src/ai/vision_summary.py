"""CAD 截图视觉概要（2026-11-28 新增）

只在 CAD/Creo 画面发生明显变化时才调用；复用现有 GLM 的 API Key 与 base_url，
不新增密钥配置。目标不是还原画图的每一步，而是回答「这段时间在干什么」。
"""

from __future__ import annotations

import base64
import io
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

_PROMPT = (
    "这是一张 CAD/Creo 工程设计软件的界面截图。"
    "请用一句中文概括用户当前正在做什么，例如「正在查看 GR1005 电池盖的结构与螺丝孔位」。\n"
    "要求：\n"
    "1. 只描述任务层面的动作（查看/修改/评审/标注哪份图纸或哪个部件）；\n"
    "2. 不要描述如何画线的细节，不要罗列尺寸数字；\n"
    "3. 如果无法判断，只回答「无法确定」；\n"
    "4. 不超过 40 个字，不要加引号和解释。"
)


class VisionSummary:
    """把 CAD 截图概括成一句人话"""

    def __init__(self, settings):
        self._settings = settings
        cfg = (settings.get("screenshot", {}) or {})
        self._model = str(cfg.get("cad_vision_model", "glm-4v-flash"))
        glm = (settings.ai.get("glm", {}) or {})
        self._api_key = str(glm.get("api_key", "") or "")
        self._base_url = str(
            glm.get("base_url", "https://open.bigmodel.cn/api/paas/v4")
        ).rstrip("/")
        self._available = bool(self._api_key) and not self._api_key.startswith("your-")

    def available(self) -> bool:
        return self._available

    def summarize(self, image, ocr_text: str = "") -> str:
        """返回一句概要；任何失败都返回空串，绝不影响截图主流程"""
        if not self._available:
            return ""
        try:
            import httpx
            from PIL import Image

            # 缩小 + JPEG 压缩，控制视觉 token 成本
            img = image.copy()
            img.thumbnail((1280, 1280))
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            buffer = io.BytesIO()
            img.save(buffer, format="JPEG", quality=75, optimize=True)
            b64 = base64.b64encode(buffer.getvalue()).decode("ascii")

            user_text = _PROMPT
            if ocr_text.strip():
                compact = " ".join(ocr_text.split())[:300]
                user_text += f"\n画面中识别到的文字（仅供参考）：{compact}"

            payload = {
                "model": self._model,
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_text},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
                        },
                    ],
                }],
                "max_tokens": 120,
                "temperature": 0.2,
            }
            response = httpx.post(
                f"{self._base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json=payload,
                timeout=25.0,
            )
            response.raise_for_status()
            data = response.json()
            content = data["choices"][0]["message"]["content"]
            summary = str(content or "").strip().strip('"').strip("'")
            if not summary or summary == "无法确定":
                return ""
            logger.info("CAD 视觉概要: %s", summary[:60])
            return summary[:80]
        except Exception:
            logger.warning("CAD 视觉概要调用失败（不影响截图）", exc_info=True)
            return ""
