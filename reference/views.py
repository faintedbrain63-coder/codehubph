from django.contrib import messages
from django.db import IntegrityError, transaction
from django.forms import modelform_factory
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from dashboard.decorators import staff_required
from reference.forms import ReferenceOptionForm
from reference.models import ClientType, ProjectCategory, ProjectType

GROUPS = {
    "project-types": ProjectType,
    "categories": ProjectCategory,
    "client-types": ClientType,
}


def get_group(group):
    if group not in GROUPS:
        raise Http404
    return GROUPS[group]


@staff_required
@require_safe
def option_list(request, group="project-types"):
    model = get_group(group)
    return render(request, "reference/list.html", {
        "group": group,
        "groups": [(key, option._meta.verbose_name_plural) for key, option in GROUPS.items()],
        "options": model.objects.all(),
    })


@staff_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def option_form(request, group, pk=None):
    model = get_group(group)
    options = model.objects.select_for_update() if request.method == "POST" else model.objects.all()
    option = get_object_or_404(options, pk=pk) if pk is not None else model()
    fields = ReferenceOptionForm.Meta.fields
    if model is ProjectCategory:
        fields = (*fields, "show_in_requests")
    form_class = modelform_factory(model, form=ReferenceOptionForm, fields=fields)
    form = form_class(request.POST if request.method == "POST" else None, instance=option)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                if model is ProjectType and pk is None:
                    option = ProjectType.create_with_generated_code(**form.cleaned_data)
                else:
                    option = form.save()
        except IntegrityError as error:
            if getattr(error.__cause__, "sqlstate", None) != "23505" or pk is not None:
                raise
            if "code" in form.fields:
                form.add_error("code", "This code is already in use in this list.")
            else:
                form.add_error(None, "Could not save the project type. Please try again.")
        else:
            messages.success(request, f"“{option.label}” was saved.")
            return redirect("dashboard:reference:group", group=group)
    return render(request, "reference/form.html", {
        "form": form, "option": option, "group": group, "kind": model._meta.verbose_name,
    })


@staff_required
@require_POST
def option_delete(request, group, pk):
    option = get_object_or_404(get_group(group), pk=pk)
    if option.is_default:
        messages.error(request, f"“{option.label}” is a default option and can be deactivated.")
    else:
        try:
            with transaction.atomic():
                option.delete()
        except IntegrityError as error:
            if getattr(error.__cause__, "sqlstate", None) != "23503":
                raise
            messages.error(request, f"“{option.label}” is in use. Deactivate it to hide it from new records.")
        else:
            messages.success(request, f"“{option.label}” was deleted.")
    return redirect("dashboard:reference:group", group=group)
