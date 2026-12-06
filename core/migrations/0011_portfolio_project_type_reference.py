from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0010_visitor_country"),
        ("reference", "0002_seed_reference_options"),
    ]
    operations = [
        migrations.AlterField(
            model_name="portfolioproject", name="project_type", field=models.CharField(default="web", max_length=20),
        ),
        # Keep the existing string field for queries and URLs. ForeignObject provides the ORM join.
        migrations.AddField(
            model_name="portfolioproject", name="project_type_reference",
            field=models.ForeignObject(
                "reference.projecttype", on_delete=models.DO_NOTHING, from_fields=["project_type"], to_fields=["code"],
                related_name="+", editable=False, serialize=False,
            ),
        ),
        migrations.RunSQL(
            "ALTER TABLE core_portfolioproject ADD CONSTRAINT core_portfolio_project_type_ref "
            "FOREIGN KEY (project_type) REFERENCES reference_projecttype (code)",
            "ALTER TABLE core_portfolioproject DROP CONSTRAINT core_portfolio_project_type_ref",
        ),
    ]
