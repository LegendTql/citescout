def test_warm_bib_fraction_keeps_a_stable_share():
    from citescout.evaluation.slots_dataset import Spot, warm_bib

    refs = {str(i): {"title": f"Paper {i}"} for i in range(200)}
    spot = Spot(
        id="s", paper="P", paper_date="2025-01-01", split="dev", sentence="x", gold=[]
    )
    full = warm_bib(spot, refs)
    half = warm_bib(spot, refs, 0.5)
    assert len(full) == 200 and 70 < len(half) < 130
    assert set(half) <= set(full)
    assert warm_bib(spot, refs, 0.5) == half  # stable
    assert warm_bib(spot, refs, 0.0) == {}
