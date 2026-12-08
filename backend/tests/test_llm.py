import pytest

from hearthline.llm_briefing import deterministic_briefing, facts, generate_briefing, is_grounded
from hearthline.service import HearthlineService


@pytest.fixture(scope="module")
def svc():
    return HearthlineService(n=150, seed=3)


def test_no_key_uses_template_and_is_grounded(svc, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    out = generate_briefing(svc)
    assert out["source"] == "template" and is_grounded(out["text"], facts(svc))


def test_facts_never_contain_real_ids_or_addresses(svc):
    import json
    blob = json.dumps(facts(svc))
    assert "B-0" not in blob and '"lat"' not in blob and '"lon"' not in blob and "address" not in blob


def test_grounded_llm_text_is_accepted(svc):
    f = facts(svc)
    good = f"{f['tiers']['BREACHED']} buildings have breached. Windows are pessimistic estimates."
    out = generate_briefing(svc, post=lambda h, b: {"content": [{"type": "text", "text": good}]})
    assert out["source"] == "llm" and out["text"] == good


def test_hallucinated_number_is_rejected(svc):
    bad = "Exactly 98765 buildings have breached."
    out = generate_briefing(svc, post=lambda h, b: {"content": [{"type": "text", "text": bad}]})
    assert out["source"] == "template" and out.get("rejected_llm_output")


def test_network_error_falls_back(svc):
    def boom(h, b):
        raise TimeoutError()
    out = generate_briefing(svc, post=boom)
    assert out["source"] == "template" and out["error"] == "TimeoutError"


def test_request_carries_only_pseudonymised_facts(svc):
    seen = {}
    def spy(h, b):
        seen["body"] = b
        return {"content": [{"type": "text", "text": "ok"}]}
    generate_briefing(svc, post=spy)
    assert "B-0" not in seen["body"]["messages"][0]["content"] and "ONLY" in seen["body"]["system"]
