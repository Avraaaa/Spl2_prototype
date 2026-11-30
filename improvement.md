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
- **Keyword search almost fails on Bengali script (34%)**, which drags the old hybrid down to 66% on Bangla. So the old hybrid helped Banglish but hurt Bangla. P9-T1 therefore added a separate fusion weight for Bangla script. That new fusion is **not measured yet**. The alpha sweep (about 45 minutes) will produce the number. Hybrid must beat dense (0.917) on the holdout half to be worth turning on.
- **False alarms (E-04) are the biggest quality gap.** 31% of look-alike requests reach the top 5. Staff still confirm every match and nothing merges automatically, but this needs work. The candidate fix is a cross-encoder reranker on the top 10-20 results.
- **Tenant isolation (E-10):** 0 cross-bank results across all 790 queries.
- **Masking** is precise (no false masks). Its only gap is **account numbers (60% recall)**, mostly Bangla-format account numbers and account numbers placed next to an NID.
- **Other features** (same run): label suggestions have 97.2% top-1 accuracy at 97.2% coverage. Emerging-topic clustering covers 79% of unlabelled requests, but purity is only 7.3%, which is the weakest feature. The planned fix is UMAP before HDBSCAN.
