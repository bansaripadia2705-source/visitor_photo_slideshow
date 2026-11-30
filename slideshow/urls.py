from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("join/", views.register, name="register"),
    path("welcome/", views.welcome, name="welcome"),
    path("back/", views.returning, name="returning"),
    path("upload/", views.upload, name="upload"),
    path("me/", views.me, name="me"),
    path("me/slideshow/", views.my_slideshow, name="my_slideshow"),
    path("me/photos/<uuid:pk>/delete/", views.delete_photo, name="delete_photo"),
    path("me/delete/", views.delete_me, name="delete_me"),
    path("me/signout/", views.signout, name="signout"),
    path("me/new-code/", views.new_code, name="new_code"),
    path("privacy/", views.privacy, name="privacy"),
    path("photos/<uuid:pk>/image/", views.photo_image, name="photo_image"),
    path("display/", views.display, name="display"),
    path("api/display/next/", views.display_next, name="display_next"),
    path("api/display/status/", views.display_status, name="display_status"),
]
