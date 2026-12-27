"""The three agents as one LangGraph graph.

next_call -> calling_agent -> detail_agent <-> faq_agent
    ^             |               |               |
    |             +--> human_handoff <------------+
    |                       |
    +------ save_call <-----+
next_call (nobody left) -> decision_agent -> END, or back to next_call for waiting-list customers
"""
from datetime import datetime, timezone
from typing import TypedDict
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from . import db, llm, rag, rules
from .messages import slot_name, text

MAX_TRIES = 2   # menu attempts for no answer / wrong key
MAX_TURNS = 6   # detail questions per call
KEYS = {"1": "confirm", "2": "cancel", "3": "reschedule"}


class State(TypedDict, total=False):
    # whole run
    run_id: str
    queue: list[int]        # visits still to call
    call_waiting_list: bool # also phone customers promoted from the waiting list
    # current call
    visit: dict | None
    action: str | None      # confirm / reschedule / cancel
    heard: str | None       # words not processed yet
    asked: str              # last thing the agent asked
    details: dict           # problem, landmark, preferred_slot, language
    question: str | None
    turns: int
    vague_count: int
    afternoon: bool         # customer said "after lunch" or similar
    not_home: bool          # customer said they cannot be there for the booked slot
    release_slot: bool
    human_reason: str | None
    goto: str               # where the conditional edge should go


def get_phone(config):
    return config["configurable"]["phone"]


# ---------- 1. calling agent ----------
def next_call(state: State, config: RunnableConfig):
    """Take the next visit from the queue and reset the per-call state."""
    queue = list(state["queue"])
    while queue:
        visit = db.get_visit(queue.pop(0))
        if visit["do_not_call"]:
            continue  # never phone someone who opted out
        get_phone(config).start(visit)
        return {"queue": queue, "visit": visit, "action": None, "heard": None, "asked": "", "question": None,
                "details": {"problem": None, "landmark": None, "preferred_slot": None, "language": "en"},
                "turns": 0, "vague_count": 0, "not_home": False, "afternoon": False, "release_slot": False,
                "human_reason": None, "goto": "calling_agent"}
    return {"queue": [], "visit": None, "goto": "decision_agent"}


def calling_agent(state: State, config: RunnableConfig):
    """Play the menu, read the key, save every response."""
    phone, visit = get_phone(config), state["visit"]
    phone.say(text("greeting", customer=visit["name"].split()[0], appliance=visit["appliance"],
                   slot=slot_name(visit["slot"])))
    for attempt in range(1, MAX_TRIES + 1):
        phone.say(text("menu"))
        reply = phone.listen()
        key = rules.spoken_key(reply)  # saying "one" counts as pressing 1

        if reply is None:
            meaning = "no_answer"
        elif key in KEYS:
            meaning = KEYS[key]
        elif key.isdigit() or key in ("*", "#"):
            meaning = "wrong_key"
        else:
            meaning = "speech"
        db.save_response(visit["id"], attempt, reply, meaning)

        if meaning == "confirm":
            phone.say(text("confirm", slot=slot_name(visit["slot"])))
            return {"action": "confirm", "goto": "detail_agent"}
        if meaning == "reschedule":
            phone.say(text("reschedule"))
            return {"action": "reschedule", "goto": "detail_agent"}
        if meaning == "cancel":
            phone.say(text("cancelled"))
            return {"action": "cancel", "release_slot": True, "goto": "save_call"}
        if meaning == "speech":  # customer talked instead of pressing a key
            return {"heard": reply, "asked": text("menu"), "goto": "detail_agent"}
        if meaning == "wrong_key":
            phone.say(text("wrong_key" if attempt < MAX_TRIES else "wrong_key_end"))

    reason = "No answer after 2 attempts" if meaning == "no_answer" else "Pressed a wrong key twice"
    return {"human_reason": reason, "goto": "human_handoff"}


