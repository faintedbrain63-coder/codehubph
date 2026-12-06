from django.core.validators import RegexValidator
from django.db import migrations, models


def option_fields():
    return [
        ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
        ("code", models.SlugField(
            max_length=20, unique=True,
            validators=[RegexValidator(r"^[a-z0-9_-]+\Z", "Use lowercase letters, numbers, hyphens or underscores.")],
            help_text="Short identifier used in links and saved records. Set it when you create the option.",
        )),
        ("label", models.CharField(max_length=100, verbose_name="name")),
        ("sort_order", models.PositiveSmallIntegerField(default=0, help_text="Lower numbers appear first.")),
        ("is_active", models.BooleanField(
            default=True, help_text="Active options can be selected on new records.", verbose_name="active",
        )),
    ]


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="ProjectType", fields=option_fields(), options={"ordering": ("sort_order", "label", "code")},
        ),
        migrations.CreateModel(
            name="ClientType", fields=option_fields(), options={"ordering": ("sort_order", "label", "code")},
        ),
        migrations.CreateModel(
            name="ProjectCategory",
            fields=[
                *option_fields(),
                ("show_in_requests", models.BooleanField(
                    default=True,
                    help_text="Offer this category when a customer starts a request without choosing a project service.",
                    verbose_name="show in custom project requests",
                )),
            ],
            options={
                "ordering": ("sort_order", "label", "code"),
                "verbose_name": "category / field",
                "verbose_name_plural": "categories / fields",
            },
        ),
    ]
