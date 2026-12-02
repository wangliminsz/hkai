from django.db import migrations


def encrypt_passwords(apps, schema_editor):
    InsurerPortal = apps.get_model("proposal", "InsurerPortal")

    from dvadmin.aikeys import crypto

    for portal in InsurerPortal.objects.exclude(password="").iterator():
        raw = portal.password
        try:
            raw = crypto.decrypt(portal.password)
        except crypto.DecryptError:
            pass
        portal.password = crypto.encrypt(raw)
        portal.password_mask = crypto.mask(raw)
        portal.save(update_fields=["password", "password_mask"])


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("proposal", "0003_alter_insurerportal_options_and_more"),
    ]

    operations = [
        migrations.RunPython(encrypt_passwords, noop),
    ]
