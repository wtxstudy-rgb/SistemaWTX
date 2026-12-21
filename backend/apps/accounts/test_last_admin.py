"""A empresa nunca pode ficar sem administrador ativo (senão ninguém consegue gerir usuários, plano ou integrações)."""
import pytest

from apps.accounts.models import Role, User
from apps.core.testing import client_for, make_company, make_user

pytestmark = pytest.mark.django_db


def patch(admin, target, **data):
    return client_for(admin).patch(f"/api/auth/users/{target.id}/", data, format="json")


def test_unico_admin_nao_pode_se_rebaixar():
    admin = make_user(make_company("A"), "adm@a.test", Role.ADMIN)
    r = patch(admin, admin, role=Role.STAFF)
    assert r.status_code == 400 and "ao menos um administrador" in str(r.data)
    assert User.objects.get(pk=admin.pk).role == Role.ADMIN


def test_unico_admin_nao_pode_se_desativar():
    admin = make_user(make_company("A"), "adm@a.test", Role.ADMIN)
    assert patch(admin, admin, is_active=False).status_code == 400
    assert User.objects.get(pk=admin.pk).is_active


def test_com_dois_admins_um_pode_ser_rebaixado_mas_o_ultimo_nao():
    company = make_company("A")
    first = make_user(company, "um@a.test", Role.ADMIN)
    second = make_user(company, "dois@a.test", Role.ADMIN)
    assert patch(first, second, role=Role.MANAGER).status_code == 200
    assert patch(first, first, role=Role.MANAGER).status_code == 400  # agora é o único


def test_admin_inativo_nao_conta_como_reserva():
    company = make_company("A")
    active = make_user(company, "ativo@a.test", Role.ADMIN)
    inactive = make_user(company, "inativo@a.test", Role.ADMIN)
    User.objects.filter(pk=inactive.pk).update(is_active=False)
    assert patch(active, active, role=Role.STAFF).status_code == 400


def test_admins_de_outra_empresa_nao_valem_como_reserva():
    mine = make_user(make_company("A"), "adm@a.test", Role.ADMIN)
    make_user(make_company("B"), "adm@b.test", Role.ADMIN)
    assert patch(mine, mine, role=Role.STAFF).status_code == 400


def test_editar_outros_campos_do_unico_admin_continua_permitido():
    admin = make_user(make_company("A"), "adm@a.test", Role.ADMIN)
    assert patch(admin, admin, full_name="Novo Nome").status_code == 200
