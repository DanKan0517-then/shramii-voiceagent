# Integration design

How this would plug into an existing booking platform. This is a design only and is not built.

![Integration diagram](integration.png)

**The booking platform stays the owner of bookings.** We keep a copy, make the calls and send results back.

## APIs

| Endpoint | Used by | Purpose |
|---|---|---|
| `POST /webhooks/bookings` | Booking platform | New, changed or cancelled visit |
| `POST /webhooks/telephony` | Twilio / Exotel | Key pressed, speech, call status |
| `GET /schedule?date=` | Booking platform, technician app | Schedule by technician |
| `GET /handoffs`, `POST /handoffs/{id}/resolve` | Human dashboard | See and close human cases |

## Webhooks we send back

`visit.confirmed`, `visit.rescheduled`, `visit.cancelled`, `visit.needs_human`. Each one is signed (HMAC) and has an `event_id`, so the receiver can ignore repeats.

## Database tables

- Already in this project: `customers`, `visits`, `technicians`, `waiting_list`, `call_responses`, `schedule`.
- To add: `external_booking_id` on `visits`, `webhook_events` (incoming `event_id`, unique) and `outbox` (events waiting to be sent).
- MongoDB stays the same: `calls` and `decision_logs`.

## Failure handling

| Failure | What happens |
|---|---|
| Same webhook arrives twice | `event_id` is unique, so the second one is ignored |
| Booking platform is down | Event stays in `outbox` and is retried at 1, 5 and 30 minutes, then an alert is raised |
| Two customers want one slot | Postgres `UNIQUE (technician_id, visit_date, slot)` lets only one in |
| Booking changed during our call | Compare the visit version before saving. If it changed, send to a human |
| Call drops or worker crashes | Visit is still `booked`, so the job calls again, up to 2 times |
| LLM is slow or down | 20 second timeout, 2 retries, then keyword rules. Unclear cases go to a human |
| MongoDB is down | Schedule is safe in Postgres. The transcript is queued and saved later |
| Customer said do not call | Checked in Postgres right before every dial |

**Privacy:** calls only in allowed hours, phone numbers masked in logs and LangSmith traces, transcripts deleted after 90 days.
