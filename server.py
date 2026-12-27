"""Small web page for the demo: play the customer in a browser. Same graph as main.py.
Local run: uvicorn server:app --port 8000"""
import json
import queue
import threading
import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agent import db, llm
from agent.graph import run
from agent.phone import Phone, ScriptedPhone

SILENCE_SECONDS = 90  # includes the time the browser needs to speak


class WebPhone(Phone):
    """say() adds to a list the browser reads. listen() waits for the browser to send a reply."""

    def __init__(self):
        super().__init__()
        self.lines, self.replies = [], queue.Queue()
        self.waiting = False
        self.done = False
        self.hung_up = False

    def say(self, text):
        super().say(text)
        self.lines.append({"speaker": "agent", "text": text})

    def get_reply(self):
        if self.hung_up:
            return None
        self.waiting = True
        try:
            reply = self.replies.get(timeout=SILENCE_SECONDS)
        except queue.Empty:
            reply = None
        self.waiting = False
        self.lines.append({"speaker": "customer", "text": reply})
        return reply


class Reply(BaseModel):
    text: str | None = Field(default=None, max_length=300)  # None = no answer


@asynccontextmanager
async def lifespan(_):
    db.seed()
    yield


app = FastAPI(lifespan=lifespan)
busy = threading.Lock()  # one call at a time, because everyone shares the same mock data
phone = WebPhone()
phone.done = True


def start(job, new_phone=None):
    """Run a job in the background. It keeps the lock until it finishes."""
    global phone
    if not busy.acquire(blocking=False):
        raise HTTPException(409, "A call is already running. Try again in a minute.")
    phone = new_phone or phone

    def work():
        try:
            job()
        except Exception:
            traceback.print_exc()
            phone.lines.append({"speaker": "system", "text": "Something went wrong. Reset the data and try again."})
        finally:
            phone.done = True
            busy.release()
    threading.Thread(target=work, daemon=True).start()


@app.get("/")
def page():
    return FileResponse(db.ROOT / "web/index.html")


app.mount("/static", StaticFiles(directory=db.ROOT / "web"), name="static")


@app.get("/healthz")
def health():
    return {"ok": True}


@app.get("/api/cases")
def cases():
    rows = json.loads((db.ROOT / "data/test_cases.json").read_text(encoding="utf-8"))
    return [c for c in rows if c["on_site"]]


@app.get("/api/state")
def state():
    if not busy.locked() and not db.query("SELECT 1 FROM visits WHERE visit_date = %s LIMIT 1", (db.tomorrow(),)):
        db.seed()  # the day changed while the server was running
    return {
        "date": str(db.tomorrow()), "llm": llm.has_key(), "busy": busy.locked(),
        "to_call": db.query("""SELECT v.id, c.name, v.appliance, s.slot FROM visits v
                               JOIN customers c ON c.id = v.customer_id JOIN schedule s ON s.visit_id = v.id
                               WHERE v.status = 'booked' AND NOT c.do_not_call ORDER BY v.id"""),
        "schedule": db.query((db.ROOT / "sql/tomorrow_schedule.sql").read_text(encoding="utf-8")),
        "humans": list(db.mongo.calls.find({"needs_human": True}, {"_id": 0, "customer": 1, "human_reason": 1})),
        "last_call": db.mongo.calls.find_one({}, {"_id": 0, "customer": 1, "status": 1, "needs_human": 1, "human_reason": 1,
                                                 "extracted": 1},
                                             sort=[("_id", -1)]),
    }


@app.post("/api/call/{visit_id}")
def call(visit_id: int):
    if visit_id not in db.visits_to_call():
        raise HTTPException(404, "This visit was already called.")

    new_phone = WebPhone()
    start(lambda: run([visit_id], new_phone, f"web_call_visit_{visit_id}"), new_phone)
    return {"ok": True}


@app.get("/api/call")
def call_lines():
    return {"lines": phone.lines, "waiting": phone.waiting, "done": phone.done}


@app.post("/api/reply")
def reply(body: Reply):
    if not phone.waiting:
        raise HTTPException(409, "The agent is not waiting for a reply.")
    phone.waiting = False
    phone.replies.put((body.text or "").strip() or None)
    return {"ok": True}


@app.post("/api/hangup")
def hang_up():
    """The customer puts the phone down. The agent hears silence from here on."""
    phone.hung_up = True
    if phone.waiting:
        phone.waiting = False
        phone.replies.put(None)
    return {"ok": True}


@app.post("/api/run-day")
def run_day():
    """Fresh data, then the scripted replies for everyone."""
    def job():
        db.seed()
        scripts = json.loads((db.ROOT / "data/day_scripts.json").read_text(encoding="utf-8"))
        run(db.visits_to_call(), ScriptedPhone(scripts), "daily_calls", call_waiting_list=True)
    start(job)
    return {"ok": True}


@app.post("/api/reset")
def reset():
    if not busy.acquire(blocking=False):
        raise HTTPException(409, "A call is running. Try again when it ends.")
    try:
        db.seed()
    finally:
        busy.release()
    return {"ok": True}
