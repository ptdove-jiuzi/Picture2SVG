# -*- coding: utf-8 -*-
"""SVG document model: extraction, layer tree, reordering, serialization.

Structure-agnostic: every top-level child of <svg> becomes one layer
(<g> = group layer, <path>/<rect>/... = shape layer). Partial (streaming)
SVG text is auto-closed so live previews and aborted jobs stay renderable.
"""
import copy
import re
import xml.etree.ElementTree as ET
from typing import List, Optional, Tuple

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"

ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)

# Non-visual resource/metadata elements that define gradients, clipPaths,
# masks, styles, etc. Always preserved when serializing single-layer subsets.
RESOURCE_TAGS = {
    "defs", "style", "linearGradient", "radialGradient", "pattern",
    "clipPath", "mask", "filter", "symbol", "marker",
    "metadata", "title", "desc", "script",
}

_amp = re.compile(r"&(?!#\d+;|#x[0-9a-fA-F]+;|\w+;)")
_num = re.compile(r"-?\d+(?:\.\d+)?")


def _local(tag) -> str:
    t = str(tag)
    return t.split("}", 1)[-1] if t.startswith("{") else t


def _parse_ok(s: str) -> bool:
    try:
        ET.fromstring(s)
        return True
    except Exception:
        return False


def extract_svg(text: str) -> Tuple[Optional[str], bool]:
    """(svg_string, complete). Handles finished and partial (auto-closed) SVG."""
    if not text:
        return None, False
    m = re.search(r"<svg\b", text)
    if not m:
        return None, False
    s = text[m.start():]
    end = s.rfind("</svg>")
    if end != -1:
        cand = s[: end + 6]
        if _parse_ok(cand):
            return cand, True
        # trailing junk after a real </svg> — take the first complete one
        m2 = re.search(r"<svg\b.*?</svg>", s, re.DOTALL)
        if m2 and _parse_ok(m2.group()):
            return m2.group(), True
    fixed = _auto_close(s)
    return (fixed, False) if fixed else (None, False)


def _needed_closes(chunk: str) -> str:
    opens = len(re.findall(r"<g[\s>]", chunk))
    closes = len(re.findall(r"</g>", chunk))
    return "</g>" * max(0, opens - closes)


def _auto_close(s: str) -> Optional[str]:
    s = _amp.sub("&amp;", s)
    cut = s.rfind(">") + 1
    for _ in range(300):
        if cut <= 5:
            return None
        chunk = s[:cut]
        trial = chunk + _needed_closes(chunk) + "</svg>"
        if _parse_ok(trial):
            return trial
        prev = s.rfind(">", 0, cut - 1)
        if prev == -1:
            return None
        cut = prev + 1
    return None


