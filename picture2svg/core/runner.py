# -*- coding: utf-8 -*-
"""Device-agnostic inference runner for baidu/Unlimited-SVG.

Replicates the official ``modeling_unlimitedsvg.py::infer`` flow (crop_mode=False,
global view only) but without the hard-coded CUDA calls, so it runs on CPU or
CUDA. Adds: streaming deltas, abort, a low-memory chunked attention patch for
the SAM vision tower at 2048², and precision strategies:

  bf16  — official fidelity, resident weights (6.7 GB private RAM). Default
          on CUDA / on roomy Linux boxes.
  mmap  — official bf16 fidelity with weights kept as zero-copy memory-mapped
          views of the safetensors file: near-instant load, ~1 GB private
          commit, the OS pages weights in/out of RAM on demand (the model file
          itself is the backing store). Default on Windows — and the only
          low-RAM route there, because PyTorch Windows wheels ship without
          the quantized::linear CPU kernels.
  int8  — stream-quantized dynamic INT8 for every nn.Linear (fp32
          activations), ~4 GB resident. Linux fallback for tight RAM
          (requires quantized CPU kernels, unavailable on official Windows
          builds).

Official references (MIT, Baidu Inc.):
  https://github.com/baidu/Unlimited-SVG
  https://huggingface.co/baidu/Unlimited-SVG
"""
import ctypes
import math
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import torch
from PIL import Image, ImageOps
from torchvision import transforms
from transformers import StoppingCriteria

# Explicit imports required by Unlimited-SVG's dynamic remote code
# (modeling_unlimitedsvg.py / deepencoder.py / modeling_deepseekv2.py) so that
# frozen builds (PyInstaller) always bundle them.
import addict  # noqa: F401
import easydict  # noqa: F401
import einops  # noqa: F401
import tqdm  # noqa: F401
import accelerate  # noqa: F401
import requests  # noqa: F401

IMAGE_TOKEN_ID = 128815
BOS_ID = 0
PATCH_SIZE = 16
DOWNSAMPLE_RATIO = 4


# ---------------------------------------------------------------------------
# memory helpers
# ---------------------------------------------------------------------------
class _PMC(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t)]


_K32 = None


def get_process_ram_mb() -> float:
    """Working-set RAM of this process in MB (-1 if unavailable)."""
    global _K32
    try:
        if _K32 is None:
            _K32 = ctypes.WinDLL("kernel32", use_last_error=True)
            _K32.GetCurrentProcess.restype = ctypes.c_void_p
            fn = getattr(_K32, "K32GetProcessMemoryInfo", None) or \
                ctypes.WinDLL("psapi.dll").GetProcessMemoryInfo
            fn.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PMC), ctypes.c_ulong]
            fn.restype = ctypes.c_int
            _K32._mem_fn = fn
        pmc = _PMC()
        pmc.cb = ctypes.sizeof(_PMC)
        if not _K32._mem_fn(_K32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
            return -1.0
        return pmc.WorkingSetSize / (1024 * 1024)
    except Exception:
        return -1.0


def memory_info() -> dict:
    try:
        class MSTAT(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong),
                        ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_uint64),
                        ("ullAvailPhys", ctypes.c_uint64),
                        ("ullTotalPageFile", ctypes.c_uint64),
                        ("ullAvailPageFile", ctypes.c_uint64),
                        ("ullTotalVirtual", ctypes.c_uint64),
                        ("ullAvailVirtual", ctypes.c_uint64),
                        ("ullAvailExtendedVirtual", ctypes.c_uint64)]
        m = MSTAT()
        m.dwLength = ctypes.sizeof(MSTAT)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return {"avail_phys_gb": m.ullAvailPhys / 1e9,
                "avail_page_gb": m.ullAvailPageFile / 1e9}
    except Exception:
        return {"avail_phys_gb": 16.0, "avail_page_gb": 16.0}


def recommend_precision() -> str:
    if torch.cuda.is_available():
        return "bf16"
    if sys.platform.startswith("win"):
        # torch.ao quantized CPU kernels are not shipped in Windows wheels —
        # mmap keeps fidelity AND makes 16 GB-class machines viable.
        return "mmap"
    info = memory_info()
    if info["avail_phys_gb"] >= 10.0 and info["avail_page_gb"] >= 9.0:
        return "bf16"
    return "int8"


