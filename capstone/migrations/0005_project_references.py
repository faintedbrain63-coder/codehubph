from django.db import migrations, models


def clear_blank_project_types(apps, schema_editor):
    requests = apps.get_model("capstone", "CapstoneRequest").objects.using(schema_editor.connection.alias)
    requests.filter(project_type="").update(project_type=None)


def restore_blank_project_types(apps, schema_editor):
    requests = apps.get_model("capstone", "CapstoneRequest").objects.using(schema_editor.connection.alias)
    requests.filter(project_type__isnull=True).update(project_type="")


class Migration(migrations.Migration):
    dependencies = [
        ("capstone", "0004_request_concept_file"),
        ("reference", "0002_seed_reference_options"),
    ]
    operations = [
        migrations.AlterField(
            model_name="capstoneproject", name="field",
            field=models.CharField("category / field", default="web", max_length=20),
        ),
        migrations.AlterField(
            model_name="capstonerequest", name="client_type",
            field=models.CharField("client type", default="student", max_length=20),
        ),
        migrations.AlterField(
            model_name="capstonerequest", name="project_type",
            field=models.CharField(blank=True, null=True, max_length=20),
        ),
        migrations.RunPython(clear_blank_project_types, restore_blank_project_types),
        migrations.AddField(
            model_name="capstoneproject", name="category_reference",
            field=models.ForeignObject(
                "reference.projectcategory", on_delete=models.DO_NOTHING, from_fields=["field"], to_fields=["code"],
                related_name="+", editable=False, serialize=False,
            ),
        ),
        migrations.AddField(
            model_name="capstonerequest", name="project_type_reference",
            field=models.ForeignObject(
                "reference.projectcategory", on_delete=models.DO_NOTHING, from_fields=["project_type"],
                to_fields=["code"], related_name="+", editable=False, serialize=False, null=True,
            ),
        ),
        migrations.AddField(
            model_name="capstonerequest", name="client_type_reference",
            field=models.ForeignObject(
                "reference.clienttype", on_delete=models.DO_NOTHING, from_fields=["client_type"], to_fields=["code"],
                related_name="+", editable=False, serialize=False,
            ),
        ),
        migrations.RunSQL(
            [
                "ALTER TABLE capstone_capstoneproject ADD CONSTRAINT capstone_project_category_ref "
                "FOREIGN KEY (field) REFERENCES reference_projectcategory (code)",
                "ALTER TABLE capstone_capstonerequest ADD CONSTRAINT capstone_request_project_type_ref "
                "FOREIGN KEY (project_type) REFERENCES reference_projectcategory (code)",
                "ALTER TABLE capstone_capstonerequest ADD CONSTRAINT capstone_request_client_type_ref "
                "FOREIGN KEY (client_type) REFERENCES reference_clienttype (code)",
            ],
            [
                "ALTER TABLE capstone_capstoneproject DROP CONSTRAINT capstone_project_category_ref",
                "ALTER TABLE capstone_capstonerequest DROP CONSTRAINT capstone_request_project_type_ref",
                "ALTER TABLE capstone_capstonerequest DROP CONSTRAINT capstone_request_client_type_ref",
            ],
        ),
    ]
