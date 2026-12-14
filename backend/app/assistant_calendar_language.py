"""Parse user-supplied calendar fields before creating an approval proposal."""

from calendar import day_name, month_abbr, month_name
from datetime import date, datetime, time, timedelta, timezone
from difflib import get_close_matches
import re

_PREFIX = (r"^(?:please\s+|(?:(?:can|could|would) you|i need you to|i(?:['’]d| would) like you to)\s+(?:please\s+)?)?")
_MEETING = re.compile(
    _PREFIX + r"(?:(?:request|ask for)\s+(?:administrator\s+)?approval\s+to\s+)?"
    r"(?P<verb>set\s+up|[a-z]+)\s+"
    r"(?:(?!(?:tickets?|documents?|docs?|reports?|files?)\b)[\w-]+\s+){0,6}"
    r"(?P<resource>meeting|appointments?|events?|meetng|meetin)\b", re.I,
)
_CREATE_VERBS = ("create", "schedule", "book", "make", "set up", "arrange", "add", "put")
_MONTHS = {label.casefold(): month for names in (month_name, month_abbr) for month, label in enumerate(names) if label}
_MONTH = r"(?:" + "|".join(_MONTHS) + r")"
_DATE = re.compile(
    rf"\b(?:(?P<iso>\d{{4}}-\d{{2}}-\d{{2}})|(?P<relative>today|tomorrow)|"
    rf"(?P<weekday>(?:next\s+)?(?:{'|'.join(day_name)}))|"
    rf"(?:(?P<day>\d{{1,2}})(?:\s*(?:st|nd|rd|th))?\s+(?:of\s+)?(?P<month>{_MONTH})|"
    rf"(?P<month_first>{_MONTH})\s+(?P<day_last>\d{{1,2}})(?:\s*(?:st|nd|rd|th))?)"
    r"(?:,?\s+(?P<year>\d{4}))?)\b", re.I,
)
_CLOCK = r"\d{1,2}(?:[:.]\d{2})?(?:\s*[ap](?:\.?m)\.?)?"
_HOURS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "half": 0.5}
_DURATION = re.compile(
    r"\b(?P<number>\d{1,3}|an?|one|two|three|four|half)(?:\s+an?)?[ -]+(?P<unit>hours?|hrs?|minutes?|mins?)\b", re.I,
)
_RANGE = re.compile(rf"(?<![\w:-])(?P<start>{_CLOCK})(?:\s+(?:o['’])?clock)?\s*"
                    rf"(?:[-–—]|\bto\b|\buntil\b|\bthrough\b|\band\b)\s*(?P<end>{_CLOCK})(?![\w:-]|\.\d)(?:\s+(?:o['’])?clock)?", re.I)
_START = re.compile(rf"\b(?:at|from|starting(?: at)?|start(?: time)?\s+(?:to|at)|"
                    rf"(?:it(?:\s+back)?|(?:the\s+)?time)\s+to|make it)\s+(?P<start>{_CLOCK})(?![\w:-]|\.\d)", re.I)
