import pytest

from apps.accounts.models import Role
from apps.core.models import AuditLog
from apps.core.testing import client_for, make_company, make_user
from apps.crm.models import Contact, FollowUpTask, Interaction


@pytest.fixture
def world(db):
    a, b = make_company("Empresa A"), make_company("Empresa B")
    return {
        "a": a,
        "b": b,
        "admin_a": make_user(a, "admin@a.com", Role.ADMIN),
        "manager_a": make_user(a, "manager@a.com", Role.MANAGER),
        "staff_a": make_user(a, "staff@a.com", Role.STAFF),
        "viewer_a": make_user(a, "viewer@a.com", Role.VIEWER),
        "admin_b": make_user(b, "admin@b.com", Role.ADMIN),
    }


def contact(company, name="Ana", **extra):
    return Contact.objects.create(company=company, name=name, **extra)


class TestContacts:
    def test_create_assigns_company_from_user_not_from_payload(self, world):
        client = client_for(world["staff_a"])
        res = client.post("/api/crm/contacts/", {"name": "Ana", "company": world["b"].id}, format="json")
        assert res.status_code == 201
        assert Contact.objects.get(pk=res.data["id"]).company == world["a"]
        assert AuditLog.objects.filter(action="contact.created").exists()

    def test_direct_customer_starts_in_won_without_counting_as_sale(self, world):
        client = client_for(world["staff_a"])
        res = client.post("/api/crm/contacts/", {"name": "Cliente", "kind": "customer"}, format="json")
        assert res.data["stage"] == "won"
        assert res.data["won_at"] is None

    def test_stage_cannot_be_set_through_regular_update(self, world):
        c = contact(world["a"])
        client = client_for(world["staff_a"])
        res = client.patch(f"/api/crm/contacts/{c.id}/", {"stage": "won"}, format="json")
        assert res.status_code == 200
        c.refresh_from_db()
        assert c.stage == "new" and c.won_at is None

    def test_list_is_isolated_between_companies(self, world):
        contact(world["a"], "Do A")
        contact(world["b"], "Do B")
        res = client_for(world["viewer_a"]).get("/api/crm/contacts/")
        assert [c["name"] for c in res.data["results"]] == ["Do A"]

    def test_other_company_contact_is_404_for_all_operations(self, world):
        other = contact(world["b"], "Do B")
        client = client_for(world["admin_a"])
        url = f"/api/crm/contacts/{other.id}/"
        assert client.get(url).status_code == 404
        assert client.patch(url, {"name": "x"}, format="json").status_code == 404
        assert client.delete(url).status_code == 404
        assert client.post(f"{url}move/", {"stage": "won"}, format="json").status_code == 404
        other.refresh_from_db()
        assert other.name == "Do B" and other.stage == "new"

    def test_cannot_assign_responsible_from_other_company(self, world):
        client = client_for(world["staff_a"])
        res = client.post(
            "/api/crm/contacts/", {"name": "Ana", "responsible": world["admin_b"].id}, format="json"
        )
        assert res.status_code == 400

    def test_can_assign_responsible_from_own_company(self, world):
        client = client_for(world["staff_a"])
        res = client.post(
            "/api/crm/contacts/", {"name": "Ana", "responsible": world["manager_a"].id}, format="json"
        )
        assert res.status_code == 201
        assert res.data["responsible_name"] == "manager@a.com"

    def test_search_and_filters(self, world):
        contact(world["a"], "Maria Silva", email="maria@x.com", origin="website")
        contact(world["a"], "João Souza", phone="6199999", origin="referral")
        client = client_for(world["viewer_a"])
        assert len(client.get("/api/crm/contacts/?search=maria").data["results"]) == 1
        assert len(client.get("/api/crm/contacts/?search=6199").data["results"]) == 1
        assert len(client.get("/api/crm/contacts/?origin=referral").data["results"]) == 1

    def test_viewer_is_read_only(self, world):
        c = contact(world["a"])
        client = client_for(world["viewer_a"])
        assert client.get("/api/crm/contacts/").status_code == 200
        assert client.post("/api/crm/contacts/", {"name": "x"}, format="json").status_code == 403
        assert client.patch(f"/api/crm/contacts/{c.id}/", {"name": "x"}, format="json").status_code == 403
        assert client.post(f"/api/crm/contacts/{c.id}/move/", {"stage": "won"}, format="json").status_code == 403

    def test_delete_requires_manager(self, world):
        c = contact(world["a"])
        assert client_for(world["staff_a"]).delete(f"/api/crm/contacts/{c.id}/").status_code == 403
        assert client_for(world["manager_a"]).delete(f"/api/crm/contacts/{c.id}/").status_code == 204
        assert not Contact.objects.filter(pk=c.id).exists()

    def test_negative_deal_value_rejected(self, world):
        res = client_for(world["staff_a"]).post("/api/crm/contacts/", {"name": "x", "deal_value": "-5"}, format="json")
        assert res.status_code == 400


