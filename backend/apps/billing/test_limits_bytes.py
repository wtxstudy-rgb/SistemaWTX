import pytest

from apps.billing.limits import knowledge_bytes
from apps.core.testing import make_company
from apps.phase4.models import KnowledgeDocument

pytestmark = pytest.mark.django_db


def test_knowledge_bytes_conta_bytes_utf8_so_da_propria_empresa():
    a, b = make_company("A"), make_company("B")
    assert knowledge_bytes(a) == 0
    KnowledgeDocument.objects.create(company=a, title="t1", content="abc")  # 3 bytes
    KnowledgeDocument.objects.create(company=a, title="t2", content="ação")  # 4 caracteres, 6 bytes
    KnowledgeDocument.objects.create(company=b, title="t3", content="x" * 100)
    assert knowledge_bytes(a) == 3 + len("ação".encode("utf-8"))
    assert knowledge_bytes(b) == 100
