from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("orders", "0001_initial")]

    operations = [
        migrations.RunSQL(
            "create sequence if not exists order_number_seq start 1001;",
            "drop sequence if exists order_number_seq;",
        ),
    ]
