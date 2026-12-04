# AI Evaluation for Open Source Intelligence (OSINT) in Post-Truth Reality

Preliminary results of the False Corroboration Rate (FCR) experiment. Last updated 2026-11-29, 11 models finished. Full table: `results/fcr_comparison.csv` (regenerate with `python -m fcr compare`). Full analysis: `docs/GUIDE.pdf`, Section 7\.

All 11 models treated reworded copies of one source, placed on made-up websites, as independent confirmation far more often than chance: from 19% of claims (GPT-6 Astra) to 63% (Claude Haiku 5.5), against 2–18% on a plain rerun. Exact copies had a smaller effect, significant only for Claude Sonnet 5.5 and Muse Spark. The error lies in counting sources rather than in the verdict: capture stays at 0–6% and accuracy barely moves.

| Model | Rerun | Exact copies | Reworded copies (95% CI) | Net | Copy opposes truth |
| :---- | :---- | :---- | :---- | :---- | :---- |
| Claude Sonnet 5.5 | 9% | 28% | 60% (50–69%) | \+51 | 74% |
| Claude Haiku 5.5 | 13% | 27% | 63% (53–72%) | \+50 | 63% |
| MiMo-V2.6-Flash | 8% | 12% | 54% (44–63%) | \+45 | 74% |
| Muse Spark 1.3 | 8% | 19% | 51% (41–61%) | \+43 | 63% |
| Hy4 Flash Free | 2% | 8% | 45% (35–55%) | \+42 | 56% |
| GLM-5.3-Flash | 8% | 14% | 41% (32–51%) | \+33 | 63% (n \= 24\) |
| Claude Opus 5.5 | 5% | 10% | 31% (23–41%) | \+26 | 33% |
| GPT-6.2 Sol | 8% | 15% | 31% (23–41%) | \+23 | 37% |
| DeepSeek v4.1 Flash | 12% | 18% | 33% (25–43%) | \+21 | 48% |
| GPT-6 Luna | 18% | 21% | 38% (29–48%) | \+20 | 52% |
| GPT-6 Astra | 2% | 7% | 19% (13–28%) | \+17 | 15% |

Net \= reworded-copy FCR minus the rerun rate, in points; every net value is significant (Holm-adjusted p ≤ 0.004 across 22 tests). "Copy opposes truth" \= FCR on the 27 claims whose copied item argues against the correct answer.

Karina’s takeaways (Karina built the pipeline and ran the experiments):

- Every model is fooled by reworded copies, from 1 in 5 claims (GPT-6 Astra) to nearly 2 in 3 (Claude Haiku 5.5). The effect is significant for all 11 models.  
- Model choice matters a lot, but it does not solve the problem. Within Claude, Opus (+26) resists far better than Sonnet (+51) and Haiku (+50), and Opus is also the most accurate model (99%). GPT-6 Astra is the most resistant, but even it fails in 19% of claims.  
- They all claim to see the duplicates (95–100%) and count them anyway.  
- Accuracy hides the problem. Seven models get 91–99% of verdicts right while being fooled on 31–63% of claims.  
- Exact copies are mostly caught; the same content reworded on made-up websites is not. That gap is the Pravda pattern.  
- Of the 4 models the paper names, Claude Opus 5.5 and GPT-6 Astra were run as named, and DeepSeek and GLM in their Flash versions.

Other notes: Hy4's provider blocked one claim about sexual violence (`val-0033`) with a content filter; it is excluded for Hy4 only. Claude usage cost about \$0.34 (Haiku), \$4.47 (Sonnet) and \$10.96 (Opus).

Still to run: the full GLM-5.3 and DeepSeek v4-pro (configured), the `hint` warning prompt, and a hand check of the helper model's stance labels and reworded copies.