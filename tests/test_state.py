import json, threading
import pytest
from astro_ptz.state import JsonStateStore, StateCorruptionError, StateLockTimeout

def test_missing_corrupt_and_atomic_write(tmp_path):
    store = JsonStateStore(tmp_path / "state.json", .05)
    assert store.read({"fresh": True}) == {"fresh": True}
    store.write({"value": 1}); assert json.loads((tmp_path / "state.json").read_text()) == {"value": 1}
    (tmp_path / "state.json").write_text("not json")
    with pytest.raises(StateCorruptionError): store.read()

def test_lock_timeout(tmp_path):
    store = JsonStateStore(tmp_path / "state.json", .03)
    with store.locked():
        outcome = []; thread = threading.Thread(target=lambda: outcome.append(_locked(store))); thread.start(); thread.join()
    assert outcome == [True]
def _locked(store):
    try: store.read(); return False
    except StateLockTimeout: return True
