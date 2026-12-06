from django import forms
from django.conf import settings
from django.utils import timezone

from capstone.models import CapstoneMessage, CapstoneProject, CapstoneRequest
from reference.forms import set_reference_choices
from reference.models import ClientType, ProjectCategory

ACCEPTED_CONCEPT_FILE_TYPES = ".pdf,.doc,.docx,.ppt,.pptx"


class CapstoneProjectCategoryForm(forms.ModelForm):
    field = forms.ChoiceField(
        label="Category / field",
        help_text="Kind of system you are offering. Customers see this as a tag and can filter the catalog by it.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        current = self.instance.field
        choices = ProjectCategory.active_choices(keep=current if self.instance.pk else "")
        set_reference_choices(self.fields["field"], choices, initial=current)

    class Meta:
        model = CapstoneProject
        fields = "__all__"


class CapstoneRequestForm(forms.ModelForm):
    client_type = forms.ChoiceField()
    project_type = forms.ChoiceField()

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.project = project
        self.fields["request_title"].required = project is None
        self.fields["project_type"].required = project is None
        client_choices = ClientType.active_choices()
        self.default_client_type = ClientType.default_code if ClientType.default_code in dict(client_choices) else ""
        self.fields["client_type"].required = not self.default_client_type
        self.fields["client_type"].initial = self.default_client_type
        set_reference_choices(self.fields["client_type"], client_choices, initial=self.default_client_type)
        set_reference_choices(
            self.fields["project_type"],
            ProjectCategory.active_choices(for_requests=True, keep=project.field if project else ""),
            initial=project.field if project else None,
        )
        self.fields["concept_file"].help_text = (
            "Optional. Attach your concept paper, algorithm or flowchart as a PDF, Word or PowerPoint file "
            f"(up to {settings.MAX_CONCEPT_FILE_MB} MB)."
        )

    def clean(self):
        data = super().clean()
        if "client_type" in data:
            data["client_type"] = data["client_type"] or self.default_client_type
        if self.project:
            data["request_title"] = data.get("request_title") or self.project.title
            data["project_type"] = data.get("project_type") or self.project.field
        if data.get("client_type") == CapstoneRequest.ClientType.STUDENT and not data.get("program"):
            self.add_error("program", "Enter your course or program for a student capstone project.")
        return data

    class Meta:
        model = CapstoneRequest
        fields = ("client_type", "request_title", "project_type", "school_name", "program", "group_members",
                  "customization_notes", "concept_file", "preferred_deadline")
        widgets = {
            "group_members": forms.Textarea(attrs={"rows": 3, "placeholder": "Juan Dela Cruz\nMaria Santos"}),
            "customization_notes": forms.Textarea(
                attrs={
                    "rows": 5,
                    "placeholder": "Tell us what you need to build, who will use it, the features you need "
                    "and any school, department or business requirements.",
                }
            ),
            "concept_file": forms.ClearableFileInput(attrs={"accept": ACCEPTED_CONCEPT_FILE_TYPES}),
            "preferred_deadline": forms.DateInput(attrs={"type": "date"}),
        }

    def clean_preferred_deadline(self):
        deadline = self.cleaned_data.get("preferred_deadline")
        if deadline and deadline <= timezone.localdate():
            raise forms.ValidationError("Choose a date in the future.")
        return deadline


class CapstoneMessageForm(forms.ModelForm):
    class Meta:
        model = CapstoneMessage
        fields = ("body",)
        labels = {"body": "Your message"}
        widgets = {"body": forms.Textarea(attrs={"rows": 3, "placeholder": "Write a message…"})}
