from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    # AccountDB's primary key became a BigAutoField in 0012. InnoDB requires
    # both ends of the foreign key to have the same width on fresh installs.
    dependencies = [("accounts", "0012_defaultaccount_alter_accountdb_id_account_bot_and_more")]
    operations = [
        migrations.CreateModel(
            name="MiniPlayer",
            fields=[
                ("subject", models.CharField(max_length=64, primary_key=True, serialize=False)),
                ("account", models.OneToOneField(
                    null=True, on_delete=models.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL
                )),
            ],
        ),
    ]
