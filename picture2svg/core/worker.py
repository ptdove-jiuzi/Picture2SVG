# -*- coding: utf-8 -*-
"""Inference worker subprocess.

Speaks JSON-lines on stdio (requests on stdin, events on stdout).
Library prints (the model code prints banners) are diverted to stderr so
they never corrupt the protocol channel.

Run:  python -u -m picture2svg.core.worker     (dev)
      Picture2SVG.exe --worker                (packaged, cwd/py env preserved)

Requests:
  ping | load {model_dir,device,threads,low_mem}
  infer {image,resolution,max_new_tokens,temperature}
  abort | unload | quit
Events: load_stage, stage, delta, done, error  (all carry the request id).
"""
import gc
import json
import os
import queue
import sys
import threading
import time
import traceback

_REAL_STDOUT = None


def send(obj: dict):
    global _REAL_STDOUT
    data = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
    try:
        _REAL_STDOUT.write(data)
        _REAL_STDOUT.flush()
    except Exception:
        pass


def _start_parent_watchdog(parent_pid: int):
    """Background daemon that immediately terminates this worker (os._exit(0))
    if the GUI parent process dies or disappears — prevents orphan workers."""
    if parent_pid <= 0:
        return

    def _pid_alive(pid: int) -> bool:
        if os.name == "nt":
            try:
                import ctypes
                PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
                STILL_ACTIVE = 259
                k32 = ctypes.windll.kernel32
                h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
                if not h:
                    return False
                code = ctypes.c_ulong(0)
                ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
                k32.CloseHandle(h)
                return bool(ok and code.value == STILL_ACTIVE)
            except Exception:
                return True
        else:
            try:
                os.kill(pid, 0)
                return True
            except OSError:
                return False

    def _watch():
        while True:
            time.sleep(2.0)
            if not _pid_alive(parent_pid):
                os._exit(0)

    threading.Thread(target=_watch, daemon=True).start()


def _lower_process_priority():
    """Set worker process to BELOW_NORMAL priority on Windows so heavy CPU
    inference never freezes the desktop or GUI responsiveness."""
    if os.name == "nt":
        try:
            import ctypes
            BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
            k32 = ctypes.windll.kernel32
            k32.SetPriorityClass(k32.GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS)
        except Exception:
            pass


def main():
    global _REAL_STDOUT
    # keep the real stdout handle; divert python-level stdout to stderr
    _REAL_STDOUT = os.fdopen(os.dup(sys.stdout.fileno()), "wb", 0)
    sys.stdout = sys.stderr

    _lower_process_priority()
    parent_pid = int(os.environ.get("P2SVG_PARENT_PID", "0") or "0")
    _start_parent_watchdog(parent_pid)

    import torch
    torch.set_grad_enabled(False)

    state = {
        "runner": None,       # ModelRunner | None
        "busy": False,
        "abort": threading.Event(),
        "load_dir": None,
    }
    req_q: "queue.Queue" = queue.Queue()

    def respond(req, ok=True, **kw):
        obj = {"id": req.get("id"), "ok": bool(ok)}
        obj.update(kw)
        send(obj)

    def event(req, name, **kw):
        obj = {"event": name, "id": req.get("id")}
        obj.update(kw)
        send(obj)

    def reader():
        """Read stdin lines.

        IMPORTANT: `abort` must be handled on this thread and never queued.
        While a generation is running the main thread is blocked inside
        generate_stream(), so a queued abort would not be seen until the
        generation had already finished on its own.
        """
        try:
            for line in sys.stdin:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if obj.get("cmd") == "abort":
                    state["abort"].set()
                    respond(obj)
                    continue
                req_q.put(obj)
        except Exception:
            pass
        # stdin closed (parent exited or closed pipe) -> abort any in-flight generation and exit
        state["abort"].set()
        req_q.put(None)
        time.sleep(0.5)
        os._exit(0)

    threading.Thread(target=reader, daemon=True).start()

    from picture2svg.core.runner import ModelRunner, get_process_ram_mb

    while True:
        req = req_q.get()
        if req is None:
            return
        cmd = req.get("cmd")

        if cmd == "quit":
            return

        elif cmd == "ping":
            respond(req, loaded=state["runner"] is not None,
                    busy=state["busy"], ram_mb=get_process_ram_mb(),
                    model_dir=state["load_dir"])

        elif cmd == "abort":
            state["abort"].set()
            respond(req)

        elif cmd == "unload":
            state["runner"] = None
            gc.collect()
            respond(req)
            time.sleep(0.2)  # let the ack flush
            os._exit(0)      # only reliable way to return ~7 GB to the OS

        elif cmd == "load":
            if state["busy"]:
                respond(req, ok=False, error="busy")
                continue
            try:
                stage0 = time.time()

                def progress(stage, detail):
                    event(req, "load_stage", stage=stage, detail=str(detail)[:300])

                runner = ModelRunner(
                    model_dir=req.get("model_dir", ""),
                    device=req.get("device", "auto"),
                    precision=req.get("precision", "auto"),
                    threads=int(req.get("threads", 0) or 0),
                    low_mem=bool(req.get("low_mem", True)),
                    progress=progress,
                )
                runner.load()
                state["runner"] = runner
                state["load_dir"] = runner.model_dir
                respond(req, device=runner.device,
                        ram_mb=get_process_ram_mb(),
                        load_seconds=round(time.time() - stage0, 1))
            except Exception as e:
                traceback.print_exc()
                respond(req, ok=False, error=f"{type(e).__name__}: {e}")

        elif cmd == "infer":
            if state["runner"] is None:
                respond(req, ok=False, error="model_not_loaded")
                continue
            if state["busy"]:
                respond(req, ok=False, error="busy")
                continue
            state["busy"] = True
            state["abort"] = threading.Event()
            abort = state["abort"]
            try:
                runner = state["runner"]

                def on_delta(text, tokens, rate):
                    event(req, "delta", text=text, tokens=int(tokens),
                          rate=round(rate, 2), ram_mb=get_process_ram_mb())

                def on_stage(stage):
                    event(req, "stage", stage=stage)

                res = runner.generate_stream(
                    image_path=req.get("image", ""),
                    resolution=int(req.get("resolution", 1024)),
                    max_new_tokens=int(req.get("max_new_tokens", 30000)),
                    temperature=float(req.get("temperature", 0.0)),
                    on_delta=on_delta,
                    on_stage=on_stage,
                    abort=abort,
                )
                event(req, "done", ok=True, **res)
            except Exception as e:
                traceback.print_exc()
                event(req, "error", error=f"{type(e).__name__}: {e}")
            finally:
                state["busy"] = False
        else:
            respond(req, ok=False, error=f"unknown_cmd_{cmd}")


if __name__ == "__main__":
    try:
        main()
    finally:
        try:
            sys.stderr.flush()
        except Exception:
            pass
