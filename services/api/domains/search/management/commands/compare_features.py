"""Compare live, tenant-scoped suggestions with the synthetic ground-truth manifest."""

import hashlib
import json
import math
import os
import re
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from domains.issues.models import Issue
from domains.issues.services import mask_sensitive
from domains.search.banglish import normalize_banglish
from domains.search.embeddings import MODEL_ID, embedding_input, passage_text, query_text
from domains.search.evaluation import (
    label_metrics,
    ndcg_at_k,
    reciprocal_rank,
    topic_cluster_purity,
)
from domains.search.fusion import (
    alpha_for,
    bangla_ratio,
    combine_rerank_score,
    fuse,
    normalise_dense,
    normalise_lexical,
)
from domains.search.models import IssueLabelSelection, Label
from domains.search.progress import ProgressReporter
from domains.search.services import cluster_recent_unidentified, label_suggestions

TOKEN = re.compile(r"[\w\u0980-\u09ff]+", re.UNICODE)
SENSITIVE = {
    "otp": "[OTP REDACTED]",
    "email": "[EMAIL]",
    "card": "[CARD REDACTED]",
    "account": "[ACCOUNT_NUMBER]",
    "nid": "[NID]",
    "phone": "[PHONE_NUMBER]",
}


def _load_embedder(path):
    """Load the optional local sentence model without requiring a download."""
    if not path:
        return None
    checkpoint = Path(path)
    if not (checkpoint / "config.json").exists() and (checkpoint / MODEL_ID).is_dir():
        checkpoint = checkpoint / MODEL_ID
    if not checkpoint.is_dir():
        return None
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(str(checkpoint.resolve()), local_files_only=True)


