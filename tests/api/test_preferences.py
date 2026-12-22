from citescout.api.schema import FindRequest, ScanRequest
from citescout.api.service import with_preferences
from citescout.config import Settings


def test_with_preferences_switches_only_when_asked():
    s = Settings()
    assert with_preferences(s, None) is s
    on = with_preferences(s, True)
    assert on.preferences.enabled and not s.preferences.enabled
    assert with_preferences(s, False).preferences.enabled is False


def test_a_preset_or_an_order_turns_the_preference_on():
    s = Settings()
    p = with_preferences(s, None, "recent_top").preferences
    assert p.enabled and p.preset == "recent_top"
    p = with_preferences(s, None, None, ["recent", "ccf_a"]).preferences
    assert p.enabled and p.preset == "custom" and p.order == ["recent", "ccf_a"]
    assert with_preferences(s, False, "classic").preferences.enabled is False


def test_requests_accept_the_preference_fields():
    r = FindRequest(
        sentence="x", preference_preset="classic", preference_order=["cited"]
    )
    assert r.preference_preset == "classic" and r.preference_order == ["cited"]
    assert ScanRequest(project_id="p").preference_preset is None


async def test_find_publishes_an_early_result_with_the_final_request_id(monkeypatch):
    from citescout.api import service
    from citescout.api.schema import FindRequest
    from citescout.pipeline.slot_run import SentenceSlots
    from citescout.slot_models import CiteSlot, SlotResult

    def sr(refining):
        slot = CiteSlot(
            id="s1",
            anchor_text="Raft",
            span=(0, 4),
            attaches_to="class",
            role="use",
            form="examples",
        )
        return SlotResult(slot=slot, status="found", refining=refining)

    async def fake_find_slots(text, deps, settings, *, on_partial=None, **kw):
        if on_partial:
            on_partial([SentenceSlots(sentence=text, offset=0, slots=[sr(True)])])
        return [SentenceSlots(sentence=text, offset=0, slots=[sr(False)])]

    monkeypatch.setattr(service, "find_slots", fake_find_slots)
    monkeypatch.setattr(service, "require_index", lambda *a: None)
    early = []
    final = await service.run_find(
        FindRequest(sentence="Raft is used.", mode="slots"),
        object(),
        Settings(),
        on_partial=early.append,
    )
    assert len(early) == 1 and early[0].slots[0].refining is True
    assert final.slots[0].refining is False
    assert early[0].request_id == final.request_id
