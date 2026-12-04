import math
import sys
from http.client import IncompleteRead
from types import ModuleType

import pytest

from domains.issues.models import Issue, IssueStatus
from domains.search import services
from domains.search.fusion import combine_rerank_score
from domains.search.management.commands.compare_features import Command


def test_rerank_score_combination_clamps_beta():
    assert combine_rerank_score(0.2, 0.8, 2) == pytest.approx(0.8)
    assert combine_rerank_score(0.2, 0.8, -1) == pytest.approx(0.2)
    assert combine_rerank_score(0.2, 0.9, 0.7) == pytest.approx(0.69)


@pytest.mark.parametrize("beta", [float("nan"), float("inf"), float("-inf")])
def test_rerank_score_combination_handles_non_finite_inputs(beta):
    assert math.isfinite(combine_rerank_score(float("nan"), float("inf"), beta))


def test_non_finite_beta_uses_default_weight():
    assert combine_rerank_score(0.2, 0.9, float("nan")) == pytest.approx(0.69)


def test_compare_features_reranker_loader_requests_explicit_sigmoid(monkeypatch, tmp_path):
    calls = []

    class Sigmoid:
        pass

    class CrossEncoder:
        def __init__(self, path, **kwargs):
            calls.append((path, kwargs))

    torch_module = ModuleType("torch")
    torch_module.nn = ModuleType("torch.nn")
    torch_module.nn.Sigmoid = Sigmoid
    sentence_transformers = ModuleType("sentence_transformers")
    sentence_transformers.CrossEncoder = CrossEncoder
    monkeypatch.setitem(sys.modules, "torch", torch_module)
    monkeypatch.setitem(sys.modules, "sentence_transformers", sentence_transformers)
    checkpoint = tmp_path / "mmarco-mMiniLMv2-L12-H384-v1"
    checkpoint.mkdir()

    Command._load_reranker(tmp_path)
    assert isinstance(calls[0][1]["activation_fn"], Sigmoid)


def test_compare_features_rerank_metrics_are_split_and_batched():
    samples = [
        {
            "key": "synthetic-one",
            "grades": [2, 0],
            "ids": [0, 1],
            "candidate_ids": [11, 12],
            "hard_negative_ids": {12},
            "methods": {"dense": [0.9, 0.8], "hybrid": [0.8, 0.9]},
            "query": "masked query",
            "candidates": ["masked duplicate", "masked lookalike"],
        },
        {
            # Keep one deterministic sample in each SHA-256 evaluation half.
            "key": "synthetic-three",
            "grades": [0, 2],
            "ids": [0, 1],
            "candidate_ids": [21, 22],
            "hard_negative_ids": set(),
            "methods": {"dense": [0.8, 0.9], "hybrid": [0.9, 0.8]},
            "query": "masked query two",
            "candidates": ["masked lookalike two", "masked duplicate two"],
        },
    ]

    class Reranker:
        def __init__(self):
            self.batches = []

        def predict(self, pairs, **_kwargs):
            self.batches.append(pairs)
            return [0.9 if "duplicate" in candidate else 0.1 for _, candidate in pairs]

    model = Reranker()
    report = Command._rerank_sweep(samples, model, [0.7])
    assert set(report) == {"dense", "hybrid"}
    assert set(report["dense"]["0.7"]) == {"tune", "holdout"}
    assert sum(len(batch) for batch in model.batches) == 8


@pytest.mark.parametrize(("value", "expected"), [("0", 1), ("100", 30), ("oops", 20)])
def test_rerank_top_k_is_bounded_with_default(value, expected, monkeypatch):
    monkeypatch.setenv("SEARCH_RERANK_TOP_K", value)
    assert services._rerank_top_k() == expected


@pytest.mark.django_db
def test_rerank_reorders_scoped_candidates_and_filters_final_score(
    officer_a, officer_b, monkeypatch
):
    own = []
    for bank, title in (
        (officer_a, "Synthetic first"),
        (officer_a, "Synthetic second"),
        (officer_b, "Synthetic foreign"),
    ):
        own.append(
            Issue.objects.create(
                organization=bank.account.organization,
                created_by=bank,
                submitted_by=bank,
                status=IssueStatus.SUBMITTED,
                title=title,
                description="Synthetic settlement issue",
            )
        )
    monkeypatch.setattr(services, "_ml_embeddings", lambda _texts: None)
    monkeypatch.setenv("SEARCH_MIN_RELEVANCE", "0")
    monkeypatch.setenv("SEARCH_RERANK_BETA", "0")
    fused_results = services.candidate_suggestions(
        Issue.objects.filter(organization=officer_a.account.organization),
        title="Synthetic settlement",
        description="Synthetic settlement issue",
    )
    fused_by_id = {row["id"]: row["score"] for row in fused_results}
    sent = []
    monkeypatch.setattr(
        services,
        "_ml_rerank",
        lambda query, candidates: (
            sent.extend(candidates)
            or [0.9 if "Synthetic second" in candidate else 0.1 for candidate in candidates]
        ),
    )
    monkeypatch.setenv("SEARCH_RERANK_BETA", "0.7")
    monkeypatch.setenv("SEARCH_MIN_RELEVANCE", "0.5")
    results = services.candidate_suggestions(
        Issue.objects.filter(organization=officer_a.account.organization),
        title="Synthetic settlement",
        description="Synthetic settlement issue",
    )
    assert [row["id"] for row in results] == [own[1].pk]
    assert results[0]["score"] == pytest.approx(0.7 * 0.9 + 0.3 * fused_by_id[own[1].pk])
    assert len(sent) == 2 and all("foreign" not in row for row in sent)