class Command(BaseCommand):
    help = "Compare duplicate, label, topic and masking features on tagged live synthetic requests."

    def add_arguments(self, parser):
        parser.add_argument("--manifest", default="seed/p7t9_synthetic_manifest.json")
        parser.add_argument("--output", default="seed/p7t9_feature_comparison.json")
        parser.add_argument("--embedder-path", default=os.getenv("ML_MODELS_DIR"))
        parser.add_argument("--progress-every", type=int, default=25)
        parser.add_argument("--log-file")
        parser.add_argument("--fusion-alphas")
        parser.add_argument("--rerank", action="store_true")
        parser.add_argument("--rerank-betas", default="0.3,0.5,0.7,1.0")

    def handle(self, *args, **options):
        root = Path.cwd()
        manifest_path = Path(options["manifest"])
        if not manifest_path.is_absolute():
            manifest_path = root / manifest_path
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise CommandError(f"Cannot read synthetic manifest: {exc}") from exc
        if manifest.get("synthetic_only") is not True or not manifest.get("records"):
            raise CommandError("Manifest is not a P7-T9 synthetic dataset manifest.")
        ids = [row["issue_id"] for row in manifest["records"]]
        issues = {
            issue.pk: issue
            for issue in Issue.objects.filter(pk__in=ids, is_synthetic=True).select_related(
                "organization", "product", "module"
            )
        }
        records = [row for row in manifest["records"] if row["issue_id"] in issues]
        if not records:
            raise CommandError("No tagged manifest requests exist in the live database.")
        embedder_path = options["embedder_path"] or (root / "models")
        embedder = self._load_embedder(embedder_path)
        reranker = self._load_reranker(embedder_path) if options["rerank"] else None
        if options["progress_every"] < 1:
            raise CommandError("--progress-every must be positive")
        result = self._compare(
            records,
            issues,
            embedder,
            options["progress_every"],
            options["log_file"],
            fusion_alphas=options["fusion_alphas"],
            reranker=reranker,
            rerank_betas=options["rerank_betas"] if options["rerank"] else None,
        )
        output = Path(options["output"])
        if not output.is_absolute():
            output = root / output
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        markdown = output.with_suffix(".md")
        markdown.write_text(self._summary(result), encoding="utf-8")
        self.stdout.write(f"Feature comparison written to {output} and {markdown}")

    @staticmethod
    def _load_embedder(path):
        return _load_embedder(path)

    @staticmethod
    def _load_reranker(path):
        checkpoint = Path(path or Path.cwd() / "models")
        if not checkpoint.is_absolute():
            checkpoint = Path.cwd() / checkpoint
        checkpoint = checkpoint / "mmarco-mMiniLMv2-L12-H384-v1"
        if not checkpoint.is_dir():
            return None
        try:
            import torch
            from sentence_transformers import CrossEncoder
        except ImportError:
            return None

        return CrossEncoder(
            str(checkpoint.resolve()),
            activation_fn=torch.nn.Sigmoid(),
            model_kwargs={"local_files_only": True},
        )

    @staticmethod
    def _encode_issue_vectors(records, issues, embedder):
        """Encode each manifest issue as a query and passage in one batch."""
        issue_ids = [record["issue_id"] for record in records]
        inputs = [
            encoded_text
            for issue_id in issue_ids
            for encoded_text in (
                embedding_input(
                    query_text(f"{issues[issue_id].title}\n{issues[issue_id].description}")
                ),
                embedding_input(
                    passage_text(f"{issues[issue_id].title}\n{issues[issue_id].description}")
                ),
            )
        ]
        encoded = embedder.encode(inputs, normalize_embeddings=True)
        vectors = encoded.tolist() if hasattr(encoded, "tolist") else encoded
        return {
            issue_id: (vectors[index * 2], vectors[index * 2 + 1])
            for index, issue_id in enumerate(issue_ids)
        }

    @classmethod
    def _compare(
        cls,
        records,
        issues,
        embedder,
        progress_every=25,
        log_file=None,
        fusion_alphas=None,
        reranker=None,
        rerank_betas=None,
    ):
        candidates_by_tenant = defaultdict(list)
        for issue in issues.values():
            candidates_by_tenant[issue.organization_id].append(issue)
        cutoff = timezone.now() - timedelta(days=365)
        rankings = {name: defaultdict(list) for name in ("lexical", "dense", "hybrid")}
        rankings_by_type = {name: defaultdict(list) for name in rankings}
        hard_negative_ranks = {name: [] for name in rankings}
        labels_report = []
        fusion_samples = []
        tenants = {}
        cross_bank_candidates = 0
        labels = list(Label.objects.filter(is_active=True).order_by("pk"))
        vectors_by_issue = (
            cls._encode_issue_vectors(records, issues, embedder) if embedder is not None else {}
        )
        progress = ProgressReporter(
            "ranking lexical and dense", len(records), progress_every, log_file
        )
        labels_progress = ProgressReporter("labels", len(records), progress_every, log_file)
        progress.start()
        labels_progress.start()
        for done, record in enumerate(records, start=1):
            query = issues[record["issue_id"]]
            candidates = [
                row
                for row in candidates_by_tenant[query.organization_id]
                if row.pk != query.pk and row.status != "DRAFT" and row.created_at >= cutoff
            ]
            cross_bank_candidates += sum(
                row.organization_id != query.organization_id for row in candidates
            )
            # Group ids are manifest-only; equality is resolved below from peer records.
            group_peers = {
                item["issue_id"]
                for item in records
                if item["tenant"] == record["tenant"]
                and item["group"] == record["group"]
                and not item.get("hard_negative", False)
            }
            relevant_ids = group_peers - {query.pk}
            ordered = sorted(candidates, key=lambda row: row.pk)
            grades = [2 if row.pk in relevant_ids else 0 for row in ordered]
            lexical_scores = [cls._overlap(query, row) for row in ordered]
            lexical_order = sorted(
                range(len(ordered)), key=lambda idx: (-lexical_scores[idx], ordered[idx].pk)
            )
            hard_negative_ids = {
                item["issue_id"]
                for item in records
                if item["tenant"] == record["tenant"] and item.get("hard_negative", False)
            }
            hard_negative_candidates = hard_negative_ids & {row.pk for row in ordered}
            if hard_negative_candidates:
                hard_negative_ranks["lexical"].append(
                    any(ordered[idx].pk in hard_negative_candidates for idx in lexical_order[:5])
                )
            rankings["lexical"][(record["tenant"], record["language"])].append(
                (grades, lexical_order)
            )
            request_type = record.get("request_type", query.request_type or "unknown")
            rankings_by_type["lexical"][request_type].append((grades, lexical_order))
            if embedder is not None and ordered:
                query_vector = vectors_by_issue[query.pk][0]
                dense_order = sorted(
                    range(len(ordered)),
                    key=lambda idx: (
                        -sum(
                            a * b
                            for a, b in zip(
                                query_vector,
                                vectors_by_issue[ordered[idx].pk][1],
                                strict=True,
                            )
                        ),
                        ordered[idx].pk,
                    ),
                )
                rankings["dense"][(record["tenant"], record["language"])].append(
                    (grades, dense_order)
                )
                rankings_by_type["dense"][request_type].append((grades, dense_order))
                if hard_negative_candidates:
                    hard_negative_ranks["dense"].append(
                        any(ordered[idx].pk in hard_negative_candidates for idx in dense_order[:5])
                    )
                lexical_by_index = dict(
                    zip(range(len(ordered)), normalise_lexical(lexical_scores), strict=True)
                )
                similarities = [
                    sum(
                        a * b
                        for a, b in zip(
                            vectors_by_issue[query.pk][0],
                            vectors_by_issue[row.pk][1],
                            strict=True,
                        )
                    )
                    for row in ordered
                ]
                dense_by_index = dict(
                    zip(range(len(ordered)), normalise_dense(similarities), strict=True)
                )
                query_text_value = f"{query.title} {query.description}"
                hybrid_scores = fuse(lexical_by_index, dense_by_index, alpha_for(query_text_value))
                hybrid_order = sorted(
                    range(len(ordered)), key=lambda idx: (-hybrid_scores[idx], ordered[idx].pk)
                )
                rankings["hybrid"][(record["tenant"], record["language"])].append(
                    (grades, hybrid_order)
                )
                rankings_by_type["hybrid"][request_type].append((grades, hybrid_order))
                if hard_negative_candidates:
                    hard_negative_ranks["hybrid"].append(
                        any(ordered[idx].pk in hard_negative_candidates for idx in hybrid_order[:5])
                    )
                fusion_samples.append(
                    {
                        "key": query.synthetic_key or str(query.pk),
                        "text": query_text_value,
                        "grades": grades,
                        "lexical": lexical_by_index,
                        "dense": dense_by_index,
                        "ids": list(range(len(ordered))),
                        "candidate_ids": [row.pk for row in ordered],
                        "hard_negative_ids": hard_negative_candidates,
                        "methods": {
                            "dense": dense_by_index,
                            "hybrid": hybrid_scores,
                        },
                        "query": mask_sensitive(f"{query.title} {query.description}"),
                        "candidates": [
                            mask_sensitive(f"{row.title} {row.description}") for row in ordered
                        ],
                    }
                )
            suggestions = label_suggestions(
                title=query.title,
                description=query.description,
                labels=labels,
                organization=query.organization,
            )
            prediction = suggestions[0] if suggestions else None
            selected = (
                IssueLabelSelection.objects.filter(issue=query).select_related("label").first()
            )
            thresholds = {label.name: label.confidence_threshold for label in labels}
            if record.get("expected_label"):
                labels_report.append(
                    {
                        "tenant": record["tenant"],
                        "request_type": request_type,
                        "expected": record["expected_label"],
                        "predicted": prediction["name"] if prediction else None,
                        "score": prediction["score"] if prediction else 0.0,
                        "threshold": (
                            thresholds.get(prediction["name"], 1.0) if prediction else 1.0
                        ),
                        "confirmed": selected.label.name if selected else None,
                    }
                )
            tenants[record["tenant"]] = query.organization
            progress.item(done)
            labels_progress.item(done)
        progress.finish()
        labels_progress.finish()
        ranking_result = {}
        for mode in ("lexical", "dense", "hybrid"):
            by_variant = {}
            variant_samples = defaultdict(list)
            all_rows = [item for samples in rankings[mode].values() for item in samples]
            for key, samples in rankings[mode].items():
                by_variant[f"{key[0]}:{key[1]}"] = cls._rank_metrics(samples)
                variant_samples[key[1]].extend(samples)
            if all_rows:
                ranking_result[mode] = cls._rank_metrics(all_rows)
            elif mode == "lexical" or embedder is not None:
                # An available embedder with no eligible candidates is still a
                # completed comparison; report zero samples instead of claiming
                # the model was unavailable.
                ranking_result[mode] = cls._rank_metrics([])
            else:
                ranking_result[mode] = {
                    "status": "SKIPPED",
                    "reason": "no local embedder available",
                }
            ranking_result[mode]["per_tenant_language"] = by_variant
            ranking_result[mode]["per_request_type"] = {
                request_type: cls._rank_metrics(samples)
                for request_type, samples in sorted(rankings_by_type[mode].items())
            }
            ranking_result[mode]["per_variant"] = {
                variant: cls._rank_metrics(samples)
                for variant, samples in sorted(variant_samples.items())
            }
            negative_samples = hard_negative_ranks[mode]
            ranking_result[mode]["hard_negatives"] = {
                "false_positive_rate@5": round(sum(negative_samples) / len(negative_samples), 4)
                if negative_samples
                else 0.0,
                "sample_count": len(negative_samples),
            }
            if mode in {"dense", "hybrid"} and embedder is None:
                ranking_result[mode] = {
                    "status": "SKIPPED",
                    "reason": "no local embedder available",
                    "per_tenant_language": {},
                    "per_variant": {},
                    "per_request_type": {
                        request_type: cls._rank_metrics(samples)
                        for request_type, samples in sorted(rankings_by_type[mode].items())
                    },
                    "hard_negatives": {
                        "false_positive_rate@5": 0.0,
                        "sample_count": len(hard_negative_ranks[mode]),
                    },
                }
        topic_ids = {
            str(record["issue_id"]): record.get("topic", record["group"]) for record in records
        }
        topic_clusters = []
        proposed_issue_ids = set()
        emerging_ids = {
            record["issue_id"] for record in records if record.get("emerging_topic_sample")
        }
        topic_by_tenant = {}
        progress = ProgressReporter("topics", len(tenants), progress_every, log_file)
        progress.start()
        for done, (tenant, organization) in enumerate(tenants.items(), start=1):
            proposals = cluster_recent_unidentified(
                Issue.objects.filter(organization=organization, is_synthetic=True)
            )
            clusters = [
                [str(issue_id) for issue_id in proposal["issue_ids"]] for proposal in proposals
            ]
            proposed_issue_ids.update(
                issue_id for proposal in proposals for issue_id in proposal["issue_ids"]
            )
            topic_clusters.extend(clusters)
            topic_by_tenant[tenant] = {
                "cluster_count": len(clusters),
                "purity": topic_cluster_purity(clusters, topic_ids),
            }
            progress.item(done)
        progress.finish()
        mask_totals = {"true_positive": 0, "false_positive": 0, "false_negative": 0}
        altered_lookalikes = []
        sensitive_types = ("otp", "card", "account", "nid", "email", "phone")
        mask_by_type = {
            category: {"true_positive": 0, "false_positive": 0, "false_negative": 0}
            for category in sensitive_types
        }
        progress = ProgressReporter("masking", len(records), progress_every, log_file)
        progress.start()
        for done, record in enumerate(records, start=1):
            issue = issues[record["issue_id"]]
            expected = set(record.get("mask_categories", []))
            detected = {
                category for category, marker in SENSITIVE.items() if marker in issue.description
            }
            altered = [
                token for token in record.get("must_not_mask", []) if token not in issue.description
            ]
            if altered:
                altered_lookalikes.append({"issue_id": issue.pk, "substrings": altered})
            mask_totals["true_positive"] += len(expected & detected)
            mask_totals["false_positive"] += len(detected - expected)
            mask_totals["false_negative"] += len(expected - detected)
            for category in sensitive_types:
                mask_by_type[category]["true_positive"] += int(
                    category in expected and category in detected
                )
                mask_by_type[category]["false_positive"] += int(
                    category not in expected and category in detected
                )
                mask_by_type[category]["false_negative"] += int(
                    category in expected and category not in detected
                )
            progress.item(done)
        progress.finish()
        tp, fp, fn = (
            mask_totals[key] for key in ("true_positive", "false_positive", "false_negative")
        )
        masking = {
            **mask_totals,
            "precision": round(tp / (tp + fp), 4) if tp + fp else 1.0,
            "recall": round(tp / (tp + fn), 4) if tp + fn else 1.0,
            "per_type": {
                category: {
                    **totals,
                    "precision": round(
                        totals["true_positive"]
                        / (totals["true_positive"] + totals["false_positive"]),
                        4,
                    )
                    if totals["true_positive"] + totals["false_positive"]
                    else 1.0,
                    "recall": round(
                        totals["true_positive"]
                        / (totals["true_positive"] + totals["false_negative"]),
                        4,
                    )
                    if totals["true_positive"] + totals["false_negative"]
                    else 1.0,
                }
                for category, totals in mask_by_type.items()
            },
            "altered_must_not_mask": altered_lookalikes,
        }
        result = {
            "dataset_revision": "p7t9-live",
            "sample_count": len(records),
            "ranking": ranking_result,
            "labels": {
                **label_metrics(labels_report),
                "per_request_type": {
                    request_type: label_metrics(
                        [item for item in labels_report if item["request_type"] == request_type]
                    )
                    for request_type in sorted({item["request_type"] for item in labels_report})
                },
            },
            "topics": {
                "purity": topic_cluster_purity(topic_clusters, topic_ids),
                "emerging_samples": len(emerging_ids),
                "emerging_samples_proposed": len(emerging_ids & proposed_issue_ids),
                "emerging_proposal_coverage": round(
                    len(emerging_ids & proposed_issue_ids) / len(emerging_ids), 4
                )
                if emerging_ids
                else 0.0,
                "per_tenant": topic_by_tenant,
            },
            "masking": masking,
            "tenant_isolation": {"cross_bank_candidates": cross_bank_candidates},
        }
        if fusion_alphas is not None and embedder is not None:
            try:
                alphas = sorted(
                    {min(1.0, max(0.0, float(value.strip()))) for value in fusion_alphas.split(",")}
                )
            except ValueError as exc:
                raise CommandError(
                    "--fusion-alphas must be a comma-separated list of numbers"
                ) from exc
            if not alphas:
                raise CommandError("--fusion-alphas must include at least one alpha")
            result["fusion_alpha_sweep"] = cls._alpha_sweep(fusion_samples, alphas)
        elif fusion_alphas is not None:
            result["fusion_alpha_sweep"] = {
                "status": "SKIPPED",
                "reason": "no local embedder available",
            }
        if rerank_betas is not None:
            if reranker is None:
                result["cross_encoder_reranking"] = {
                    "status": "SKIPPED",
                    "reason": "local reranker checkpoint unavailable",
                }
            else:
                try:
                    parsed_betas = [float(value.strip()) for value in rerank_betas.split(",")]
                except ValueError as exc:
                    raise CommandError("--rerank-betas must be comma-separated numbers") from exc
                if any(not math.isfinite(value) for value in parsed_betas):
                    raise CommandError("--rerank-betas must be finite numbers")
                betas = sorted({min(1.0, max(0.0, value)) for value in parsed_betas})
                if not betas:
                    raise CommandError("--rerank-betas must include at least one beta")
                result["cross_encoder_reranking"] = cls._rerank_sweep(
                    fusion_samples, reranker, betas
                )
        return result

    @classmethod
    def _rerank_sweep(cls, samples, reranker, betas):
        """Evaluate dense and hybrid top-20 reranking on stable tune/holdout halves."""
        scored = {name: [] for name in ("dense", "hybrid")}
        for sample in samples:
            split = cls._evaluation_split(sample["key"])
            for method in scored:
                retrieval = sample["methods"][method]
                top = sorted(
                    sample["ids"],
                    key=lambda index: (-retrieval[index], sample["candidate_ids"][index]),
                )[:20]
                pairs = [(sample["query"], sample["candidates"][index]) for index in top]
                if not pairs:
                    continue
                scores = reranker.predict(pairs, batch_size=32, show_progress_bar=False)
                confidence = []
                for score in scores:
                    value = float(score)
                    confidence.append(min(1.0, max(0.0, value)) if math.isfinite(value) else 0.0)
                scored[method].append((sample, split, top, confidence))
        report = {}
        for method, rows in scored.items():
            report[method] = {}
            for beta in betas:
                halves = {"tune": [], "holdout": []}
                false_positives = {"tune": [], "holdout": []}
                for sample, split, top, confidence in rows:
                    final = {
                        index: combine_rerank_score(sample["methods"][method][index], score, beta)
                        for index, score in zip(top, confidence, strict=True)
                    }
                    reranked = sorted(
                        top,
                        key=lambda index: (
                            -final[index],
                            sample["candidate_ids"][index],
                        ),
                    )
                    tail = [index for index in sample["ids"] if index not in top]
                    order = reranked + tail
                    halves[split].append((sample["grades"], order))
                    negatives = sample["hard_negative_ids"]
                    if negatives:
                        false_positives[split].append(
                            any(sample["candidate_ids"][index] in negatives for index in order[:5])
                        )
                report[method][str(beta)] = {
                    half: {
                        **cls._rank_metrics(halves[half]),
                        "false_positive_rate@5": round(
                            sum(false_positives[half]) / len(false_positives[half]), 4
                        )
                        if false_positives[half]
                        else 0.0,
                    }
                    for half in ("tune", "holdout")
                }
        return report

    @staticmethod
    def _evaluation_split(issue_key):
        digest = hashlib.sha256(str(issue_key).encode("utf-8")).hexdigest()
        return "tune" if int(digest, 16) % 2 == 0 else "holdout"

    @classmethod
    def _alpha_sweep(cls, samples, alphas):
        reports = {}
        for setting in ("default", "bangla"):
            alpha_results = {}
            for alpha in alphas:
                halves = {"tune": [], "holdout": []}
                hard_negatives = {"tune": [], "holdout": []}
                for sample in samples:
                    selected_alpha = (
                        alpha
                        if (bangla_ratio(sample["text"]) >= 0.5) == (setting == "bangla")
                        else alpha_for(sample["text"])
                    )
                    scores = fuse(sample["lexical"], sample["dense"], selected_alpha)
                    order = sorted(
                        sample["ids"],
                        key=lambda index: (-scores[index], sample["candidate_ids"][index]),
                    )
                    split = cls._evaluation_split(sample["key"])
                    halves[split].append((sample["grades"], order))
                    negatives = sample["hard_negative_ids"]
                    if negatives:
                        hard_negatives[split].append(
                            any(sample["candidate_ids"][index] in negatives for index in order[:5])
                        )
                alpha_results[str(alpha)] = {
                    half: {
                        **cls._rank_metrics(halves[half]),
                        "hard_negative_fp@5": round(
                            sum(hard_negatives[half]) / len(hard_negatives[half]), 4
                        )
                        if hard_negatives[half]
                        else 0.0,
                    }
                    for half in ("tune", "holdout")
                }
            best = max(alphas, key=lambda value: alpha_results[str(value)]["tune"]["mrr@5"])
            reports[setting] = {
                "alpha_results": alpha_results,
                "selected_alpha": best,
                "tune": alpha_results[str(best)]["tune"],
                "holdout": alpha_results[str(best)]["holdout"],
            }
        return {"split": "sha256(issue key) parity", **reports}

    @staticmethod
    def _overlap(query, candidate):
        left_text = normalize_banglish(mask_sensitive(f"{query.title} {query.description}"))
        right_text = normalize_banglish(
            mask_sensitive(f"{candidate.title} {candidate.description}")
        )
        left = set(TOKEN.findall(left_text.casefold()))
        right = set(TOKEN.findall(right_text.casefold()))
        return len(left & right) / max(1, len(left | right))

    @staticmethod
    def _rank_metrics(samples):
        if not samples:
            return {
                "status": "OK",
                "hit_rate@5": 0.0,
                "mrr@5": 0.0,
                "ndcg@5": 0.0,
                "sample_count": 0,
            }
        hits = [float(any(grades[index] > 0 for index in order[:5])) for grades, order in samples]
        mrr = [reciprocal_rank(grades, order) for grades, order in samples]
        ndcg = [ndcg_at_k(grades, order) for grades, order in samples]
        return {
            "status": "OK",
            "hit_rate@5": round(sum(hits) / len(hits), 4),
            "mrr@5": round(sum(mrr) / len(mrr), 4),
            "ndcg@5": round(sum(ndcg) / len(ndcg), 4),
            "sample_count": len(samples),
        }

    @staticmethod
    def _summary(result):
        lines = [
            "# P7-T9 live feature comparison",
            "",
            f"Synthetic requests scored: {result['sample_count']}",
            "",
            "## Duplicate ranking",
            "",
            "| Method | HitRate@5 | MRR@5 | nDCG@5 |",
            "|---|---:|---:|---:|",
        ]
        for method, metrics in result["ranking"].items():
            if metrics.get("status") == "SKIPPED":
                lines.append(f"| {method} | SKIPPED | SKIPPED | SKIPPED |")
            else:
                lines.append(
                    f"| {method} | {metrics['hit_rate@5']:.4f} | "
                    f"{metrics['mrr@5']:.4f} | {metrics['ndcg@5']:.4f} |"
                )
        lines.extend(["", "## Hard-negative ranking", ""])
        for method, metrics in result["ranking"].items():
            negative = metrics.get("hard_negatives", {})
            lines.append(
                f"{method}: false-positive rate@5 "
                f"{negative.get('false_positive_rate@5', 0.0):.4f} "
                f"({negative.get('sample_count', 0)} samples)."
            )
        labels = result["labels"]
        lines.extend(
            [
                "",
                "## Labels and masking",
                "",
                f"Label accuracy@1: {labels['accuracy@1']:.4f}; "
                f"coverage: {labels['coverage']:.4f}; "
                f"abstention: {labels['abstention_rate']:.4f}.",
                f"Masking precision: {result['masking']['precision']:.4f}; "
                f"recall: {result['masking']['recall']:.4f}.",
                "",
                "| Sensitive type | Precision | Recall | TP | FP | FN |",
                "|---|---:|---:|---:|---:|---:|",
                *[
                    f"| {category} | {metrics['precision']:.4f} | {metrics['recall']:.4f} | "
                    f"{metrics['true_positive']} | {metrics['false_positive']} | "
                    f"{metrics['false_negative']} |"
                    for category, metrics in result["masking"]["per_type"].items()
                ],
                f"Topic cluster purity: {result['topics']['purity']:.4f}.",
                f"Emerging topic proposal coverage: "
                f"{result['topics']['emerging_proposal_coverage']:.4f} "
                f"({result['topics']['emerging_samples_proposed']}/"
                f"{result['topics']['emerging_samples']}).",
                "",
            ]
        )
        return "\n".join(lines)
