from django.db import models
from django.utils import timezone

from apps.core.models import TenantModel


class SiteTemplate(models.TextChoices):
    CLEAN = "clean", "Claro"
    NOIR = "noir", "Escuro"
    CLASSIC = "classic", "Clássico"
    BOLD = "bold", "Vibrante"
    ATELIER = "atelier", "Ateliê"


class Site(TenantModel):
    """O site público de uma empresa. O cliente edita o rascunho e publica uma cópia (`published`).

    O conteúdo é só dado estruturado e validado (veja `schema.py`): nunca HTML. Quem monta a página é o servidor.
    """

    subdomain = models.SlugField(max_length=40, unique=True, null=True, blank=True)
    template = models.CharField(max_length=20, choices=SiteTemplate.choices, default=SiteTemplate.CLEAN)
    accent = models.CharField(max_length=7, default="#2456D6")
    draft = models.JSONField(default=dict, blank=True)
    published = models.JSONField(null=True, blank=True)
    published_template = models.CharField(max_length=20, blank=True)
    published_accent = models.CharField(max_length=7, blank=True)
    is_published = models.BooleanField(default=False, db_index=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["company"], name="one_site_per_company")]

    def __str__(self):
        return f"Site de {self.company_id} ({self.subdomain or 'sem endereço'})"

    @property
    def has_unpublished_changes(self):
        if not self.is_published:
            return False
        return (self.draft != self.published) or (self.template != self.published_template) or (self.accent != self.published_accent)

    def publish(self):
        self.published = self.draft
        self.published_template = self.template
        self.published_accent = self.accent
        self.is_published = True
        self.published_at = timezone.now()
        self.save()

    def unpublish(self):
        self.is_published = False
        self.save(update_fields=["is_published", "updated_at"])
