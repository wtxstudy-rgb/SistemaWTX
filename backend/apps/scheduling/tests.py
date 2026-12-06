from datetime import datetime, time, timedelta

import pytest
from django.utils import timezone

from apps.accounts.models import Role
from apps.core.testing import client_for, make_company, make_user
from apps.crm.models import Contact
from apps.scheduling.models import Appointment, Professional, Service, WorkingHours

TZ = timezone.get_current_timezone()


def local(day, hh, mm=0):
    return timezone.make_aware(datetime.combine(day, time(hh, mm)), TZ)


def next_weekday(weekday, weeks_ahead=1):
    today = timezone.localdate()
    days = (weekday - today.weekday()) % 7 + 7 * weeks_ahead
    return today + timedelta(days=days)


@pytest.fixture
def world(db):
    a, b = make_company("Clínica A"), make_company("Clínica B")
    w = {
        "a": a,
        "b": b,
        "admin_a": make_user(a, "admin@a.com", Role.ADMIN),
        "manager_a": make_user(a, "manager@a.com", Role.MANAGER),
        "staff_a": make_user(a, "staff@a.com", Role.STAFF),
        "viewer_a": make_user(a, "viewer@a.com", Role.VIEWER),
        "admin_b": make_user(b, "admin@b.com", Role.ADMIN),
    }
    w["service"] = Service.objects.create(company=a, name="Consulta", duration_minutes=60, price=200)
    w["pro"] = Professional.objects.create(company=a, name="Dra. Lia")
    w["pro"].services.add(w["service"])
    # Segunda a sexta, 09h-12h e 14h-18h (intervalo de almoço).
    for weekday in range(5):
        for start, end in ((9, 12), (14, 18)):
            WorkingHours.objects.create(
                company=a, professional=w["pro"], weekday=weekday, start_time=time(start), end_time=time(end)
            )
    w["monday"] = next_weekday(0)
    return w


def book(client, world, start, **extra):
    payload = {"service": world["service"].id, "professional": world["pro"].id, "start": start.isoformat(), **extra}
    return client.post("/api/scheduling/appointments/", payload, format="json")


class TestAvailability:
    def test_slots_follow_working_hours_and_service_duration(self, world):
        res = client_for(world["staff_a"]).get(
            f"/api/scheduling/availability/?service={world['service'].id}&date={world['monday']}"
        )
        assert res.status_code == 200
        slots = res.data["professionals"][0]["slots"]
        starts = [datetime.fromisoformat(s).astimezone(TZ).strftime("%H:%M") for s in slots]
        # Serviço de 60 min em blocos 09-12 e 14-18, passo de 30 min.
        assert starts == ["09:00", "09:30", "10:00", "10:30", "11:00", "14:00", "14:30", "15:00", "15:30", "16:00", "16:30", "17:00"]

    def test_booked_slot_and_overlaps_disappear(self, world):
        book(client_for(world["staff_a"]), world, local(world["monday"], 10))
        res = client_for(world["staff_a"]).get(
            f"/api/scheduling/availability/?service={world['service'].id}&date={world['monday']}"
        )
        starts = [datetime.fromisoformat(s).astimezone(TZ).strftime("%H:%M") for s in res.data["professionals"][0]["slots"]]
        assert "10:00" not in starts and "09:30" not in starts and "10:30" not in starts
        assert "09:00" in starts and "11:00" in starts

    def test_canceled_appointment_frees_the_slot(self, world):
        client = client_for(world["staff_a"])
        appt = book(client, world, local(world["monday"], 10)).data
        client.post(f"/api/scheduling/appointments/{appt['id']}/status/", {"status": "canceled"}, format="json")
        res = client.get(f"/api/scheduling/availability/?service={world['service'].id}&date={world['monday']}")
        starts = [datetime.fromisoformat(s).astimezone(TZ).strftime("%H:%M") for s in res.data["professionals"][0]["slots"]]
        assert "10:00" in starts

    def test_weekend_has_no_slots(self, world):
        saturday = next_weekday(5)
        res = client_for(world["staff_a"]).get(
            f"/api/scheduling/availability/?service={world['service'].id}&date={saturday}"
        )
        assert res.data["professionals"][0]["slots"] == []

    def test_invalid_params(self, world):
        client = client_for(world["staff_a"])
        assert client.get(f"/api/scheduling/availability/?service={world['service'].id}&date=hoje").status_code == 400
        assert client.get(f"/api/scheduling/availability/?service=999999&date={world['monday']}").status_code == 400

    def test_cannot_query_availability_for_other_company_service(self, world):
        other = Service.objects.create(company=world["b"], name="Outro", duration_minutes=30)
        res = client_for(world["staff_a"]).get(f"/api/scheduling/availability/?service={other.id}&date={world['monday']}")
        assert res.status_code == 400


