from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate
from apps.accounts.models import Company, User
from apps.phase4.models import Conversation

class MetricsApiTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Tenant A", slug="tenant-a")
        self.other = Company.objects.create(name="Tenant B", slug="tenant-b")
        self.user = User.objects.create_user(email="a@example.com", password="SecurePass123!", company=self.company)
        self.factory = APIRequestFactory()
        Conversation.objects.create(company=self.company, wa_id="1")
        Conversation.objects.create(company=self.other, wa_id="2")
    def test_bi_metrics_only_include_current_tenant(self):
        from apps.phase4.views import BusinessMetricsView
        request = self.factory.get("/api/phase4/bi/metrics/")
        force_authenticate(request, self.user)
        response = BusinessMetricsView.as_view()(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["conversations"]["total"], 1)
