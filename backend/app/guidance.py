"""Validated responses have public audio and optional, consent-gated details."""

from calendar import month_name
from datetime import date

from fastapi import HTTPException


def guide(en, hi, *, details=None):
    return {"text": {"en": en, "hi": hi}, "details": details}


class GuidanceError(HTTPException):
    def __init__(self, status, en, hi):
        super().__init__(status, en)
        self.guidance = guide(en, hi)


QUESTIONS = {
    "contractor_id": guide(
        "Which contractor? Say Aslam or choose a contractor in the form.",
        "कौन से ठेकेदार? असलम कहें या फ़ॉर्म में ठेकेदार चुनें।",
    ),
    "item": guide(
        "What kind of work? Say blouse, for example.", "किस तरह का काम है? जैसे, ब्लाउज़ कहें।"
    ),
    "quantity": guide(
        "How many pieces? Say the number of pieces.", "कितने पीस हैं? पीस की संख्या बताएं।"
    ),
    "rate_paise": guide(
        "What is the rate per piece? Say the amount in rupees.",
        "एक पीस की दर क्या है? रकम रुपये में बताएं।",
    ),
    "due_date": guide(
        "When is the work due? You can say the full date, for example 21 June 2027.",
        "काम कब देना है? पूरी तारीख बताएं, जैसे इक्कीस जून 2027।",
    ),
}

REVIEW = guide(
    "Would you like to confirm?",
    "क्या आप पुष्टि करना चाहते हैं?",
)
PAUSED = guide(
    "Nothing was saved. Correct the quantity, rate, date or who can see it. Then review the draft again.",
    "रिकॉर्ड सहेजा नहीं गया। संख्या, दर, तारीख या रिकॉर्ड देखने की अनुमति सुधारें। फिर मसौदा दोबारा जाँचें।",
)
CANCELLED = guide(
    "Draft cancelled. No batch was created.", "मसौदा रद्द कर दिया गया। बैच नहीं बनाया गया।"
)


def amount(paise, language):
    rupees, remainder = divmod(abs(paise), 100)
    if language == "hi":
        return f"{'ऋण ' if paise < 0 else ''}{rupees} रुपये" + (
            f" और {remainder} पैसे" if remainder else ""
        )
    return f"{'minus ' if paise < 0 else ''}{rupees} rupees" + (
        f" and {remainder} paise" if remainder else ""
    )


HINDI_MONTHS = "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split()
HINDI_ITEMS = {
    "blouse": "ब्लाउज़",
    "kurta": "कुर्ता",
    "shirt": "कमीज़",
    "embroidery": "कढ़ाई",
}


def draft_guidance(fields, missing, status, contractor, potential):
    if status == "paused":
        return PAUSED
    if status == "cancelled":
        return CANCELLED
    if status == "committed":
        return saved_batch(fields["visibility"] == "shared")
    if missing:
        return QUESTIONS[missing[0]]
    deadline = date.fromisoformat(fields["due_date"])
    issued = date.fromisoformat(fields["issued_date"]) if fields.get("issued_date") else None
    issue_en = f"Issued {issued.day} {month_name[issued.month]} {issued.year}. " if issued else ""
    issue_hi = f"काम {issued.day} {HINDI_MONTHS[issued.month - 1]} {issued.year} को मिला। " if issued else ""
    count, rate = fields["quantity"], fields["rate_paise"]
    item = fields["item"]
    notes = fields["material_notes"]
    shared = fields["visibility"] == "shared"
    return {
        **REVIEW,
        "details": {
            "en": (
                f"You received {count} pieces of {item} from {contractor}. "
                f"The rate is {amount(rate, 'en')} per piece. "
                f"{issue_en}The work is due on {deadline.day} {month_name[deadline.month]} {deadline.year}. "
                f"If all pieces are accepted, you could earn {amount(potential, 'en')}. "
                f"{f'The note about the materials says {notes}. ' if notes else ''}"
                f"{'The batch will be shared with the contractor for review.' if shared else 'The batch will be saved privately.'} "
                f"{REVIEW['text']['en']}"
            ),
            "hi": (
                f"आपको {contractor} से {HINDI_ITEMS.get(item.lower(), item)} के {count} पीस मिले हैं। "
                f"हर पीस की दर {amount(rate, 'hi')} है। "
                f"{issue_hi}काम {deadline.day} {HINDI_MONTHS[deadline.month - 1]} {deadline.year} तक देना है। "
                f"सारे पीस स्वीकार होने पर {amount(potential, 'hi')} की कमाई हो सकती है। "
                f"{f'सामग्री के बारे में आपने यह लिखा है। {notes}। ' if notes else ''}"
                f"{'यह बैच जाँच के लिए ठेकेदार के साथ साझा होगा।' if shared else 'यह बैच आपके निजी रिकॉर्ड में सहेजा जाएगा।'} "
                f"{REVIEW['text']['hi']}"
            ),
        },
    }


def saved_batch(shared):
    if shared:
        return guide(
            "Batch saved and sent for contractor review. Check its status in My Work.",
            "बैच सहेजा गया और ठेकेदार की समीक्षा के लिए भेज दिया गया। स्थिति मेरा काम में देखें।",
        )
    return guide(
        "Batch saved privately. Open My Records to see it.",
        "बैच निजी रूप से सहेजा गया। इसे देखने के लिए मेरे रिकॉर्ड खोलें।",
    )