_END = re.compile(rf"\b(?:until|ending(?: at)?|end(?: time)?\s+(?:to|at))\s+(?P<end>{_CLOCK})(?![\w:-]|\.\d)", re.I)
_BARE_CLOCK = re.compile(rf"(?P<start>{_CLOCK})[.!?\s]*$", re.I)
_TITLE = re.compile(r"\b(?:call it|name it|title it|named|called|titled)\s+(.+)", re.I | re.S)
_PART = re.compile(r"\b(morning|afternoon|evening|tonight)\b", re.I)
_FOLLOWUP_PREFIX = r"^(?:(?:please|actually|instead|on second thought)[, ]+)*"
_CHANGE_VERB = r"(?:rename|make|shorten|expand|lengthen|move|reschedule|change|switch|revise|edit|update|modify|set|shift|push)"
_CHANGE_REQUEST = re.compile(_FOLLOWUP_PREFIX + _CHANGE_VERB + r"\b", re.I)
_REVISION = re.compile(
    _FOLLOWUP_PREFIX + r"(?:"
    r"(?:call|name|title) (?:it|(?:the|that) (?:document|draft|meeting|ticket))|use (?:the )?title|"
    + _CHANGE_VERB + r" "
    r"(?:it|its\s+\w+|(?:(?:the|that|my|our)\s+)?(?:proposed\s+|pending\s+)?"
    r"(?:calendar|start|end|time|date|duration|title|subject|body|description|meeting|event|appointment|document|doc|report|draft|ticket))|"
    r"(?:add|include|remove|replace)\b.+\b(?:recommendation|paragraph|section|bullet|description)\b)",
    re.I,
)
_TITLE_EDIT = re.compile(
    _FOLLOWUP_PREFIX + r"(?:(?:call|name|title|rename) (?:it|(?:the|that) (?:document|draft|meeting|ticket))(?: to)?|"
    r"use (?:the )?title|(?:change|set|update|edit) (?:(?:the|its) )?(?:(?:proposed|pending|document|meeting|ticket) )*"
    r"(?:title|name|subject)\s+to)\s+(.+)$", re.I,
)
_TITLE_ONLY = re.compile(
    _FOLLOWUP_PREFIX + r"(?:change|set|update|edit|modify) (?:(?:the|its) )?"
    r"(?:(?:proposed|pending|document|meeting|ticket) )*(?:title|name|subject)[.?! ]*$", re.I,
)
_TITLE_SCHEDULE = re.compile(rf"\s+(?:at|from|between|starting(?: at)?)\s+{_CLOCK}\b", re.I)
_EMAIL = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.I)
_CALENDAR_SUFFIX = re.compile(r"\s+(?:on|in|to)\s+(?:my\s+|the\s+)?(?:google\s+)?calendar\b.*$", re.I)


def calendar_command(message: str) -> re.Match | None:
    if revision_request(message):
        return None
    match = _MEETING.match(message.strip())
    if not match:
        return None
    verb = " ".join(match["verb"].casefold().split())
    if verb in _CREATE_VERBS or len(verb) >= 4 and get_close_matches(verb, ("create", "schedule", "arrange", "book"), n=1, cutoff=.77):
        return match
    return None


def revision_request(message: str) -> bool:
    return bool(_REVISION.match(message.strip()))


def proposes_change(message: str) -> bool:
    return bool(_CHANGE_REQUEST.match(message.strip()))


def calendar_reply(message: str) -> bool:
    text = message.strip()
    return bool(revision_request(text) or _DATE.match(text) or _START.match(text)
                or _RANGE.match(text) or _END.match(text) or _BARE_CLOCK.fullmatch(text) or _DURATION.match(text)
                or re.match(r"^(?:on|the|for|between)\s+", text, re.I)
                and (_DATE.search(text) or _RANGE.search(text) or _DURATION.search(text)))


def replacement_title(message: str) -> str | None:
    match = _TITLE_EDIT.match(message.strip())
    return _title(match[1]) if match else None


def asks_for_title_change(message: str) -> bool:
    return bool(_TITLE_ONLY.fullmatch(message.strip()))


def _title(value: str) -> str:
    return value.strip(" .,;:!?\"'“”‘’")[:200]


def _date(match: re.Match, today: date) -> date:
    if match["iso"]:
        return date.fromisoformat(match["iso"])
    if match["relative"]:
        return today + timedelta(days=match["relative"].casefold() == "tomorrow")
    if match["weekday"]:
        label = match["weekday"].casefold().split()[-1]
        index = [day.casefold() for day in day_name].index(label)
        return today + timedelta(days=(index - today.weekday()) % 7 or 7)
    month = _MONTHS[(match["month"] or match["month_first"]).casefold()]
    day = int(match["day"] or match["day_last"])
    resolved = date(int(match["year"] or today.year), month, day)
    return resolved.replace(year=today.year + 1) if not match["year"] and resolved < today else resolved


