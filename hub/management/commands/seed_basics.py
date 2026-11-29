from django.core.management.base import BaseCommand

from hub.models import Badge, Category, SkillTag

CATEGORIES = [
    ("Erişilebilirlik", "Görme veya işitme engelli bireyler için içerik doğrulama ve düzenleme"),
    ("Çeviri", "Kısa metinlerin sosyal etki projeleri için çevrilmesi"),
    ("Redaksiyon", "Duyuru ve bilgilendirme metinlerinin kontrolü"),
    ("Dijital Farkındalık", "Sosyal sorumluluk kampanyalarına içerik desteği"),
    ("Araştırma ve Veri", "Kısa araştırma, veri girişi ve doğrulama görevleri"),
]

SKILLS = [
    "Çeviri (EN→TR)",
    "Çeviri (TR→EN)",
    "Redaksiyon",
    "Yazım ve Dil Bilgisi",
    "Ses Deşifresi",
    "İçerik Yazarlığı",
    "Sosyal Medya",
    "Veri Girişi",
    "Araştırma",
    "Grafik Tasarım",
    "Erişilebilirlik",
    "Programlama",
]

BADGES = [
    ("İlk Adım", "İlk onaylanmış mikro görevini tamamladın.", "🌱", "tasks", 1),
    ("Isınıyor", "5 görevin onaylandı.", "🔥", "tasks", 5),
    ("Gönüllü Kahraman", "10 görevin onaylandı.", "🦸", "tasks", 10),
    ("Etki Yaratıcı", "25 görevin onaylandı.", "🌍", "tasks", 25),
    ("30 Dakika Kulübü", "Toplam 30 dakika katkı sağladın.", "⏱️", "minutes", 30),
    ("Zaman Bağışçısı", "Toplam 1 saat katkı sağladın.", "⌛", "minutes", 60),
    ("5 Saatlik Etki", "Toplam 5 saat katkı sağladın.", "🏅", "minutes", 300),
]


class Command(BaseCommand):
    help = "Kategori, yetenek ve rozet tanımlarını oluşturur (tekrar çalıştırılabilir, mevcut kayıtları bozmaz)."

    def handle(self, *args, **options):
        for name, description in CATEGORIES:
            Category.objects.get_or_create(name=name, defaults={"description": description})
        for name in SKILLS:
            SkillTag.objects.get_or_create(name=name)
        for name, description, icon, metric, threshold in BADGES:
            Badge.objects.get_or_create(
                name=name,
                defaults={"description": description, "icon": icon, "metric": metric, "threshold": threshold},
            )
        self.stdout.write(self.style.SUCCESS("Temel veriler hazır."))
