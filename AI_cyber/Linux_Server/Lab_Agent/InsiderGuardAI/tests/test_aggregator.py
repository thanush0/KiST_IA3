from events.event_aggregator import aggregate
from events.event_schema import ActivityEvent

def test_aggregate_preserves_events():
    e=ActivityEvent(agent_id='a',computer_id='c',event_type='X')
    assert aggregate([e])==[e]
