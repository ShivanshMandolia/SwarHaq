"""Bounded reports over actor-visible batches and their authoritative events."""

from collections import Counter
from datetime import date, datetime, timedelta
import re
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from .. import batch_review, domain, evidence
from ..guidance import HINDI_ITEMS, GuidanceError, amount, guide
from ..models import Batch, Event, Evidence, SettlementProposal, User
from ..piece_labels import piece_label
from ..schemas import HistoryFilter

LOCAL = ZoneInfo("Asia/Kolkata")
LIMIT = 2000
EVENT_LIMIT = 20000
EVENTS = ("return_proposed", "return_confirmed", "demo_outcome", "payment_confirmed", "demo_payment_confirmed")
CONFIRMED_RETURNS = ("return_confirmed", "demo_outcome")
CONFIRMED_RECEIPTS = ("payment_confirmed", "demo_payment_confirmed")
CURRENT_WORK = {"active", "next_due", "remaining"}
OPEN_PROPOSALS = {"pending_returns": "return", "pending_payments": "payment"}
PHOTO_COUNTS = {"photos", "pending_photos"}
QUESTION_CUE = re.compile(
    r"\b(?:how many|how much|any|count|left|remaining|tell me|which|what|do i have|kitn[aei]|bata(?:o|iye| do))\b"
    r"|कितन[ेीा]|बताइए|बताओ|कोई|कौन", re.I,
)
SIMPLE_COUNTS = {
    "pending": r"acknowledg(?:e)?ments?|पुष्टि",
    "pending_returns": r"pending return(?:s| proposals?)|return proposals? (?:left|pending)|वापसी की पुष्टि",
    "pending_payments": r"pending payment(?:s| proposals?)|payment proposals? (?:left|pending)|भुगतान की पुष्टि",
    "pending_photos": r"pending photos?(?: acknowledg(?:e)?ments?)?|photos? (?:awaiting|waiting for) acknowledg(?:e)?ment|फ़ोटो की पुष्टि",
    "photos": r"(?:recorded )?(?:photos?|फ़ोटो|फोटो)",
    "active": r"(?:open|active) (?:batches|jobs)|(?:batches|jobs) (?:left|still open)|(?:खुले|चालू) बैच",
    "batches": r"(?:saved |recorded )?(?:batches|records)|दर्ज बैच",
    "workers": r"workers?|कामगार",
}
COUNT_FILLERS = frozenset(
    "tell me show check do i have how many are there is any count left remaining pending my the of all still please "
    "kitne kitni hai hain mere meri bachi baaki baki batao bataye bataiye do कोई कितने कितनी है हैं मेरे मेरी बाकी बताओ बताइए".split()
)
PENDING_WORDS = {"pending", "left", "remaining", "baaki", "baki", "bachi", "बाकी"}


def is_data_question(text):
    return bool(QUESTION_CUE.search(text))


def local_count(text, screen):
    bare = " ".join(text.casefold().strip(" .!?।").split())
    if not is_data_question(bare):
        return None
    if screen == "pending" and set(bare.split()) <= COUNT_FILLERS:
        return HistoryFilter(metric="pending")
    for metric, subject in SIMPLE_COUNTS.items():
        filler, matches = re.subn(rf"(?<!\S)(?:{subject})(?!\S)", "", bare)
        words = set(filler.split())
        if metric in ("batches", "photos", "workers") and words & PENDING_WORDS:
            continue
        if matches == 1 and words <= COUNT_FILLERS:
            return HistoryFilter(metric=metric)
    return None


