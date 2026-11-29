from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('zona', '0019_task_audience_aiusage_cached'),
    ]

    operations = [
        migrations.AddField(
            model_name='aiprovider',
            name='limits',
            field=models.JSONField(blank=True, db_default={}, default=dict, verbose_name='Limitlar'),
        ),
    ]
