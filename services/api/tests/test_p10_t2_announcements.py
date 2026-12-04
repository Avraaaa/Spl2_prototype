from datetime import timedelta

import pytest
from django.utils import timezone

from domains.products.models import Product
from tests.conftest import client_for


@pytest.mark.django_db
def test_active_announcements_are_scoped_and_in_window(admin, officer_a, officer_b, bank_a, bank_b):
    from domains.announcements.models import Announcement

    product = Product.objects.create(name="Portal")
    now = timezone.now()
    shared = Announcement.objects.create(
        title="Planned work",
        body="Synthetic maintenance",
        severity="MAINTENANCE",
        product=product,
        starts_at=now - timedelta(hours=1),
        created_by=admin,
    )
    targeted = Announcement.objects.create(
        title="Bank A notice",
        body="Synthetic notice",
        severity="KNOWN_ISSUE",
        starts_at=now - timedelta(hours=1),
        created_by=admin,
    )
    targeted.organizations.add(bank_a)
    other_bank = Announcement.objects.create(
        title="Other bank notice",
        body="Synthetic private notice",
        severity="INFO",
        starts_at=now - timedelta(hours=1),
        created_by=admin,
    )
    other_bank.organizations.add(bank_b)
    expired = Announcement.objects.create(
        title="Expired",
        body="Old notice",
        severity="OUTAGE",
        starts_at=now - timedelta(days=2),
        ends_at=now - timedelta(days=1),
        created_by=admin,
    )
    future = Announcement.objects.create(
        title="Future",
        body="Later notice",
        severity="INFO",
        starts_at=now + timedelta(days=1),
        created_by=admin,
    )
    other_product = Product.objects.create(name="Cards")
    other = Announcement.objects.create(
        title="Other product",
        body="Synthetic notice",
        severity="OUTAGE",
        product=other_product,
        starts_at=now - timedelta(hours=1),
        created_by=admin,
    )
    inactive = Announcement.objects.create(
        title="Inactive",
        body="Hidden",
        severity="INFO",
        starts_at=now - timedelta(hours=1),
        created_by=admin,
        is_active=False,
    )

    response_a = client_for(officer_a).get("/api/announcements/active/")
    response_b = client_for(officer_b).get("/api/announcements/active/")
    assert response_a.status_code == response_b.status_code == 200
    assert {item["id"] for item in response_a.data} == {shared.id, targeted.id, other.id}
    assert {item["id"] for item in response_b.data} == {shared.id, other.id, other_bank.id}
    assert not {expired.id, future.id, other_bank.id} & {item["id"] for item in response_a.data}
    assert inactive.id not in {item["id"] for item in response_a.data}
    assert "organization_ids" not in response_a.data[0]
    assert "created_by" not in response_a.data[0]
    filtered = client_for(officer_a).get(f"/api/announcements/active/?product={product.id}")
    assert {item["id"] for item in filtered.data} == {shared.id, targeted.id}
    assert other.id not in {item["id"] for item in filtered.data}
    assert {item["id"] for item in filtered.data} == {shared.id, targeted.id}
    assert client_for(officer_a).get("/api/announcements/").status_code == 403


@pytest.mark.django_db
def test_staff_can_manage_announcements_and_list_inactive(admin, support, officer_a, bank_a):
    from domains.announcements.models import Announcement

    product = Product.objects.create(name="Payments")
    create = client_for(admin).post(
        "/api/announcements/",
        {
            "title": "Known delay",
            "body": "Synthetic details",
            "severity": "KNOWN_ISSUE",
            "product": product.id,
            "organization_ids": [bank_a.id],
            "starts_at": timezone.now().isoformat(),
            "is_active": False,
        },
        format="json",
    )
    assert create.status_code == 201
    assert Announcement.objects.filter(title="Known delay", created_by=admin).exists()
    assert client_for(support).get("/api/announcements/").status_code == 200
    assert client_for(officer_a).post("/api/announcements/", {}, format="json").status_code == 403
    assert (
        client_for(officer_a)
        .patch(f"/api/announcements/{create.data['id']}/", {"title": "No"}, format="json")
        .status_code
        == 403
    )


@pytest.mark.django_db
def test_targeted_multi_bank_announcement_does_not_disclose_other_bank(
    admin, officer_a, bank_a, bank_b
):
    from domains.announcements.models import Announcement

    announcement = Announcement.objects.create(
        title="Private work",
        body="Synthetic message",
        severity="OUTAGE",
        starts_at=timezone.now() - timedelta(minutes=1),
        created_by=admin,
    )
    announcement.organizations.add(bank_a, bank_b)
    response = client_for(officer_a).get("/api/announcements/active/")
    assert response.status_code == 200
    assert response.data[0]["id"] == announcement.id
    assert "organization_ids" not in response.data[0]
    assert "created_by" not in response.data[0]


@pytest.mark.django_db
def test_active_invalid_product_is_bad_request_and_staff_filters_are_documented(support, officer_a):
    assert client_for(officer_a).get("/api/announcements/active/?product=bad").status_code == 400
    assert client_for(support).get("/api/announcements/?product=bad").status_code == 400


@pytest.mark.django_db
def test_staff_can_patch_and_reactivate_announcement(admin, support):
    from domains.announcements.models import Announcement

    announcement = Announcement.objects.create(
        title="Update",
        body="Synthetic",
        severity="INFO",
        starts_at=timezone.now(),
        created_by=admin,
        is_active=False,
    )
    client = client_for(support)
    response = client.patch(
        f"/api/announcements/{announcement.id}/", {"is_active": True}, format="json"
    )
    assert response.status_code == 200
    announcement.refresh_from_db()
    assert announcement.is_active is True


@pytest.mark.django_db
def test_active_announcements_requires_authenticated_user():
    from rest_framework.test import APIClient

    assert APIClient().get("/api/announcements/active/").status_code == 403
