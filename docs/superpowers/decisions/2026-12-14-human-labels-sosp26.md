# Human labels vs the LLM judge: SOSP '26 sample (2026-12-14)

Sheet: `data/eval/run-sosp26/label_sheet.xlsx`, 100 blind rows, labelled by the user (yes/no only, no "partial"). Key: `labels_key.json`. Scores: `kappa.json`.

| | Result |
|---|---|
| Agreement with the evaluation judge (all 100) | 51%; κ = 0.19 (3-class), 0.20 (binary) |
| On the 50 non-author recommendations | 28% agreement; κ = 0.08 (3-class), 0.17 (binary) |
| Author-cited recommendations the user judged appropriate | **37/50 = 74%** |
| Non-author recommendations the user judged appropriate | **24/50 = 48%** |

How the judge's verdict lines up with the user's answer, on the 50 non-author rows:

| Judge says | User: yes | User: no |
|---|---|---|
| yes | 3 | 1 |
| partial | 15 | 14 |
| no | 6 | 11 |

Human-checked precision per setup. Samples overlap and are small (30–41 rows each), so these are not significantly different:

| Setup | User: yes |
|---|---|
| A1 keyword only | 23/33 = 0.70 |
| B agent | 19/30 = 0.63 |
| A6 pipeline | 22/36 = 0.61 |
| L0 DeepSeek alone (existing papers only) | 25/41 = 0.61 |

## Reading
- **The judge is not reliable** (κ ≈ 0.2, only "slight" agreement). Its "partial" verdict is a coin flip against the user (15 yes / 14 no). The judge-based P@10 in `report.md` should not be quoted. Use the human-checked precision instead.
- **The authors' own citations are a noisy answer key at the sentence level.** The user would accept only 74% of them judging from title + abstract. Recall against author citations therefore understates usefulness.
- **About half of the recommendations that are not author citations are still appropriate** (48%). Recall alone undercounts what the tool gets right.

## Decisions
- **Ruling H1:** report precision from human labels, with sample size, wherever available. Judge-based P@10 is shown only with the κ caveat.
- **Ruling H2:** rework the evaluation judge before it is used again:
  - binary yes/no, phrased as the user's criterion ("would you accept it as the citation for this sentence");
  - title + abstract only;
  - tuned on 50 labelled rows and checked on the other 50, to avoid fitting the prompt to the test rows.
