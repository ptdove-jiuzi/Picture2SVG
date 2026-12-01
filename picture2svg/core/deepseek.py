# -*- coding: utf-8 -*-
"""DeepSeek (OpenAI-compatible) client for the AI layer-naming mode.

Sends each layer's *structural* description (tag, geometry, colors, text
content, child count — DeepSeek's chat API is text-only) plus image context,
and asks for JSON with Chinese-friendly names, optional groups and tags.
"""
import json
import re
import threading
from typing import Callable, List, Optional

import requests

DEFAULT_BASE = "https://api.deepseek.com"

SYSTEM_PROMPT_ZH = """\
你是资深平面设计师与图层管理助手。用户给你一张图片转成 SVG 后的图层结构描述，
请为每个图层起简洁专业的中文图层名（像 Photoshop 图层命名习惯，6~14字），
并给出合理的分组建议（可选）与内容标签。
只输出 JSON，不要解释。JSON 格式：
{"layers":[{"index":0,"name":"...","group":"...","tag":"..."}]}
group 为空字符串表示不分组；同名 group 的图层归为一组。"""

SYSTEM_PROMPT_EN = """\
You are a senior vector designer and Photoshop/Figma layer organization assistant.
Given the structural metadata of SVG layers converted from an image, assign concise,
professional English layer names (Photoshop/Figma style, 2-5 words) and optional semantic groups.
Output valid JSON only, no prose:
{"layers":[{"index":0,"name":"...","group":"...","tag":"..."}]}
Use an empty string for group if ungrouped."""


def _extract_json(text: str) -> Optional[dict]:
    if not text:
        return None
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return None
    try:
        return json.loads(m.group())
    except Exception:
        try:
            return json.loads(m.group().replace("'", '"'))
        except Exception:
            return None


class DeepSeekClient:
    def __init__(self, api_base: str = DEFAULT_BASE, api_key: str = "",
                 model: str = "deepseek-chat", timeout: int = 120):
        self.base = (api_base or DEFAULT_BASE).rstrip("/")
        if not self.base.endswith("/v1") and "api.deepseek.com" in self.base:
            self.base = self.base  # deepseek accepts both with/without /v1
        self.key = api_key
        self.model = model
        self.timeout = timeout

    # -- low level ----------------------------------------------------------
    def _chat(self, messages: List[dict], temperature: float = 0.3,
              json_mode: bool = True, retries: int = 2) -> str:
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "stream": False,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        last_err = None
        for i in range(retries + 1):
            try:
                r = requests.post(self.base + "/chat/completions",
                                  headers=headers, json=payload,
                                  timeout=self.timeout)
                if r.status_code == 401:
                    raise PermissionError("API key 无效 (401)")
                if r.status_code == 404:
                    raise ValueError(f"模型不存在或路径错误 (404): {self.model}")
                if r.status_code == 402:
                    raise PermissionError("余额不足 (402)")
                r.raise_for_status()
                data = r.json()
                return data["choices"][0]["message"]["content"]
            except (requests.Timeout, requests.ConnectionError) as e:
                last_err = e
        raise ConnectionError(f"网络错误: {last_err}")

    # -- public API ---------------------------------------------------------
    def list_models(self) -> List[str]:
        headers = {}
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        r = requests.get(self.base + "/models", headers=headers, timeout=30)
        r.raise_for_status()
        return [m.get("id", "") for m in r.json().get("data", [])]

    def test_connection(self) -> str:
        try:
            models = self.list_models()
            return f"OK · {len(models)} 个模型可用"
        except Exception as e:
            return f"FAIL · {e}"

    def rename_layers(self, layers_meta: List[dict], image_name: str = "",
                      extra_context: str = "",
                      progress: Optional[Callable[[str], None]] = None,
                      cancel: Optional[Callable[[], bool]] = None) -> dict:
        """layers_meta: [{index,name,tag,children,nodes,colors,text,bbox}]
        Returns {"layers": [{"index","name","group","tag"}]}"""
        results = []
        BATCH = 60
        for start in range(0, len(layers_meta), BATCH):
            if cancel and cancel():
                raise InterruptedError("cancelled")
            batch = layers_meta[start:start + BATCH]
            desc = {
                "image": image_name or "未命名图片",
                "extra": extra_context or "",
                "layers": batch,
            }
            try:
                from picture2svg.i18n import current_lang
                lang = current_lang()
            except Exception:
                lang = "en"
            sys_prompt = SYSTEM_PROMPT_ZH if lang == "zh" else SYSTEM_PROMPT_EN
            if lang == "zh":
                user = ("图片文件名: {img}\n以下是该图片 SVG 拆分后的图层结构描述(JSON)：\n{desc}\n"
                        "请为每个图层命名。index 必须原样返回。").format(
                    img=desc["image"],
                    desc=json.dumps(desc, ensure_ascii=False))
            else:
                user = ("Image file: {img}\nBelow is the JSON structural summary of the SVG layers:\n{desc}\n"
                        "Please name and group each layer. Preserve exact index values.").format(
                    img=desc["image"],
                    desc=json.dumps(desc, ensure_ascii=False))
            if progress:
                progress(f"Batch {start // BATCH + 1}/{(len(layers_meta) + BATCH - 1) // BATCH}")
            text = self._chat(
                [{"role": "system", "content": sys_prompt},
                 {"role": "user", "content": user}],
                temperature=0.3)
            parsed = _extract_json(text) or {}
            got = parsed.get("layers", [])
            for item in got:
                try:
                    idx = int(item.get("index"))
                    results.append({
                        "index": idx,
                        "name": str(item.get("name", "")).strip(),
                        "group": str(item.get("group", "")).strip(),
                        "tag": str(item.get("tag", "")).strip(),
                    })
                except Exception:
                    continue
        return {"layers": [r for r in results if r["name"]]}


def layer_meta_from_document(doc) -> List[dict]:
    """Build the structural description list from an SVGDocument."""
    out = []
    for layer in doc.layers:
        m = layer.meta
        out.append({
            "index": layer.index,
            "当前名": layer.name,
            "tag": m["tag"],
            "id": (layer.elem.get("id") or "") if hasattr(layer, "elem") else "",
            "children": m["children"],
            "nodes": m["nodes"],
            "strokes": m["strokes"],
            "colors": m["colors"][:3],
            "text": m["text"],
        })
    return out
