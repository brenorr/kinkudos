import re
from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid5

from django.db.models import F, Q
from django.db.models.functions import Coalesce

from economy.models import AssignedTask, AssignedTaskStatus, MissionStatus


def assigned_calendar_rows(child_id, start, end):
    return (
        AssignedTask.objects.filter(batch__child_id=child_id, batch__child__is_active=True)
        .filter(Q(occurrence__isnull=True) | Q(occurrence__child_id=F("batch__child_id")))
        .exclude(status=AssignedTaskStatus.CANCELLED)
        .exclude(occurrence__status__in=(MissionStatus.CANCELLED, MissionStatus.SKIPPED))
        .annotate(calendar_date=Coalesce("occurrence__local_date", "batch__assigned_on"))
        .filter(calendar_date__range=(start, end))
        .order_by("calendar_date", "pk")
        .values_list(
            "pk", "batch__created_at", "calendar_date", "title_snapshot",
            "occurrence__suggested_at", "occurrence__deadline", "occurrence__is_surprise",
        )
        .iterator()
    )


def _text(value):
    value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", value)
    return (
        value.replace("\\", "\\\\")
        .replace("\r\n", "\n").replace("\r", "\n").replace("\n", r"\n")
        .replace(";", r"\;").replace(",", r"\,")
    )


def _content_line(value):
    # The continuation space counts toward the 75-octet limit.
    line = bytearray()
    for char in value:
        octets = char.encode("utf-8")
        if len(line) + len(octets) > 75:
            yield bytes(line) + b"\r\n"
            line = bytearray(b" ")
        line.extend(octets)
    yield bytes(line) + b"\r\n"


def _utc_stamp(value):
    return value.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def calendar_content(rows, *, zone, include_titles, routine_label, deadline_label):
    yield b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//KinKudos//Assigned Missions//EN\r\n"
    for assignment_id, created_at, day, title, suggested_at, deadline, surprise in rows:
        uid = uuid5(NAMESPACE_URL, f"urn:kinkudos:assignment:{created_at.astimezone(UTC).isoformat()}:{assignment_id}")
        summary = title if include_titles and not surprise else routine_label
        if suggested_at is not None:
            starts = f"DTSTART:{_utc_stamp(datetime.combine(day, suggested_at, tzinfo=zone))}"
        elif deadline is not None:
            starts = f"DTSTART:{_utc_stamp(deadline)}"
            summary = deadline_label % {"title": summary}
        else:
            starts = f"DTSTART;VALUE=DATE:{day:%Y%m%d}"
        for line in (
            "BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{_utc_stamp(created_at)}", starts,
            f"SUMMARY:{_text(summary)}", "CLASS:PRIVATE", "TRANSP:TRANSPARENT", "END:VEVENT",
        ):
            yield from _content_line(line)
    yield b"END:VCALENDAR\r\n"
