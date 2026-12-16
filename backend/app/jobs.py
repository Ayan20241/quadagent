"""Async job queue: in-process worker pool with retry + cancellation.
Long research runs shouldn't hold an HTTP connection. Jobs survive
client disconnects; state is process-local (free tier, documented).
Swap interface mirrors Celery/RQ: submit/status/cancel."""
import threading, time, uuid
from concurrent.futures import ThreadPoolExecutor

_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="quadagent-job")
_jobs: dict[str, dict] = {}
_lock = threading.Lock()

def submit(fn, question: str, retries: int = 1, owner: str = "local") -> str:
    job_id = uuid.uuid4().hex[:12]
    job = {"id": job_id, "question": question, "status": "queued",
           "progress": [], "result": None, "error": "", "attempts": 0,
           "created_at": time.time(), "cancelled": False, "owner": owner}
    with _lock: _jobs[job_id] = job
    def work():
        for attempt in range(retries + 1):
            with _lock:
                if job["cancelled"]: job["status"] = "cancelled"; return
                job["status"] = "running"; job["attempts"] = attempt + 1
            try:
                result = fn(lambda line: job["progress"].append(line),
                            lambda: job["cancelled"])
                with _lock:
                    job["status"] = "cancelled" if job["cancelled"] else "done"
                    job["result"] = result
                return
            except Exception as exc:
                if attempt == retries or "429" in str(exc) or "rate_limit" in str(exc):
                    with _lock: job["status"] = "error"; job["error"] = "Job failed. Please try again."
                    return
                time.sleep(2)
    _pool.submit(work)
    return job_id

def status(job_id: str) -> dict | None:
    with _lock:
        job = _jobs.get(job_id)
        return dict(job) if job else None

def cancel(job_id: str) -> bool:
    with _lock:
        job = _jobs.get(job_id)
        if not job or job["status"] in ("done", "error", "cancelled"):
            return False
        job["cancelled"] = True
        if job["status"] == "queued": job["status"] = "cancelled"
        return True