class TestPipeline:
    def test_move_to_won_sets_customer_and_date(self, world):
        c = contact(world["a"], deal_value=1500)
        res = client_for(world["staff_a"]).post(f"/api/crm/contacts/{c.id}/move/", {"stage": "won"}, format="json")
        assert res.status_code == 200
        c.refresh_from_db()
        assert c.stage == "won" and c.kind == "customer" and c.won_at is not None
        assert AuditLog.objects.filter(action="contact.moved").exists()

    def test_move_out_of_won_clears_sale_date(self, world):
        c = contact(world["a"])
        client = client_for(world["staff_a"])
        client.post(f"/api/crm/contacts/{c.id}/move/", {"stage": "won"}, format="json")
        client.post(f"/api/crm/contacts/{c.id}/move/", {"stage": "negotiating"}, format="json")
        c.refresh_from_db()
        assert c.stage == "negotiating" and c.won_at is None

    def test_move_to_lost_keeps_reason_only_for_lost(self, world):
        c = contact(world["a"])
        client = client_for(world["staff_a"])
        client.post(f"/api/crm/contacts/{c.id}/move/", {"stage": "lost", "lost_reason": "Preço"}, format="json")
        c.refresh_from_db()
        assert c.lost_reason == "Preço"
        client.post(f"/api/crm/contacts/{c.id}/move/", {"stage": "new"}, format="json")
        c.refresh_from_db()
        assert c.lost_reason == ""

    def test_move_rejects_invalid_stage(self, world):
        c = contact(world["a"])
        res = client_for(world["staff_a"]).post(f"/api/crm/contacts/{c.id}/move/", {"stage": "xyz"}, format="json")
        assert res.status_code == 400

    def test_board_groups_by_stage_with_real_counts_and_isolation(self, world):
        contact(world["a"], "n1", deal_value=100)
        contact(world["a"], "n2", deal_value=50)
        c3 = contact(world["a"], "p1", deal_value=900)
        c3.move_to("proposal_sent")
        contact(world["b"], "outra empresa", deal_value=99999)
        res = client_for(world["viewer_a"]).get("/api/crm/contacts/board/")
        cols = {c["stage"]: c for c in res.data["columns"]}
        assert [c["stage"] for c in res.data["columns"]] == [
            "new", "first_contact", "negotiating", "proposal_sent", "won", "lost",
        ]
        assert cols["new"]["count"] == 2 and cols["new"]["total_value"] == "150.00"
        assert cols["proposal_sent"]["count"] == 1 and cols["proposal_sent"]["total_value"] == "900.00"
        assert cols["won"]["count"] == 0


