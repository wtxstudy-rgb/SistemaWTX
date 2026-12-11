from django.db import migrations


def add_sites_feature(apps, schema_editor):
    Plan = apps.get_model("billing", "Plan")
    for code in ("professional", "enterprise"):
        plan = Plan.objects.filter(code=code).first()
        if not plan:
            continue
        features = dict(plan.features or {})
        features.setdefault("sites", True)
        plan.features = features
        plan.save(update_fields=["features"])


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [("billing", "0004_subscription_pending_plan")]
    operations = [migrations.RunPython(add_sites_feature, noop)]
