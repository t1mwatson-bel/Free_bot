from app.models import DropCandidate
from app.filters import keep_candidate

def make(selection):
    return DropCandidate("id","Home","Away","League","20:00",selection,4.0,2.0,-50.0,"https://example.test/m")

def test_only_p1_p2():
    assert keep_candidate(make("P1"))
    assert keep_candidate(make("P2"))
    assert not keep_candidate(make("X"))
