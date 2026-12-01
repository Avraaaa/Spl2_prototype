# Smart-feature quality: current baseline and what to improve

Measured on 790 synthetic requests (`compare_features`, baseline `.agent_runs/compare-790-p7t15.json`).
All requests are synthetic, so real-world numbers will likely be lower.

## 1. Duplicate detection (E-01 to E-04, E-10)

- **Hit@5**: the real duplicate appears in the top 5 results.
- **MRR@5**: how high the real duplicate ranks (1.0 means it is always first).
- **nDCG@5**: ranking quality with graded relevance.
- **FP@5**: how often a look-alike that is *not* a duplicate gets into the top 5. Lower is better.

| Method | Hit@5 | MRR@5 | nDCG@5 | FP@5 |
|---|---:|---:|---:|---:|
| Keyword only | 73.8% ±3.1 | 0.617 | 0.404 | 38.0% |
| AI meaning (dense) | 91.7% ±1.9 | 0.818 | 0.696 | 31.3% |
| Hybrid (old rank fusion) | 87.7% ±2.3 | 0.742 | 0.542 | 35.1% |

### Hit@5 by language variant (E-02, bilingual)

| Variant | n | Keyword | AI | Hybrid |
|---|---:|---:|---:|---:|
| English | 168 | 84.5% | 99.4% | 97.0% |
| Typo | 152 | 86.2% | 97.4% | 97.4% |
| Code-switched | 157 | 84.7% | 98.7% | 97.5% |
| Bangla (Bengali script) | 156 | 34.0% | 91.7% | 66.0% |
| Banglish (Bangla in Latin letters) | 157 | 79.0% | 70.7% | 80.3% |

### New score fusion (P9-T1): alpha sweep, 2026-12-01

`compare_features --fusion-alphas 0.5…1.0` on the same 790 requests (`.agent_runs/compare-790-fusion.json`).
Requests are split by a hash of the request key into a **tune half (397)** and a **holdout half (393)**. A weight is picked
on the tune half by MRR@5 and then checked on the holdout half. Alpha is the AI weight: 1.0 means AI only, 0.0 keyword only.
Each weight is swept while the other stays at its current default (normal text 0.95, Bangla script 0.85).

**Full run at the current defaults (0.95 / 0.85):**

| Method | Hit@5 | MRR@5 | nDCG@5 | FP@5 |
|---|---:|---:|---:|---:|
| Keyword only | 73.8% | 0.613 | 0.404 | 38.1% |
| AI meaning (dense) | **91.8%** | **0.816** | **0.697** | **32.0%** |
| Hybrid, new score fusion | 83.4% | 0.710 | 0.547 | 36.8% |

| Variant | Keyword | AI | New hybrid |
|---|---:|---:|---:|
| English | 83.9% | 99.4% | 95.8% |
| Typo | 86.2% | 98.0% | 96.1% |
| Code-switched | 85.4% | 98.7% | 96.2% |
| Bangla (Bengali script) | 34.0% | 91.7% | **46.8%** |
| Banglish | 79.0% | 70.7% | 81.5% |

**Sweep, normal-text weight (Bangla held at 0.85):**

| Alpha | Tune Hit@5 | Tune MRR@5 | Holdout Hit@5 | Holdout MRR@5 | Holdout FP@5 |
|---:|---:|---:|---:|---:|---:|
| 0.5 | 76.1% | 0.626 | 79.1% | 0.649 | 36.6% |
| 0.7 | 78.1% | 0.637 | 79.9% | 0.661 | 35.9% |
| 0.8 | 78.6% | 0.654 | 81.7% | 0.668 | 35.1% |
| 0.9 | 81.4% | 0.676 | 83.0% | 0.692 | 36.6% |
| 0.95 | 82.1% | 0.699 | 84.7% | 0.720 | 37.9% |
| **1.0 (picked)** | 82.1% | **0.721** | 84.2% | 0.725 | 36.1% |

**Sweep, Bangla-script weight (normal text held at 0.95):**

| Alpha | Tune Hit@5 | Tune MRR@5 | Holdout Hit@5 | Holdout MRR@5 | Holdout FP@5 |
|---:|---:|---:|---:|---:|---:|
| 0.5 | 80.6% | 0.690 | 81.9% | 0.706 | 38.4% |
| 0.8 | 81.6% | 0.697 | 84.7% | 0.718 | 37.9% |
| 0.85 (current) | 82.1% | 0.699 | 84.7% | 0.720 | 37.9% |
| 0.9 | 84.1% | 0.711 | 85.8% | 0.726 | 38.2% |
| 0.95 | 86.4% | 0.730 | 88.8% | 0.749 | 38.2% |
| **1.0 (picked)** | **90.9%** | **0.802** | **93.1%** | **0.804** | 36.4% |

**Result: hybrid does not beat AI-only.**
- On the tune half, the best weight is **1.0 for both** normal text and Bangla script. At 1.0 the keyword score gets no weight, so
  "hybrid" becomes AI-only ranking. Every weight below 1.0 lowered MRR, so adding keyword evidence never helped
  on balance.
