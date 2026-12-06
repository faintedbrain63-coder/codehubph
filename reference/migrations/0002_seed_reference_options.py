from django.db import migrations


def seed_reference_options(apps, schema_editor):
    alias = schema_editor.connection.alias
    ProjectType = apps.get_model("reference", "ProjectType")
    ProjectCategory = apps.get_model("reference", "ProjectCategory")
    ClientType = apps.get_model("reference", "ClientType")
    PortfolioProject = apps.get_model("core", "PortfolioProject")
    CapstoneProject = apps.get_model("capstone", "CapstoneProject")
    CapstoneRequest = apps.get_model("capstone", "CapstoneRequest")

    for model, choices in (
        (ProjectType, (
            ("web", "Web application"),
            ("mobile", "Mobile application"),
            ("software", "Software / desktop application"),
        )),
        (ProjectCategory, (
            ("web", "Web App / System"),
            ("mobile", "Mobile App"),
            ("desktop", "Desktop Application"),
            ("iot", "IoT / Embedded"),
            ("data_ai", "Data Science / AI"),
            ("game", "Game Development"),
            ("other", "Other"),
        )),
        (ClientType, (
            ("student", "Student capstone project"),
            ("lgu", "Local government unit"),
            ("military", "Military organization"),
            ("business", "Business"),
            ("other", "Other organization / individual"),
        )),
    ):
        for order, (code, label) in enumerate(choices, start=1):
            defaults = {"label": label, "sort_order": order * 10}
            if model is ProjectCategory:
                defaults["show_in_requests"] = code not in {"iot", "game"}
            model.objects.using(alias).get_or_create(code=code, defaults=defaults)

    # Earlier database columns also accepted values written outside the forms.
    for reference_model, records, field in (
        (ProjectType, PortfolioProject.objects, "project_type"),
        (ProjectCategory, CapstoneProject.objects, "field"),
        (ProjectCategory, CapstoneRequest.objects.exclude(project_type=""), "project_type"),
        (ClientType, CapstoneRequest.objects, "client_type"),
    ):
        options = reference_model.objects.using(alias)
        present_codes = set(options.values_list("code", flat=True))
        saved_codes = records.using(alias).order_by().values_list(field, flat=True).distinct()
        options.bulk_create([
            reference_model(code=code, label=code or "Unspecified", sort_order=100, is_active=False)
            for code in saved_codes if code not in present_codes
        ])


class Migration(migrations.Migration):
    dependencies = [
        ("reference", "0001_initial"),
        ("core", "0010_visitor_country"),
        ("capstone", "0004_request_concept_file"),
    ]
    operations = [migrations.RunPython(seed_reference_options, migrations.RunPython.noop)]
