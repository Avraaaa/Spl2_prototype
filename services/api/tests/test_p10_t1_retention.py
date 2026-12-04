"""P10-T1 attachment retention purge."""

import hashlib
import io
from datetime import timedelta
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image

from domains.attachments import retention
from domains.attachments.models import Attachment
from domains.audit.models import AuditRecord
from domains.audit.services import verify_chain
from domains.issues.models import Issue, IssueStatus, WorkflowSettings

from .conftest import client_for

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _media(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)


@pytest.fixture
def purge(django_capture_on_commit_callbacks):
    def run(**kwargs):
        with django_capture_on_commit_callbacks(execute=True):
            return retention.purge_expired_attachments(**kwargs)

    return run


def make_issue(org, user, ref, *, days_closed=None, status=IssueStatus.CLOSED):
    closed_at = timezone.now() - timedelta(days=days_closed) if days_closed is not None else None
    return Issue.objects.create(
        organization=org,
        created_by=user,
        submitted_by=user,
        status=status,
        title="Synthetic retention request",
        reference=ref,
        closed_at=closed_at,
    )


def synthetic_pdf() -> bytes:
    # Unreadable documents are rejected (fail closed), so upload a real one-page PDF.
    out = io.BytesIO()
    Image.new("RGB", (60, 40), "white").save(out, "PDF")
    return out.getvalue()


def upload(issue, user, name="evidence.pdf"):
    response = client_for(user).post(
        f"/api/issues/{issue.pk}/attachments/",
        {"file": SimpleUploadedFile(name, synthetic_pdf())},
        format="multipart",
    )
    assert response.status_code == 201
    return Attachment.objects.get(pk=response.data["id"])


def test_sha256_matches_stored_bytes(bank_a, officer_a):
    attachment = upload(make_issue(bank_a, officer_a, "R-1", days_closed=1), officer_a)
    assert attachment.sha256 == hashlib.sha256(attachment.file.read()).hexdigest()


def test_old_closed_purged_recent_kept_and_audited(purge, bank_a, officer_a):
    old = upload(make_issue(bank_a, officer_a, "R-OLD", days_closed=91), officer_a)
    new = upload(make_issue(bank_a, officer_a, "R-NEW", days_closed=89), officer_a)
    old_path = Path(old.file.path)
    digest = old.sha256
    assert old_path.exists()
    results = purge()
    assert [r["attachment_id"] for r in results] == [old.pk]
    old.refresh_from_db()
    new.refresh_from_db()
    assert old.purged_at is not None and not old.file.name
    assert not old_path.exists()
    assert new.purged_at is None and Path(new.file.path).exists()
    record = AuditRecord.objects.get(organization=bank_a, action="ATTACHMENT_PURGED")
    assert record.payload["original_name"] == "evidence.pdf"
    assert record.payload["sha256"] == digest
    assert record.payload["issue_reference"] == "R-OLD"
    assert verify_chain(bank_a)["valid"]


def test_reopened_request_never_purged(purge, bank_a, officer_a):
    issue = make_issue(bank_a, officer_a, "R-RE", days_closed=200, status=IssueStatus.IN_PROGRESS)
    attachment = upload(issue, officer_a)
    assert purge() == []
    attachment.refresh_from_db()
    assert attachment.purged_at is None and Path(attachment.file.path).exists()


def test_dry_run_changes_nothing_and_second_run_is_idempotent(purge, bank_a, officer_a):
    attachment = upload(make_issue(bank_a, officer_a, "R-D", days_closed=120), officer_a)
    path = Path(attachment.file.path)
    assert len(purge(dry_run=True)) == 1
    assert path.exists() and not AuditRecord.objects.filter(action="ATTACHMENT_PURGED").exists()
    assert len(purge()) == 1
    assert purge() == []
    assert AuditRecord.objects.filter(action="ATTACHMENT_PURGED").count() == 1


def test_two_banks_audit_to_own_chain(purge, bank_a, bank_b, officer_a, officer_b):
    upload(make_issue(bank_a, officer_a, "R-A", days_closed=100), officer_a)
    upload(make_issue(bank_b, officer_b, "R-B", days_closed=100), officer_b)
    assert len(purge()) == 2
    for org, ref in ((bank_a, "R-A"), (bank_b, "R-B")):
        records = AuditRecord.objects.filter(organization=org, action="ATTACHMENT_PURGED")
        assert [r.payload["issue_reference"] for r in records] == [ref]


def test_changed_setting_applies(purge, bank_a, officer_a):
    upload(make_issue(bank_a, officer_a, "R-S", days_closed=31), officer_a)
    assert purge() == []
    WorkflowSettings.objects.update_or_create(pk=1, defaults={"attachment_retention_days": 30})
    assert len(purge()) == 1


def test_download_after_purge_is_410_and_tenant_scoped(purge, bank_a, officer_a, officer_b):
    attachment = upload(make_issue(bank_a, officer_a, "R-G", days_closed=100), officer_a)
    purge()
    url = f"/api/attachments/{attachment.pk}/download/"
    response = client_for(officer_a).get(url)
    assert response.status_code == 410
    assert "retention period" in response.data["detail"]
    assert client_for(officer_b).get(url).status_code == 404


def test_only_admin_changes_retention(admin, officer_a):
    url = "/api/issues/workflow-settings/"
    body = {"reopen_days": 30, "attachment_retention_days": 45}
    assert client_for(officer_a).patch(url, body, format="json").status_code == 403
    response = client_for(admin).patch(url, body, format="json")
    assert response.status_code == 200
    assert response.data["attachment_retention_days"] == 45
    bad = {"reopen_days": 30, "attachment_retention_days": 0}
    assert client_for(admin).patch(url, bad, format="json").status_code == 400