@pytest.mark.django_db
def test_rerank_score_can_lift_candidate_above_its_fused_score(officer_a, monkeypatch):
    issue = Issue.objects.create(
        organization=officer_a.account.organization,
        created_by=officer_a,
        submitted_by=officer_a,
        status=IssueStatus.SUBMITTED,
        title="Synthetic precise duplicate",
        description="Synthetic settlement issue",
    )
    monkeypatch.setattr(services, "_ml_embeddings", lambda _texts: None)
    monkeypatch.setenv("SEARCH_MIN_RELEVANCE", "0")
    monkeypatch.setenv("SEARCH_RERANK_BETA", "0")
    baseline = services.candidate_suggestions(
        Issue.objects.filter(pk=issue.pk), title="Synthetic settlement", description="issue"
    )[0]["score"]
    monkeypatch.setattr(services, "_ml_rerank", lambda *_args: [0.9])
    monkeypatch.setenv("SEARCH_RERANK_BETA", "0.5")
    reranked = services.candidate_suggestions(
        Issue.objects.filter(pk=issue.pk), title="Synthetic settlement", description="issue"
    )[0]["score"]
    assert reranked == pytest.approx(0.5 * 0.9 + 0.5 * baseline)
    assert reranked > baseline


@pytest.mark.django_db
def test_rerank_failure_preserves_fused_order(officer_a, monkeypatch):
    rows = []
    for title in ("Synthetic first", "Synthetic second"):
        rows.append(
            Issue.objects.create(
                organization=officer_a.account.organization,
                created_by=officer_a,
                submitted_by=officer_a,
                status=IssueStatus.SUBMITTED,
                title=title,
                description="Synthetic settlement issue",
            )
        )
    monkeypatch.setattr(services, "_ml_embeddings", lambda _texts: None)
    monkeypatch.setattr(services, "_ml_rerank", lambda *_args: None)
    output = services.candidate_suggestions(
        Issue.objects.filter(organization=officer_a.account.organization),
        title="Synthetic settlement",
        description="Synthetic settlement issue",
    )
    assert output
    assert [row["id"] for row in output] == [row.pk for row in reversed(rows)]


@pytest.mark.django_db
def test_reranked_head_stays_ahead_of_unreranked_tail(officer_a, monkeypatch):
    rows = [
        Issue.objects.create(
            organization=officer_a.account.organization,
            created_by=officer_a,
            submitted_by=officer_a,
            status=IssueStatus.SUBMITTED,
            title=f"Synthetic candidate {index}",
            description="Synthetic settlement issue",
        )
        for index in range(3)
    ]
    monkeypatch.setattr(services, "_ml_embeddings", lambda _texts: None)
    monkeypatch.setenv("SEARCH_RERANK_TOP_K", "1")
    monkeypatch.setenv("SEARCH_MIN_RELEVANCE", "0")
    monkeypatch.setattr(services, "_ml_rerank", lambda _query, candidates: [0.0])
    output = services.candidate_suggestions(
        Issue.objects.filter(organization=officer_a.account.organization),
        title="Synthetic settlement",
        description="Synthetic settlement issue",
    )
    assert output
    assert output[0]["id"] == rows[-1].pk


def test_ml_rerank_is_disabled_without_configuration(monkeypatch):
    monkeypatch.delenv("ML_SERVICE_URL", raising=False)
    monkeypatch.delenv("ML_SHARED_TOKEN", raising=False)
    assert services._ml_rerank("synthetic query", ["synthetic candidate"]) is None

    monkeypatch.setenv("ML_SERVICE_URL", "http://localhost:8001")
    monkeypatch.setenv("ML_SHARED_TOKEN", "synthetic-token")
    monkeypatch.setenv("SEARCH_RERANK_ENABLED", "0")
    assert services._ml_rerank("synthetic query", ["synthetic candidate"]) is None


@pytest.mark.parametrize("body", ["[]", '{"scores": []}'])
def test_ml_rerank_rejects_malformed_responses(monkeypatch, body):
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return body.encode()

    monkeypatch.setenv("ML_SERVICE_URL", "http://localhost:8001")
    monkeypatch.setenv("ML_SHARED_TOKEN", "synthetic-token")
    monkeypatch.setenv("SEARCH_RERANK_ENABLED", "1")
    monkeypatch.setattr(services, "urlopen", lambda *_args, **_kwargs: Response())
    assert services._ml_rerank("synthetic query", ["synthetic candidate"]) is None


def test_ml_rerank_rejects_non_finite_score(monkeypatch):
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"scores": [NaN]}'

    monkeypatch.setenv("ML_SERVICE_URL", "http://localhost:8001")
    monkeypatch.setenv("ML_SHARED_TOKEN", "synthetic-token")
    monkeypatch.setenv("SEARCH_RERANK_ENABLED", "1")
    monkeypatch.setattr(services, "urlopen", lambda *_args, **_kwargs: Response())
    assert services._ml_rerank("synthetic query", ["synthetic candidate"]) is None


def test_ml_rerank_handles_incomplete_http_response(monkeypatch):
    monkeypatch.setenv("ML_SERVICE_URL", "http://localhost:8001")
    monkeypatch.setenv("ML_SHARED_TOKEN", "synthetic-token")
    monkeypatch.setenv("SEARCH_RERANK_ENABLED", "1")

    def incomplete_response(*_args, **_kwargs):
        raise IncompleteRead(b"{", 10)

    monkeypatch.setattr(services, "urlopen", incomplete_response)
    assert services._ml_rerank("synthetic query", ["synthetic candidate"]) is None
