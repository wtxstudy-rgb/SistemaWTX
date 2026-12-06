import hashlib, hmac, json
from django.test import TestCase, override_settings
from apps.accounts.models import Company
from apps.phase4.models import KnowledgeDocument, AutomationRule, AutomationRun, Conversation, Message
from apps.phase4.services import index_document, retrieve, execute_rule, verify_whatsapp_signature, ingest_whatsapp_message

class Phase4ServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.company = Company.objects.create(name="Tenant One", slug="tenant-one")
        cls.other = Company.objects.create(name="Tenant Two", slug="tenant-two")
    def test_index_and_retrieve_are_tenant_scoped_with_citation(self):
        doc = KnowledgeDocument.objects.create(company=self.company, title="Política", source="manual.pdf", content="Reembolso ocorre em sete dias.")
        self.assertEqual(index_document(doc), 1)
        self.assertEqual(retrieve(self.company, "reembolso dias")[0]["citation"], "manual.pdf")
        self.assertEqual(retrieve(self.other, "reembolso"), [])
    def test_automation_idempotency_and_allowlisted_action(self):
        rule = AutomationRule.objects.create(company=self.company, name="Tag", trigger="manual", action="tag_conversation", parameters={"tag":"vip"})
        c = Conversation.objects.create(company=self.company, wa_id="123")
        payload = {"conversation_id": c.pk}
        run, created = execute_rule(company=self.company, rule=rule, idempotency_key="event-1", payload=payload)
        again, created2 = execute_rule(company=self.company, rule=rule, idempotency_key="event-1", payload=payload)
        c.refresh_from_db()
        self.assertTrue(created); self.assertFalse(created2); self.assertEqual(run.pk, again.pk); self.assertEqual(c.tags, ["vip"])
    def test_webhook_signature_and_message_deduplication(self):
        body = b'{"ok":true}'
        with override_settings(WHATSAPP_APP_SECRET="secret"):
            sig = "sha256=" + hmac.new(b"secret", body, hashlib.sha256).hexdigest()
            self.assertTrue(verify_whatsapp_signature(body, sig))
            self.assertFalse(verify_whatsapp_signature(body, "sha256=bad"))
        c, m, created = ingest_whatsapp_message(company=self.company, wa_id="555", body="Oi", provider_id="wamid-1")
        c2, m2, created2 = ingest_whatsapp_message(company=self.company, wa_id="555", body="Oi duplicada", provider_id="wamid-1")
        self.assertTrue(created); self.assertFalse(created2); self.assertEqual(m.pk, m2.pk); self.assertEqual(Message.objects.for_company(self.company).count(), 1)


import httpx
from unittest import mock
from apps.phase4.services import fire_trigger, send_whatsapp, send_whatsapp_template, apply_whatsapp_status, IntegrationNotConfigured, IntegrationError
from apps.accounts.models import User


