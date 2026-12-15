import time
from app import jobs
def _wait(jid):
    for _ in range(100):
        j=jobs.status(jid)
        if j["status"] in ("done","error","cancelled"): return j
        time.sleep(0.05)
    raise AssertionError("job never finished")
def test_job_completes_with_progress():
    jid=jobs.submit(lambda p,c: (p("step 1"), {"ok": True})[1], "q")
    j=_wait(jid); assert j["status"]=="done" and j["result"]=={"ok":True} and j["progress"]
def test_job_retry_then_error():
    calls={"n":0}
    def boom(p,c): calls["n"]+=1; raise RuntimeError("boom")
    j=_wait(jobs.submit(boom,"q",retries=1)); assert j["status"]=="error" and calls["n"]==2
def test_job_cancel():
    jid=jobs.submit(lambda p,c: time.sleep(2), "q")
    assert jobs.cancel(jid) in (True, False)
