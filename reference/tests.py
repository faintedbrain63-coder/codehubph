from django.db import IntegrityError, transaction
from django.urls import reverse

from capstone.models import CapstoneRequest
from core.models import PortfolioProject
from core.testing import BaseTestCase
from reference.models import ClientType, ProjectCategory, ProjectType


class ReferenceTests(BaseTestCase):
    def setUp(self):
        super().setUp()
        self.staff = self.make_user("staff", staff=True)
        self.customer = self.make_user("customer")
        self.client.force_login(self.staff)

    def url(self, action, *args):
        return reverse(f"dashboard:reference:{action}", args=args)

    def test_workspace_access_and_post_only_delete(self):
        option = ProjectType.objects.get(code="mobile")
        index = self.url("list")
        delete = self.url("delete", "project-types", option.pk)
        self.assertContains(self.client.get(index), "Web application")
        self.assertContains(self.client.get(reverse("dashboard:home")), f'href="{index}"')
        self.assertEqual(self.client.get(delete).status_code, 405)
        self.client.force_login(self.customer)
        for action, args in (("list", []), ("create", ["project-types"]), ("edit", ["project-types", option.pk])):
            self.assertEqual(self.client.get(self.url(action, *args)).status_code, 403)
            self.assertEqual(self.client.post(self.url(action, *args)).status_code, 403)
        self.assertEqual(self.client.post(delete).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(index).status_code, 302)
        self.assertTrue(ProjectType.objects.filter(pk=option.pk).exists())

    def test_create_edit_and_delete_an_unused_option(self):
        group = "project-types"
        create = self.url("create", group)
        listing = self.url("group", group)
        data = {"label": "Cloud Platform", "sort_order": 1, "is_active": "on"}
        self.assertNotContains(self.client.get(create), 'name="code"')
        self.assertRedirects(self.client.post(create, data), listing)
        option = ProjectType.objects.get(code="cloud-platform")
        self.assertRedirects(self.client.post(self.url("edit", group, option.pk), {
            **data, "label": "Cloud systems", "code": "new-code",
        }), listing)
        option.refresh_from_db()
        self.assertEqual((option.label, option.code), ("Cloud systems", "cloud-platform"))
        self.assertContains(self.client.get(listing), "Cloud systems")
        self.assertRedirects(self.client.post(self.url("delete", group, option.pk)), listing)
        self.assertFalse(ProjectType.objects.filter(pk=option.pk).exists())

    def test_generated_project_type_codes_handle_long_names_and_collisions(self):
        group = "project-types"
        data = {"label": "Web and Mobile Application", "sort_order": 40, "is_active": "on"}
        create = self.url("create", group)
        listing = self.url("group", group)
        self.assertRedirects(self.client.post(create, data), listing)
        self.assertRedirects(self.client.post(create, {**data, "code": "ignored"}), listing)
        codes = set(ProjectType.objects.filter(label=data["label"]).values_list("code", flat=True))
        self.assertEqual(codes, {"web-and-mobile-appli", "web-and-mobile-app-2"})

    def test_inactive_portfolio_type_is_available_on_its_existing_project(self):
        option = ProjectType.objects.create(code="cloud", label="Cloud systems", is_active=False)
        project = PortfolioProject.objects.create(
            title="Cloud dashboard", summary="Project summary", project_type=option.code, is_published=True,
        )
        create = self.client.get(reverse("dashboard:portfolio_create"))
        self.assertNotIn(option.code, dict(create.context["form"].fields["project_type"].choices))
        edit = self.client.get(reverse("dashboard:portfolio_edit", args=[project.pk]))
        self.assertEqual(dict(edit.context["form"].fields["project_type"].choices)[option.code], option.label)
        listing = self.client.get(reverse("core:portfolio_list"), {"project_type": option.code})
        self.assertContains(listing, option.label)
        self.assertContains(listing, project.title)
        response = self.client.post(self.url("delete", "project-types", option.pk), follow=True)
        self.assertContains(response, "is in use")
        self.assertTrue(ProjectType.objects.filter(pk=option.pk).exists())
        with self.assertRaises(IntegrityError), transaction.atomic():
            PortfolioProject.objects.filter(pk=project.pk).update(project_type="missing-option")

    def test_managed_categories_and_client_types_reach_custom_requests(self):
        category_data = {"code": "data-portal", "label": "Data Portal", "sort_order": 10, "is_active": "on"}
        self.assertRedirects(
            self.client.post(self.url("create", "categories"), category_data), self.url("group", "categories"),
        )
        category = ProjectCategory.objects.get(code="data-portal")
        project = self.make_capstone_project("Public Data Portal", field=category.code)
        self.assertRedirects(self.client.post(self.url("create", "client-types"), {
            "code": "nonprofit", "label": "Nonprofit", "sort_order": 10, "is_active": "on",
        }), self.url("group", "client-types"))
        client_type = ClientType.objects.get(code="nonprofit")
        service_list = self.client.get(reverse("capstone:list"), {"field": category.code})
        self.assertContains(service_list, category.label)
        self.assertContains(service_list, project.title)
        self.client.force_login(self.customer)
        url = reverse("capstone:request_new")
        response = self.client.get(url, {"project_type": category.code, "client_type": client_type.code})
        self.assertNotIn(category.code, dict(response.context["form"].fields["project_type"].choices))
        self.assertEqual(response.context["form"]["client_type"].value(), client_type.code)
        linked = self.client.get(reverse("capstone:request_create", args=[project.slug]))
        self.assertEqual(linked.context["form"]["project_type"].value(), category.code)

        self.client.force_login(self.staff)
        self.assertRedirects(self.client.post(self.url("edit", "categories", category.pk), {
            **category_data, "show_in_requests": "on",
        }), self.url("group", "categories"))
        self.client.force_login(self.customer)
        response = self.client.post(url, {
            "request_title": "Community Data Portal",
            "project_type": category.code,
            "client_type": client_type.code,
            "school_name": "Community organization",
            "customization_notes": "Maintain an inventory of community datasets.",
        })
        project_request = CapstoneRequest.objects.get()
        self.assertRedirects(response, project_request.get_absolute_url())
        self.assertEqual(project_request.project_type_label, category.label)
        self.assertEqual(project_request.get_client_type_display(), client_type.label)
