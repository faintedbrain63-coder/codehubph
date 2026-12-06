from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q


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
