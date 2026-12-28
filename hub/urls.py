from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("healthz/", views.healthz, name="healthz"),
    # Kimlik doğrulama
    path("kayit/", views.register, name="register"),
    path("giris/", auth_views.LoginView.as_view(template_name="registration/login.html"), name="login"),
    path("cikis/", auth_views.LogoutView.as_view(), name="logout"),
    path("parola-degistir/", views.ChangePasswordView.as_view(), name="password_change"),
    # Panel ve profil
    path("panel/", views.dashboard, name="dashboard"),
    path("profil/", views.profile, name="profile"),
    path("profil/sil/", views.account_delete, name="account_delete"),
    path("gizlilik/", views.privacy, name="privacy"),
    # Görevler
    path("gorevler/", views.task_list, name="task_list"),
    path("gorevler/yeni/", views.task_create, name="task_create"),
    path("gorevler/<int:pk>/", views.task_detail, name="task_detail"),
    path("gorevler/<int:pk>/duzenle/", views.task_edit, name="task_edit"),
    path("gorevler/<int:pk>/sil/", views.task_delete, name="task_delete"),
    path("gorevler/<int:pk>/durum/", views.task_toggle, name="task_toggle"),
    path("gorevler/<int:pk>/katkilar/", views.task_submissions, name="task_submissions"),
    path("katkilar/<int:pk>/degerlendir/", views.review_submission, name="review_submission"),
    # Gönüllü
    path("katkilarim/", views.my_contributions, name="my_contributions"),
    path("rozetler/", views.badges, name="badges"),
    # Yönetici paneli
    path("yonetim/kullanicilar/", views.panel_users, name="panel_users"),
    path("yonetim/kullanicilar/<int:pk>/durum/", views.panel_user_toggle, name="panel_user_toggle"),
    path("yonetim/gorevler/", views.panel_tasks, name="panel_tasks"),
]