- The new fusion at today's defaults (0.95 / 0.85) is **worse than both AI-only and the old rank fusion**: 83.4% Hit@5 against 91.8% and 87.7%.
  The damage is concentrated in Bangla script (46.8%), where even 15% keyword weight pulls in wrong matches.
- The best mixed setting measured was normal text 0.95 with Bangla 1.0: 93.1% Hit@5 and MRR 0.804 on holdout. That is not proof
  it beats AI-only, because the run reports AI-only only over all 790 requests (91.8%, MRR 0.816), not per half. Its MRR is
  already slightly lower.
- **Recommendation:** set `SEARCH_FUSION_ALPHA=1.0` and `SEARCH_FUSION_ALPHA_BANGLA=1.0`, which means AI-only ranking with
  keyword search kept only as the offline fallback when ML is down. Keyword search still wins on Banglish (79-82% vs 70.7%), but a global
  weight cannot capture that, because it hurts every other variant. Better options: a Banglish-specific weight (detect Latin-script
  Bangla), transliterating Banglish before embedding, or a cross-encoder reranker over the AI top 10-20, which also targets the
  32% false-alarm rate.
- Caveat: the sweep varies one weight at a time, not both together. A joint grid and an AI-only per-half figure in `compare_features`
  would make the holdout comparison exact.

## 2. Sensitive-data masking (E-11, E-12, E-15)

236 planted sensitive values. Values come from the measured run (`.agent_runs/compare-790-fusion.md`, same as the P7-T15 baseline).

| Type | Caught | Missed | Precision | Recall |
|---|---:|---:|---:|---:|
| OTP | 53 | 0 | 1.00 | 1.00 |
| Card number | 39 | 0 | 1.00 | 1.00 |
| Account number | 39 | 26 | 1.00 | 0.60 |
| NID | 26 | 0 | 1.00 | 1.00 |
| Email | 13 | 0 | 1.00 | 1.00 |
| Phone | 40 | 0 | 1.00 | 1.00 |
| **Total** | **210** | **26** | **1.00** | **0.89** |

There were no false alarms: no masked text was wrong, and none of the must-not-mask values (Txn IDs, SR-xxxx, E-xxxx) was touched.

## Summary

- **AI search wins overall** (91.7% Hit@5, MRR 0.82). Its weak spot is **Banglish (70.7%)**, where keyword search does better (79.0%).
- **Keyword search almost fails on Bengali script (34%)**, which drags the old hybrid down to 66% on Bangla. So the old hybrid helped Banglish but hurt Bangla. P9-T1 therefore added a separate fusion weight for Bangla script. The sweep (2026-12-01, above) shows that **hybrid does not beat AI-only**. The best weights are 1.0 / 1.0, which is AI-only, and the new fusion at today's defaults drops to 83.4% (Bangla 46.8%). Recommendation: run AI-only (`SEARCH_FUSION_ALPHA=1.0`, `SEARCH_FUSION_ALPHA_BANGLA=1.0`) and fix Banglish separately.
- **False alarms (E-04) are the biggest quality gap.** 31% of look-alike requests reach the top 5. Staff still confirm every match and nothing merges automatically, but this needs work. The candidate fix is a cross-encoder reranker on the top 10-20 results.
- **Tenant isolation (E-10):** 0 cross-bank results across all 790 queries.
- **Masking** is precise (no false masks). Its only gap is **account numbers (60% recall)**, mostly Bangla-format account numbers and account numbers placed next to an NID.
- **Other features** (same run): label suggestions have 97.2% top-1 accuracy at 97.2% coverage. Emerging-topic clustering covers 79% of unlabelled requests, but purity is only 7.3%, which is the weakest feature. The planned fix is UMAP before HDBSCAN.

### Cross-encoder reranker (P9-T2), 2026-12-01

`compare_features --rerank` on the same 790 requests (`.agent_runs/compare-790-rerank.json`), reranking the top 20 with
`mmarco-mMiniLMv2-L12-H384-v1`. The final score is beta × reranker + (1 − beta) × the first-stage score.

| Method | Hit@5 | MRR@5 | nDCG@5 | FP@5 |
|---|---:|---:|---:|---:|
| AI meaning (dense), no reranker, all 790 | 91.8% | 0.814 | 0.697 | 31.3% |
| Dense + reranker, beta 0.3, tune half | 95.2% | 0.864 | 0.754 | 28.5% |
| Dense + reranker, beta 0.3, holdout half | 94.7% | 0.851 | 0.760 | 33.8% |

The reranker improves recall and ranking on the holdout half (+3 points Hit@5, +0.04 MRR, +0.06 nDCG). It does **not**
reliably cut look-alike false positives: FP@5 is 28.5% on the tune half but 33.8% on the holdout half, against 31.3% before.
Reranking hybrid instead of dense scores lower. Next step for false positives: a reranker fine-tuned on the hard negatives
(Kaggle/Colab GPU), or a minimum-relevance cut-off on the reranker score.
