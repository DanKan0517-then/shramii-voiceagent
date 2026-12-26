"""Text stand-ins for a phone line. A Twilio or Exotel class with say() and listen() could replace them."""


class Phone:
    def __init__(self):
        self.transcript = []

    def start(self, visit):
        self.transcript = []
        print(f"\n--- Call to {visit['name']} (visit {visit['id']}, {visit['appliance']}, {visit['slot']}) ---")

    def say(self, text):
        self.transcript.append({"speaker": "agent", "text": text})
        print(f"  Agent:    {text}")

    def listen(self):
        """Returns what the customer pressed or said, or None for silence."""
        reply = self.get_reply()
        self.transcript.append({"speaker": "customer", "text": reply})
        return reply


class ConsolePhone(Phone):
    """You play the customer. Just press Enter for no answer."""

    def get_reply(self):
        return input("  Customer: ").strip() or None


class ScriptedPhone(Phone):
    """Replies come from a dict: {visit_id: [reply, reply, ...]}. When they run out, the customer is silent."""

    def __init__(self, scripts):
        super().__init__()
        self.scripts = {int(k): list(v) for k, v in scripts.items()}

    def start(self, visit):
        super().start(visit)
        self.replies = self.scripts.get(visit["id"], [])

    def get_reply(self):
        reply = self.replies.pop(0) if self.replies else None
        print(f"  Customer: {reply or '(silence)'}")
        return reply