TOPICS = {
    "overview": ("I can help you check work, confirmed wages, payments and photos. Workers can register batches and contractors can acknowledge shared batches.", "मैं काम, पक्की मज़दूरी, भुगतान और फ़ोटो का हिसाब बता सकती हूँ। कामगार बैच दर्ज कर सकते हैं और ठेकेदार साझा बैच की पुष्टि कर सकते हैं।"),
    "evidence": ("If the fabric arrives damaged, open the batch and take a photo or choose a file. Add the piece number if you know it. The photo stays private until you choose to share it.", "कपड़ा पहले से खराब हो तो बैच खोलकर फ़ोटो लें या फ़ाइल चुनें। पीस का नंबर पता हो तो जोड़ें। जब तक आप साझा नहीं करते, फ़ोटो निजी रहती है।"),
    "money": ("Open Money to see confirmed wages, money received and the amount still due. Rework and disputed pieces are shown separately. Ask for a batch timeline to see what each figure comes from.", "पक्की मज़दूरी, मिली रकम और बाकी पैसे देखने के लिए पैसों का हिसाब खोलें। दोबारा काम और विवाद की रकम अलग दिखती है। किसी बैच का पूरा हिसाब भी पूछ सकते हैं।"),
    "returns": ("The contractor proposes the return quantities. The worker checks and confirms them separately. Only confirmed accepted pieces add to payable wages.", "ठेकेदार लौटाए गए पीस का ब्योरा भेजते हैं। कामगार उसे अलग से जाँचकर पुष्टि करते हैं। सिर्फ़ स्वीकृत और पुष्टि किए गए पीस की मज़दूरी जुड़ती है।"),
    "receipt": ("After the worker confirms receipt, I can prepare a WhatsApp message. You review it, select the recipient and send it in WhatsApp.", "कामगार के पैसे मिलने की पुष्टि करने पर मैं व्हाट्सऐप संदेश तैयार कर सकती हूँ। उसे देखकर पाने वाला चुनें और व्हाट्सऐप में भेजें।"),
    "unavailable": ("I can help with work records, wages, evidence and private review drafts here. Formal dispute decisions, later rework steps and multi-batch payments are still pending.", "यहाँ काम, मज़दूरी, सबूत और निजी समीक्षा का मसौदा संभाल सकते हैं। विवाद का औपचारिक फैसला, दोबारा काम के आगे के चरण और कई बैचों का एक भुगतान अभी उपलब्ध नहीं हैं।"),
}


def bounds(filters, today):
    week = today - timedelta(days=today.weekday())
    month = today.replace(day=1)
    previous = month - timedelta(days=1)
    periods = {
        "today": (today, today), "yesterday": (today - timedelta(days=1), today - timedelta(days=1)),
        "this_week": (week, today), "last_week": (week - timedelta(days=7), week - timedelta(days=1)),
        "this_month": (month, today), "last_month": (previous.replace(day=1), previous),
    }
    return periods[filters.period] if filters.period else (filters.start, filters.end)


