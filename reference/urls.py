from django.urls import path

from reference import views

app_name = "reference"

urlpatterns = [
    path("", views.option_list, name="list"),
    path("<slug:group>/", views.option_list, name="group"),
    path("<slug:group>/new/", views.option_form, name="create"),
    path("<slug:group>/<int:pk>/edit/", views.option_form, name="edit"),
    path("<slug:group>/<int:pk>/delete/", views.option_delete, name="delete"),
]
