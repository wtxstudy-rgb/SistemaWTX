from .services import index_document

try:
    from celery import shared_task
except ImportError:
    def shared_task(*args, **kwargs):
        return lambda fn: fn

@shared_task
def index_knowledge_document(document_id):
    from .models import KnowledgeDocument
    document = KnowledgeDocument.objects.get(pk=document_id)
    return index_document(document)
