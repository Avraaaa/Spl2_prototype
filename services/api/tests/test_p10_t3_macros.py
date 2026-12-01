import pytest

from domains.audit.models import AuditRecord
from domains.issues.models import Issue, IssueStatus
from domains.macros.models import ReplyTemplate
from domains.products.models import Product

from .conftest import client_for

pytestmark = pytest.mark.django_db


@pytest.fixture
def issue_a(bank_a, officer_a, support):
    product = Product.objects.create(name="Synthetic Product")
    return Issue.objects.create(
        organization=bank_a,
        created_by=officer_a,
        submitted_by=officer_a,
        status=IssueStatus.IN_PROGRESS,
        title="Synthetic payment issue",
        reference="SR-MACRO-1",
        product=product,
    )


@pytest.fixture
def issue_b(bank_b, officer_b):
    return Issue.objects.create(
        organization=bank_b,
        created_by=officer_b,
        submitted_by=officer_b,
        status=IssueStatus.SUBMITTED,
        title="Synthetic second-bank request",
        reference="SR-MACRO-2",
    )


def test_staff_template_crud_and_private_visibility(datasoft, support, admin, issue_a):
    support_client = client_for(support)
    admin_client = client_for(admin)
    created = support_client.post(
        "/api/macros/templates/",
        {"name": "My reply", "body": "Hello {{requester_name}}", "category": "General"},
        format="json",
    )
    assert created.status_code == 201
    template_id = created.data["id"]
    assert created.data["owner"] == support.pk
    assert not created.data["is_shared"]
    secret = support_client.post(
        "/api/macros/templates/",
        {"name": "Safe reply", "body": "Your OTP is 123456", "category": "General"},
        format="json",
    )
    assert secret.status_code == 201
    assert "123456" not in secret.data["body"]
    assert template_id not in [row["id"] for row in admin_client.get("/api/macros/templates/").data]
    assert admin_client.get(f"/api/macros/templates/{template_id}/").status_code == 404

    shared = support_client.post(
        "/api/macros/templates/",
        {
            "name": "Shared",
            "body": "We are checking this.",
            "category": "General",
            "is_shared": True,
        },
        format="json",
    )
    assert shared.status_code == 201
    assert shared.data["owner"] == support.pk
    assert any(
        row["id"] == shared.data["id"] for row in admin_client.get("/api/macros/templates/").data
    )
    assert (
        support_client.patch(
            f"/api/macros/templates/{template_id}/", {"name": "Updated"}, format="json"
        ).status_code
        == 200
    )
    assert (
        admin_client.patch(
            f"/api/macros/templates/{shared.data['id']}/", {"name": "Changed"}, format="json"
        ).status_code
        == 403
    )
    assert support_client.delete(f"/api/macros/templates/{template_id}/").status_code == 204
    assert admin_client.get(f"/api/macros/templates/{template_id}/").status_code == 404
    assert AuditRecord.objects.filter(
        organization=datasoft, actor=support, action="reply_template_created"
    ).exists()


def test_bank_users_are_denied_on_every_template_endpoint(officer_a, issue_a):
    template = ReplyTemplate.objects.create(
        name="Shared", body="Hello", category="General", is_shared=True
    )
    bank = client_for(officer_a)
    assert bank.get("/api/macros/templates/").status_code == 403
    assert (
        bank.post("/api/macros/templates/", {"name": "x", "body": "x"}, format="json").status_code
        == 403
    )
    assert bank.get(f"/api/macros/templates/{template.pk}/").status_code == 403
    assert (
        bank.patch(
            f"/api/macros/templates/{template.pk}/", {"name": "Changed"}, format="json"
        ).status_code
        == 403
    )
    assert bank.delete(f"/api/macros/templates/{template.pk}/").status_code == 403
    assert (
        bank.post(
            f"/api/macros/templates/{template.pk}/render/", {"issue": issue_a.pk}, format="json"
        ).status_code
        == 403
    )


def test_render_placeholders_and_issue_tenant_scope(
    issue_a, issue_b, support, officer_a, officer_b
):
    template = ReplyTemplate.objects.create(
        name="Context",
        body="{{reference}} {{title}} {{bank}} {{product}} {{requester_name}} {{status}} {{unknown}}",
        category="General",
        is_shared=True,
    )
    url = f"/api/macros/templates/{template.pk}/render/"
    rendered = client_for(support).post(url, {"issue": issue_a.pk}, format="json")
    assert rendered.status_code == 200
    assert "SR-MACRO-1 Synthetic payment issue" in rendered.data["body"]
    assert "Northwind Demo Bank" in rendered.data["body"]
    assert "Synthetic Product" in rendered.data["body"]
    assert officer_a.account.full_name in rendered.data["body"]
    assert "IN_PROGRESS" in rendered.data["body"]
    assert "{{unknown}}" in rendered.data["body"]
    other_bank = client_for(support).post(url, {"issue": issue_b.pk}, format="json")
    assert "Riverstone Demo Bank" in other_bank.data["body"]
    assert client_for(officer_a).get("/api/macros/templates/").status_code == 403
    assert client_for(officer_a).post(url, {"issue": issue_a.pk}, format="json").status_code == 403
    assert client_for(officer_b).post(url, {"issue": issue_a.pk}, format="json").status_code == 403
    assert client_for(support).post(url, {"issue": 999999}, format="json").status_code == 404


def test_seeded_shared_templates_are_available(datasoft, support):
    assert ReplyTemplate.objects.filter(is_shared=True, owner__isnull=True).count() >= 4
    response = client_for(support).get("/api/macros/templates/")
    assert response.status_code == 200
    assert {
        "Need more information",
        "Steps to reproduce",
        "Ready for verification",
        "Fix delivered",
    }.issubset({row["name"] for row in response.data})
