# Generated manually for AI news support (2026-12-23)

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('funds', '0004_aiprompt'),
    ]

    operations = [
        migrations.AddField(
            model_name='newssource',
            name='category',
            field=models.CharField(
                choices=[('finance', '金融资讯'), ('ai', 'AI 资讯')],
                default='finance', help_text='finance=金融资讯；ai=AI 资讯',
                max_length=16, verbose_name='所属简报',
            ),
        ),
        migrations.AlterField(
            model_name='newssource',
            name='kind',
            field=models.CharField(
                choices=[('builtin', '内置源'), ('rss', 'RSS/Atom'), ('ai_daily', 'AI 日报(全文 RSS)')],
                default='rss', max_length=16, verbose_name='类型',
            ),
        ),
        migrations.AddField(
            model_name='channelfeishugroup',
            name='ai_news_enabled',
            field=models.BooleanField(default=True, verbose_name='接收 AI 资讯'),
        ),
    ]
