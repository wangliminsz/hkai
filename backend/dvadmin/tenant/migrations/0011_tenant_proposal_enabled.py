from django.db import migrations, models


def enable_for_existing_tenants(apps, schema_editor):
    Tenant = apps.get_model('tenant', 'Tenant')
    Tenant.objects.update(proposal_enabled=True)


class Migration(migrations.Migration):

    dependencies = [
        ('tenant', '0010_referral_code'),
    ]

    operations = [
        migrations.AddField(
            model_name='tenant',
            name='proposal_enabled',
            field=models.BooleanField(default=False, help_text='是否向该渠道开放计划书生成菜单(默认关闭, 由超管开通)', verbose_name='开通计划书生成'),
        ),
        migrations.RunPython(enable_for_existing_tenants, migrations.RunPython.noop),
    ]
