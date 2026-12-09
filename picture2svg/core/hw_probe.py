# -*- coding: utf-8 -*-
"""Zero-torch hardware & system memory probes for the lightweight GUI process."""
import ctypes
import sys
from picture2svg.core.env_manager import detect_host_gpu


def memory_info() -> dict:
    try:
        class MSTAT(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_uint64),
                ("ullAvailPhys", ctypes.c_uint64),
                ("ullTotalPageFile", ctypes.c_uint64),
                ("ullAvailPageFile", ctypes.c_uint64),
                ("ullTotalVirtual", ctypes.c_uint64),
                ("ullAvailVirtual", ctypes.c_uint64),
                ("ullAvailExtendedVirtual", ctypes.c_uint64),
            ]
        m = MSTAT()
        m.dwLength = ctypes.sizeof(MSTAT)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return {
            "avail_phys_gb": m.ullAvailPhys / 1e9,
            "avail_page_gb": m.ullAvailPageFile / 1e9,
        }
    except Exception:
        return {"avail_phys_gb": 16.0, "avail_page_gb": 16.0}


_GPU_CACHE = None


def gpu_info() -> dict:
    global _GPU_CACHE
    if _GPU_CACHE is None:
        d = detect_host_gpu()
        _GPU_CACHE = {
            "cuda_available": bool(d.get("has_nvidia", False)),
            "name": str(d.get("gpu_name", "")),
            "vram_gb": float(d.get("vram_gb", 0.0)),
            "driver": str(d.get("driver", "")),
            "compute_cap": str(d.get("compute_cap", "")),
            "driver_cuda": str(d.get("driver_cuda", "")),
            "recommended_profile": str(d.get("recommended_profile", "cpu")),
        }
    return _GPU_CACHE


def recommend_precision() -> str:
    if gpu_info().get("cuda_available"):
        return "bf16"
    if sys.platform.startswith("win"):
        return "mmap"
    info = memory_info()
    if info["avail_phys_gb"] >= 10.0 and info["avail_page_gb"] >= 9.0:
        return "bf16"
    return "int8"
