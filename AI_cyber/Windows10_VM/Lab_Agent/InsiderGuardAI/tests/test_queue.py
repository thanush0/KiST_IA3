from pathlib import Path
from storage.local_queue import LocalQueue

def test_queue_roundtrip(tmp_path):
    q=LocalQueue(tmp_path/'q.db',100)
    e={'event_id':'e1','event_type':'TEST'}
    q.enqueue(e)
    assert q.pending()[0][0]=='e1'
    q.acknowledge(['e1'])
    assert q.pending_count()==0

def test_reject_quarantines_and_prunes(tmp_path):
    import os, stat
    q = LocalQueue(tmp_path / 'q.db', 100); q.enqueue({'event_id': 'bad'}); q.enqueue({'event_id': 'ok'})
    q.reject('bad', 'HTTP 403'); assert [e for e, _ in q.pending()] == ['ok'] and q.rejected_count() == 1
    if os.name == "posix": assert stat.S_IMODE((tmp_path / 'q.db').stat().st_mode) == 0o600

def test_duplicate_enqueue_is_ignored(tmp_path):
    q = LocalQueue(tmp_path / 'q.db', 100); q.enqueue({'event_id': 'x'}); q.enqueue({'event_id': 'x'}); assert q.pending_count() == 1

def test_queue_limit_retains_pending_data(tmp_path):
    import pytest
    q = LocalQueue(tmp_path / 'q.db', 2); q.enqueue({'event_id': '1'}); q.enqueue({'event_id': '2'})
    with pytest.raises(RuntimeError): q.enqueue({'event_id': '3'})
    assert q.pending_count() == 2

def test_queue_survives_restart(tmp_path):
    LocalQueue(tmp_path / 'q.db', 100).enqueue({'event_id': 'persist'})
    assert [e for e, _ in LocalQueue(tmp_path / 'q.db', 100).pending()] == ['persist']
