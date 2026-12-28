from django.urls import path

from .views import ExportView, LogoutView, MeView, OtpRequestView, OtpVerifyView, ProfileView, RefreshView

client_patterns = [
    path("auth/otp/request", OtpRequestView.as_view()),
    path("auth/otp/verify", OtpVerifyView.as_view()),
    path("auth/refresh", RefreshView.as_view()),
    path("auth/logout", LogoutView.as_view()),
    path("me", MeView.as_view()),
    path("me/profile", ProfileView.as_view()),
    path("me/export", ExportView.as_view()),
]