# ---------------------------------------------------------------------------
def _norm_color(v: str) -> str:
    if not v:
        return ""
    v = v.strip().lower()
    if v in ("none", "transparent"):
        return v
    m = re.match(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", v)
    if m:
        return "#{:02x}{:02x}{:02x}".format(*(min(255, int(x)) for x in m.groups()))
    return v


def summarize(elem: ET.Element) -> dict:
    meta = {"tag": _local(elem.tag), "colors": [], "text": "",
             "children": 0, "nodes": 0, "strokes": 0}
    nodes = list(elem.iter())
    for n in nodes:
        for attr in ("fill", "stroke"):
            c = _norm_color(n.get(attr, ""))
            if c and c not in ("none", "transparent") and c not in meta["colors"]:
                meta["colors"].append(c)
        if not meta["text"] and _local(n.tag) == "text" and (n.text or "").strip():
            meta["text"] = (n.text or "").strip()[:60]
    meta["nodes"] = len(nodes)
    meta["strokes"] = sum(1 for n in nodes if _local(n.tag) == "path")
    if _local(elem.tag) == "g":
        meta["children"] = len(list(elem))
    return meta


def default_name(layer_index: int, meta: dict, elem_id: str = "", lang: Optional[str] = None) -> str:
    if lang is None:
        try:
            from picture2svg.i18n import current_lang
            lang = current_lang()
        except Exception:
            lang = "en"
    tag = meta["tag"]
    if lang == "zh":
        cn = {"background": "背景", "rectangle": "矩形", "ellipse": "椭圆",
              "circle": "圆形", "triangle": "三角形", "text": "文字",
              "line": "线条", "star": "星形", "arrow": "箭头",
              "downward-triangle": "倒三角", "upward-triangle": "正三角",
              "icon": "图标", "border": "边框", "shadow": "阴影",
              "image": "位图", "logo": "标志", "path": "路径"}
        if elem_id:
            pretty = cn.get(elem_id.lower(), elem_id)
            return f"{layer_index + 1:03d} · {pretty}"
        bits = [f"{layer_index + 1:03d}"]
        if tag == "g":
            bits.append(f"图层组 ({meta['children']})")
        elif tag == "text" and meta["text"]:
            bits.append(f"文本 “{meta['text'][:16]}”")
        elif tag == "image":
            bits.append("位图")
        else:
            bits.append({"path": "路径", "rect": "矩形", "circle": "圆形",
                         "ellipse": "椭圆", "line": "直线", "polyline": "折线",
                         "polygon": "多边形"}.get(tag, tag))
    else:
        en = {"background": "Background", "rectangle": "Rectangle", "ellipse": "Ellipse",
              "circle": "Circle", "triangle": "Triangle", "text": "Text",
              "line": "Line", "star": "Star", "arrow": "Arrow",
              "downward-triangle": "Triangle (Down)", "upward-triangle": "Triangle (Up)",
              "icon": "Icon", "border": "Border", "shadow": "Shadow",
              "image": "Bitmap", "logo": "Logo", "path": "Path"}
        if elem_id:
            pretty = en.get(elem_id.lower(), elem_id.replace("-", " ").title())
            return f"{layer_index + 1:03d} · {pretty}"
        bits = [f"{layer_index + 1:03d}"]
        if tag == "g":
            bits.append(f"Group ({meta['children']})")
        elif tag == "text" and meta["text"]:
            bits.append(f"Text “{meta['text'][:16]}”")
        elif tag == "image":
            bits.append("Bitmap")
        else:
            bits.append({"path": "Vector Path", "rect": "Rectangle", "circle": "Circle",
                         "ellipse": "Ellipse", "line": "Line", "polyline": "Polyline",
                         "polygon": "Polygon"}.get(tag, tag.title()))
    if meta["colors"] and meta["colors"][0] not in ("none",):
        bits.append(meta["colors"][0])
    return " · ".join(bits)


# ---------------------------------------------------------------------------
class Layer:
    __slots__ = ("index", "elem", "tag", "meta", "visible", "export", "name",
                 "group", "ai_named", "custom_named")

    def __init__(self, index: int, elem: ET.Element):
        self.index = index
        self.elem = elem
        self.tag = _local(elem.tag)
        self.meta = summarize(elem)
        self.visible = True
        self.export = True
        self.name = default_name(index, self.meta, (elem.get("id") or "").strip())
        self.group = ""
        self.ai_named = False
        self.custom_named = False

    def refresh_default_name(self, lang: Optional[str] = None) -> None:
        if not self.ai_named and not self.custom_named:
            self.name = default_name(
                self.index, self.meta, (self.elem.get("id") or "").strip(), lang=lang)

    @property
    def uid(self) -> int:
        return id(self.elem)

    @property
    def is_resource(self) -> bool:
        return self.tag in RESOURCE_TAGS


# ---------------------------------------------------------------------------
class SVGDocument:
    def __init__(self, svg_string: str, complete: bool, raw_text: str = ""):
        self.svg_string = svg_string
        self.complete = complete
        self.raw_text = raw_text
        self.root = ET.fromstring(svg_string)
        self.layers: List[Layer] = [
            Layer(i, el) for i, el in enumerate(self.root)
            if isinstance(el.tag, str)          # skip comments/PIs
        ]

    # -- canvas ------------------------------------------------------------
    @property
    def view_box(self) -> Tuple[float, float, float, float]:
        vb = self.root.get("viewBox")
        if vb:
            parts = [float(x) for x in re.split(r"[\s,]+", vb.strip()) if x]
            if len(parts) == 4:
                return tuple(parts)
        try:
            w = float(self.root.get("width", "").rstrip("px") or 0)
            h = float(self.root.get("height", "").rstrip("px") or 0)
            if w and h:
                return (0.0, 0.0, w, h)
        except ValueError:
            pass
        return (0.0, 0.0, 2048.0, 2048.0)

    def content_rect(self, orig_w: int, orig_h: int) -> Tuple[float, float, float, float]:
        """Sub-rect of the SVG canvas where the user's (padded) image sits.

        The model receives the image centered on a square gray canvas
        (ImageOps.pad), so the content keeps the original aspect ratio
        centered inside the square viewBox — scale-free.
        """
        vx, vy, vw, vh = self.view_box
        m = float(max(orig_w, orig_h)) or 1.0
        cw = vw * orig_w / m
        ch = vh * orig_h / m
        return (vx + (vw - cw) / 2.0, vy + (vh - ch) / 2.0, cw, ch)

    # -- layer ops ----------------------------------------------------------
    def reorder(self, ordered: List[Layer]):
        """Rewrite <svg> children order to match ``ordered``."""
        keep = {}
        for el in list(self.root):
            keep[id(el)] = el
            self.root.remove(el)
        for layer in ordered:
            el = keep.get(layer.uid)
            if el is not None:
                self.root.append(el)
        self.layers = ordered
        for i, l in enumerate(ordered):
            l.index = i

    # -- serialization -----------------------------------------------------
    def serialize(self, subset: Optional[List[Layer]] = None,
                  visible_only: bool = False,
                  crop: Optional[Tuple[float, float, float, float]] = None,
                  write_names_as_id: bool = False,
                  include_resources: bool = True) -> bytes:
        root = ET.Element(self.root.tag, dict(self.root.attrib))
        emitted_ids = set()
        if include_resources:
            for layer in self.layers:
                if layer.is_resource:
                    root.append(copy.deepcopy(layer.elem))
                    emitted_ids.add(id(layer.elem))
        for layer in (self.layers if subset is None else subset):
            if id(layer.elem) in emitted_ids:
                continue
            if visible_only and not layer.visible:
                continue
            el = copy.deepcopy(layer.elem)
            if write_names_as_id and layer.name and not el.get("id"):
                el.set("id", re.sub(r"[^\w\-一-龥]+", "_", layer.name)[:80])
            root.append(el)
        if not root.get("xmlns") and not root.tag.startswith("{"):
            root.set("xmlns", SVG_NS)
        if crop is not None:
            root.set("viewBox", f"{crop[0]:.2f} {crop[1]:.2f} {crop[2]:.2f} {crop[3]:.2f}")
            root.set("width", f"{crop[2]:.2f}")
            root.set("height", f"{crop[3]:.2f}")
        try:
            ET.indent(root)
        except Exception:
            pass
        return ('<?xml version="1.0" encoding="UTF-8"?>\n'
                + ET.tostring(root, encoding="unicode")).encode("utf-8")

    def element_count(self) -> int:
        return len(self.layers)