def _meridiem(value: str) -> str | None:
    suffix = re.search(r"([ap])\.?m\.?$", value.strip(), re.I)
    return suffix[1].casefold() if suffix else None


def _clock(value: str, hint: str | None, *, standalone: bool = False) -> str:
    match = re.fullmatch(r"(\d{1,2})(?:[:.](\d{2}))?(?:\s*([ap])\.?m\.?)?", value.strip(), re.I)
    hour, minute = int(match[1]), int(match[2] or 0)
    marker = _meridiem(value) or (hint if hour <= 12 else None)
    if marker:
        if not 1 <= hour <= 12:
            raise ValueError("Invalid clock time")
        hour = hour % 12 + (12 if marker == "p" else 0)
    elif standalone and hour < 12 and not match[2]:
        raise ValueError("Use AM, PM, or a 24-hour time for the start.")
    return time(hour, minute).isoformat(timespec="minutes")


def _meeting_minutes(fields: dict) -> int:
    if "minutes" in fields:
        return fields["minutes"]
    start = time.fromisoformat(fields["start"])
    end = time.fromisoformat(fields["end"])
    return ((end.hour - start.hour) * 60 + end.minute - start.minute) % (24 * 60)


def calendar_fields(message: str, now: datetime, previous: dict | None = None, *, semantic_title: str = "") -> dict:
    """Merge only fields present in the new request. Keep calendar dates in the configured time zone."""
    message = " ".join(message.split())
    values = dict(previous or {})
    command = calendar_command(message)
    # A title-only revision can contain month names, weekdays or clock times.
    if not command and (title := replacement_title(message)):
        return {**values, "title": title}
    name = _TITLE.search(message)
    dates = list(_DATE.finditer(message, command.end() if command else 0))
    if name:
        # A weekday in a title such as “Friday Review” does not override a stated scheduling date.
        dates = [item for item in dates if item.start() < name.start() or re.search(
            r"\b(?:on|for)\s+(?:the\s+)?$", message[:item.start()], re.I,
        ) or re.match(r"\s+(?:at|from|between|morning|afternoon|evening)\b", message[item.end():], re.I)]
    if len(dates) > 1:
        raise ValueError("Give one date for the meeting.")
    date_match = dates[0] if dates else None
    dated_text = message[date_match.end():] if date_match else message
    time_text = dated_text if not name else (
        dated_text if date_match and name.start() < date_match.start()
        else message[(date_match.end() if date_match else 0):name.start()]
    )
    range_match = _RANGE.search(time_text)
    bare_clock = _BARE_CLOCK.fullmatch(time_text.strip()) if not command else None
    end_match = _END.search(time_text)
    start_match = _START.search(time_text)
    if date_match and not (range_match or start_match or end_match):
        before_date = message[:min(date_match.start(), name.start() if name else len(message))]
        if name and name.start() < date_match.start():
            if schedule := _TITLE_SCHEDULE.search(message, name.start(1), date_match.start()):
                before_date = message[schedule.start():date_match.start()]
        range_match = _RANGE.search(before_date)
        start_match = _START.search(before_date)
    duration = _DURATION.search(time_text) or (_DURATION.search(message[:command.end()]) if command else None)
    part = _PART.search(time_text)
    hint = ("a" if part[1].casefold() == "morning" else "p") if part else None
    if date_match:
        values["day"] = _date(date_match, now.date()).isoformat()
    if range_match:
        first, last = range_match["start"], range_match["end"]
        values.update(start=_clock(first, _meridiem(last) or hint), end=_clock(last, _meridiem(first) or hint))
        values.pop("minutes", None)
    elif start_match and end_match:
        first, last = start_match["start"], end_match["end"]
        values.update(start=_clock(first, _meridiem(last) or hint), end=_clock(last, _meridiem(first) or hint))
        values.pop("minutes", None)
    elif end_match or (bare_clock and values.get("start") and not (values.get("end") or values.get("minutes"))):
        values["end"] = _clock(end_match["end"] if end_match else bare_clock["start"], hint, standalone=True)
        values.pop("minutes", None)
    elif start_match or bare_clock:
        if values.get("start") and values.get("end") and not duration:
            values["minutes"] = _meeting_minutes(values)
            values.pop("end")
        values["start"] = _clock((start_match or bare_clock)["start"], hint, standalone=True)
        if not duration and not previous:
            values.pop("end", None)
    if duration and not range_match:
        number = duration["number"].casefold()
        amount = int(number) if number.isdigit() else _HOURS[number]
        minutes = int(amount * (60 if duration["unit"].casefold().startswith(("hour", "hr")) else 1))
        adjustment = re.match(r"\s+(longer|shorter|more|less)\b", time_text[duration.end():], re.I)
        if previous and adjustment and values.get("start"):
            if not (values.get("end") or values.get("minutes")):
                raise ValueError("Give the new meeting duration.")
            minutes = _meeting_minutes(values) + minutes * (-1 if adjustment[1].casefold() in {"shorter", "less"} else 1)
        if not 1 <= minutes <= 720:
            raise ValueError("Give a meeting duration between 1 minute and 12 hours.")
        values["minutes"] = minutes
        values.pop("end", None)
    if name:
        label = name[1]
        if date_match and name.start() < date_match.start():
            label = re.sub(r"\s+(?:on|for)\s+(?:the\s+)?$", "", message[name.start(1):date_match.start()], flags=re.I)
        label = _TITLE_SCHEDULE.split(label, maxsplit=1)[0]
        values["title"] = _title(_CALENDAR_SUFFIX.sub("", label))
    elif command:
        end = date_match.start() if date_match else len(message)
        description = _CALENDAR_SUFFIX.sub("", message[command.end():end])
        description = re.sub(r"^\s*(?:for (?:me|us)|about|for|to discuss)\s*", "", description, flags=re.I)
        description = re.sub(r"\b(?:on|for|at|from)\s+(?:the\s*)?$|^\s*(?:on|in|to)\s+(?:my\s+)?(?:google\s+)?calendar\s*$", "", description, flags=re.I)
        values["title"] = _title(description) or semantic_title or values.get("title", "")
    elif semantic_title and not values.get("title"):
        values["title"] = _title(semantic_title)
    if invitation := re.search(r"\b(?:invite|with|attendees?|guests?)\b(.+)", message, re.I):
        attendees = list(dict.fromkeys(email.lower() for email in _EMAIL.findall(invitation[1])))
        if attendees:
            values["attendees"] = attendees
    return values


def calendar_parameters(fields: dict, now: datetime) -> dict | None:
    if not fields.get("day") or not fields.get("start") or not (fields.get("end") or fields.get("minutes")):
        return None
    day = date.fromisoformat(fields["day"])

    def local(clock: time) -> datetime:
        value = datetime.combine(day, clock, now.tzinfo)
        if (value.utcoffset() != value.replace(fold=1).utcoffset()
                or value.astimezone(timezone.utc).astimezone(now.tzinfo).replace(tzinfo=None) != value.replace(tzinfo=None)):
            raise ValueError("That time is ambiguous or unavailable in your time zone. Choose another time.")
        return value

    start = local(time.fromisoformat(fields["start"]))
    if fields.get("minutes"):
        end = (start.astimezone(timezone.utc) + timedelta(minutes=fields["minutes"])).astimezone(now.tzinfo)
    else:
        end = local(time.fromisoformat(fields["end"]))
    if start <= now or start >= end:
        raise ValueError("Give a future start time and a later end time.")
    return {"summary": fields.get("title") or "Meeting", "start": start, "end": end,
            "description": fields.get("description", ""), "attendees": fields.get("attendees", [])}