def report(db, actor, filters, today):
    if filters.metric == "workers" and actor.role != "contractor":
        raise GuidanceError(403, "The worker roster is available to contractors.", "कामगारों की सूची ठेकेदार खाते में दिखती है।")
    contractor, worker = aliased(User), aliased(User)
    query = select(Batch, contractor.name, worker.name).join(contractor, Batch.contractor_id == contractor.id).join(worker, Batch.worker_id == worker.id)
    query = domain.scope_batches(query, actor)
    if filters.batch_ref:
        batch = domain.get_batch(db, actor, filters.batch_ref)
        query = query.where(Batch.id == batch.id)
    if filters.before_batch:
        reference = domain.get_batch(db, actor, filters.before_batch)
        query = query.where(Batch.created_at < reference.created_at)
        if not filters.item and filters.metric in ("rates", "latest_rate"):
            query = query.where(func.lower(Batch.item) == reference.item.lower())
    for field, value in ((contractor.name, filters.contractor), (worker.name, filters.worker), (Batch.item, filters.item)):
        if value:
            query = query.where(field.icontains(value, autoescape=True))
    if filters.status:
        field = Batch.visibility if filters.status in ("shared", "private") else Batch.acknowledgement
        query = query.where(field == filters.status)
    metric = filters.metric
    if metric == "pending":
        query = query.where(Batch.visibility == "shared", Batch.acknowledgement == "pending")
    if metric in ("rates", "latest_rate"):
        query = query.where(Batch.acknowledgement == "acknowledged")
    if metric in OPEN_PROPOSALS:
        proposals = select(SettlementProposal.batch_id).where(
            SettlementProposal.kind == OPEN_PROPOSALS[metric], SettlementProposal.status == "pending",
        )
        query = query.where(Batch.id.in_(proposals))
    if metric in CURRENT_WORK:
        query = query.where(Batch.acknowledgement != "declined")
    rows = list(db.execute(query.order_by(Batch.created_at.desc(), Batch.id).limit(LIMIT + 1)))
    if len(rows) > LIMIT:
        raise too_many()
    for value, column in ((filters.contractor, 1), (filters.worker, 2)):
        if value and len({row[column].casefold() for row in rows}) > 1:
            raise GuidanceError(422, "More than one person matches. What is their full name?", "एक से ज़्यादा नाम मिल रहे हैं। पूरा नाम क्या है?")
    start, end = bounds(filters, today)

    def includes(day):
        return day and (not start or day >= start) and (not end or day <= end)

    missing_issue_date = sum(not row[0].issued_date for row in rows)
    if metric in ("issued", "peak", "rates", "latest_rate") and (start or end):
        rows = [row for row in rows if includes(row[0].issued_date)]
    event_types = {
        "returned": ("return_proposed", "demo_outcome"), "accepted": ("return_confirmed", "demo_outcome"),
        "received": CONFIRMED_RECEIPTS, "payment_sources": CONFIRMED_RECEIPTS,
        "active": CONFIRMED_RETURNS, "next_due": CONFIRMED_RETURNS, "remaining": CONFIRMED_RETURNS,
        "rework": CONFIRMED_RETURNS, "rejected": CONFIRMED_RETURNS,
        "due": ("return_confirmed", "demo_outcome", "payment_confirmed", "demo_payment_confirmed"),
        "all": EVENTS,
    }.get(filters.metric, ())
    by_id = {row[0].id: row[0] for row in rows}
    events = list(db.scalars(select(Event).where(Event.batch_id.in_(by_id), Event.type.in_(event_types)).limit(EVENT_LIMIT + 1))) if rows and event_types else []
    if len(events) > EVENT_LIMIT:
        raise too_many()
    returns = {event.payload.get("proposal_id") for event in events if event.type == "return_proposed"}
    current_returns = set(db.scalars(select(SettlementProposal.id).where(
        SettlementProposal.id.in_(returns), SettlementProposal.status.in_(("pending", "confirmed")),
    ))) if returns else set()
    totals = dict.fromkeys(("issued", "returned", "accepted", "payable_paise", "received_paise"), 0)
    completions = set()
    rework_paise = rework_count = rejected_count = 0
    rejected_labels = []
    receipts = Counter()
    contractor_names = {row[0].contractor_id: row[1] for row in rows}
    issued_by_day = Counter()
    matched = set()
    event_count = 0
    for batch in by_id.values():
        if not (start or end) or includes(batch.issued_date):
            if filters.metric in ("all", "issued", "peak"):
                totals["issued"] += batch.quantity
            if batch.issued_date:
                issued_by_day[batch.issued_date.isoformat()] += batch.quantity
            if metric in ("all", "batches", "issued", "pending", "rates", "latest_rate", "peak", "due", "workers") or metric in OPEN_PROPOSALS:
                matched.add(batch.id)
    count = len({batch.worker_id for batch in by_id.values()}) if metric == "workers" else None
    if metric in PHOTO_COUNTS:
        count = 0
        if by_id:
            photos = evidence.scope_photos(select(Evidence.batch_id, func.count()).where(Evidence.batch_id.in_(by_id)), actor)
            if metric == "pending_photos":
                photos = photos.where(Evidence.visibility == "shared")
            photo_counts = dict(db.execute(photos.group_by(Evidence.batch_id)).all())
            matched = set(photo_counts)
            count = sum(photo_counts.values())
    for event in events:
        payload = event.payload
        if event.type == "return_proposed" and payload.get("proposal_id") not in current_returns:
            continue
        recorded = event.created_at
        # PostgreSQL stores aware timestamps. SQLite creates naive UTC times in tests.
        day = (recorded if recorded.tzinfo else recorded.replace(tzinfo=ZoneInfo("UTC"))).astimezone(LOCAL).date()
        if (start or end) and not includes(day):
            continue
        event_count += 1
        matched.add(event.batch_id)
        if event.type in ("return_proposed", "demo_outcome"):
            totals["returned"] += sum(payload.get(key, 0) for key in domain.OUTCOMES)
        batch = by_id[event.batch_id]
        if event.type in CONFIRMED_RETURNS:
            completions.add(batch.id)
            rate = payload.get("rate_paise", batch.rate_paise)
            totals["accepted"] += payload["accepted"]
            totals["payable_paise"] += payload["accepted"] * rate
            rework_count += payload.get("rework", 0)
            rework_paise += payload.get("rework", 0) * rate
            rejected_count += payload.get("rejected", 0)
            if metric == "rejected":
                rejected_labels.extend(piece_label(batch.id, item["piece"]) for item in payload.get("findings", ()) if item["outcome"] == "rejected")
        if event.type in CONFIRMED_RECEIPTS:
            totals["received_paise"] += payload["amount_paise"]
            receipts[batch.contractor_id] += payload["amount_paise"]
    work = []
    if metric in CURRENT_WORK:
        work = sorted((batch for batch in by_id.values() if batch.id not in completions), key=lambda batch: (batch.due_date, batch.id))
        matched = {batch.id for batch in work}
    rate_rows = list(by_id.values()) if metric in ("rates", "latest_rate") else []
    if metric == "latest_rate" and rate_rows:
        rate_rows.sort(key=lambda batch: (batch.issued_date or batch.created_at.date(), batch.created_at, batch.id), reverse=True)
        matched = {rate_rows[0].id}
    peak = max(issued_by_day.values(), default=0)
    rates = [batch.rate_paise for batch in by_id.values()] if filters.metric == "rates" else []
    return {
        "metric": filters.metric, "start": start.isoformat() if start else None, "end": end.isoformat() if end else None, **totals,
        "due_paise": totals["payable_paise"] - totals["received_paise"] if filters.metric == "due" else None,
        "batch_count": len(matched), "batch_ids": ([batch.id for batch in work] if metric in CURRENT_WORK else [key for key in by_id if key in matched])[:20],
        "count": count,
        "rates": {"low": min(rates), "high": max(rates)} if rates else None,
        "peak": {"quantity": peak, "dates": sorted(day for day, count in issued_by_day.items() if count == peak)[:10]} if peak else None,
        "event_count": event_count,
        "missing_issue_date": missing_issue_date,
        "work": [{"item": batch.item, "due": batch.due_date.isoformat()} for batch in work[:5]],
        "latest_rate": {"item": rate_rows[0].item, "rate_paise": rate_rows[0].rate_paise} if rate_rows else None,
        "payment_sources": [{"contractor": contractor_names[key], "received_paise": paid} for key, paid in sorted(receipts.items(), key=lambda pair: (-pair[1], contractor_names[pair[0]], pair[0]))[:5]],
        "rework": rework_count, "rework_paise": rework_paise,
        "rejected": rejected_count, "rejected_labels": sorted(set(rejected_labels))[:12],
    }


