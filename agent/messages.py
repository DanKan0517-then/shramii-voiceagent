"""Everything the agent says, as (English, Hindi)."""

SLOT_NAMES = {
    "09-11": ("9 to 11 AM", "सुबह 9 से 11"), "11-13": ("11 AM to 1 PM", "11 से 1 बजे"),
    "14-16": ("2 to 4 PM", "दोपहर 2 से 4"), "16-18": ("4 to 6 PM", "शाम 4 से 6"),
}

TEXT = {
    "menu": ("Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.",
             "कल की विज़िट कन्फर्म करने के लिए 1, कैंसल के लिए 2, समय बदलने के लिए 3 दबाएं।"),
    "wrong_key": ("Sorry, that is not a valid choice.", "माफ़ कीजिए, यह सही विकल्प नहीं है।"),
    "wrong_key_end": ("Sorry, I could not get your choice. Our team will contact you.",
                      "माफ़ कीजिए, आपका विकल्प समझ नहीं आया। हमारी टीम आपसे संपर्क करेगी।"),
    "confirm": ("Thank you, your visit is confirmed for tomorrow, {slot}. If another slot suits you better, just tell me.", "धन्यवाद, कल {slot} की विज़िट कन्फर्म है। दूसरा समय चाहिए तो बता दीजिए।"),
    "reschedule": ("Sure, let us find a new time.", "ज़रूर, नया समय चुनते हैं।"),
    "cancelled": ("Your visit is cancelled. Thank you for telling us.", "आपकी विज़िट कैंसल हो गई है। बताने के लिए धन्यवाद।"),
    "ask_action": ("Will you be home for tomorrow's visit, or do you want another time?",
                   "क्या आप कल घर पर रहेंगे, या दूसरा समय चाहिए?"),
    "ask_problem": ("What is the problem with your {appliance}?", "आपके {appliance} में क्या समस्या है?"),
    "ask_landmark": ("What is a landmark near your address?", "आपके पते के पास कोई लैंडमार्क बताइए।"),
    "ask_slot": ("Which slot suits you tomorrow: {slots}?", "कल कौन सा समय ठीक रहेगा: {slots}?"),
    "slot_full": ("Sorry, {slot} is full.", "माफ़ कीजिए, {slot} का समय भर चुका है।"),
    "not_home": ("No problem, I have removed the confirmation.", "कोई बात नहीं, मैंने कन्फर्मेशन हटा दिया है।"),
    "done": ("Thank you. Your visit is set for tomorrow, {slot}.", "धन्यवाद। आपकी विज़िट कल {slot} तय है।"),
    "faq_unknown": ("I do not have that information. A team member will call you back with the answer.",
                    "मेरे पास यह जानकारी नहीं है। हमारी टीम आपको कॉल करके बताएगी।"),
    "urgent": ("Please stop using the appliance and switch it off at the mains if it is safe to do so. "
               "I am passing this to our team right now.",
               "कृपया उपकरण का इस्तेमाल बंद करें और सुरक्षित हो तो मेन स्विच बंद कर दें। मैं अभी हमारी टीम को बता रहा हूँ।"),
    "do_not_call": ("Understood. We will not call you again.", "ठीक है, हम आपको दोबारा कॉल नहीं करेंगे।"),
    "human": ("Our team will contact you to settle this.", "हमारी टीम आपसे संपर्क करके इसे तय करेगी।"),
}


def text(name, language="en", **values):
    return TEXT[name][language == "hi"].format(**values)


def slot_name(slot, language="en"):
    return SLOT_NAMES[slot][language == "hi"]
