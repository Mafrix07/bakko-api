from django.urls import path

from .views import CelebratedView, NoticesView, WalletView

client_patterns = [
    path("wallet", WalletView.as_view()),
    path("wallet/celebrated", CelebratedView.as_view()),
    path("notices", NoticesView.as_view()),
]