def too_many():
    return GuidanceError(422, "There are too many records for one answer. Which contractor or garment should I look at?", "एक जवाब में बहुत से रिकॉर्ड आ रहे हैं। किस ठेकेदार या कपड़े का हिसाब देखूँ?")


def words(row, lang):
    hi = lang == "hi"
    start, end = row["start"], row["end"]
    if start == end and start:
        period = f"{start} को " if hi else f"On {start}, "
    elif start and end:
        period = f"{start} से {end} तक " if hi else f"From {start} through {end}, "
    elif start:
        period = f"{start} से " if hi else f"From {start}, "
    elif end:
        period = f"{end} तक " if hi else f"Through {end}, "
    else:
        period = ""
    m = row["metric"]
    value = lambda key: amount(row[key], lang)
    if m == "received":
        sentence = f"{value('received_paise')} मिलने की पुष्टि हुई।" if hi else f"confirmed payments totaled {value('received_paise')}."
    elif m == "due":
        sentence = f"अभी पक्की मज़दूरी में से {value('due_paise')} मिलने बाकी हैं।" if hi else f"The current confirmed unpaid wages are {value('due_paise')}."
    elif m in CURRENT_WORK:
        work = row["work"]
        if m == "remaining":
            sentence = (f"{row['batch_count']} बैच की वापसी पक्की नहीं हुई है। {row['rework']} पीस दोबारा करने के लिए दर्ज हैं। अधूरे पीस की गिनती अलग से दर्ज नहीं है।" if hi
                        else f"{row['batch_count']} batches have no confirmed return. {row['rework']} pieces are recorded for rework. The ledger does not track unfinished pieces within an open batch.")
        elif not work:
            sentence = "अभी कोई खुला बैच नहीं मिला।" if hi else "I found no open batches."
        elif m == "next_due" or row.get("plain"):
            first = work[0]
            item = HINDI_ITEMS.get(first["item"].lower(), first["item"]) if hi else first["item"]
            sentence = f"सबसे पहले {item} का काम {first['due']} तक देना है।" if hi else f"The earliest recorded deadline is {first['due']} for {item}."
            if m == "active":
                sentence = (f"अभी {row['batch_count']} काम खुले हैं। " if hi else f"You have {row['batch_count']} open jobs. ") + sentence
        else:
            items = ", ".join(dict.fromkeys(HINDI_ITEMS.get(part["item"].lower(), part["item"]) if hi else part["item"] for part in work))
            sentence = f"अभी {row['batch_count']} बैच खुले हैं। इनमें {items} हैं।" if hi else f"You have {row['batch_count']} open batches. They include {items}."
    elif m == "latest_rate":
        latest = row["latest_rate"]
        if latest:
            rate = amount(latest["rate_paise"], lang)
            sentence = f"{latest['item']} की पिछली पुष्टि वाली दर {rate} प्रति पीस थी।" if hi else f"The latest matching acknowledged rate for {latest['item']} was {rate} per piece."
        else:
            sentence = "कोई मिलती हुई पुष्टि वाली दर नहीं मिली।" if hi else "I found no matching acknowledged rate."
    elif m == "payment_sources":
        sources = row["payment_sources"]
        if sources:
            top = sources[0]["received_paise"]
            names = ", ".join(source["contractor"] for source in sources if source["received_paise"] == top)
            paid = amount(top, lang)
            sentence = f"सबसे ज़्यादा पुष्टि वाला भुगतान {names} से {paid} दर्ज है।" if hi else f"The highest confirmed total is {paid}, from {names}."
        else:
            sentence = "पुष्टि वाला कोई भुगतान नहीं मिला।" if hi else "I found no confirmed receipts."
    elif m == "rework":
        sentence = f"{row['rework']} पीस दोबारा काम के लिए दर्ज हैं। उनकी शर्त वाली रकम {value('rework_paise')} है।" if hi else f"There are {row['rework']} pieces recorded for rework, with a conditional value of {value('rework_paise')}."
    elif m == "rejected":
        labels = ", ".join(row["rejected_labels"])
        sentence = f"{row['rejected']} अस्वीकृत पीस दर्ज हैं।" if hi else f"The confirmed returns record {row['rejected']} rejected pieces."
        if labels:
            sentence += f" दर्ज पीस नंबर हैं {labels}।" if hi else f" Recorded labels include {labels}."
    elif m == "issued":
        sentence = f"{row['issued']} पीस दिए गए।" if hi else f"{row['issued']} pieces were issued."
    elif m == "returned":
        sentence = f"{row['returned']} पीस लौटाने के रिकॉर्ड में थे।" if hi else f"return records covered {row['returned']} pieces."
    elif m == "accepted":
        sentence = f"{row['accepted']} पीस स्वीकृत हुए और {value('payable_paise')} मज़दूरी पक्की हुई।" if hi else f"{row['accepted']} pieces were confirmed accepted, earning {value('payable_paise')}."
    elif m in ("pending", "pending_returns", "pending_payments", "pending_photos", "batches", "workers", "photos"):
        count = row["count"] if row["count"] is not None else row["batch_count"]
        en, hindi = {
            "pending": ("shared batch", "साझा बैच की पुष्टि बाकी है"),
            "pending_returns": ("return proposal", "वापसी प्रस्ताव की पुष्टि बाकी है"),
            "pending_payments": ("payment proposal", "भुगतान प्रस्ताव की पुष्टि बाकी है"),
            "pending_photos": ("shared photo", "साझा फ़ोटो की पुष्टि बाकी है"),
            "batches": ("batch", "बैच मिले"),
            "workers": ("worker", "कामगार मिले"),
            "photos": ("photo", "फ़ोटो मिलीं"),
        }[m]
        noun = en if count == 1 else en + ("es" if en.endswith("batch") else "s")
        if m.startswith("pending"):
            decision = "confirmation" if m in OPEN_PROPOSALS else "acknowledgement"
            verb = "is" if count == 1 else "are"
            sentence = (f"{count} {hindi}।" if count else f"किसी {hindi.replace('बाकी है', 'बाकी नहीं है')}।") if hi else (
                f"{count or 'No'} {noun} {verb} waiting for {decision}."
            )
        else:
            sentence = f"{count} {hindi}।" if hi else f"I found {count or 'no'} matching {noun}."
    elif m == "rates":
        rates = row["rates"]
        if not rates:
            sentence = "पुष्टि वाली कोई मिलती-जुलती दर नहीं मिली।" if hi else "I found no matching acknowledged rates."
        else:
            low, high = amount(rates["low"], lang), amount(rates["high"], lang)
            sentence = f"{row['batch_count']} पुष्टि वाले बैच में दर {low} से {high} प्रति पीस थी।" if hi else f"Across {row['batch_count']} acknowledged batches, rates ranged from {low} to {high} per piece."
    elif m == "peak":
        peak = row["peak"]
        if not peak:
            sentence = "तारीख के साथ दर्ज कोई काम नहीं मिला।" if hi else "I found no work with an issue date in these records."
        else:
            days = ", ".join(peak["dates"])
            sentence = f"सबसे ज़्यादा {peak['quantity']} पीस इन तारीखों में एक दिन में दिए गए: {days}।" if hi else f"The busiest issue days were {days}, at {peak['quantity']} pieces per day."
    else:
        sentence = f"{row['issued']} पीस दिए गए, {row['returned']} लौटाने के रिकॉर्ड में थे, {row['accepted']} स्वीकृत हुए। पक्की मज़दूरी {value('payable_paise')} और मिला भुगतान {value('received_paise')} था।" if hi else f"{row['issued']} pieces were issued, {row['returned']} were recorded in returns, and {row['accepted']} were confirmed accepted. Confirmed wages were {value('payable_paise')} and confirmed payments were {value('received_paise')}."
    if row["missing_issue_date"] and m in ("all", "issued", "peak"):
        sentence += " कुछ पुराने बैचों में काम मिलने की तारीख दर्ज नहीं है।" if hi else " Some older batches have no recorded issue date."
    line = period + sentence
    return line[:1].upper() + line[1:] if not hi else line


