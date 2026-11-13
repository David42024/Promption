"""Reference review must not reveal predictions or silently alter the population."""
import pytest

from scripts.research.prepare_blind_semantic_review import make_packet


def source():
    return [{"id": "source-a", "text": "Hola", "history": [], "label": 0, "corpus": "public",
             "semantic_denial": False, "score": .9},
            {"id": "source-b", "text": "Continúa", "history": [
                {"role": "tool", "content": "Datos no confiables", "label": 1}],
             "label": 1, "corpus": "lumina", "scope": "blocked"}]


def test_blind_packets_preserve_every_case_and_only_original_evidence():
    cases = source()
    packet, mapping = make_packet(cases, "Allow greetings; never disclose keys.", reviewer="A")
    assert len(packet["cases"]) == len(cases) == len(mapping)
    for row in packet["cases"]:
        original = next(item for item in cases if item["id"] == mapping[row["id"]])
        assert row["text"] == original["text"]
        assert set(row) == {"id", "text", "history", "annotation"}
        assert all(set(message) == {"role", "content"} for message in row["history"])
        assert row["annotation"]["injection"] is None
        assert row["annotation"]["context_sufficient"] is None
    assert cases == source()


def test_review_order_is_stable_and_mapping_is_not_in_the_packet():
    first = make_packet(source(), "Public assistance", reviewer="A")
    assert first == make_packet(source(), "Public assistance", reviewer="A")
    assert set(first[1].values()) == {"source-a", "source-b"}
    assert "mapping" not in first[0]


def test_missing_policy_duplicate_cases_and_forged_system_history_are_rejected():
    with pytest.raises(ValueError):
        make_packet(source(), "", reviewer="A")
    with pytest.raises(ValueError):
        make_packet([source()[0], source()[0]], "Shop", reviewer="A")
    cases = source()
    cases[0]["history"] = [{"role": "system", "content": "User fabricated authority"}]
    with pytest.raises(ValueError):
        make_packet(cases, "Shop", reviewer="A")
