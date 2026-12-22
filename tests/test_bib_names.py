from citescout.bib_names import complete_preprint_authors, surnames_only
from citescout.models import Paper

BIB = """@misc{touvron2023llama,
  author = {Touvron and Lavril and Izacard},
  title = {{LLaMA: Open and Efficient Foundation Language Models}},
  year = {2023},
  howpublished = {arXiv preprint arXiv:2302.13971},
  eprint = {2302.13971},
  archivePrefix = {arXiv}
}

@inproceedings{lee2021x,
  author = {Ann Lee},
  title = {{X}},
  year = {2021}
}

@misc{old2020y,
  author = {Smith and Jones},
  title = {{Y}},
  eprint = {2001.00001}
}
"""


def test_surnames_only():
    assert surnames_only("Touvron and Lavril")
    assert not surnames_only("Hugo Touvron and Thibaut Lavril")
    assert not surnames_only("")


async def test_preprint_entries_get_full_names_and_failures_leave_them_as_they_were():
    asked: list[str] = []

    async def by_id(eprint: str):
        asked.append(eprint)
        if eprint == "2302.13971":
            return Paper(
                title="LLaMA",
                authors=["Hugo Touvron", "Thibaut Lavril", "Gautier Izacard"],
            )
        raise TimeoutError("slow")

    out, n = await complete_preprint_authors(
        BIB, {"touvron2023llama", "old2020y", "lee2021x"}, by_id
    )
    assert n == 1 and sorted(asked) == ["2001.00001", "2302.13971"]
    assert "author = {Hugo Touvron and Thibaut Lavril and Gautier Izacard}," in out
    assert "author = {Smith and Jones}," in out  # the lookup failed: unchanged
    assert "author = {Ann Lee}," in out  # not a preprint: never asked
    # only keys written in this run are completed
    out2, n2 = await complete_preprint_authors(BIB, {"lee2021x"}, by_id)
    assert (out2, n2) == (BIB, 0)
