from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.text import slugify


class Company(models.Model):
    """Empresa-cliente (tenant). Todos os dados de negócio referenciam uma Company."""

    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=170, unique=True)
    is_active = models.BooleanField(default=True, help_text="Contas suspensas não conseguem autenticar nem usar a API.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "companies"
        ordering = ["name"]

    def __str__(self):
        return self.name

    @classmethod
    def unique_slug(cls, name):
        base = slugify(name)[:150] or "empresa"
        slug, n = base, 1
        while cls.objects.filter(slug=slug).exists():
            n += 1
            slug = f"{base}-{n}"
        return slug


class Role(models.TextChoices):
    ADMIN = "admin", "Administrador da empresa"
    MANAGER = "manager", "Gerente"
    STAFF = "staff", "Funcionário"
    VIEWER = "viewer", "Visualizador"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create(self, email, password, **extra):
        if not email:
            raise ValueError("E-mail é obrigatório.")
        user = self.model(email=self.normalize_email(email).lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        """Superadministrador da WTX: sem empresa, acesso à área de plataforma."""
        extra.update(is_staff=True, is_superuser=True, is_platform_admin=True, company=None, email_verified=True)
        return self._create(email, password, **extra)


class User(AbstractUser):
    username = None
    email = models.EmailField(unique=True)
    company = models.ForeignKey(Company, null=True, blank=True, on_delete=models.CASCADE, related_name="users")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STAFF)
    is_platform_admin = models.BooleanField(
        default=False, help_text="Superadministrador WTX. Não pertence a nenhuma empresa."
    )
    google_sub = models.CharField(
        max_length=64, null=True, blank=True, unique=True,
        help_text="Identificador estável da conta Google vinculada (campo `sub`). Vazio se nunca entrou com Google.",
    )
    email_verified = models.BooleanField(
        default=False,
        help_text="O dono do endereço abriu o link de confirmação enviado por e-mail. Sem isso, IA e convite de usuários ficam travados.",
    )
    terms_version = models.CharField(
        max_length=20, blank=True, default="",
        help_text="Versão dos Termos de Uso e da Política de Privacidade que a pessoa aceitou. Vazio = ainda não aceitou.",
    )
    terms_accepted_at = models.DateTimeField(null=True, blank=True)
    totp_enabled = models.BooleanField(default=False, help_text="Verificação em duas etapas ligada.")
    totp_secret_enc = models.CharField(max_length=255, blank=True, default="", help_text="Segredo do autenticador, criptografado.")
    totp_last_step = models.BigIntegerField(default=0, help_text="Último passo de 30 s já aceito (impede reutilizar um código).")
    recovery_codes = models.JSONField(default=list, blank=True, help_text="Hashes dos códigos de recuperação ainda não usados.")
    created_at = models.DateTimeField(auto_now_add=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    objects = UserManager()

    class Meta:
        ordering = ["email"]

    def __str__(self):
        return self.email

    def accept_terms(self, save=True):
        from django.utils import timezone

        from .terms import CURRENT_TERMS_VERSION

        self.terms_version = CURRENT_TERMS_VERSION
        self.terms_accepted_at = timezone.now()
        if save:
            self.save(update_fields=["terms_version", "terms_accepted_at"])

    @property
    def terms_accepted(self):
        from .terms import CURRENT_TERMS_VERSION

        return self.terms_version == CURRENT_TERMS_VERSION

    def save(self, *args, **kwargs):
        self.email = (self.email or "").lower()
        # Superadmin da plataforma nunca pertence a uma empresa; os demais precisam de uma.
        if self.is_platform_admin:
            self.company = None
        super().save(*args, **kwargs)
