"""Retention purge: delete stored files of attachments on long-closed requests.

The audit chain keeps the original name and SHA-256 after the file is gone.
"""

import hashlib
from datetime import timedelta
from functools import partial
from typing import Any

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from domains.audit.services import append_record
from domains.issues.models import IssueStatus, WorkflowSettings

from .models import Attachment

SYSTEM_USERNAME = "system-retention"


def file_sha256(attachment: Attachment) -> str:
    digest = hashlib.sha256()
    with attachment.file.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class SystemActorConflict(RuntimeError):
    """A portal user holds the reserved system username; refuse to attribute to them."""


def _system_actor() -> Any:
    """Inactive, password-less user with no portal account that records system purges.

    It cannot sign in and is not listed in user administration (which shows only users
    with a portal account). A real portal user with the same username is never used.
    """
    user_model = get_user_model()
    user, created = user_model.objects.get_or_create(
        username=SYSTEM_USERNAME, defaults={"is_active": False}
    )
    if created:
        user.set_unusable_password()
        user.save(update_fields=["password"])
    if hasattr(user, "account") or user.is_active or user.has_usable_password():
        raise SystemActorConflict(f"The username {SYSTEM_USERNAME!r} is reserved.")
    return user


def _eligible(attachment: Attachment, cutoff: Any) -> bool:
    issue = attachment.issue
    return (
        attachment.purged_at is None
        and bool(attachment.file.name)
        and issue.status == IssueStatus.CLOSED
        and issue.closed_at is not None
        and issue.closed_at <= cutoff
    )


def _summary(attachment: Attachment, retention_days: int, sha256: str) -> dict[str, Any]:
    issue = attachment.issue
    return {
        "attachment_id": attachment.pk,
        "issue_id": issue.pk,
        "issue_reference": issue.reference,
        "original_name": attachment.original_name,
        "sha256": sha256,
        "size": attachment.size,
        "content_type": attachment.content_type,
        "closed_at": issue.closed_at.isoformat() if issue.closed_at else None,
        "retention_days": retention_days,
    }


def purge_expired_attachments(*, now: Any = None, dry_run: bool = False) -> list[dict[str, Any]]:
    now = now or timezone.now()
    setting, _ = WorkflowSettings.objects.get_or_create(pk=1)
    days = setting.attachment_retention_days
    cutoff = now - timedelta(days=days)
    candidates = list(
        Attachment.objects.filter(
            purged_at__isnull=True,
            issue__status=IssueStatus.CLOSED,
            issue__closed_at__lte=cutoff,
        )
        .exclude(file="")
        .values_list("pk", flat=True)
        .order_by("pk")
    )
    results: list[dict[str, Any]] = []
    actor = None
    for pk in candidates:
        if dry_run:
            attachment = Attachment.objects.select_related("issue").get(pk=pk)
            if _eligible(attachment, cutoff):
                results.append(_summary(attachment, days, attachment.sha256))
            continue
        with transaction.atomic():
            attachment = (
                Attachment.objects.select_for_update(of=("self",))
                .select_related("issue", "issue__organization")
                .get(pk=pk)
            )
            if not _eligible(attachment, cutoff):
                continue
            sha256 = attachment.sha256
            if not sha256:
                try:
                    sha256 = file_sha256(attachment)
                except OSError:
                    # File already missing from storage: record what we know.
                    sha256 = ""
            if actor is None:
                actor = _system_actor()
            storage = attachment.file.storage
            stored_name = str(attachment.file.name)
            summary = _summary(attachment, days, sha256)
            summary["purged_at"] = now.isoformat()
            append_record(
                organization=attachment.issue.organization,
                actor=actor,
                action="ATTACHMENT_PURGED",
                payload=dict(summary),
            )
            attachment.sha256 = sha256
            attachment.purged_at = now
            attachment.file = ""
            attachment.save(update_fields=["sha256", "purged_at", "file"])
            transaction.on_commit(partial(storage.delete, stored_name))
            results.append(summary)
    return results
