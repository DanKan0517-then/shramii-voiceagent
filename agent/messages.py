"""Everything the agent says, as (English, Hindi)."""

SLOT_NAMES = {
    "09-11": ("9 to 11 AM", "सुबह 9 से 11"), "11-13": ("11 AM to 1 PM", "11 से 1 बजे"),
    "14-16": ("2 to 4 PM", "दोपहर 2 से 4"), "16-18": ("4 to 6 PM", "शाम 4 से 6"),
}

TEXT = {
    "greeting": ("Hi {customer}, this is Tara, the automated assistant at your repair service. "
                 "Your {appliance} visit is booked for tomorrow, {slot}.",
                 "नमस्ते {customer}, मैं तारा हूँ, आपकी रिपेयर सर्विस की ऑटोमेटेड असिस्टेंट। आपकी विज़िट कल {slot} है।"),
    "menu": ("Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.",
             "कल की विज़िट कन्फर्म करने के लिए 1, कैंसल के लिए 2, समय बदलने के लिए 3 दबाएं।"),
    "wrong_key": ("Hmm, that key does nothing here. Let us try once more.", "माफ़ कीजिए, यह सही विकल्प नहीं है।"),
    "wrong_key_end": ("I could not get your choice, so someone from our team will contact you.",
                      "माफ़ कीजिए, आपका विकल्प समझ नहीं आया। हमारी टीम आपसे संपर्क करेगी।"),
    "confirm": ("Lovely, you are confirmed for tomorrow, {slot}. If another slot suits you better, just say so.", "धन्यवाद, कल {slot} की विज़िट कन्फर्म है। दूसरा समय चाहिए तो बता दीजिए।"),
    "reschedule": ("No problem, let us find a better time.", "ज़रूर, नया समय चुनते हैं।"),
    "cancelled": ("Done, your visit is cancelled. Thanks for telling us, someone else can use that slot.", "आपकी विज़िट कैंसल हो गई है। बताने के लिए धन्यवाद।"),
    "ask_action": ("Will you be home for tomorrow's visit, or do you want another time?",
                   "क्या आप कल घर पर रहेंगे, या दूसरा समय चाहिए?"),
    "ask_problem": ("So, what is the {appliance} doing wrong?", "आपके {appliance} में क्या समस्या है?"),
    "ask_landmark": ("Got it. What landmark should the technician look for near your home?", "आपके पते के पास कोई लैंडमार्क बताइए।"),
    "ask_slot": ("For tomorrow I have {slots}. What works for you?", "कल कौन सा समय ठीक रहेगा: {slots}?"),
    "slot_full": ("Ah, {slot} is already full.", "माफ़ कीजिए, {slot} का समय भर चुका है।"),
    "not_home": ("Good that you told me. I have taken off the confirmation.", "कोई बात नहीं, मैंने कन्फर्मेशन हटा दिया है।"),
    "done": ("All set. The technician will see you tomorrow, {slot}. Have a good day!", "धन्यवाद। आपकी विज़िट कल {slot} तय है।"),
    "faq_unknown": ("I do not know that one, and I do not want to guess. A team member will call you back with the answer.",
                    "मेरे पास यह जानकारी नहीं है। हमारी टीम आपको कॉल करके बताएगी।"),
    "urgent": ("Please stop using it now, and switch it off at the mains if that is safe. "
               "I am passing this to our team right away.",
               "कृपया उपकरण का इस्तेमाल बंद करें और सुरक्षित हो तो मेन स्विच बंद कर दें। मैं अभी हमारी टीम को बता रही हूँ।"),
    "do_not_call": ("Understood. We will not call you again.", "ठीक है, हम आपको दोबारा कॉल नहीं करेंगे।"),
    "human": ("Let me get a person to sort this out. Our team will contact you.", "हमारी टीम आपसे संपर्क करके इसे तय करेगी।"),
}


def text(name, language="en", **values):
    return TEXT[name][language == "hi"].format(**values)


def slot_name(slot, language="en"):
    return SLOT_NAMES[slot][language == "hi"]
