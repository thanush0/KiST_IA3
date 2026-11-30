from events.event_schema import ActivityEvent
from datetime import datetime, timezone

def test_event_schema():
    e=ActivityEvent(agent_id='a',computer_id='c',event_type='TEST',metadata={})
    assert e.timestamp.tzinfo is not None
    assert e.json_dict()['event_type']=='TEST'
