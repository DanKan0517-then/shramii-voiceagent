# DK, a voice agent for repair visits

Technicians reach a house and nobody is home. That wastes a full slot.

So DK calls every customer one day before. It asks if they will be home, what is wrong with the appliance and a landmark near the house, and then makes the schedule for tomorrow. If something is risky or not clear, a real person gets it.

**Try it:** https://shramii-voiceagent.onrender.com

Use Chrome or Edge and allow the mic. It is on a free server, so the first load can take a minute. All customers are made up and no real phone is called.

![A call going on](docs/screen-call.png)

DK speaks English. Say "Hindi please" or just start talking in Hindi and it switches.

## How it works

![Simple flow](docs/simple.png)

Four agents in one LangGraph graph:

- **Calling agent** plays the menu, reads the key and saves every response. If there is no answer or a wrong key, it tries twice.
- **Detail agent** asks for the problem, landmark and time. Groq turns the reply into JSON.
- **FAQ agent** answers questions from `data/faq.md` only (RAG). If the answer is not there it says so. It never guesses a price.
- **Decision agent** fills the free slots from the waiting list and writes one reason for each visit.

The decision agent has no LLM, on purpose. The LLM is good at understanding people, but I want the schedule to come out the same every time.

If Groq goes down, simple keyword rules take over so the call does not die. Burning smell and "do not call me again" are always checked by these rules too.

Full diagram with every node: [docs/flow.png](docs/flow.png)

## The schedule it makes

![Schedule](docs/screen-board.png)

Green is confirmed, blue is moved to a new time, red needs a person.

## What it does in tricky cases

| Customer | DK |
|---|---|
| Does not answer, or presses a wrong key | Tries twice, then a person. Slot is kept |
| Presses 1, then says "I will not be home" | Takes back the confirmation and asks for a new time. No new time, slot goes free |
| "Come after lunch, maybe" | Asks which afternoon slot. Still not clear, then a person |
| Wants a slot that is full | Says it is full and tells the free ones |
| "There is a burning smell" | Tells them to stop using it, and a person gets it right away |
| "How much will the repair cost?" | Says it does not know, and a person calls back |
| "Do not call me again" | Never calls them again. A person settles the visit without phoning |
| Wants another day | Slot goes free, and a person books the new day |

All 8 test cases with the full conversation are in [results/test_cases.md](results/test_cases.md).

Booked customers choose first. After all of them are called, free slots go to whoever has waited longest and wants that time. People who are fine with any time go last. DK calls them also, because they have to confirm too.

## Run it on your laptop

You need Python 3.11+ and Docker.

```bash
docker compose up -d                 # starts PostgreSQL and MongoDB
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                 # Windows: copy .env.example .env
```

Put your Groq key in `.env`. It also runs without a key, but then only the keyword rules read the replies.

For the voice page:

```bash
uvicorn server:app --port 8000       # open http://localhost:8000
```

Or in the terminal:

```bash
python main.py seed          # fresh data: 10 visits, 3 technicians, 4 people waiting
python main.py run           # calls everyone with scripted replies, then makes the schedule
python main.py call 1        # you play customer 1 (run seed first, Enter = no answer)
python main.py schedule      # tomorrow's schedule
python main.py humans        # cases given to a person
python run_cases.py          # the test cases
python main.py trace-fail    # fails on purpose, for LangSmith
```

`seed`, `run_cases.py` and `trace-fail` wipe the old data.

For LangSmith, set `LANGSMITH_API_KEY` and `LANGSMITH_TRACING=true` in `.env`. Also check that `LANGSMITH_ENDPOINT` matches the region of your account.

## Why two databases

**PostgreSQL** has customers, visits, technicians, waiting list, key presses and the schedule. All of these are linked and always have the same shape. One wrong row here means a technician at the wrong house, so I want strict rules.

**MongoDB** has the conversations, the JSON from each call and the decision logs. Every call is different. Some have 2 lines and some have 12. We write it once and read it back as one document.

**How the same slot is never booked twice:** the schedule table has `UNIQUE (technician_id, visit_date, slot)`. I don't check first and then insert, because two calls can check at the same moment and both think it is free. I just insert, and Postgres refuses the second one. `run_cases.py` tests this with two bookings at the same time.

Tables are in [sql/schema.sql](sql/schema.sql). To see the data:

```bash
# tomorrow's schedule by technician
docker compose exec -T postgres psql -U shramii < sql/tomorrow_schedule.sql

# cases given to a person
docker compose exec mongo mongosh shramii --eval "db.calls.find({needs_human: true}, {customer: 1, human_reason: 1})"
```

One saved call looks like [this](results/sample_mongo_document.json).

## LangSmith traces

- [Good call](https://aws.smith.langchain.com/public/9d064d32-f406-4dd2-b57e-bb53c83446e2/r/01a2b80c-b8c7-7057-aa13-2487aafa1a3a): confirms, asks the visit charge, then tells the problem in Hinglish
- [Failed call](https://aws.smith.langchain.com/public/6ce9c950-2817-4504-9fff-43b8cff4a5a0/r/01a2b80f-4229-7539-b5eb-60033b8b6bec): I gave a wrong model name on purpose and turned the backup off, so you can see `detail_agent` fail with a 404

## Plugging it into a real booking platform

One page with a diagram: [docs/integration_design.md](docs/integration_design.md). This part is only a design, not built.

## Where things are

```text
agent/graph.py      all the agents and the graph, start here
agent/llm.py        Groq, prompts and the JSON format
agent/rag.py        FAQ search
agent/rules.py      safety checks and the backup
agent/db.py         both databases
agent/phone.py      the pretend phone line
agent/messages.py   everything DK says, English and Hindi
server.py, web/     the voice page
data/               FAQ, test cases and 10 training samples (JSONL)
```

## What it can't do yet

- It is not a real phone call. The browser does the speaking and listening. For real calls, Twilio or Exotel would replace `phone.py`.
- Voice needs Chrome, Edge or Safari. In other browsers you can type or use the keypad. Chrome sends the audio to Google to turn it into text.
- Hindi voice works only if your device has one. If not, you can read it on the screen.
- Slots are only for tomorrow.
- FAQ search is basic (TF-IDF). Fine for 9 questions, but a big FAQ needs proper embeddings.
- Even "no burning smell" goes to a person. I'd rather be safe there.
- On the live site everyone shares the same data, one call at a time, and it resets when the server restarts.
