def test_the_systems_components_are_its_own_and_compared_systems_are_not():
    from citescout.pipeline.context import _own_names

    tex = (
        "\\documentclass{article}\n"
        "\\newcommand{\\system}{\\textsf{TensorDex}\\xspace}\n"
        "\\newcommand{\\tensorsketch}{\\textsf{TensorSketch}\\xspace}\n"
        "\\newcommand{\\tensorpred}{\\textsf{TensorPred}\\xspace}\n"
        "\\newcommand{\\zipnn}{\\textsf{ZipNN}\\xspace}\n"
        "\\newcommand{\\zipllm}{\\textsf{ZipLLM}\\xspace}\n"
        "\\newcommand{\\fm}{\\textsf{FM-Delta}\\xspace}\n"
        "\\title{\\system: A Compact Storage System}\n"
        "\\begin{document}\\maketitle Text.\\end{document}"
    )
    names = [n for n in _own_names(tex) if not n.startswith("\\")]
    assert names == ["TensorDex", "TensorSketch", "TensorPred"]
    # without an own system name nothing is guessed from other macros
    plain = tex.replace("\\system", "\\tdx").replace("\\title{\\tdx: A", "\\title{A")
    assert _own_names(plain) == []


def test_a_component_listed_with_an_own_one_is_the_papers_own():
    # "a planner ({\\pred} and {\\split})": the paper names its parts together;
    # a compared system named elsewhere stays citable
    from citescout.pipeline.context import _own_names

    tex = (
        "\\documentclass{article}\n"
        "\\newcommand{\\system}{\\textsf{GroveDB}\\xspace}\n"
        "\\newcommand{\\grovepred}{\\textsf{GrovePred}\\xspace}\n"
        "\\newcommand{\\flexcut}{\\textsf{FlexCut}\\xspace}\n"
        "\\newcommand{\\rival}{\\textsf{RivalKV}\\xspace}\n"
        "\\title{\\system: Planning Storage}\n"
        "\\begin{document}\\maketitle A planner ({\\grovepred} and {\\flexcut}) "
        "beats \\rival and \\system.\\end{document}"
    )
    names = [n for n in _own_names(tex) if not n.startswith("\\")]
    assert names == ["GroveDB", "GrovePred", "FlexCut"]
