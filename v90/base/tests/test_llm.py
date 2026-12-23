"""The outside model: closed output, clean input, offline fallback. No network here."""

import json

import pytest

from v90.base.llm import ServiceError

from .. import ask, explain, gate, llm
from .test_explain import LIMITED, make


def client(tmp_path, reply, limit=5):
    sent = []

    def send(body):
        sent.append(body)
        if isinstance(reply, Exception):
            raise reply
        return {"content": reply, "input": 1, "output": 1, "ms": 1}

    return llm.Client(tmp_path / "cache", True, limit, send), sent


@pytest.fixture
def packet():
    return make(LIMITED, (gate.OPEN, "UNKNOWN", None))


def test_nothing_is_sent_without_confirmation_and_a_limit(tmp_path):
    for confirmed, limit in ((False, 5), (True, -1), (True, 10**6), ("yes", 5), (True, 2.0)):
        with pytest.raises(ValueError):
            llm.Client(tmp_path, confirmed, limit)


def test_the_limit_counts_new_requests_only(tmp_path):
    c, sent = client(tmp_path, {"rule": "R07", "intent": "why"}, limit=1)
    assert llm.parse(c, "câu một") == llm.parse(c, "câu một") == ask.Request("R07", "why")
    assert llm.parse(c, "câu hai").intent == ask.UNCLEAR and len(sent) == 1


def test_identifiers_stop_a_request(tmp_path, packet):
    c, sent = client(tmp_path, {"sentences": []})
    text, why = llm.word(c, packet, ask.WHY, {"O_Accepted"})
    assert not sent and "Identifier" in why[0] and text == explain.narrate(packet, ask.WHY)
    llm.parse(c, "Application_123456789 của User_7 đạt chưa?")
    assert "123456789" not in json.dumps(sent) and "User_7" not in json.dumps(sent)
    assert llm.parse(c, "Hồ sơ của anna đạt chưa?", {"anna"}).intent == ask.UNCLEAR and len(sent) == 1


def test_a_reply_of_another_type_does_not_stop_the_answer(tmp_path):
    c, _ = client(tmp_path, {"rule": [], "intent": "why"})
    assert llm.parse(c, "Vì sao?").intent == ask.UNCLEAR


@pytest.mark.parametrize(
    "reply",
    [
        None,
        [],
        {"sentences": "x"},
        {"other": 1},
        {"sentences": []},
        {"sentences": [{"facts": ["verdict"], "text": "R07 đạt."}]},
        ServiceError("Network error."),
    ],
)
def test_a_bad_reply_falls_back_to_the_facts(tmp_path, packet, reply):
    c, _ = client(tmp_path, reply)
    text, why = llm.word(c, packet, ask.WHY, set())
    assert text == explain.narrate(packet, ask.WHY) and why


def test_a_faithful_rewording_is_shown(tmp_path, packet):
    facts = packet["facts"]
    good = [
        {"facts": ["verdict"], "text": "Hiện tại, " + facts["verdict"]},
        {"facts": ["hidden", "route"], "text": f"{facts['hidden']} Tuy nhiên, {facts['route']}"},
    ]
    c, _ = client(tmp_path, {"sentences": good})
    assert llm.word(c, packet, ask.WHO, set()) == (good, [])


def test_the_schema_offers_only_the_facts_of_this_packet(packet):
    items = llm.word_body(packet, ask.WHO)["response_format"]["json_schema"]["schema"]
    names = items["properties"]["sentences"]["items"]["properties"]["facts"]["items"]["enum"]
    assert names == explain.chosen(packet, ask.WHO)
