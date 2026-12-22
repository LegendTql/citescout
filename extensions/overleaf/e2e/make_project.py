"""Build the end-to-end test project: three papers in three folders, long files, several .bib files."""
import zipfile, pathlib, textwrap

FILL = [
    "The design separates the control path from the data path so that each can evolve on its own schedule.",
    "We measure throughput and tail latency under a mix of read-heavy and write-heavy workloads.",
    "Each experiment is repeated five times and we report the median together with the spread.",
    "The implementation consists of roughly twelve thousand lines of code, most of it in the storage layer.",
]

def filler(n: int, tag: str) -> str:
    return "\n\n".join(f"{FILL[i % len(FILL)]} (filler {tag}-{i})" for i in range(n))

def bib(prefix: str, n: int) -> str:
    out = []
    for i in range(n):
        out.append(textwrap.dedent(f"""\
            @inproceedings{{{prefix}{i:03d},
              author = {{Author, A. and Writer, B.}},
              title = {{An Existing Entry Number {i} of the {prefix} bibliography}},
              booktitle = {{Proceedings of a Conference}},
              year = {{20{10 + i % 15}}}
            }}"""))
    return "\n\n".join(out) + "\n"

PAPERS = {
    "ATC26": ("SpecOS: Tailoring Kernel Configurations", "SpecOS.tex"),
    "HPCA26": ("Cache Access Paths for Fast Network IO", "main.tex"),
    "Ppopp26": ("Work Stealing Runtimes Revisited", "main.tex"),
}

def paper(folder: str, title: str, main: str) -> dict[str, str]:
    f: dict[str, str] = {}
    f[f"{folder}/{main}"] = textwrap.dedent(f"""\
        \\documentclass{{article}}
        \\title{{{title}}}
        \\begin{{document}}
        \\maketitle
        \\begin{{abstract}}
        This is the abstract of the {folder} paper and it carries no citations at all.
        \\end{{abstract}}
        \\input{{sections/01_introduction}}
        \\input{{sections/02_background}}
        \\input{{sections/10_related}}
        \\bibliographystyle{{plain}}
        \\bibliography{{refs,software}}
        \\end{{document}}
        """)
    f[f"{folder}/sections/01_introduction.tex"] = "\\section{Introduction}\n\n" + "\n\n".join([
        f"Paxos is the classic protocol for consensus in asynchronous systems, and the {folder} paper builds on it.",
        filler(6, folder + "-intro-a"),
        "Many production key-value stores are built on log-structured merge trees, for example RocksDB and LevelDB.",
        filler(6, folder + "-intro-b"),
    ]) + "\n"
    f[f"{folder}/sections/02_background.tex"] = "\\section{Background}\n\n" + "\n\n".join([
        filler(60, folder + "-bg-top"),
        "Raft was designed to be easier to understand than earlier consensus protocols.",
        filler(60, folder + "-bg-mid"),
        "MapReduce popularised a simple programming model for large clusters of commodity machines.",
        filler(60, folder + "-bg-end"),
    ]) + "\n"
    f[f"{folder}/sections/10_related.tex"] = "\\section{Related Work}\n\n" + "\n\n".join([
        "The Google File System stores large files across many commodity machines~\\cite{" + folder.lower() + "005}.",
        filler(4, folder + "-rel"),
        "Dynamo is a highly available key-value store that favours availability over strict consistency.",
        filler(4, folder + "-rel2"),
    ]) + "\n"
    f[f"{folder}/refs.bib"] = bib(folder.lower(), 120)
    f[f"{folder}/software.bib"] = bib(folder.lower() + "sw", 3)
    return f

files: dict[str, str] = {}
for folder, (title, main) in PAPERS.items():
    files.update(paper(folder, title, main))
out = pathlib.Path(__file__).parent / "fixtures" / "citescout-e2e.zip"
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for path, text in sorted(files.items()):
        z.writestr(path, text)
print(out, len(files), "files,", sum(len(t) for t in files.values()) // 1024, "KB of text")