# ---------- 2. detail agent ----------
def slots_to_offer(state):
    """Free slots, plus the customer's own slot unless they said they will not be home then."""
    own = None if state["not_home"] else state["visit"]["slot"]
    free = db.open_slots()
    offer = [s for s in db.SLOTS if s in free or s == own]
    later = [s for s in offer if s in ("14-16", "16-18")]
    return later if state["afternoon"] and later else offer


def next_question(state, details):
    """The next missing thing to ask, or None when we have everything."""
    lang = details["language"]
    if not state["action"]:
        return text("ask_action", lang)
    if state["action"] == "reschedule" and not details["preferred_slot"]:
        slots = ", ".join(slot_name(s, lang) for s in slots_to_offer(state))
        return text("ask_slot", lang, slots=slots)
    if not details["problem"]:
        return text("ask_problem", lang, appliance=state["visit"]["appliance"])
    if not details["landmark"]:
        return text("ask_landmark", lang)
    return None


def detail_agent(state: State, config: RunnableConfig):
    """One question and one reply per run. The graph loops back here until the details are complete."""
    phone, visit = get_phone(config), state["visit"]
    details = dict(state["details"])
    changes = {"details": details, "heard": None, "goto": "detail_agent"}

    def hand_over(reason, message="human", **extra):
        phone.say(text(message, details["language"]))
        return {**changes, "human_reason": reason, "goto": "human_handoff", **extra}

    # Ask, unless the customer already said something we have not processed.
    reply, asked = state["heard"], state["asked"]
    if reply is None:
        if state["action"] == "reschedule" and not details["preferred_slot"] and not slots_to_offer(state):
            return hand_over("No free slot left tomorrow", release_slot=state["not_home"])
        asked = next_question(state, details)
        if asked is None:
            return finish_details(state, phone, changes)
        if state["turns"] >= MAX_TURNS:
            return hand_over("Details still incomplete after several questions", release_slot=state["not_home"])
        phone.say(asked)
        reply = phone.listen()
        changes.update(asked=asked, turns=state["turns"] + 1)
        if reply is None:
            reason = "Not home for the booked slot and gave no new time" if state["not_home"] \
                else "Customer went silent before giving all details"
            return hand_over(reason, release_slot=state["not_home"])

    # English by default. Switch when they ask for a language, or start speaking Hindi.
    wanted = rules.language_request(reply)
    if wanted:
        details["language"] = wanted
        return changes  # ask the same thing again in that language

    new = llm.understand(reply, asked)
    if new["language"] == "hi":
        details["language"] = "hi"
    for field in ("problem", "landmark"):
        details[field] = new[field] or details[field]

    # Safety and consent come before everything else.
    if new["is_urgent"]:
        details["problem"] = details["problem"] or reply
        return hand_over(f"URGENT safety risk: {reply}", "urgent")
    if new["intent"] == "do_not_call":
        db.query("UPDATE customers SET do_not_call = TRUE WHERE id = %s", (visit["customer_id"],))
        return hand_over("Asked not to be called again. Do not phone; settle the visit another way", "do_not_call")

    if new["intent"] == "cancel":
        phone.say(text("cancelled", details["language"]))
        return {**changes, "action": "cancel", "release_slot": True, "goto": "save_call"}
    if new["wants_other_day"]:
        return hand_over(f"Wants a different day: {reply}", action="reschedule", release_slot=True)
    if new["intent"] == "question":
        return {**changes, "question": new["question"] or reply, "goto": "faq_agent"}
    if new["intent"] == "not_available":
        phone.say(text("not_home", details["language"]))
        changes.update(action="reschedule", not_home=True)
        details["preferred_slot"] = None
    elif new["intent"] == "confirm" and not state["action"]:
        changes["action"] = "confirm"
    elif new["intent"] == "reschedule":
        changes["action"] = "reschedule"
        details["preferred_slot"] = None

    # Time slot
    slot = new["preferred_slot"]
    if slot and not (new["intent"] == "not_available" and slot == visit["slot"]):
        if db.book_slot(visit["id"], slot):
            details["preferred_slot"] = slot
            changes.update(action="confirm" if slot == visit["slot"] else "reschedule", not_home=False)
        else:
            phone.say(text("slot_full", details["language"], slot=slot_name(slot, details["language"])))
            changes["action"] = "reschedule"
    elif new["slot_is_vague"]:
        changes.update(action="reschedule", vague_count=state["vague_count"] + 1,
                       afternoon=bool(rules.AFTERNOON.search(reply)))
        if changes["vague_count"] >= 2:
            return hand_over(f"Time still unclear after asking again: {reply}", release_slot=state["not_home"])
    return changes


