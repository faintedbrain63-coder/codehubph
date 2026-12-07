from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q
from django.utils.text import slugify


class ReferenceOption(models.Model):
    code = models.SlugField(
        max_length=20, unique=True,
        validators=[RegexValidator(r"^[a-z0-9_-]+\Z", "Use lowercase letters, numbers, hyphens or underscores.")],
        help_text="Short identifier used in links and saved records. Set it when you create the option.",
    )
    label = models.CharField("name", max_length=100)
    sort_order = models.PositiveSmallIntegerField(default=0, help_text="Lower numbers appear first.")
    is_active = models.BooleanField(
        "active", default=True, help_text="Active options can be selected on new records."
    )

    default_code = None

    class Meta:
        abstract = True
        ordering = ("sort_order", "label", "code")

    def __str__(self):
        return self.label

    @property
    def is_default(self):
        return self.code == self.default_code

    @classmethod
    def choices(cls):
        return list(cls.objects.values_list("code", "label"))

    @classmethod
    def active_choices(cls, *, keep="", used_by=None, for_requests=False):
        available = Q(is_active=True)
        if for_requests:
            available &= Q(show_in_requests=True)
        if keep:
            available |= Q(code=keep)
        if used_by is not None:
            available |= Q(code__in=used_by)
        return list(cls.objects.filter(available).values_list("code", "label"))


class ProjectType(ReferenceOption):
    default_code = "web"

    @classmethod
    def create_with_generated_code(cls, *, label, sort_order, is_active):
        max_length = cls._meta.get_field("code").max_length
        base = slugify(label)[:max_length].rstrip("-_") or "project-type"
        code, number = base, 1
        while True:
            option, created = cls.objects.get_or_create(
                code=code, defaults={"label": label, "sort_order": sort_order, "is_active": is_active},
            )
            if created:
                return option
            number += 1
            suffix = f"-{number}"
            code = base[:max_length - len(suffix)].rstrip("-_") + suffix


class ProjectCategory(ReferenceOption):
    default_code = "web"
    show_in_requests = models.BooleanField(
        "show in custom project requests", default=True,
        help_text="Offer this category when a customer starts a request without choosing a project service.",
    )

    class Meta(ReferenceOption.Meta):
        verbose_name = "category / field"
        verbose_name_plural = "categories / fields"


class ClientType(ReferenceOption):
    default_code = "student"
