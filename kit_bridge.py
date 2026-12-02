"""OdinSamKit 对接：优先用官方约定工具，未安装时回退到手写嵌入标记。"""

from __future__ import annotations

import json
from typing import Any

_BEGIN = "@@ODINSAM_KIT@@"
_END = "@@/ODINSAM_KIT@@"


def embed_kit_config(description: str, config: dict[str, Any]) -> str:
    """将 KIT 配置嵌入 DESCRIPTION；有 OdinSamKit 则复用其实现。"""
    try:
        from OdinSamKit.kit import embed_kit_config as _embed

        return _embed(description, config)
    except Exception:
        payload = json.dumps(config, ensure_ascii=False, separators=(",", ":"))
        base = (description or "").rstrip()
        return f"{base}\n\n{_BEGIN}\n{payload}\n{_END}"