class Phase4CompletionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.company = Company.objects.create(name="Tenant One", slug="t1")
        cls.other = Company.objects.create(name="Tenant Two", slug="t2")
        cls.user = User.objects.create_user(email="a@x.com", password="Senha-Forte-123", company=cls.company)
        cls.outsider = User.objects.create_user(email="b@x.com", password="Senha-Forte-123", company=cls.other)

    def conv(self):
        return Conversation.objects.create(company=self.company, wa_id="5538999")

    def test_trigger_runs_matching_rules_once_per_event(self):
        AutomationRule.objects.create(company=self.company, name="tag", trigger="message_received", action="tag_conversation", parameters={"tag": "novo"})
        AutomationRule.objects.create(company=self.company, name="off", trigger="message_received", action="tag_conversation", parameters={"tag": "x"}, enabled=False)
        AutomationRule.objects.create(company=self.other, name="alheia", trigger="message_received", action="tag_conversation", parameters={"tag": "vazou"})
        c = self.conv()
        for _ in range(2):
            fire_trigger(company=self.company, trigger="message_received", payload={"conversation_id": c.pk}, event_key="m1")
        c.refresh_from_db()
        self.assertEqual(c.tags, ["novo"])
        self.assertEqual(AutomationRun.objects.for_company(self.company).count(), 1)

    def test_assign_only_to_user_of_same_company(self):
        c = self.conv()
        ok = AutomationRule.objects.create(company=self.company, name="a", trigger="manual", action="assign_conversation", parameters={"user_id": self.user.pk})
        bad = AutomationRule.objects.create(company=self.company, name="b", trigger="manual", action="assign_conversation", parameters={"user_id": self.outsider.pk})
        execute_rule(company=self.company, rule=ok, idempotency_key="k1", payload={"conversation_id": c.pk})
        c.refresh_from_db(); self.assertEqual(c.assigned_to_id, self.user.pk)
        c.assigned_to = None; c.save()
        runs = fire_trigger(company=self.company, trigger="manual", payload={"conversation_id": c.pk}, event_key="e")
        failed = [r for r in runs if r.rule_id == bad.pk][0]
        c.refresh_from_db()
        self.assertEqual(failed.status, "failed"); self.assertIn(c.assigned_to_id, (self.user.pk, None)); self.assertNotEqual(c.assigned_to_id, self.outsider.pk)

    def test_failed_automation_is_recorded_not_raised(self):
        AutomationRule.objects.create(company=self.company, name="t", trigger="message_received", action="send_template", parameters={"template": "oi"})
        runs = fire_trigger(company=self.company, trigger="message_received", payload={"conversation_id": self.conv().pk}, event_key="m9")
        self.assertEqual(runs[0].status, "failed")

    @override_settings(WHATSAPP_ACCESS_TOKEN="", WHATSAPP_TENANT_PHONE_IDS={})
    def test_send_requires_configuration(self):
        with self.assertRaises(IntegrationNotConfigured):
            send_whatsapp(conversation=self.conv(), body="oi")
        self.assertEqual(Message.objects.count(), 0)

    def _cfg(self):
        return override_settings(WHATSAPP_ACCESS_TOKEN="tok", WHATSAPP_TENANT_PHONE_IDS={"PHONE1": self.company.pk})

    def test_send_uses_tenant_phone_id_and_records_message(self):
        resp = httpx.Response(200, json={"messages": [{"id": "wamid.OUT1"}]}, request=httpx.Request("POST", "x"))
        with self._cfg(), mock.patch("apps.phase4.services.httpx.post", return_value=resp) as post:
            msg = send_whatsapp(conversation=self.conv(), body="Olá!")
        url = post.call_args.args[0]; kw = post.call_args.kwargs
        self.assertTrue(url.endswith("/PHONE1/messages")); self.assertEqual(kw["json"]["to"], "5538999"); self.assertEqual(kw["headers"]["Authorization"], "Bearer tok")
        self.assertEqual((msg.status, msg.provider_message_id, msg.direction), ("sent", "wamid.OUT1", "outbound"))

    def test_send_failure_is_recorded_without_leaking_token(self):
        resp = httpx.Response(400, json={"error": {"message": "Re-engagement message"}}, request=httpx.Request("POST", "x"))
        with self._cfg(), mock.patch("apps.phase4.services.httpx.post", return_value=resp):
            with self.assertRaises(IntegrationError) as cm:
                send_whatsapp(conversation=self.conv(), body="oi")
        self.assertNotIn("tok", str(cm.exception))
        self.assertEqual(Message.objects.get().status, "failed")

    def test_template_action_sends(self):
        resp = httpx.Response(200, json={"messages": [{"id": "wamid.T"}]}, request=httpx.Request("POST", "x"))
        c = self.conv()
        rule = AutomationRule.objects.create(company=self.company, name="t", trigger="manual", action="send_template", parameters={"template": "boas_vindas"})
        with self._cfg(), mock.patch("apps.phase4.services.httpx.post", return_value=resp) as post:
            execute_rule(company=self.company, rule=rule, idempotency_key="t1", payload={"conversation_id": c.pk})
        self.assertEqual(post.call_args.kwargs["json"]["template"]["name"], "boas_vindas")

    def test_status_updates_never_regress(self):
        c = self.conv()
        m = Message.objects.create(company=self.company, conversation=c, direction="outbound", provider_message_id="w1", status="sent")
        self.assertTrue(apply_whatsapp_status(company=self.company, provider_id="w1", status="read"))
        self.assertFalse(apply_whatsapp_status(company=self.company, provider_id="w1", status="delivered"))
        self.assertFalse(apply_whatsapp_status(company=self.other, provider_id="w1", status="failed"))
        m.refresh_from_db(); self.assertEqual(m.status, "read")


class Phase4WebhookFlowTests(TestCase):
    def test_webhook_fires_triggers_once_and_applies_status(self):
        from rest_framework.test import APIClient
        company = Company.objects.create(name="W", slug="w")
        AutomationRule.objects.create(company=company, name="tag", trigger="message_received", action="tag_conversation", parameters={"tag": "inbound"})
        AutomationRule.objects.create(company=company, name="tag2", trigger="conversation_opened", action="tag_conversation", parameters={"tag": "aberta"})
        body = json.dumps({"entry": [{"changes": [{"value": {"metadata": {"phone_number_id": "P1"}, "messages": [{"id": "wamid.IN1", "from": "5538111", "type": "text", "text": {"body": "oi"}}]}}]}]}).encode()
        with override_settings(WHATSAPP_APP_SECRET="s", WHATSAPP_TENANT_PHONE_IDS={"P1": company.pk}):
            sig = "sha256=" + hmac.new(b"s", body, hashlib.sha256).hexdigest()
            for _ in range(2):  # reentrega do webhook
                r = APIClient().post("/api/phase4/integrations/whatsapp/webhook/", data=body, content_type="application/json", HTTP_X_HUB_SIGNATURE_256=sig)
                self.assertEqual(r.status_code, 200)
        conv = Conversation.objects.for_company(company).get()
        self.assertEqual(sorted(conv.tags), ["aberta", "inbound"])
        self.assertEqual(AutomationRun.objects.for_company(company).count(), 2)