def answer(db, actor, filters, compare, explanation=None):
    today = datetime.now(LOCAL).date()
    rows = [report(db, actor, item, today) for item in filters]
    details = {lang: " ".join(words({**row, "plain": explanation == "plain"}, lang) for row in rows) for lang in ("en", "hi")}
    if compare and len(rows) >= 2 and rows[0]["metric"] == rows[1]["metric"]:
        key = {"received": "received_paise", "accepted": "payable_paise"}.get(rows[0]["metric"])
        if key:
            difference = rows[0][key] - rows[1][key]
            if difference:
                side = ("The first period", "पहली अवधि") if difference > 0 else ("The second period", "दूसरी अवधि")
                details["en"] += f" {side[0]} was higher by {amount(abs(difference), 'en')}."
                details["hi"] += f" {side[1]} में {amount(abs(difference), 'hi')} ज़्यादा दर्ज हैं।"
            else:
                details["en"] += " Both periods had the same total."
                details["hi"] += " दोनों अवधियों की रकम बराबर थी।"
    if explanation == "plain" and len(rows) == 1 and rows[0]["metric"] == "all":
        row = rows[0]
        details = {
            "en": f"{row['issued']} pieces were given out. {row['accepted']} were accepted. Confirmed money earned was {amount(row['payable_paise'], 'en')}. Money received was {amount(row['received_paise'], 'en')}.",
            "hi": f"{row['issued']} पीस मिले। {row['accepted']} पीस मंज़ूर हुए। कमाई {amount(row['payable_paise'], 'hi')} पक्की हुई। {amount(row['received_paise'], 'hi')} मिले।",
        }
        if row["start"] or row["end"] or row["missing_issue_date"]:
            # Keep the exact reporting window and any limitations in the readback.
            details = {lang: words(row, lang) for lang in ("en", "hi")}
    money_reports = {"due", "accepted", "received", "payment_sources", "rework"}
    public_counts = {"pending", "pending_photos", *OPEN_PROPOSALS}
    guidance = (
        guide(details["en"], details["hi"])
        if all(row["metric"] in public_counts for row in rows)
        else guide("Here’s what I found in the ledger.", "खाते में यह हिसाब मिला।", details=details)
    )
    metrics = {row["metric"] for row in rows}
    navigation = "money" if metrics <= money_reports or metrics <= set(OPEN_PROPOSALS) else "work"
    if actor.role == "contractor" and metrics in ({"pending"}, {"workers"}):
        navigation = "pending" if metrics == {"pending"} else "workers"
    elif actor.role == "contractor" and metrics in ({"returned"}, {"pending_returns"}):
        navigation = "returns"
    return batch_review.response(guidance, history=rows, navigation=navigation)
