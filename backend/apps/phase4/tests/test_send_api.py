from unittest import mock

import httpx
import pytest
from django.test import override_settings

from apps.core.testing import client_for, make_company, make_user
from apps.phase4.models import Conversation


@pytest.fixture
def setup(db):
    a, b = make_company("A", plan="enterprise"), make_company("B", plan="enterprise")
    conv = Conversation.objects.create(company=a, wa_id="5538999")
    return a, b, conv


def test_send_endpoint_roles_tenant_and_config(setup):
    a, b, conv = setup
    staff, viewer = make_user(a, "s@a.com", role="staff"), make_user(a, "v@a.com", role="viewer")
    outsider = make_user(b, "o@b.com")
    url = f"/api/phase4/conversations/{conv.pk}/send/"
    assert client_for(viewer).post(url, {"body": "oi"}, format="json").status_code == 403
    assert client_for(outsider).post(url, {"body": "oi"}, format="json").status_code == 404
    assert client_for(staff).post(url, {"body": ""}, format="json").status_code == 400
    with override_settings(WHATSAPP_ACCESS_TOKEN="", WHATSAPP_TENANT_PHONE_IDS={}):
        assert client_for(staff).post(url, {"body": "oi"}, format="json").status_code == 503
    resp = httpx.Response(200, json={"messages": [{"id": "w1"}]}, request=httpx.Request("POST", "x"))
    with override_settings(WHATSAPP_ACCESS_TOKEN="t", WHATSAPP_TENANT_PHONE_IDS={"P": a.pk}), mock.patch("apps.phase4.services.httpx.post", return_value=resp):
        r = client_for(staff).post(url, {"body": "Olá"}, format="json")
    assert r.status_code == 201 and r.data["status"] == "sent"
    msgs = client_for(staff).get(f"/api/phase4/messages/?conversation={conv.pk}").json()
    assert len(msgs) == 1 and msgs[0]["body"] == "Olá"
    assert client_for(outsider).get(f"/api/phase4/messages/?conversation={conv.pk}").json() == []
