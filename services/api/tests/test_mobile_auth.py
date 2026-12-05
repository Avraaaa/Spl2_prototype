"""Mobile bearer-token authentication: issue, expiry, revocation, logout, device tokens,
two-bank isolation, unauthorized users, and deactivation revoking tokens (ADR-0004)."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from domains.accounts import services
from domains.accounts.models import DeviceToken, MobileToken
from domains.accounts.roles import Role

from .conftest import PASSWORD, client_for

pytestmark = pytest.mark.django_db


def mobile_login(username: str, password: str = PASSWORD) -> tuple[APIClient, object]:
    client = APIClient()
    response = client.post(
        "/api/auth/mobile/login/", {"username": username, "password": password}, format="json"
    )
    return client, response


def bearer_client(token: str) -> APIClient:
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


def test_login_issues_token_and_authenticates_requests(officer_a):
    client, response = mobile_login("officer_a")
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["username"] == "officer_a"
    token = body["token"]
    assert MobileToken.objects.filter(user=officer_a).count() == 1

    authed = bearer_client(token)
    me = authed.get("/api/auth/me/")
    assert me.status_code == 200
    assert me.json()["username"] == "officer_a"


def test_invalid_credentials_rejected_without_leaking_cross_tenant_detail(officer_a, officer_b):
    _client, response = mobile_login("officer_a", password="wrong-password")
    assert response.status_code == 401
    assert response.json()["code"] == "invalid_credentials"
    assert MobileToken.objects.count() == 0


def test_unauthorized_user_without_account_cannot_log_in(datasoft):
    from django.contrib.auth.models import User

    bare = User.objects.create_user(username="bare_user", password=PASSWORD)
    _client, response = mobile_login(bare.username)
    assert response.status_code == 401
    assert MobileToken.objects.count() == 0


def test_bogus_or_missing_token_rejected(officer_a):
    client, response = mobile_login("officer_a")
    assert response.status_code == 200
    bogus = bearer_client("not-a-real-token")
    # SessionAuthentication is first in DEFAULT_AUTHENTICATION_CLASSES and issues no
    # challenge header, so DRF reports every unauthenticated case here as 403 (matching
    # the existing session-based convention, see test_ex_02).
    assert bogus.get("/api/auth/me/").status_code == 403

    anon = APIClient()
    assert anon.get("/api/auth/me/").status_code == 403  # no credential at all: unauthenticated


def test_expired_token_is_rejected(officer_a):
    _client, response = mobile_login("officer_a")
    token = response.json()["token"]
    MobileToken.objects.filter(user=officer_a).update(
        expires_at=timezone.now() - timedelta(seconds=1)
    )
    assert bearer_client(token).get("/api/auth/me/").status_code == 403


def test_logout_revokes_only_the_presented_token(officer_a):
    _c1, r1 = mobile_login("officer_a")
    _c2, r2 = mobile_login("officer_a")
    token_a, token_b = r1.json()["token"], r2.json()["token"]
    assert MobileToken.objects.filter(user=officer_a, revoked_at__isnull=True).count() == 2

    client_a = bearer_client(token_a)
    assert client_a.post("/api/auth/mobile/logout/").status_code == 204
    assert client_a.get("/api/auth/me/").status_code == 403
    # The other device's token is untouched.
    assert bearer_client(token_b).get("/api/auth/me/").status_code == 200
    # Idempotent: logging out again with no credential still succeeds.
    assert APIClient().post("/api/auth/mobile/logout/").status_code == 204


def test_deactivation_revokes_all_mobile_tokens_and_deletes_device_tokens(admin, officer_a):
    _c1, r1 = mobile_login("officer_a")
    _c2, r2 = mobile_login("officer_a")
    token_a, token_b = r1.json()["token"], r2.json()["token"]
    bearer_client(token_a).post(
        "/api/auth/mobile/device-token/", {"platform": "ANDROID", "token": "fcm-abc"}, format="json"
    )
    assert DeviceToken.objects.filter(user=officer_a).count() == 1

    admin_client = client_for(admin)
    resp = admin_client.post(f"/api/admin/users/{officer_a.id}/deactivate/")
    assert resp.status_code == 200

    assert not MobileToken.objects.filter(user=officer_a, revoked_at__isnull=True).exists()
    assert DeviceToken.objects.filter(user=officer_a).count() == 0
    assert bearer_client(token_a).get("/api/auth/me/").status_code == 403
    assert bearer_client(token_b).get("/api/auth/me/").status_code == 403


def test_cross_bank_tokens_still_enforce_tenant_isolation(officer_a, officer_b, bank_a, bank_b):
    _ca, ra = mobile_login("officer_a")
    _cb, rb = mobile_login("officer_b")
    client_a = bearer_client(ra.json()["token"])
    client_b = bearer_client(rb.json()["token"])

    assert client_a.get("/api/auth/me/").json()["organization"]["code"] == bank_a.code
    assert client_b.get("/api/auth/me/").json()["organization"]["code"] == bank_b.code
    # Admin-only endpoints stay denied regardless of auth mechanism.
    assert client_a.get("/api/admin/users/").status_code == 403
    assert client_a.get(f"/api/admin/users/{officer_b.id}/").status_code == 403


def test_device_token_register_and_unregister(officer_a):
    _client, response = mobile_login("officer_a")
    client = bearer_client(response.json()["token"])

    reg = client.post(
        "/api/auth/mobile/device-token/", {"platform": "ANDROID", "token": "fcm-xyz"}, format="json"
    )
    assert reg.status_code == 204
    assert DeviceToken.objects.filter(user=officer_a, token="fcm-xyz").exists()

    unreg = client.delete("/api/auth/mobile/device-token/", {"token": "fcm-xyz"}, format="json")
    assert unreg.status_code == 204
    assert not DeviceToken.objects.filter(user=officer_a, token="fcm-xyz").exists()


def test_registering_a_device_token_already_used_elsewhere_moves_it(officer_a, officer_b):
    DeviceToken.objects.create(user=officer_b, platform="ANDROID", token="shared-token")
    services.register_device_token(officer_a, platform="ANDROID", token="shared-token")
    assert not DeviceToken.objects.filter(user=officer_b, token="shared-token").exists()
    assert DeviceToken.objects.filter(user=officer_a, token="shared-token").exists()


def test_temporary_credential_users_cannot_complete_mobile_login(admin, bank_a):
    user, temporary = services.create_user(
        admin,
        organization=bank_a,
        username="new_mobile_user",
        email="new_mobile_user@example.test",
        full_name="New Mobile User",
        roles=[Role.ISSUE_OFFICER],
    )
    _client, response = mobile_login(user.username, password=temporary)
    assert response.status_code == 200  # temporary password itself logs in...
    client = bearer_client(response.json()["token"])
    gate = client.post(
        "/api/auth/mobile/device-token/", {"platform": "ANDROID", "token": "fcm-new"}, format="json"
    )
    assert gate.status_code == 403  # ...but PasswordChangeCompleted still blocks portal access
    assert gate.json()["code"] == "password_change_required"