class TestInteractionsAndTasks:
    def test_interaction_records_author_and_company(self, world):
        c = contact(world["a"])
        res = client_for(world["staff_a"]).post(
            "/api/crm/interactions/", {"contact": c.id, "type": "call", "content": "Ligou"}, format="json"
        )
        assert res.status_code == 201
        i = Interaction.objects.get(pk=res.data["id"])
        assert i.author == world["staff_a"] and i.company == world["a"]

    def test_cannot_attach_interaction_to_other_company_contact(self, world):
        other = contact(world["b"])
        res = client_for(world["staff_a"]).post(
            "/api/crm/interactions/", {"contact": other.id, "content": "x"}, format="json"
        )
        assert res.status_code == 400
        assert not Interaction.objects.exists()

    def test_interactions_cannot_be_edited(self, world):
        c = contact(world["a"])
        i = Interaction.objects.create(company=world["a"], contact=c, author=world["staff_a"], content="orig")
        res = client_for(world["admin_a"]).patch(f"/api/crm/interactions/{i.id}/", {"content": "x"}, format="json")
        assert res.status_code == 405

    def test_interaction_list_filtered_by_contact_and_isolated(self, world):
        c1, c2 = contact(world["a"], "c1"), contact(world["a"], "c2")
        other = contact(world["b"], "o")
        for c in (c1, c2, other):
            Interaction.objects.create(company=c.company, contact=c, content=c.name)
        res = client_for(world["viewer_a"]).get(f"/api/crm/interactions/?contact={c1.id}")
        assert [i["content"] for i in res.data["results"]] == ["c1"]
        assert len(client_for(world["viewer_a"]).get("/api/crm/interactions/").data["results"]) == 2

    def test_task_done_sets_and_clears_timestamp(self, world):
        c = contact(world["a"])
        client = client_for(world["staff_a"])
        task = client.post("/api/crm/tasks/", {"contact": c.id, "title": "Ligar", "due_date": "2030-01-01"}, format="json").data
        res = client.patch(f"/api/crm/tasks/{task['id']}/", {"done": True}, format="json")
        assert res.data["done"] is True and res.data["done_at"] is not None
        res = client.patch(f"/api/crm/tasks/{task['id']}/", {"done": False}, format="json")
        assert res.data["done_at"] is None

    def test_cannot_create_task_for_other_company_contact_or_assign_foreign_user(self, world):
        mine, other = contact(world["a"]), contact(world["b"])
        client = client_for(world["staff_a"])
        assert client.post("/api/crm/tasks/", {"contact": other.id, "title": "x"}, format="json").status_code == 400
        res = client.post(
            "/api/crm/tasks/", {"contact": mine.id, "title": "x", "assigned_to": world["admin_b"].id}, format="json"
        )
        assert res.status_code == 400
        assert not FollowUpTask.objects.exists()

    def test_task_filters(self, world):
        c = contact(world["a"])
        FollowUpTask.objects.create(company=world["a"], contact=c, title="mine", assigned_to=world["staff_a"])
        FollowUpTask.objects.create(company=world["a"], contact=c, title="done", done=True)
        client = client_for(world["staff_a"])
        assert [t["title"] for t in client.get("/api/crm/tasks/?mine=1").data["results"]] == ["mine"]
        assert [t["title"] for t in client.get("/api/crm/tasks/?done=1").data["results"]] == ["done"]


class TestPlanGating:
    def test_company_without_subscription_is_blocked(self, db):
        company = make_company("Sem plano", subscribed=False)
        user = make_user(company, "x@x.com")
        assert client_for(user).get("/api/crm/contacts/").status_code == 403

    def test_starter_has_crm_and_customers(self, db):
        company = make_company("Starter", plan="starter")
        user = make_user(company, "x@x.com")
        assert client_for(user).get("/api/crm/contacts/").status_code == 200


# ---- Revisão de segurança (/seguro): filtro não numérico não pode dar 500 ----
@pytest.mark.django_db
@pytest.mark.parametrize("url", ["/api/crm/contacts/?responsible=abc", "/api/crm/interactions/?contact=abc", "/api/crm/tasks/?contact=abc"])
def test_filtro_nao_numerico_devolve_400(url):
    from rest_framework.test import APIClient
    from apps.accounts.models import Company, User

    company = Company.objects.create(name="F", slug="f")
    user = User.objects.create_user(email="f@a.com", password="Senha-Forte-12345", company=company, role="admin")
    from apps.billing.services import start_trial
    start_trial(company)
    c = APIClient(raise_request_exception=False); c.force_authenticate(user)
    assert c.get(url).status_code == 400
