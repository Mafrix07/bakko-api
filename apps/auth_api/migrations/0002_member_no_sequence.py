from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("auth_api", "0001_initial")]

    operations = [
        migrations.RunSQL(
            "create sequence if not exists member_no_seq start 1;",
            "drop sequence if exists member_no_seq;",
        ),
    ]