def finish_details(state, phone, changes):
    details = changes["details"]
    details["preferred_slot"] = details["preferred_slot"] or state["visit"]["slot"]
    phone.say(text("done", details["language"], slot=slot_name(details["preferred_slot"], details["language"])))
    return {**changes, "goto": "save_call"}


def faq_agent(state: State, config: RunnableConfig):
    """RAG. Answer from the FAQ, or say we do not know and pass it to a human."""
    phone, lang = get_phone(config), state["details"]["language"]
    result = rag.answer(state["question"], lang)
    if result["found"]:
        phone.say(result["answer"])
        return {"question": None, "goto": "detail_agent"}
    phone.say(text("faq_unknown", lang))
    return {"human_reason": f"Question not in FAQ: {state['question']}", "goto": "human_handoff"}


# ---------- end of a call ----------
def human_handoff(state: State):
    """Put the visit in the human queue. Its slot is held unless the customer clearly cannot use it."""
    db.query("UPDATE visits SET needs_human = TRUE, human_reason = %s WHERE id = %s",
             (state["human_reason"], state["visit"]["id"]))
    print(f"  >> HUMAN: {state['human_reason']}")
    return {}


def save_call(state: State, config: RunnableConfig):
    """Final status to Postgres, full conversation to MongoDB."""
    visit, details, action = state["visit"], state["details"], state["action"]
    if state["release_slot"]:
        db.release_slot(visit["id"])

    if action == "cancel":
        status = "cancelled"
    elif action == "confirm":
        status = "confirmed"
    elif action == "reschedule" and details["preferred_slot"]:
        status = "rescheduled"
    else:
        status = "unconfirmed"
    db.query("""UPDATE visits SET status = %s, problem = %s, landmark = %s, preferred_slot = %s,
                needs_human = %s, human_reason = %s WHERE id = %s""",
             (status, details["problem"], details["landmark"], details["preferred_slot"],
              bool(state["human_reason"]), state["human_reason"], visit["id"]))
    db.mongo.calls.insert_one({
        "run_id": state["run_id"], "visit_id": visit["id"], "customer": visit["name"],
        "transcript": get_phone(config).transcript, "extracted": {**details, "appliance": visit["appliance"]},
        "status": status, "needs_human": bool(state["human_reason"]), "human_reason": state["human_reason"],
        "ended_at": datetime.now(timezone.utc),
    })
    return {}


# ---------- 3. decision agent ----------
def explain(visit):
    """One line for each choice. Returns (decision, reason)."""
    if visit["needs_human"]:
        held = f"{visit['slot']} held" if visit["slot"] else "slot released"
        return "human", f"{visit['human_reason']} ({held})"
    if visit["status"] == "cancelled":
        return "release", "Customer cancelled, so the slot was released"
    if visit["status"] == "rescheduled":
        return "schedule", f"Customer moved to {visit['slot']} and a technician was free"
    if visit["status"] == "confirmed":
        return "schedule", "Customer confirmed the visit"
    return "pending", "Not called yet, slot kept"


