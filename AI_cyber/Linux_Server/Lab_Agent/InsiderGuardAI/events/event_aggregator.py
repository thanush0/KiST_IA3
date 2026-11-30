from collections import Counter
from typing import Iterable
from events.event_schema import ActivityEvent

def aggregate(events: Iterable[ActivityEvent]) -> list[ActivityEvent]:
    # Keep event boundaries: collectors already emit bounded interval summaries.
    # This function intentionally does not fabricate missing measurements.
    return list(events)
