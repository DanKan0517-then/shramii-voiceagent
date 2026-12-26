"""Commands:
  python main.py seed         create tables and mock data (wipes old data)
  python main.py run          call every booked customer with scripted replies, then build the schedule
  python main.py call 1       call visit 1 yourself in the terminal
  python main.py schedule     tomorrow's schedule by technician (Postgres)
  python main.py humans       cases sent to a human (MongoDB)
  python main.py graph        print the LangGraph diagram as Mermaid
  python main.py trace-fail   make one failing run for LangSmith
"""
import json
import os
import sys

from langchain_core.tracers.langchain import wait_for_all_tracers

from agent import db, llm
from agent.graph import build_graph, run
from agent.phone import ConsolePhone, ScriptedPhone

sys.stdout.reconfigure(encoding="utf-8")  # Hindi on Windows terminals


def show_schedule():
    rows = db.query((db.ROOT / "sql/tomorrow_schedule.sql").read_text(encoding="utf-8"))
    print(f"\nSchedule for {db.tomorrow()}")
    for r in rows:
        flag = " [HUMAN]" if r["needs_human"] else ""
        print(f"  {r['technician']:7} {r['slot']}  {r['customer']:13} {r['appliance']:16} {r['status']}{flag} - {r['reason']}")


def show_humans():
    print("\nCases sent to a human")
    for c in db.mongo.calls.find({"needs_human": True}, {"_id": 0, "visit_id": 1, "customer": 1, "human_reason": 1}):
        print(f"  visit {c['visit_id']:2} {c['customer']:13} {c['human_reason']}")


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else "help"
    if command == "seed":
        db.seed()
        print("Seeded 10 visits, 3 technicians and 4 waiting customers.")
    elif command == "run":
        scripts = json.loads((db.ROOT / "data/day_scripts.json").read_text(encoding="utf-8"))
        print("Using Groq" if llm.has_key() else "No GROQ_API_KEY: using the keyword backup")
        run(db.visits_to_call(), ScriptedPhone(scripts), "daily_calls", call_waiting_list=True)
        show_schedule()
        show_humans()
    elif command == "call" and len(sys.argv) > 2:
        if not db.get_visit(int(sys.argv[2]))["slot"]:
            sys.exit("That visit has no slot any more. Run `python main.py seed` to start again.")
        run([int(sys.argv[2])], ConsolePhone(), f"call_visit_{sys.argv[2]}")
        show_schedule()
    elif command == "schedule":
        show_schedule()
    elif command == "humans":
        show_humans()
    elif command == "graph":
        print(build_graph().get_graph().draw_mermaid())
    elif command == "trace-fail":
        if not llm.has_key():
            sys.exit("Set GROQ_API_KEY first.")
        db.seed()
        os.environ["GROQ_MODEL"] = "model-that-does-not-exist"
        os.environ["DISABLE_BACKUP"] = "1"
        try:
            run([1], ScriptedPhone({1: ["1", "It is not draining"]}), "failed_call_bad_model")
        except Exception as error:
            print(f"\nFailed as planned: {type(error).__name__}: {error}")
        db.seed()
    else:
        print(__doc__)


if __name__ == "__main__":
    try:
        main()
    finally:
        wait_for_all_tracers()  # send LangSmith traces before exiting