SHARED = guide(
    "Batch shared. It is waiting for the contractor to review it.",
    "बैच साझा कर दिया गया। अब ठेकेदार की समीक्षा बाकी है।",
)
ACKNOWLEDGED = guide(
    "Your acknowledgement was saved. Open Issued Work to see the updated record.",
    "आपकी पुष्टि सहेज ली गई। नया रिकॉर्ड देखने के लिए दिया हुआ काम खोलें।",
)
DECLINED = guide(
    "Your decline was saved. The worker's record is still available to them.",
    "आपकी असहमति सहेज ली गई। कामगार का रिकॉर्ड उनके पास है।",
)


NAVIGATION = {
    "worker": {
        "home": guide("Home shows your unpaid wages, recent work and actions you need to take.",
                      "मुख्य पेज पर बाकी मज़दूरी, हाल का काम और आपकी बाकी कार्रवाई दिखती है।"),
        "work": guide(
            "My Work shows your batches. Select a batch to review its terms, or choose New batch.",
            "मेरा काम में आपके बैच हैं। शर्तें देखने के लिए बैच चुनें या नया बैच खोलें।",
        ),
        "money": guide(
            "My Money shows potential earnings and confirmed wages separately. Scroll down for pending and disputed amounts.",
            "मेरा हिसाब में संभावित कमाई और पुष्टि हुई मज़दूरी अलग हैं। बाकी और विवादित रकम के लिए नीचे जाएं।",
        ),
        "records": guide(
            "My Records lists saved batches. Select one to open its details.",
            "मेरे रिकॉर्ड में सहेजे गए बैच हैं। विवरण देखने के लिए कोई बैच चुनें।",
        ),
        "new": guide(
            "Choose a contractor, then enter the work type, number of pieces, rate and deadline. Select Review draft when you are ready.",
            "ठेकेदार चुनें, फिर काम का प्रकार, पीस की संख्या, दर और तारीख भरें। तैयार होने पर मसौदा जाँचें दबाएं।",
        ),
        "batch": guide(
            "Review the batch terms on screen. For a private batch, you can choose to share it for review.",
            "स्क्रीन पर बैच की शर्तें जाँचें। निजी बैच को चाहें तो समीक्षा के लिए साझा करें।",
        ),
    },
    "contractor": {
        "home": guide("Home shows wages owed, your next actions and proposals awaiting the worker.",
                      "मुख्य पेज पर देने वाली मज़दूरी, आपकी बाकी कार्रवाई और कामगार की पुष्टि के इंतज़ार वाले प्रस्ताव दिखते हैं।"),
        "returns": guide("Returns lists inspections and shows when the worker has confirmed the accepted pieces.",
                         "वापसी में जाँच की सूची और स्वीकृत पीस पर कामगार की पुष्टि दिखती है।"),
        "work": guide(
            "Issued Work shows shared batches. Select one to review its terms.",
            "दिया हुआ काम में साझा बैच हैं। शर्तें देखने के लिए बैच चुनें।",
        ),
        "pending": guide(
            "Acknowledgements shows batches waiting for review. Open a batch to acknowledge or decline its terms.",
            "पुष्टि बाकी में समीक्षा के लिए बैच हैं। पुष्टि या असहमति दर्ज करने के लिए बैच खोलें।",
        ),
        "workers": guide(
            "Workers lists the workers with records shared with you.",
            "कामगार सूची में वे लोग हैं जिन्होंने आपके साथ रिकॉर्ड साझा किए हैं।",
        ),
        "money": guide(
            "Payments shows confirmed amounts and receipts. Scroll down for pending and disputed amounts.",
            "हिसाब में पुष्टि हुई रकम और प्राप्त भुगतान हैं। बाकी और विवादित रकम के लिए नीचे जाएं।",
        ),
        "batch": guide(
            "Review the terms on screen. If your review is pending, select acknowledge or decline after checking the details.",
            "स्क्रीन पर शर्तें देखें। अगर समीक्षा बाकी है, तो विवरण जाँचकर पुष्टि या असहमति चुनें।",
        ),
    },
}
HELP = guide(
    "Start a voice conversation and choose English or Hindi. With auto-send on, finish dictation in Wispr Flow to submit. You can also type and press Send.",
    "आवाज़ में बातचीत शुरू करें और अंग्रेज़ी या हिंदी चुनें। अपने आप भेजना चालू हो, तो Wispr Flow में बोलना खत्म करें। आप टाइप करके भेजें भी दबा सकते हैं।",
)


def navigation_guidance(role, section):
    if section == "help":
        return HELP
    if section == "back":
        return guide(
            "Back in the workspace. Choose a section or say another command.",
            "वर्कस्पेस में वापस। कोई हिस्सा चुनें या अगली कमांड बोलें।",
        )
    if section not in NAVIGATION[role]:
        raise GuidanceError(
            404,
            "That screen is unavailable. Choose a section in your menu.",
            "यह स्क्रीन उपलब्ध नहीं है। अपने मेन्यू से कोई हिस्सा चुनें।",
        )
    return NAVIGATION[role][section]
