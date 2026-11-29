import pytest
from django.contrib.auth.models import User

from domains.audit.models import AuditRecord
from domains.issues.models import Issue, IssueEvent, IssueStatus

pytestmark = pytest.mark.django_db


def make_issue(org, user, *, status=IssueStatus.SUBMITTED):
    return Issue.objects.create(
        organization=org,
        created_by=user,
        title="Synthetic request",
        status=status,
        reference=f"SR-{User.objects.count()}-{org.pk}",
    )


def test_stage_must_match_status_and_move_is_atomic_audited(
    client, admin, support, bank_a, officer_a
):
    issue = make_issue(bank_a, officer_a)
    client.force_login(admin)
    created = client.post(
        "/api/workflow/stages/",
        {"status": "SUBMITTED", "name": "Triage", "color": "#123456"},
        content_type="application/json",
    )
    assert created.status_code == 201
    stage = created.json()
    mismatch = client.post(
        f"/api/issues/{issue.pk}/stage/",
        {"stage": stage["id"], "version": issue.version + 1},
        content_type="application/json",
    )
    assert mismatch.status_code == 409
    moved = client.post(
        f"/api/issues/{issue.pk}/stage/",
        {"stage": stage["id"], "version": issue.version},
        content_type="application/json",
    )
    assert moved.status_code == 200
    issue.refresh_from_db()
    assert issue.stage_id == stage["id"]
    assert issue.status == IssueStatus.SUBMITTED
    assert issue.version == 2
    assert IssueEvent.objects.filter(issue=issue, kind="STAGE_CHANGED").count() == 1
    assert AuditRecord.objects.filter(
        organization=bank_a, action="issue.stage_changed", payload__issue_id=issue.pk
    ).exists()


def test_stage_names_staff_only_and_stage_management_admin_only(
    client, admin, support, officer_a, bank_a, bank_b, officer_b
):
    own = make_issue(bank_a, officer_a)
    other = make_issue(bank_b, officer_b)
    client.force_login(admin)
    first = client.post(
        "/api/workflow/stages/",
        {"status": "SUBMITTED", "name": "Review", "color": "#123456"},
        content_type="application/json",
    ).json()
    client.force_login(support)
    assert client.get("/api/workflow/stages/").status_code == 200
    assert (
        client.post(
            "/api/workflow/stages/",
            {"status": "SUBMITTED", "name": "Forbidden", "color": "#123456"},
            content_type="application/json",
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/issues/{own.pk}/stage/",
            {"stage": first["id"], "version": own.version},
            content_type="application/json",
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/issues/{other.pk}/stage/",
            {"stage": first["id"], "version": other.version},
            content_type="application/json",
        ).status_code
        == 200
    )
    client.force_login(officer_a)
    assert client.get("/api/workflow/stages/").status_code == 403
    assert client.get("/api/issues/board/").status_code == 403
    assert client.get(f"/api/issues/{other.pk}/").status_code == 404
    assert (
        client.post(
            f"/api/issues/{other.pk}/stage/",
            {"stage": first["id"], "version": other.version},
            content_type="application/json",
        ).status_code
        == 403
    )
    visible = client.get(f"/api/issues/{own.pk}/").json()
    assert "stage" not in visible
    assert all(event["kind"] != "STAGE_CHANGED" for event in visible["events"])


def test_wrong_status_stage_rejected_and_transition_clears_stage(client, admin, bank_a, officer_a):
    issue = make_issue(bank_a, officer_a)
    client.force_login(admin)
    stage = client.post(
        "/api/workflow/stages/",
        {"status": "PENDING", "name": "Ready", "color": "#123456"},
        content_type="application/json",
    ).json()
    response = client.post(
        f"/api/issues/{issue.pk}/stage/",
        {"stage": stage["id"], "version": issue.version},
        content_type="application/json",
    )
    assert response.status_code == 400

    issue.status = IssueStatus.PENDING
    issue.version += 1
    issue.save(update_fields=["status", "version"])
    assert (
        client.post(
            f"/api/issues/{issue.pk}/stage/",
            {"stage": stage["id"], "version": issue.version},
            content_type="application/json",
        ).status_code
        == 200
    )
    issue.refresh_from_db()
    transitioned = client.post(
        f"/api/issues/{issue.pk}/start/",
        {"version": issue.version},
        content_type="application/json",
    )
    assert transitioned.status_code == 200
    issue.refresh_from_db()
    assert issue.status == IssueStatus.IN_PROGRESS
    assert issue.stage_id is None
    assert (
        IssueEvent.objects.get(issue=issue, kind="STARTED").details["cleared_stage"] == stage["id"]
    )


def test_stage_move_rolls_back_when_audit_append_fails(
    client, admin, officer_a, bank_a, monkeypatch
):
    issue = make_issue(bank_a, officer_a)
    client.force_login(admin)
    created = client.post(
        "/api/workflow/stages/",
        {"status": "SUBMITTED", "name": "Triage", "color": "#123456"},
        content_type="application/json",
    )
    assert created.status_code == 201

    def fail_audit(**kwargs):
        raise RuntimeError("Synthetic audit failure")

    monkeypatch.setattr("domains.issues.stages_api.append_record", fail_audit)
    version = issue.version
    with pytest.raises(RuntimeError, match="Synthetic audit failure"):
        client.post(
            f"/api/issues/{issue.pk}/stage/",
            {"stage": created.json()["id"], "version": version},
            content_type="application/json",
        )

    issue.refresh_from_db()
    assert issue.stage_id is None
    assert issue.version == version
    assert not IssueEvent.objects.filter(issue=issue, kind="STAGE_CHANGED").exists()


def test_board_serializes_stage_and_delete_deactivates_it(client, admin, officer_a, bank_a):
    issue = make_issue(bank_a, officer_a)
    client.force_login(admin)
    stage = client.post(
        "/api/workflow/stages/",
        {"status": "SUBMITTED", "name": "Triage", "color": "#123456"},
        content_type="application/json",
    ).json()
    assert (
        client.post(
            f"/api/issues/{issue.pk}/stage/",
            {"stage": stage["id"], "version": issue.version},
            content_type="application/json",
        ).status_code
        == 200
    )
    board = client.get("/api/issues/board/", {"organization": bank_a.pk}).json()
    assert board["issues"][0]["stage_name"] == "Triage"
    assert board["issues"][0]["stage"] == stage["id"]
    assert client.delete(f"/api/workflow/stages/{stage['id']}/").status_code == 204
    issue.refresh_from_db()
    assert issue.stage_id == stage["id"]
    assert issue.stage is not None and not issue.stage.is_active
