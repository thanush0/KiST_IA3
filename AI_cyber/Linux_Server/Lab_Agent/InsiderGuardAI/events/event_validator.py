from events.event_schema import ActivityEvent

def validate_event(payload: dict) -> ActivityEvent:
    return ActivityEvent.model_validate(payload)
