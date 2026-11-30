"""Role-appropriate product knowledge and guided navigation."""

import re
from difflib import get_close_matches

from ..batch_review import response
from ..guidance import guide
from .history import TOPICS
from .intent import Proposal


HELP = {
    **TOPICS,
    "greeting": ("Namaste! I’m SwarHaq. How can I help you today?", "नमस्ते! मैं स्वर हक़ हूँ। आज आपकी क्या मदद करूँ?"),
    "money": (
        "Confirmed wages are the accepted piece count multiplied by the agreed rate. Confirmed payments reduce the unpaid amount. Potential value assumes all pieces are accepted. Rework and disputes are tracked separately.",
        "पक्की मज़दूरी स्वीकृत पीस की संख्या और तय दर को गुणा करके निकलती है। पुष्टि वाला भुगतान बाकी रकम घटाता है। संभावित रकम सभी पीस स्वीकार होने पर बनती है। दोबारा काम और विवाद अलग दर्ज हैं।",
    ),
    "voice": (
        "Speak to me in your own words about your work, money or photos. In Live Voice, wait for Listening and pause after a sentence. I’ll answer and listen again. Typing and buttons are available too.",
        "अपने शब्दों में काम, पैसे या फ़ोटो के बारे में पूछिए। लाइव बातचीत में सुन रही हूँ दिखे तो बोलिए और वाक्य के बाद रुकिए। मैं जवाब देकर फिर सुनूँगी। लिखकर और बटन से भी काम कर सकते हैं।",
    ),
    "issue": (
        "To record a batch, tell me who gave you the work, what you received, how many pieces, the rate and the due date. I’ll ask for anything missing and show the draft for you to confirm.",
        "काम लिखने के लिए बताइए किसने दिया, क्या दिया, कितने पीस हैं, हर पीस की दर क्या है और कब लौटाना है। जो छूटेगा, मैं पूछूँगी और पुष्टि के लिए मसौदा दिखाऊँगी।",
    ),
    "visibility": (
        "A private batch is visible to the worker who created it. A shared batch is also visible to its contractor. Photos have their own sharing control.",
        "निजी बैच उसे दर्ज करने वाले कामगार को दिखता है। साझा बैच उस ठेकेदार को भी दिखता है। फ़ोटो साझा करने का फैसला अलग से होता है।",
    ),
    "acknowledgement": (
        "You can keep your work record privately even while the contractor hasn’t acknowledged a shared batch. Check the acknowledgement status on the work record.",
        "ठेकेदार ने साझा बैच की पुष्टि नहीं की है, तब भी अपना रिकॉर्ड निजी तौर पर रख सकते हैं। काम के रिकॉर्ड में पुष्टि की स्थिति देख सकते हैं।",
    ),
}

SCREENS = {
    "home": ("current work, confirmed balances and actions that need your attention", "चल रहा काम, पक्का हिसाब और आपकी बाकी कार्रवाई"),
    "work": ("work batches, due dates and agreed terms", "काम के बैच, देने की तारीख और तय शर्तें"),
    "money": ("confirmed wages, receipts and unpaid balances", "पक्की मज़दूरी, मिले पैसे और बाकी रकम"),
    "records": ("private work records and photos you control", "आपके निजी काम के रिकॉर्ड और फ़ोटो"),
    "pending": ("shared batches waiting for the contractor’s acknowledgement", "ठेकेदार की पुष्टि का इंतज़ार कर रहे साझा बैच"),
    "workers": ("workers with records shared with the contractor", "ठेकेदार से रिकॉर्ड साझा करने वाले कामगार"),
    "returns": ("return inspections and the worker’s confirmation status", "वापसी की जाँच और कामगार की पुष्टि की स्थिति"),
    "help": ("help with the available workflows, and evidence reviews for the worker", "उपलब्ध कामों की मदद और कामगार की साक्ष्य समीक्षा"),
}
ROLE_SCREENS = {
    "worker": ("work", "money", "records", "help", "home"),
    "contractor": ("work", "pending", "workers", "returns", "money", "help", "home"),
}


def local_tour(text, active):
    bare = " ".join(text.casefold().strip(" .!?।").split())
    if active:
        if bare in ("next", "next section", "aage", "aage badho", "agla hissa", "आगे", "अगला हिस्सा"):
            return Proposal(tool="guide_tour", tour_step="next")
        if bare in ("end tour", "stop tour", "sair roko", "सैर रोकें", "सैर रोको"):
            return Proposal(tool="guide_tour", tour_step="stop")
    if re.fullmatch(r"(?:please )?(?:website tour|(?:show me around|walk me through) (?:the |this )?(?:(?:whole|entire) )?(?:website|site|app))(?: please)?", bare):
        return Proposal(tool="guide_tour", detected_language="en")
    if re.fullmatch(
        r"(?:मुझे )?(?:पूरी वेबसाइट|पूरा ऐप) (?:समझाइए|समझाएं|समझाओ|दिखाइए|दिखाओ)", bare,
    ):
        return Proposal(tool="guide_tour", detected_language="hi")
    # Only this read-only fallback tolerates misspelled nouns. The request to
    # explain or show the whole site must still be a separate, complete turn.
    if match := re.fullmatch(
        r"(?:mujhe )?([a-z]{4,6}) (web site|[a-z]{3,8}) (?:samjha(?:o|iye|yie|ye)|dikha(?:o|iye)|ghumaiye)", bare,
    ):
        whole, site = match.groups()
        if get_close_matches(whole, ("puri", "poori", "poora", "pura"), n=1, cutoff=0.84) and get_close_matches(
            site.replace(" ", ""), ("website", "app"), n=1, cutoff=0.71,
        ):
            return Proposal(tool="guide_tour", detected_language="hi")
    return None


def read_help(actor, proposal, saved):
    topic = proposal.help_topic
    previous = saved.get("tour") or []
    tour = proposal.tool == "guide_tour"
    order = (proposal.tour or ROLE_SCREENS[actor.role]) if tour else []
    remaining = list(dict.fromkeys(section for section in order if section in ROLE_SCREENS[actor.role]))
    if tour and proposal.tour_step == "next":
        remaining = [section for section in previous if section in ROLE_SCREENS[actor.role]]
    if tour and previous and proposal.tour_step == "stop":
        return response(guide(
            "That’s the end of the tour. What would you like help with?",
            "वेबसाइट की सैर पूरी हुई। अब किस काम में मदद करूँ?",
        ), _tour=[], tour_active=False)
    if remaining:
        section, *rest = remaining
        en, hi = SCREENS[section]
        nudge = (" Say ‘next’ when you’re ready to continue.", " आगे बढ़ने के लिए ‘आगे’ कहिए।") if rest else ("", "")
        introduction = ("I’ll guide you by voice. ", "मैं आपको बोलकर एक-एक हिस्सा समझाऊँगी। ") if not proposal.tour_step else ("", "")
        return response(guide(
            f"{introduction[0]}Here you’ll find {en}.{nudge[0]}",
            f"{introduction[1]}यहाँ {hi} मिलेंगे।{nudge[1]}",
        ), navigation=section, tour_active=bool(rest), _tour=rest, _help_scope=section)
    if proposal.tour_step and topic == "overview":
        topic = "voice"
    if topic == "issue" and actor.role == "contractor":
        wording = ("Workers enter their own batches. I can help you find and acknowledge work they share with you.",
                   "कामगार अपने बैच दर्ज करते हैं। आपके साथ साझा काम खोजने और उसकी पुष्टि करने में मैं मदद कर सकती हूँ।")
    else:
        wording = HELP[topic]
    return response(guide(*wording), _help_scope=topic)
