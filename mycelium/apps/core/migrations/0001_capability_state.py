from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name="CapabilityState",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("capability_id", models.CharField(max_length=100, unique=True)),
                ("active", models.BooleanField(default=True)),
            ],
        ),
    ]
