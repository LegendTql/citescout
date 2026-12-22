import asyncio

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


TEAMS = """@misc{team2024gemma,
  author = {{Gemma Team} and Mesnard and Hardin},
  title = {{Gemma: Open Models Based on Gemini Research and Technology}},
  year = {2024},
  eprint = {2403.08295},
  archivePrefix = {arXiv}
}

@misc{qwen2024qwen2,
  author = {Qwen and : and Yang and Yang},
  title = {{Qwen2.5 Technical Report}},
  year = {2024},
  eprint = {2412.15115},
  archivePrefix = {arXiv}
}
"""


def test_a_team_or_a_stray_mark_does_not_hide_surnames_only():
    assert surnames_only("{Gemma Team} and Mesnard and Hardin")
    assert surnames_only("Qwen and : and Yang and Yang")
    assert not surnames_only("{Gemma Team} and Thomas Mesnard")
    assert not surnames_only("{Gemma Team}")  # no person at all


def test_clean_authors_drops_marks_and_a_list_label_only():
    from citescout.bib_names import clean_authors

    assert clean_authors(["Qwen", ":", "An Yang", "Baosong Yang"]) == [
        "An Yang",
        "Baosong Yang",
    ]
    assert clean_authors(["Qwen:", "An Yang"]) == ["An Yang"]
    assert clean_authors(["Gemma Team", "Thomas Mesnard"]) == [
        "Gemma Team",
        "Thomas Mesnard",
    ]
    # two people with one surname both stay; a lone name before a final mark too
    assert clean_authors(["A Yang", "B Yang", " ", "-"]) == ["A Yang", "B Yang"]
    assert clean_authors(["Ann Lee", ":"]) == ["Ann Lee"]


async def test_team_and_labelled_preprints_get_clean_full_names():
    full = {
        "2403.08295": ["Gemma Team", "Thomas Mesnard", "Cassidy Hardin"],
        "2412.15115": ["Qwen", ":", "An Yang", "Baosong Yang"],
    }

    async def by_id(eprint):
        return Paper(title="x", authors=full[eprint])

    out, n = await complete_preprint_authors(
        TEAMS, {"team2024gemma", "qwen2024qwen2"}, by_id
    )
    assert n == 2
    assert "author = {{Gemma Team} and Thomas Mesnard and Cassidy Hardin}," in out
    assert "author = {An Yang and Baosong Yang}," in out


async def test_lookups_run_one_after_the_other():
    # sent together, the requests queue for arXiv's 3 s spacing inside the HTTP
    # client, whose time budget per request includes that wait: the last ones of
    # thirteen timed out (Mistral 7B and LLaMA kept bare surnames)
    keys = [f"k{i}" for i in range(13)]
    bib = "\n".join(
        f"@misc{{{k},\n  author = {{Smith and Jones}},\n  eprint = {{2001.{i:05d}}}\n}}\n"
        for i, k in enumerate(keys)
    )
    running = peak = 0

    async def by_id(eprint):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0)
        running -= 1
        return Paper(title="x", authors=["Ann Smith", "Bob Jones"])

    out, n = await complete_preprint_authors(bib, set(keys), by_id)
    assert peak == 1 and n == 13
    assert out.count("author = {Ann Smith and Bob Jones},") == 13
