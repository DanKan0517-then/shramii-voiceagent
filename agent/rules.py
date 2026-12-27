"""Keyword rules, used in two places:
1. Safety net: burning smell and "do not call" are always caught, even if the LLM misses them.
2. Backup: if Groq is down (or there is no API key) a call can still continue.
"""
import re

URGENT = re.compile(r"burning|burnt|smoke|spark|electric shock|gas leak|\bfire\b|jalne ki|jal raha|dhua|"
                    r"जलने|जल रह|धुआ|धुएं|चिंगारी|करंट|आग ", re.I)
DO_NOT_CALL = re.compile(r"(do not|don'?t|never) (call|phone)( me)? (again|any ?more|ever)|stop calling|"
                         r"(call|phone) mat kar|(कॉल|फोन|फ़ोन) मत कर", re.I)

NOT_HOME = re.compile(r"(not|won'?t) be (at )?home|not at home|ghar (par|pe) nahi|घर (पर|पे) नहीं", re.I)
CANCEL = re.compile(r"\bcancel\b|कैंसल|रद्द", re.I)
RESCHEDULE = re.compile(r"another time|different time|reschedule|change the time|दूसरा समय|समय बदल", re.I)
QUESTION = re.compile(r"\?|how much|kitna|kitne|कितना|कितने|क्या", re.I)
YES = re.compile(r"\b(yes|yeah|ok|okay|sure|confirm|haan|theek)\b|will be home|हाँ|हां|ठीक है", re.I)
OTHER_DAY = re.compile(r"another day|next week|day after|\b(mon|tues|wednes|thurs|fri|satur|sun)day|parso|"
                       r"परसों|अगले हफ्ते|किसी और दिन", re.I)
VAGUE = re.compile(r"lunch|afternoon|evening|morning|sometime|any ?time|maybe|shayad|dopahar|shaam|subah|"
                   r"शायद|दोपहर|शाम|सुबह|कभी भी", re.I)
AFTERNOON = re.compile(r"lunch|afternoon|evening|dopahar|shaam|दोपहर|शाम", re.I)
SYMPTOM = re.compile(r"\bnot\b|n't|nahi|noise|leak|broken|problem|kharab|smell|stop|"
                     r"नहीं|खराब|आवाज|लीक|टपक", re.I)
LANDMARK = re.compile(r"\bnear\b|opposite|behind|next to|ke paas|ke saamne|के पास|के सामने|के पीछे", re.I)
TO = r"\s*(?:am|pm|baje|बजे)?\s*(?:to|-|se|से)\s*"
SLOT_PATTERNS = {"09-11": rf"\b9{TO}11\b", "11-13": rf"\b11{TO}1\b",
                 "14-16": rf"\b2{TO}4\b", "16-18": rf"\b4{TO}6\b"}


SLOT_BY_HOUR = {9: "09-11", 10: "09-11", 11: "11-13", 12: "11-13", 2: "14-16", 3: "14-16", 4: "16-18", 5: "16-18"}
NUMBERS = {"one": "1", "two": "2", "three": "3", "four": "4", "six": "6", "nine": "9", "eleven": "11"}
KEY_WORDS = {"one": "1", "ek": "1", "एक": "1", "two": "2", "do": "2", "दो": "2", "three": "3", "teen": "3", "तीन": "3"}


def normalise(text):
    """Speech recognition writes "2:00 p.m." or "two to four". Turn both into "2 pm" and "2 to 4"."""
    text = re.sub(r"\b([ap])\.\s?m\b\.?", r"\1m", text, flags=re.I).replace(":00", "")
    return re.sub(r"\b(" + "|".join(NUMBERS) + r")\b", lambda m: NUMBERS[m[0].lower()], text, flags=re.I)


def spoken_key(reply):
    """"one", "press 1" and "1." all mean key 1. Anything else comes back unchanged."""
    if reply is None:
        return None
    word = re.sub(r"^(press|number|option)\s+", "", reply.strip(" .!").lower())
    return KEY_WORDS.get(word, word)


def language_request(text):
    """"Hindi please" -> hi, "speak in English" -> en. Longer sentences are treated as normal replies."""
    if len(text.split()) > 8:
        return None
    if re.search(r"\bhindi\b|हिंदी|हिन्दी", text, re.I):
        return "hi"
    return "en" if re.search(r"\benglish\b|अंग्रेज़ी|अंग्रेजी|इंग्लिश", text, re.I) else None


def extract(text, asked=""):
    """Rough version of what the LLM does. Returns the same fields as CallDetails."""
    text = normalise(text)
    parts = [p.strip() for p in re.split(r"[,.;।]| and | aur | और |\s(?=near |opposite |behind |next to )", text) if p.strip()]
    slot = next((s for s, pattern in SLOT_PATTERNS.items() if re.search(pattern, text, re.I)), None)
    one_time = re.search(r"\b(\d{1,2})\s*(?:am|pm|baje|बजे|o'?clock)", text, re.I)
    if not slot and one_time:  # "come at 4 pm"
        slot = SLOT_BY_HOUR.get(int(one_time[1]))

    if DO_NOT_CALL.search(text):
        intent = "do_not_call"
    elif NOT_HOME.search(text):
        intent = "not_available"
    elif CANCEL.search(text):
        intent = "cancel"
    elif RESCHEDULE.search(text):
        intent = "reschedule"
    elif QUESTION.search(text):
        intent = "question"
    elif YES.search(text):
        intent = "confirm"
    else:
        intent = "give_details"

    landmark = next((p for p in parts if LANDMARK.search(p)), None)
    problem = next((p for p in parts if p != landmark and (URGENT.search(p) or SYMPTOM.search(p))), None)
    # A plain answer to a direct question, such as "City Mall"
    vague = slot is None and bool(VAGUE.search(text))
    if intent == "give_details" and not (slot or vague or landmark or problem or OTHER_DAY.search(text)):
        if "landmark" in asked or "लैंडमार्क" in asked:
            landmark = text
        elif "doing wrong" in asked or "समस्या" in asked:
            problem = text
    return {
        "intent": intent,
        "problem": problem if intent in ("give_details", "confirm") else None,
        "landmark": landmark,
        "preferred_slot": slot,
        "slot_is_vague": vague,
        "wants_other_day": bool(OTHER_DAY.search(text)),
        "is_urgent": bool(URGENT.search(text)),
        "question": text if intent == "question" else None,
        "language": "hi" if re.search(r"[\u0900-\u097F]|\b(hai|nahi|ghar|paas|baje|kitna|mat)\b", text, re.I) else "en",
    }