def gpu_info() -> dict:
    """Probe NVIDIA CUDA availability, device name, VRAM (GB), and BF16 support."""
    try:
        if torch.cuda.is_available():
            props = torch.cuda.get_device_properties(0)
            vram_gb = getattr(props, "total_memory", 0) / (1024 ** 3)
            bf16_ok = bool(getattr(torch.cuda, "is_bf16_supported", lambda: True)())
            return {
                "cuda_available": True,
                "name": props.name,
                "vram_gb": round(vram_gb, 1),
                "bf16": bf16_ok,
                "cuda_version": getattr(torch.version, "cuda", "") or "",
            }
    except Exception:
        pass
    return {
        "cuda_available": False,
        "name": "",
        "vram_gb": 0.0,
        "bf16": False,
        "cuda_version": getattr(torch.version, "cuda", "") or "",
    }


# ---------------------------------------------------------------------------
# image preparation (identical to the official example)
# ---------------------------------------------------------------------------
def flatten_alpha(image: Image.Image) -> Image.Image:
    if image.mode not in ("RGBA", "LA", "PA") and "transparency" not in image.info:
        return image.convert("RGB")
    rgba = image.convert("RGBA")
    white = Image.new("RGB", rgba.size, (255, 255, 255))
    white.paste(rgba, mask=rgba.getchannel("A"))
    return white


def prepare_canvas(image_path: str, size: int) -> Image.Image:
    with Image.open(image_path) as im:
        im = ImageOps.exif_transpose(im)
        im = flatten_alpha(im)
        return ImageOps.pad(im, (size, size),
                            method=Image.Resampling.BICUBIC,
                            color=(127, 127, 127))


# ---------------------------------------------------------------------------
# streamer + abort
# ---------------------------------------------------------------------------
class DeltaStreamer:
    """transformers BaseStreamer-compatible: full-text snapshots at intervals.
    Also sets `abort_event` automatically as soon as a closing `</svg>` tag is emitted,
    so the model never wastes CPU/GPU cycles generating trailing tokens after `</svg>`.
    """

    def __init__(self, tokenizer, on_delta: Optional[Callable] = None,
                 interval: float = 0.4, abort_event: Optional[threading.Event] = None):
        self.tokenizer = tokenizer
        self.on_delta = on_delta
        self.interval = interval
        self.abort_event = abort_event
        self.completed_svg = False
        self.gen_ids: list = []
        self._prompt_seen = False
        self._first_token_at: Optional[float] = None
        self._last_emit = 0.0

    def put(self, value):
        if not torch.is_tensor(value):
            try:
                value = torch.as_tensor(value)
            except Exception:
                return
        if value.dim() == 0:
            return
        n = value.shape[-1]
        if n == 0:
            return
        if not self._prompt_seen:
            # transformers puts the whole prompt first (see generate() 4.46)
            self._prompt_seen = True
            if n > 4:
                return
        self.gen_ids.extend(value.reshape(-1).tolist())
        if self._first_token_at is None:
            self._first_token_at = time.time()

        # Check the tail tokens for `</svg>` so we can stop generation immediately
        if len(self.gen_ids) >= 4:
            try:
                tail_txt = self.tokenizer.decode(self.gen_ids[-16:], skip_special_tokens=True)
                if "</svg>" in tail_txt.lower():
                    self.completed_svg = True
                    if self.abort_event is not None:
                        self.abort_event.set()
            except Exception:
                pass

        now = time.time()
        if now - self._last_emit >= self.interval or self.completed_svg:
            self._last_emit = now
            self.emit()

    def emit(self):
        if not self.gen_ids or not self.on_delta:
            return
        try:
            text = self.tokenizer.decode(self.gen_ids, skip_special_tokens=True)
        except Exception:
            return
        dt = max(time.time() - self._first_token_at, 1e-6)
        self.on_delta(text, len(self.gen_ids), len(self.gen_ids) / dt)

    def end(self):
        self.emit()

    @property
    def text(self) -> str:
        return self.tokenizer.decode(self.gen_ids, skip_special_tokens=True)


class AbortCriteria(StoppingCriteria):
    def __init__(self, event: threading.Event):
        super().__init__()
        self.event = event

    def __call__(self, input_ids, score, **kwargs) -> bool:
        return self.event.is_set()