class TestBooking:
    def test_book_computes_end_from_service_duration(self, world):
        res = book(client_for(world["staff_a"]), world, local(world["monday"], 9))
        assert res.status_code == 201
        assert res.data["status"] == "scheduled"
        assert datetime.fromisoformat(res.data["end"]).astimezone(TZ).hour == 10

    def test_double_booking_is_rejected(self, world):
        client = client_for(world["staff_a"])
        assert book(client, world, local(world["monday"], 10)).status_code == 201
        assert book(client, world, local(world["monday"], 10)).status_code == 400
        assert book(client, world, local(world["monday"], 10, 30)).status_code == 400  # sobreposição parcial
        assert book(client, world, local(world["monday"], 11)).status_code == 201  # encosta, não sobrepõe
        assert Appointment.objects.count() == 2

    def test_outside_working_hours_is_rejected(self, world):
        client = client_for(world["staff_a"])
        assert book(client, world, local(world["monday"], 8)).status_code == 400
        assert book(client, world, local(world["monday"], 12)).status_code == 400  # intervalo de almoço
        assert book(client, world, local(world["monday"], 17, 30)).status_code == 400  # termina após o expediente
        assert book(client, world, local(next_weekday(5), 10)).status_code == 400  # sábado

    def test_past_time_is_rejected(self, world):
        yesterday = timezone.localdate() - timedelta(days=1)
        assert book(client_for(world["staff_a"]), world, local(yesterday, 10)).status_code == 400

    def test_professional_must_offer_service(self, world):
        other = Service.objects.create(company=world["a"], name="Retorno", duration_minutes=30)
        res = client_for(world["staff_a"]).post(
            "/api/scheduling/appointments/",
            {"service": other.id, "professional": world["pro"].id, "start": local(world["monday"], 9).isoformat()},
            format="json",
        )
        assert res.status_code == 400

    def test_inactive_professional_or_service_rejected(self, world):
        world["pro"].is_active = False
        world["pro"].save()
        assert book(client_for(world["staff_a"]), world, local(world["monday"], 9)).status_code == 400

    def test_cannot_use_other_company_resources_or_contact(self, world):
        svc_b = Service.objects.create(company=world["b"], name="B", duration_minutes=30)
        pro_b = Professional.objects.create(company=world["b"], name="B")
        contact_b = Contact.objects.create(company=world["b"], name="Cliente B")
        client = client_for(world["staff_a"])
        start = local(world["monday"], 9).isoformat()
        assert client.post("/api/scheduling/appointments/", {"service": svc_b.id, "professional": world["pro"].id, "start": start}, format="json").status_code == 400
        assert client.post("/api/scheduling/appointments/", {"service": world["service"].id, "professional": pro_b.id, "start": start}, format="json").status_code == 400
        assert book(client, world, local(world["monday"], 9), contact=contact_b.id).status_code == 400
        assert not Appointment.objects.exists()

    def test_link_contact_from_own_company(self, world):
        c = Contact.objects.create(company=world["a"], name="Paciente")
        res = book(client_for(world["staff_a"]), world, local(world["monday"], 9), contact=c.id)
        assert res.status_code == 201 and res.data["contact_name"] == "Paciente"

    def test_reschedule_checks_conflicts_but_ignores_itself(self, world):
        client = client_for(world["staff_a"])
        first = book(client, world, local(world["monday"], 9)).data
        book(client, world, local(world["monday"], 11))
        url = f"/api/scheduling/appointments/{first['id']}/"
        # Mesmo horário (ele mesmo) e novo horário livre: ok. Horário ocupado: 400.
        assert client.patch(url, {"notes": "obs"}, format="json").status_code == 200
        assert client.patch(url, {"start": local(world["monday"], 10).isoformat()}, format="json").status_code == 200
        assert client.patch(url, {"start": local(world["monday"], 11).isoformat()}, format="json").status_code == 400

    def test_cannot_reschedule_inactive_appointment(self, world):
        client = client_for(world["staff_a"])
        appt = book(client, world, local(world["monday"], 9)).data
        client.post(f"/api/scheduling/appointments/{appt['id']}/status/", {"status": "canceled"}, format="json")
        res = client.patch(f"/api/scheduling/appointments/{appt['id']}/", {"notes": "x"}, format="json")
        assert res.status_code == 400


class TestStatusTransitions:
    def test_confirm_then_cancel_with_reason(self, world):
        client = client_for(world["staff_a"])
        appt = book(client, world, local(world["monday"], 9)).data
        url = f"/api/scheduling/appointments/{appt['id']}/status/"
        assert client.post(url, {"status": "confirmed"}, format="json").data["status"] == "confirmed"
        res = client.post(url, {"status": "canceled", "cancel_reason": "Paciente pediu"}, format="json")
        assert res.data["status"] == "canceled" and res.data["cancel_reason"] == "Paciente pediu"

    def test_final_status_cannot_change(self, world):
        client = client_for(world["staff_a"])
        appt = book(client, world, local(world["monday"], 9)).data
        url = f"/api/scheduling/appointments/{appt['id']}/status/"
        client.post(url, {"status": "canceled"}, format="json")
        assert client.post(url, {"status": "confirmed"}, format="json").status_code == 400

    def test_cannot_complete_future_appointment(self, world):
        client = client_for(world["staff_a"])
        appt = book(client, world, local(world["monday"], 9)).data
        url = f"/api/scheduling/appointments/{appt['id']}/status/"
        assert client.post(url, {"status": "completed"}, format="json").status_code == 400
        assert client.post(url, {"status": "no_show"}, format="json").status_code == 400

    def test_can_complete_after_start(self, world):
        past = timezone.now() - timedelta(hours=2)
        appt = Appointment.objects.create(
            company=world["a"], service=world["service"], professional=world["pro"],
            start=past, end=past + timedelta(hours=1),
        )
        res = client_for(world["staff_a"]).post(
            f"/api/scheduling/appointments/{appt.id}/status/", {"status": "completed"}, format="json"
        )
        assert res.data["status"] == "completed"

    def test_status_endpoint_rejects_arbitrary_status(self, world):
        client = client_for(world["staff_a"])
        appt = book(client, world, local(world["monday"], 9)).data
        res = client.post(f"/api/scheduling/appointments/{appt['id']}/status/", {"status": "scheduled"}, format="json")
        assert res.status_code == 400


