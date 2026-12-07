from django import forms

from reference.models import ProjectType, ReferenceOption


class ReferenceOptionForm(forms.ModelForm):
    class Meta:
        model = ReferenceOption
        fields = ("label", "code", "sort_order", "is_active")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk or isinstance(self.instance, ProjectType):
            self.fields.pop("code")


def set_reference_choices(field, choices, *, initial=None):
    if initial in dict(choices):
        field.initial = initial
        field.choices = choices
    else:
        field.choices = [("", "---------"), *choices]