# ---------------------------------------------------------------------------
# low-memory SAM global attention (CPU only, seq > 8192)
# ---------------------------------------------------------------------------
def _patch_sam_attention_low_mem(model, enabled: bool, allow_cuda: bool = False) -> bool:
    """Monkey-patch deepencoder.Attention.forward with a row-chunked version.

    The original materializes a full (heads, L, L) relative-position bias —
    ~400 MB at 1024² but ~6.4 GB transient at 2048². The chunked version
    computes the same result block-by-block.
    """
    try:
        root_pkg = type(model).__module__.rsplit(".", 1)[0]
        import importlib
        deepenc = importlib.import_module(root_pkg + ".deepencoder")
        get_rel_pos = deepenc.get_rel_pos
        Attention = deepenc.Attention
        original_forward = Attention.forward

        def chunked_forward(self, x):
            B, H, W, _ = x.shape
            L = H * W
            if (not enabled) or (x.is_cuda and not allow_cuda) or L <= 8192 or not self.use_rel_pos:
                return original_forward(self, x)
            qkv = self.qkv(x).reshape(B, L, 3, self.num_heads, -1).permute(2, 0, 3, 1, 4)
            q, k, v = qkv.reshape(3, B * self.num_heads, L, -1).unbind(0)
            C = q.shape[-1]
            q_full = q.view(B, self.num_heads, L, C)
            k_full = k.view(B, self.num_heads, L, C)
            v_full = v.view(B, self.num_heads, L, C)
            Rh = get_rel_pos(H, H, self.rel_pos_h).to(q_full.dtype)
            Rw = get_rel_pos(W, W, self.rel_pos_w).to(q_full.dtype)
            out = torch.empty_like(q_full)
            rows = max(1, 1024 // W)
            for r0 in range(0, H, rows):
                r1 = min(r0 + rows, H)
                qs, qe = r0 * W, r1 * W
                rq = q_full[:, :, qs:qe, :].reshape(B, self.num_heads, r1 - r0, W, C)
                rh = torch.einsum("bnhwc,hkc->bnhwk", rq, Rh[r0:r1])
                rw = torch.einsum("bnhwc,wkc->bnhwk", rq, Rw)
                bias = (rh.unsqueeze(-1) + rw.unsqueeze(-2)).reshape(
                    B, self.num_heads, qe - qs, H, W)
                o = torch.nn.functional.scaled_dot_product_attention(
                    q_full[:, :, qs:qe, :], k_full, v_full, attn_mask=bias)
                out[:, :, qs:qe, :] = o
            x2 = out.view(B, self.num_heads, H, W, -1).permute(0, 2, 3, 1, 4).reshape(B, H, W, -1)
            return self.proj(x2)

        Attention.forward = chunked_forward
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# INT8 helpers (Linux-only path; Windows wheels lack quantized::linear)
# ---------------------------------------------------------------------------
def _quantize_weight(w: torch.Tensor) -> torch.Tensor:
    w32 = w.to(torch.float32)
    scale = float(w32.abs().max().item()) / 127.0
    if scale == 0.0:
        scale = 1e-9
    return torch.quantize_per_tensor(w32, scale, 0, torch.qint8)


# ---------------------------------------------------------------------------
# the runner
# ---------------------------------------------------------------------------
class ModelRunner:
    def __init__(self, model_dir: str, device: str = "auto",
                 precision: str = "auto", threads: int = 0,
                 low_mem: bool = True,
                 progress: Optional[Callable[[str, str], None]] = None):
        self.model_dir = str(Path(model_dir).resolve())
        self.device_name = device
        self.precision = precision
        self.threads = threads
        self.low_mem = low_mem
        self.progress = progress or (lambda stage, detail: None)
        self.tokenizer = None
        self.model = None
        self.device = None
        self.eos_id = 1
        self.param_count = 0

    # -- loading ------------------------------------------------------------
    def _resolve_device(self) -> str:
        want = self.device_name
        if want == "auto":
            return "cuda" if torch.cuda.is_available() else "cpu"
        if want == "cuda" and not torch.cuda.is_available():
            return "cpu"
        return want

    def _verify_cuda_and_dtype(self) -> str:
        """Run a real 4x4 CUDA kernel test before loading 6.7 GB weights and pick bf16 vs fp16."""
        gpu_name = "NVIDIA GPU"
        sm_txt = "unknown SM"
        cb = getattr(torch.version, "cuda", "") or "unknown"
        try:
            gpu_name = torch.cuda.get_device_name(0)
            cap = torch.cuda.get_device_capability(0)
            sm_txt = f"sm_{cap[0]}{cap[1]}"
        except Exception:
            pass
        try:
            a = torch.ones((4, 4), dtype=torch.float16, device="cuda")
            _ = (a @ a).sum().item()
            torch.cuda.synchronize()
        except Exception as e:
            raise RuntimeError(
                f"CUDA kernel execution failed on {gpu_name} ({sm_txt}) with PyTorch {torch.__version__} "
                f"(CUDA {cb}): {type(e).__name__}: {e}. "
                "Please open Settings -> Runtime Environment and switch to Picture2SVG's managed CUDA runtime."
            ) from e
        try:
            if getattr(torch.cuda, "is_bf16_supported", lambda: False)():
                b = torch.ones((4, 4), dtype=torch.bfloat16, device="cuda")
                _ = (b @ b).sum().item()
                torch.cuda.synchronize()
                return "bf16"
        except Exception:
            pass
        return "fp16"

    def load(self):
        from picture2svg.core.model_manager import ensure_cpu_patch
        st = ensure_cpu_patch(self.model_dir)
        self.progress("patch", st)

        if self.threads and self.threads > 0:
            torch.set_num_threads(int(self.threads))
        else:
            # Reserve 2 logical cores for Windows desktop & GUI responsiveness
            import os as _os
            logical = _os.cpu_count() or 4
            torch.set_num_threads(max(1, logical - 2))

        from transformers import AutoTokenizer
        self.progress("tokenizer", "")
        self.tokenizer = AutoTokenizer.from_pretrained(self.model_dir, trust_remote_code=True)
        self.eos_id = self.tokenizer.eos_token_id
        if self.eos_id is None:
            self.eos_id = 1

        self.device = self._resolve_device()
        precision = self.precision
        if self.device == "cuda":
            cuda_dtype = self._verify_cuda_and_dtype()
            if cuda_dtype == "fp16":
                self.progress("precision_note", "GPU lacks native BF16; using FP16 on CUDA")
                precision = "fp16"
            elif precision in ("auto", "int8", "mmap", "bf16"):
                precision = "bf16"
        else:
            if precision == "auto":
                precision = recommend_precision()
            if precision == "int8" and sys.platform.startswith("win"):
                self.progress("precision_note",
                              "int8 unavailable on Windows wheels; using mmap")
                precision = "mmap"
        self.precision = precision

        model = self._stream_load(precision)

        model.eval()
        if self.device == "cuda":
            self._move_model_to_cuda_staged(model)
        if self.low_mem:
            if self.device == "cpu":
                _patch_sam_attention_low_mem(model, True, allow_cuda=False)
            elif self.device == "cuda":
                try:
                    props = torch.cuda.get_device_properties(0)
                    vram_gb = getattr(props, "total_memory", 0) / (1024 ** 3)
                    if vram_gb <= 12.5:
                        _patch_sam_attention_low_mem(model, True, allow_cuda=True)
                except Exception:
                    pass
        self.model = model
        vram_info = ""
        if self.device == "cuda" and torch.cuda.is_available():
            try:
                vram_mb = torch.cuda.memory_allocated(0) / (1024 * 1024)
                vram_info = f" vram={vram_mb:.0f}MB"
            except Exception:
                pass
        self.progress("ready",
                      f"device={self.device} precision={precision} "
                      f"params={self.param_count/1e9:.2f}B{vram_info}")
        return self

    def _move_model_to_cuda_staged(self, model):
        """Transfer model weights to NVIDIA GPU block-by-block with live VRAM progress
        so the UI never stalls on cloud PCs / WDDM drivers."""
        t0 = time.time()
        self.progress("weights", "Initializing CUDA context on NVIDIA GPU…")
        init_dt = torch.float16 if self.precision == "fp16" else torch.bfloat16
        _ = torch.zeros(1, dtype=init_dt, device="cuda")
        gpu_name = "CUDA GPU"
        try:
            gpu_name = torch.cuda.get_device_name(0)
        except Exception:
            pass
        self.progress("weights", f"CUDA initialized ({gpu_name}) in {time.time()-t0:.1f}s")

        inner = getattr(model, "model", None)
        blocks = []
        if inner is not None:
            for attr in ("sam_model", "vision_model", "projector", "embed_tokens", "norm"):
                m = getattr(inner, attr, None)
                if m is not None:
                    blocks.append((attr, m))
            layers = getattr(inner, "layers", None)
            if layers is not None:
                for i, lyr in enumerate(layers):
                    blocks.append((f"MoE Layer {i+1}/{len(layers)}", lyr))
        lm_head = getattr(model, "lm_head", None)
        if lm_head is not None:
            blocks.append(("lm_head", lm_head))

        total = max(len(blocks), 1)
        for idx, (bname, submod) in enumerate(blocks, 1):
            submod.to("cuda")
            vram_gb = 0.0
            try:
                vram_gb = torch.cuda.memory_allocated(0) / (1024 ** 3)
            except Exception:
                pass
            self.progress(
                "weights",
                f"GPU [{idx}/{total}] {bname} -> {gpu_name} ({vram_gb:.2f} GB VRAM)",
            )

        # Move any remaining top-level parameters/buffers (e.g. image_newline, view_seperator)
        model.to("cuda")
        torch.cuda.synchronize()
        # Reclaim CPU-side mmap file cache pages after GPU upload
        if sys.platform.startswith("win"):
            try:
                k32 = ctypes.WinDLL("kernel32", use_last_error=True)
                k32.GetCurrentProcess.restype = ctypes.c_void_p
                psapi = ctypes.WinDLL("psapi.dll", use_last_error=True)
                psapi.EmptyWorkingSet.argtypes = [ctypes.c_void_p]
                psapi.EmptyWorkingSet.restype = ctypes.c_int
                psapi.EmptyWorkingSet(k32.GetCurrentProcess())
            except Exception:
                pass

    def _stream_load(self, precision: str):
        """meta-init + per-tensor checkpoint streaming.

        mmap : attach zero-copy file views (bf16 fidelity, ~instant, minimal
               private commit; the OS owns paging).
        bf16 : resident bf16 copies (GPU / roomy machines).
        int8 : swap each nn.Linear for a dynamic-INT8 Linear during streaming
               (fp32 activations) — Linux only.
        """
        from transformers import AutoConfig
        from transformers.dynamic_module_utils import get_class_from_dynamic_module
        from accelerate import init_empty_weights
        import safetensors

        self.progress("weights", f"streaming-{precision}")
        cls = get_class_from_dynamic_module(
            "modeling_unlimitedsvg.UnlimitedSVGForCausalLM", self.model_dir)
        config = AutoConfig.from_pretrained(self.model_dir, trust_remote_code=True)
        shards = sorted(Path(self.model_dir).glob("model-*.safetensors"))
        if not shards:
            raise FileNotFoundError("no model-*.safetensors in " + self.model_dir)

        prev_dtype = torch.get_default_dtype()
        if precision == "fp16":
            target_dt = torch.float16
        elif precision in ("mmap", "bf16"):
            target_dt = torch.bfloat16
        else:
            target_dt = torch.float32
        torch.set_default_dtype(target_dt)
        try:
            with init_empty_weights():
                model = cls(config)

            use_cuda = (self.device == "cuda")
            params = {}
            bufs = {}
            linear_specs = {}

            if precision == "int8":
                from torch.ao.nn.quantized.modules.linear import Linear as QLinear  # noqa
                def _collect(mod, prefix):
                    for name, child in list(mod.named_children()):
                        path = f"{prefix}.{name}" if prefix else name
                        if isinstance(child, torch.nn.Linear):
                            linear_specs[path] = (mod, name, child.in_features,
                                                   child.out_features,
                                                   child.bias is not None)
                        else:
                            _collect(child, path)

                _collect(model, "")
                for parent, attr, *_r in linear_specs.values():
                    delattr(parent, attr)
                self.progress("weights", f"int8 linears: {len(linear_specs)}")
                model.to_empty(device="cpu")
                params = dict(model.named_parameters())
                bufs = dict(model.named_buffers())
                param_keys = set(params.keys())
            else:
                # mmap / bf16 / fp16: replace _parameters/_buffers entries directly —
                # assigning .data on a meta param raises "incompatible tensor type"
                # None-valued entries are *removed* params (phantoms) — skip them
                param_map = {}
                buf_map = {}
                for mod_name, mod in model.named_modules():
                    prefix = mod_name + "." if mod_name else ""
                    for pname in list(mod._parameters.keys()):
                        if isinstance(mod._parameters.get(pname), torch.Tensor):
                            param_map[prefix + pname] = (mod, pname)
                    for bname in list(mod._buffers.keys()):
                        if isinstance(mod._buffers.get(bname), torch.Tensor):
                            buf_map[prefix + bname] = (mod, bname)
                param_keys = set(param_map.keys())

            loaded = set()
            pending_bias = {}
            t0 = time.time()
            done = 0
            n_params = 0
            st_handle = safetensors.safe_open(str(shards[0]), framework="pt", device="cpu")
            model._safetensors_handle = st_handle
            with torch.no_grad():
                f = st_handle
                keys = list(f.keys())
                for key in keys:
                    tensor = f.get_tensor(key)
                    if precision in ("mmap", "bf16", "fp16"):
                        if precision == "fp16" and tensor.dtype == torch.bfloat16:
                            tensor = tensor.to(torch.float16)
                        target = param_map.get(key) or buf_map.get(key)
                        if target is not None:
                            mod, name = target
                            if key in param_map:
                                mod._parameters[name] = torch.nn.Parameter(
                                    tensor, requires_grad=False)
                            else:
                                mod._buffers[name] = tensor
                            loaded.add(key)
                            n_params += tensor.numel()
                    else:  # int8
                        base, leaf = key.rsplit(".", 1)
                        spec = linear_specs.get(base)
                        if spec is not None:
                            parent, attr, in_f, out_f, has_bias = spec
                            if leaf == "weight":
                                q = getattr(parent, attr, None)
                                if q is None:
                                    q = QLinear(in_f, out_f, bias_=has_bias,
                                                dtype=torch.qint8)
                                    setattr(parent, attr, q)
                                bias = pending_bias.pop(base, None)
                                if bias is not None:
                                    bias = bias.to(torch.float32)
                                q.set_weight_bias(_quantize_weight(tensor), bias)
                                n_params += tensor.numel()
                                loaded.add(key)
                                if bias is not None:
                                    loaded.add(base + ".bias")
                            elif leaf == "bias":
                                q = getattr(parent, attr, None)
                                if q is not None:
                                    q.set_weight_bias(q.weight(),
                                                      tensor.to(torch.float32))
                                    loaded.add(key)
                                else:
                                    pending_bias[base] = tensor
                        elif key in params:
                            params[key].copy_(tensor)
                            n_params += tensor.numel()
                            loaded.add(key)
                        elif key in bufs:
                            bufs[key].copy_(tensor)
                            loaded.add(key)
                    del tensor
                    done += 1
                    if done % 250 == 0:
                        self.progress("weights",
                                      f"Binding tensors {done}/{len(keys)} "
                                      f"({time.time()-t0:.1f}s)")
            missing = [k for k in param_keys if k not in loaded]
            missing_weights = [k for k in missing if not k.endswith(".bias")]
            missing_biases = [k for k in missing if k.endswith(".bias")]
            if missing_weights:
                raise RuntimeError(
                    f"{len(missing_weights)} tensors missing from checkpoint, "
                    f"e.g. {missing_weights[:5]}")
            if missing_biases:
                # expert Linear biases are absent from the released checkpoint
                # (trained bias-free); zero-init reproduces the official
                # from_pretrained behaviour exactly.
                self.progress("weights",
                              f"zero-init {len(missing_biases)} unstored biases")
                dtype = (
                    torch.float16
                    if precision == "fp16"
                    else (torch.bfloat16 if precision in ("mmap", "bf16") else torch.float32)
                )
                device = "cuda" if use_cuda else "cpu"
                with torch.no_grad():
                    for k in missing_biases:
                        if precision == "int8":
                            params[k].zero_()
                        else:
                            mod, name = param_map[k]
                            shape = tuple(mod._parameters[name].shape)
                            mod._parameters[name] = torch.nn.Parameter(
                                torch.zeros(shape, dtype=dtype, device=device),
                                requires_grad=False)
            self.param_count = n_params
        finally:
            torch.set_default_dtype(prev_dtype)
        return model

    # -- generation ---------------------------------------------------------
    def generate_stream(self, image_path: str, resolution: int = 1024,
                        max_new_tokens: int = 30000, temperature: float = 0.0,
                        on_delta: Optional[Callable] = None,
                        on_stage: Optional[Callable] = None,
                        abort: Optional[threading.Event] = None,
                        emit_interval: float = 0.4) -> dict:
        assert self.model is not None, "call load() first"
        from transformers import StoppingCriteriaList

        t_start = time.time()
        res = int(resolution)
        canvas = prepare_canvas(image_path, res)

        image_transform = transforms.Compose([
            transforms.ToTensor(),
            transforms.Normalize((0.5, 0.5, 0.5), (0.5, 0.5, 0.5)),
        ])
        vision_dtype = (
            torch.float16
            if self.precision == "fp16"
            else (torch.bfloat16 if self.precision in ("mmap", "bf16") else torch.float32)
        )
        images_ori = image_transform(canvas).to(vision_dtype).unsqueeze(0)

        prompt_text = "<image> SVG:"
        text_splits = prompt_text.split("<image>")
        nq = math.ceil(res / PATCH_SIZE / DOWNSAMPLE_RATIO)

        def text_encode(text: str) -> list:
            return self.tokenizer.encode(text, add_special_tokens=False)

        ids: list = []
        mask: list = []
        head = text_encode(text_splits[0])
        ids += head
        mask += [False] * len(head)
        tokenized_image = ([IMAGE_TOKEN_ID] * nq + [IMAGE_TOKEN_ID]) * nq
        tokenized_image += [IMAGE_TOKEN_ID]
        ids += tokenized_image
        mask += [True] * len(tokenized_image)
        tail = text_encode(text_splits[-1])
        ids += tail
        mask += [False] * len(tail)
        ids = [BOS_ID] + ids
        mask = [False] + mask

        dev = next(self.model.parameters()).device
        input_ids = torch.tensor([ids], dtype=torch.long, device=dev)
        images_seq_mask = torch.tensor([mask], dtype=torch.bool, device=dev)
        images_crop = torch.zeros((1, 3, res, res), dtype=vision_dtype, device=dev)
        images_spatial_crop = [[1, 1]]

        stop_event = abort or threading.Event()
        streamer = DeltaStreamer(self.tokenizer, on_delta,
                                 interval=emit_interval, abort_event=stop_event)
        stop = StoppingCriteriaList([AbortCriteria(stop_event)])

        gen_kwargs = dict(
            input_ids=input_ids,
            images=[(images_crop, images_ori.to(dev))],
            images_seq_mask=images_seq_mask,
            images_spatial_crop=images_spatial_crop,
            eos_token_id=self.eos_id,
            max_new_tokens=int(max_new_tokens),
            no_repeat_ngram_size=0,
            repetition_penalty=1.0,
            use_cache=True,
            streamer=streamer,
            stopping_criteria=stop,
        )
        if temperature and float(temperature) > 0:
            gen_kwargs.update(do_sample=True, temperature=float(temperature), top_p=1.0)
        else:
            gen_kwargs.update(do_sample=False)

        if on_stage:
            on_stage("vision_prefill")
        from contextlib import nullcontext
        amp_dtype = torch.float16 if self.precision == "fp16" else torch.bfloat16
        amp_ctx = (
            torch.autocast("cuda", dtype=amp_dtype)
            if dev.type == "cuda"
            else nullcontext()
        )
        try:
            with torch.inference_mode(), amp_ctx:
                self.model.generate(**gen_kwargs)
        finally:
            # Immediately release KV cache & return mmap physical pages to OS standby list
            import gc
            gc.collect()
            if torch.cuda.is_available():
                try:
                    torch.cuda.empty_cache()
                except Exception:
                    pass
            if sys.platform.startswith("win") and self.precision == "mmap":
                try:
                    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
                    k32.GetCurrentProcess.restype = ctypes.c_void_p
                    psapi = ctypes.WinDLL("psapi.dll", use_last_error=True)
                    psapi.EmptyWorkingSet.argtypes = [ctypes.c_void_p]
                    psapi.EmptyWorkingSet.restype = ctypes.c_int
                    psapi.EmptyWorkingSet(k32.GetCurrentProcess())
                except Exception:
                    pass

        if streamer.gen_ids and streamer.gen_ids[-1] == self.eos_id:
            streamer.gen_ids = streamer.gen_ids[:-1]
        text = self.tokenizer.decode(streamer.gen_ids, skip_special_tokens=True).strip()
        elapsed = time.time() - t_start
        user_aborted = bool(abort and abort.is_set() and not streamer.completed_svg)
        return {
            "text": text,
            "tokens": len(streamer.gen_ids),
            "elapsed": elapsed,
            "aborted": user_aborted,
        }
