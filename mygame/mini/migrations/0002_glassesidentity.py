from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("mini", "0001_initial")]
    operations = [
        migrations.CreateModel(
            name="GlassesIdentity",
            fields=[
                ("player", models.OneToOneField(on_delete=models.CASCADE, primary_key=True,
                                               serialize=False, to="mini.miniplayer")),
                ("kind", models.CharField(max_length=8)),
                ("navigator_hash", models.CharField(db_index=True, max_length=64)),
                ("rokid_hash", models.CharField(blank=True, max_length=64)),
            ],
        ),
    ]
