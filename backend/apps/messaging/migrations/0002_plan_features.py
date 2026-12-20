from django.db import migrations

# Libera mensagens nos planos que já existem no banco (os planos novos já nascem com o recurso).
# Só ADICIONA chaves; não remove nem altera nada que o administrador tenha configurado.
FEATURES = {"professional": {"messaging": True}, "enterprise": {"messaging": True, "messaging_sms": True}}


def add_features(apps, schema_editor):
    Plan = apps.get_model("billing", "Plan")
    for code, extra in FEATURES.items():
        for plan in Plan.objects.filter(code=code):
            plan.features = {**extra, **(plan.features or {})}
            plan.save(update_fields=["features"])


class Migration(migrations.Migration):
    dependencies = [
        ("messaging", "0001_initial"),
        ("billing", "0001_initial"),
    ]
    operations = [migrations.RunPython(add_features, migrations.RunPython.noop)]
