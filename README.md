# Voice AI agent for repair visits

DK, an automated voice agent, calls customers about tomorrow's repair visit, collects the details by voice, and builds the technician schedule. It speaks English and switches to Hindi when the customer asks for it or speaks it. All data is mock data and no real phone is called.

**Live demo:** https://shramii-voiceagent.onrender.com (use Chrome or Edge and allow the microphone; the free server takes about a minute to wake up)

![Flow](docs/flow.png)

## Setup

You need Python 3.11+ and Docker.

```bash
docker compose up -d                 # PostgreSQL and MongoDB
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                 # Windows: copy .env.example .env
```

Put your Groq key in `.env`. For traces, also set `LANGSMITH_API_KEY` and `LANGSMITH_TRACING=true`.

## Run

```bash
python main.py seed          # mock data: 10 visits, 3 technicians, 4 waiting customers
python main.py run           # call everyone with scripted replies and build the schedule
python main.py call 1        # after a fresh seed: play the customer yourself (Enter = no answer)
python main.py schedule      # tomorrow's schedule by technician
python main.py humans        # cases sent to a human
python run_cases.py          # the 8 test cases, writes results/test_cases.md
python main.py trace-fail    # one failing run for LangSmith (wrong model name, backup off)
```

`seed`, `run_cases.py` and `trace-fail` wipe the old data.

## Web demo

`uvicorn server:app --port 8000`, then open http://localhost:8000 in Chrome or Edge. Press Call, listen, and talk back. You can also use the keypad or type.

The browser is the phone line. It speaks the agent's lines (`speechSynthesis`) and turns the customer's voice into text (`SpeechRecognition`), so the graph only ever sees text. This is free and needs no extra key. In Chrome, the audio is sent to Google to be turned into text. Hindi speech needs a Hindi voice on the device; without one the words are shown on screen.

To host it, `render.yaml` creates one free Render service from the `Dockerfile`. The container runs the app, PostgreSQL and MongoDB together, because all data is mock and is seeded again on each start. A real system would use managed databases through `POSTGRES_URL` and `MONGO_URL`. Everyone who opens the page shares the same data, one call at a time.

## The agents

| Agent | What it does | Uses the LLM? |
|---|---|---|
| Calling agent | Plays the menu, reads the key, saves every response. Tries twice for no answer or a wrong key | No |
| Detail agent | Asks for problem, landmark and slot. Turns the reply into JSON and books the slot | Yes |
| FAQ agent (RAG) | Finds the closest entries in `data/faq.md` and answers only from them, or passes to a human | Yes |
| Decision agent | Fills free slots from the waiting list and writes one reason per visit | No, plain rules |

The decision agent is plain code on purpose. The LLM understands language, and rules decide who gets a slot. The same input always gives the same schedule.

If Groq fails, keyword rules in `agent/rules.py` take over so the call can go on. The same rules always check for a burning smell and "do not call me again", even when the LLM works.

## How each case is handled

| Situation | Decision |
|---|---|
| Wrong key or no answer | Try twice, then a human. Slot is held |
| Confirms, then says not home | Confirmation is removed and a new slot is asked for. If none is given, the slot is released |
| Vague time | Ask once more with the open slots, then a human |
| Slot is full | Say so and offer the open slots |
| Burning smell | Tell the customer to stop using it, then a human. Slot is held |
| Answer not in FAQ | Say so, then a human |
| Do not call again | Saved on the customer and checked before every call. A human settles the visit without phoning |
| Wants another day | Slot is released and a human books the new day |

Booked customers choose first. Once all of them have been called, freed slots go to whoever has waited longest and wants that slot. People who can take any slot go last. They get a call too, because they also need to confirm.

## Databases

**PostgreSQL** holds customers, visits, technicians, the waiting list, call responses and the schedule. These are linked to each other, have a fixed shape and need transactions and constraints.

**MongoDB** holds call transcripts, extracted JSON and decision logs. Each call has a different length and shape, is written once, and is read back as one document.

**No double booking:** `schedule` has `UNIQUE (technician_id, visit_date, slot)`. The code does not check first and insert later. It tries to insert, and Postgres refuses the second booking even if two calls arrive together. `run_cases.py` tests this with two threads.

Schema: `sql/schema.sql`. Tomorrow's schedule query: `sql/tomorrow_schedule.sql`.

```bash
docker compose exec -T postgres psql -U shramii < sql/tomorrow_schedule.sql
docker compose exec mongo mongosh shramii
```

```js
// cases sent to a human
db.calls.find({ needs_human: true }, { customer: 1, human_reason: 1 })
// one full saved call
db.calls.findOne({ visit_id: 1 })
```

A saved document is in `results/sample_mongo_document.json`.

## LangSmith traces

- Successful: [web_call_visit_1](https://aws.smith.langchain.com/public/9d064d32-f406-4dd2-b57e-bb53c83446e2/r/01a2b80c-b8c7-7057-aa13-2487aafa1a3a). The customer confirms, asks the visit charge (RAG), then gives the details in Hinglish.
- Failed: [web_call_visit_2](https://aws.smith.langchain.com/public/6ce9c950-2817-4504-9fff-43b8cff4a5a0/r/01a2b80f-4229-7539-b5eb-60033b8b6bec). Made on purpose with a wrong model name and the keyword backup off. Groq returns 404 and `detail_agent` fails. Normally the backup takes over and the call goes on.

## Files

```text
main.py                     commands
run_cases.py                test cases
server.py, web/             voice demo in the browser
Dockerfile, render.yaml     hosting
agent/graph.py              the graph and all agents
agent/llm.py                Groq, prompts, JSON format
agent/rag.py                FAQ search and answer
agent/rules.py              safety rules and LLM backup
agent/db.py                 Postgres and MongoDB
agent/phone.py              simulated phone line
agent/messages.py           what the agent says, in English and Hindi
data/training_samples.jsonl 10 fine-tuning examples
docs/                       flow diagram and integration design
results/                    test results and sample output
```

## Limits

- The voice call runs in the browser, not on a phone network. A Twilio or Exotel class with `say()` and `listen()` can replace the one in `phone.py`.
- Speech recognition works in Chrome, Edge and Safari. In other browsers the customer types or uses the keypad.
- Slots are for tomorrow only.
- FAQ search uses TF-IDF, which is fine for 9 entries. A bigger FAQ needs an embedding model.
- The keyword backup is rough. It misses unusual wording that the LLM would understand.
- The burning-smell rule prefers caution, so "no burning smell" also goes to a human.