class TestListingAndIsolation:
    def test_filter_by_date_uses_local_day(self, world):
        client = client_for(world["staff_a"])
        book(client, world, local(world["monday"], 9))
        book(client, world, local(world["monday"] + timedelta(days=1), 9))
        res = client.get(f"/api/scheduling/appointments/?date={world['monday']}")
        assert res.data["count"] == 1

    def test_other_company_appointments_invisible_and_untouchable(self, world):
        svc = Service.objects.create(company=world["b"], name="B", duration_minutes=30)
        pro = Professional.objects.create(company=world["b"], name="B")
        start = timezone.now() + timedelta(days=1)
        appt = Appointment.objects.create(company=world["b"], service=svc, professional=pro, start=start, end=start + timedelta(minutes=30))
        client = client_for(world["admin_a"])
        assert client.get("/api/scheduling/appointments/").data["count"] == 0
        assert client.get(f"/api/scheduling/appointments/{appt.id}/").status_code == 404
        assert client.post(f"/api/scheduling/appointments/{appt.id}/status/", {"status": "canceled"}, format="json").status_code == 404
        assert client.delete(f"/api/scheduling/appointments/{appt.id}/").status_code == 404

    def test_viewer_can_read_but_not_book(self, world):
        client = client_for(world["viewer_a"])
        assert client.get("/api/scheduling/appointments/").status_code == 200
        assert book(client, world, local(world["monday"], 9)).status_code == 403


class TestConfiguration:
    def test_only_manager_or_above_configures(self, world):
        payload = {"name": "Novo", "duration_minutes": 30, "price": "50"}
        assert client_for(world["staff_a"]).post("/api/scheduling/services/", payload, format="json").status_code == 403
        assert client_for(world["manager_a"]).post("/api/scheduling/services/", payload, format="json").status_code == 201
        assert client_for(world["staff_a"]).get("/api/scheduling/services/").status_code == 200

    def test_professional_cannot_link_foreign_service(self, world):
        svc_b = Service.objects.create(company=world["b"], name="B", duration_minutes=30)
        res = client_for(world["manager_a"]).post(
            "/api/scheduling/professionals/", {"name": "X", "services": [svc_b.id]}, format="json"
        )
        assert res.status_code == 400

    def test_working_hours_validation(self, world):
        client = client_for(world["manager_a"])
        base = {"professional": world["pro"].id, "weekday": 6}
        assert client.post("/api/scheduling/working-hours/", {**base, "start_time": "10:00", "end_time": "09:00"}, format="json").status_code == 400
        assert client.post("/api/scheduling/working-hours/", {**base, "start_time": "09:00", "end_time": "12:00"}, format="json").status_code == 201
        assert client.post("/api/scheduling/working-hours/", {**base, "start_time": "11:00", "end_time": "13:00"}, format="json").status_code == 400
        assert client.post("/api/scheduling/working-hours/", {**base, "weekday": 9, "start_time": "09:00", "end_time": "10:00"}, format="json").status_code == 400

    def test_working_hours_for_other_company_professional_rejected(self, world):
        pro_b = Professional.objects.create(company=world["b"], name="B")
        res = client_for(world["manager_a"]).post(
            "/api/scheduling/working-hours/",
            {"professional": pro_b.id, "weekday": 0, "start_time": "09:00", "end_time": "10:00"},
            format="json",
        )
        assert res.status_code == 400

    def test_delete_service_with_appointments_returns_400_not_500(self, world):
        start = timezone.now() + timedelta(days=1)
        Appointment.objects.create(company=world["a"], service=world["service"], professional=world["pro"], start=start, end=start + timedelta(hours=1))
        res = client_for(world["manager_a"]).delete(f"/api/scheduling/services/{world['service'].id}/")
        assert res.status_code == 400
        assert Service.objects.filter(pk=world["service"].id).exists()


class TestPlanGating:
    def test_starter_plan_has_no_scheduling(self, db):
        company = make_company("Starter", plan="starter")
        user = make_user(company, "x@x.com")
        client = client_for(user)
        assert client.get("/api/scheduling/appointments/").status_code == 403
        assert client.get("/api/scheduling/services/").status_code == 403
        assert client.get("/api/scheduling/availability/?service=1&date=2030-01-07").status_code == 403
