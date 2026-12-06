from django.db import migrations


def add_phase4_features(apps, schema_editor):
    Plan = apps.get_model("billing", "Plan")
    for code in ("professional", "enterprise"):
        plan = Plan.objects.filter(code=code).first()
        if not plan:
            continue
        features = dict(plan.features or {})
        features.setdefault("knowledge", True)
        features.setdefault("bi", True)
        plan.features = features
        plan.save(update_fields=["features"])


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [("billing", "0002_subscription_current_period_start_and_more")]
    operations = [migrations.RunPython(add_phase4_features, noop)]
