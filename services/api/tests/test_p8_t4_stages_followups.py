import pytest
from django.contrib.auth.models import User

from domains.audit.models import AuditRecord
from domains.issues.models import Issue, IssueStatus, WorkflowStage

pytestmark = pytest.mark.django_db

JSON = "application/json"
CARD = "4111 1111 1111 1111"


def make_issue(org, user, *, status=IssueStatus.SUBMITTED):
    return Issue.objects.create(
        organization=org,
        created_by=user,
        title="Synthetic request",
        status=status,
        reference=f"SF-{User.objects.count()}-{org.pk}",
    )


def create_stage(client, name, status="SUBMITTED"):
    return client.post(
        "/api/workflow/stages/",
        {"status": status, "name": name, "color": "#123456"},
        content_type=JSON,
    )


def test_stage_name_masked_on_create_and_rename_in_db_and_audit(client, admin):
    client.force_login(admin)
    created = create_stage(client, f"Card {CARD}")
    assert created.status_code == 201
    assert "4111" not in created.json()["name"]
    stage = WorkflowStage.objects.get(pk=created.json()["id"])
    assert "4111" not in stage.name
    safe = create_stage(client, "Plain")
    renamed = client.patch(
        f"/api/workflow/stages/{safe.json()['id']}/",
        {"name": f"Pay {CARD}"},
        content_type=JSON,
    )
    assert renamed.status_code == 200
    assert "4111" not in renamed.json()["name"]
    assert not WorkflowStage.objects.filter(name__contains="4111").exists()
    records = AuditRecord.objects.filter(action__startswith="workflow.stage")
    assert records.exists()
    for record in records:
        assert "4111" not in str(record.payload)


def test_masked_name_longer_than_limit_is_400_not_500(client, admin):
    client.force_login(admin)
    # Short raw text whose masked form ("[EMAIL]" per address) exceeds 80 characters.
    raw = " ".join(["a@b.co"] * 11)
    assert len(raw) <= 80
    response = create_stage(client, raw)
    assert response.status_code == 400
    assert "name" in response.json()
    ok = create_stage(client, "Short")
    response = client.patch(
        f"/api/workflow/stages/{ok.json()['id']}/", {"name": raw}, content_type=JSON
    )
    assert response.status_code == 400


def test_reorder_swaps_and_keeps_positions_contiguous(client, admin):
    client.force_login(admin)
    ids = [create_stage(client, name).json()["id"] for name in ("One", "Two", "Three")]
    other = create_stage(client, "Other", status="PENDING").json()["id"]
    response = client.patch(f"/api/workflow/stages/{ids[0]}/", {"position": 1}, content_type=JSON)
    assert response.status_code == 200
    rows = list(WorkflowStage.objects.filter(status="SUBMITTED").order_by("position", "id"))
    assert [row.pk for row in rows] == [ids[1], ids[0], ids[2]]
    assert [row.position for row in rows] == [0, 1, 2]
    client.patch(f"/api/workflow/stages/{ids[2]}/", {"position": 0}, content_type=JSON)
    rows = list(WorkflowStage.objects.filter(status="SUBMITTED").order_by("position", "id"))
    assert [row.pk for row in rows] == [ids[2], ids[1], ids[0]]
    assert [row.position for row in rows] == [0, 1, 2]
    assert WorkflowStage.objects.get(pk=other).position == 0


def test_bank_users_never_see_stage_fields_in_list_or_detail(client, admin, officer_a, bank_a):
    issue = make_issue(bank_a, officer_a)
    client.force_login(admin)
    stage = create_stage(client, "Secret triage").json()
    assert (
        client.post(
            f"/api/issues/{issue.pk}/stage/",
            {"stage": stage["id"], "version": issue.version},
            content_type=JSON,
        ).status_code
        == 200
    )
    client.force_login(officer_a)
    detail = client.get(f"/api/issues/{issue.pk}/")
    listing = client.get("/api/issues/")
    assert detail.status_code == 200 and listing.status_code == 200
    assert "Secret triage" not in detail.content.decode()
    assert "Secret triage" not in listing.content.decode()
    assert "stage_name" not in detail.json()
    assert client.get("/api/workflow/stages/").status_code == 403


def test_bank_user_cannot_create_or_set_stage_and_stale_version_is_409(
    client, admin, support, officer_a, bank_a
):
    issue = make_issue(bank_a, officer_a)
    client.force_login(admin)
    stage = create_stage(client, "Triage").json()
    client.force_login(officer_a)
    assert create_stage(client, "Nope").status_code == 403
    assert (
        client.post(
            f"/api/issues/{issue.pk}/stage/",
            {"stage": stage["id"], "version": issue.version},
            content_type=JSON,
        ).status_code
        == 403
    )
    client.force_login(support)
    assert (
        client.patch(
            f"/api/workflow/stages/{stage['id']}/", {"position": 0}, content_type=JSON
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/issues/{issue.pk}/stage/",
            {"stage": stage["id"], "version": issue.version + 5},
            content_type=JSON,
        ).status_code
        == 409
    )
    issue.refresh_from_db()
    assert issue.stage_id is None