def decision_agent(state: State):
    """Fill free slots from the waiting list, then record one reason per visit.

    Plain code on purpose: the LLM reads language, but rules decide who gets a slot,
    so the result is repeatable and easy to explain.
    """
    promoted = []
    # Booked customers choose first. The waiting list gets what is left once all of them have been called.
    still_to_call = db.query("SELECT 1 FROM visits WHERE source = 'booking' AND status = 'booked' AND visit_date = %s",
                             (db.tomorrow(),))
    waiting = [] if still_to_call else db.query("""SELECT w.* FROM waiting_list w JOIN customers c ON c.id = w.customer_id
                          WHERE w.visit_id IS NULL AND NOT c.do_not_call
                          ORDER BY w.preferred_slot IS NULL, w.id""")
    # Longest wait first, but people who can take any slot go last so they do not use up a slot someone needs.
    for person in waiting:
        free = db.open_slots()
        slot = person["preferred_slot"] or (free[0] if free else None)
        if slot not in free:
            log_decision(state, None, "wait", f"Waiting list #{person['id']}: no free slot matches", person["customer_id"])
            continue
        visit_id = db.query("""INSERT INTO visits (customer_id, visit_date, appliance, source)
                               VALUES (%s, %s, %s, 'waiting_list') RETURNING id""",
                            (person["customer_id"], db.tomorrow(), person["appliance"]))[0]["id"]
        if db.book_slot(visit_id, slot):
            db.query("UPDATE waiting_list SET visit_id = %s WHERE id = %s", (visit_id, person["id"]))
            log_decision(state, visit_id, "fill", f"Waiting list #{person['id']} given free slot {slot}",
                         person["customer_id"])
            promoted.append(visit_id)
        else:  # someone took the slot in between
            db.query("DELETE FROM visits WHERE id = %s", (visit_id,))

    if promoted and state["call_waiting_list"]:
        return {"queue": promoted, "goto": "next_call"}  # they must confirm too

    for row in db.query("SELECT id FROM visits WHERE visit_date = %s ORDER BY id", (db.tomorrow(),)):
        visit = db.get_visit(row["id"])
        decision, reason = explain(visit)
        db.query("UPDATE schedule SET reason = %s WHERE visit_id = %s", (reason, visit["id"]))
        log_decision(state, visit["id"], decision, reason, visit["customer_id"])
    return {"goto": END}


def log_decision(state, visit_id, decision, reason, customer_id):
    db.mongo.decision_logs.insert_one({
        "run_id": state["run_id"], "visit_id": visit_id, "customer_id": customer_id,
        "decision": decision, "reason": reason, "at": datetime.now(timezone.utc)})


# ---------- graph ----------
def build_graph():
    def goto(state):
        return state["goto"]

    g = StateGraph(State)
    for node in (next_call, calling_agent, detail_agent, faq_agent, human_handoff, save_call, decision_agent):
        g.add_node(node.__name__, node)
    g.add_edge(START, "next_call")
    g.add_conditional_edges("next_call", goto, ["calling_agent", "decision_agent"])
    g.add_conditional_edges("calling_agent", goto, ["detail_agent", "human_handoff", "save_call"])
    g.add_conditional_edges("detail_agent", goto, ["detail_agent", "faq_agent", "human_handoff", "save_call"])
    g.add_conditional_edges("faq_agent", goto, ["detail_agent", "human_handoff"])
    g.add_edge("human_handoff", "save_call")
    g.add_edge("save_call", "next_call")
    g.add_conditional_edges("decision_agent", goto, ["next_call", END])
    return g.compile()


def run(visit_ids, phone, name, call_waiting_list=False):
    """Run the graph for some visits. `name` is what the trace is called in LangSmith."""
    return build_graph().invoke(
        {"run_id": str(uuid4()), "queue": visit_ids, "call_waiting_list": call_waiting_list},
        config={"run_name": name, "recursion_limit": 1000, "configurable": {"phone": phone}})
