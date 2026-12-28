import os

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.utils.crypto import get_random_string

from hub import services
from hub.models import Category, MicroTask, SkillTag, TaskCompletion, TaskSkill, User, UserSkill

ORGS = [
    ("patidostlari", "Pati Dostları Hayvan Barınağı"),
    ("acikses", "Açık Ses Erişilebilirlik Derneği"),
    ("ceviritopluluk", "Açık Kaynak Çeviri Topluluğu"),
]

VOLUNTEERS = [
    ("ayse", "Ayşe", "Demir", ["Çeviri (EN→TR)", "Redaksiyon"]),
    ("mehmet", "Mehmet", "Kaya", ["Ses Deşifresi", "Yazım ve Dil Bilgisi"]),
    ("elif", "Elif", "Şahin", ["Sosyal Medya", "İçerik Yazarlığı"]),
]

# (kurum, başlık, kategori, süre, açıklama, içerik, yetenekler)
TASKS = [
    ("patidostlari", "Sahiplendirme duyurusunu düzelt", "Redaksiyon", 8,
     "Barınağımızın sahiplendirme duyurusundaki yazım ve noktalama hatalarını düzeltin.",
     "Barınağımızda yeni yuva bekleyen 12 kedi ve 8 köpek var. Hepsi asilanmış, kisirlastirilmis ve cipli. "
     "Sahiplenmek isteyenler hafta ici her gun 10.00-16.00 arasinda barinagimiza gelebilir.",
     ["Redaksiyon", "Yazım ve Dil Bilgisi"]),
    ("patidostlari", "Mama bağışı kampanyası için kısa metin yaz", "Dijital Farkındalık", 12,
     "Sosyal medyada paylaşılacak 280 karakterlik bir mama bağışı çağrısı yazın.",
     "Kış geliyor. Barınağımızın mama stoğu 2 haftalık. Amacımız bağış toplamak.",
     ["İçerik Yazarlığı", "Sosyal Medya"]),
    ("acikses", "Ses dökümünü doğrula", "Erişilebilirlik", 10,
     "Görme engelli bireyler için hazırlanan sesli kitap bölümünün yazılı dökümünü kontrol edin ve hataları düzeltin.",
     "Bir varmış bir yokmuş, evvel zaman içinde, kalbur saman içinde, develer tellal iken, pireler berber iken... "
     "ben anamın beşiğini tıngır mıngır sallar iken. Küçük bir köyde yaşlı bir bilge ve onun bir keçisi varmış.",
     ["Ses Deşifresi", "Yazım ve Dil Bilgisi"]),
    ("acikses", "Alt metin (alternatif yazı) önerisi yaz", "Erişilebilirlik", 6,
     "Web sitemizdeki 3 görsel için ekran okuyucu kullanıcılarına yönelik kısa açıklamalar yazın.",
     "Görsel 1: Bir grup gönüllü, parkta çöp toplarken. Görsel 2: Büyük puntolu bir kitabı okuyan yaşlı bir kadın. "
     "Görsel 3: Bir rampadan inen tekerlekli sandalyedeki çocuk.",
     ["Erişilebilirlik", "İçerik Yazarlığı"]),
    ("ceviritopluluk", "Kısa bir README paragrafını Türkçeye çevir", "Çeviri", 10,
     "Açık kaynak projemizin tanıtım paragrafını Türkçeye çevirin.",
     "This project helps volunteers find small tasks they can finish in a few minutes. "
     "No long-term commitment is required: pick a task, do your part, and see the impact you make.",
     ["Çeviri (EN→TR)"]),
    ("ceviritopluluk", "Duyuru metnini İngilizceye çevir", "Çeviri", 15,
     "Topluluk etkinliği duyurusunu İngilizceye çevirin.",
     "Bu cumartesi saat 14.00'te çevrim içi bir araya geliyoruz. Katılım ücretsizdir, "
     "yeni gönüllüleri bekliyoruz!",
     ["Çeviri (TR→EN)"]),
    ("ceviritopluluk", "Araştırma: 5 yerel dernek bul", "Araştırma ve Veri", 15,
     "Şehrinizde faaliyet gösteren, gönüllü arayan 5 derneği ve iletişim sayfalarını listeleyin.",
     "", ["Araştırma", "Veri Girişi"]),
]


class Command(BaseCommand):
    help = "Sunum/deneme için örnek kurum, gönüllü ve görevler oluşturur."

    @staticmethod
    def _is_old_demo(user, env_password):
        """DEMO_PASSWORD verilmişse daha önce oluşturulmuş demo hesaplarının parolası da yenilenir."""
        return bool(env_password) and user.email == f"{user.username}@example.com"

    def handle(self, *args, **options):
        call_command("seed_basics")
        env_password = os.environ.get("DEMO_PASSWORD")
        if not env_password and settings.IS_PRODUCTION:
            self.stderr.write("DEMO_PASSWORD tanımlı değil; canlı ortamda demo verisi yüklenmedi.")
            return
        password = env_password or get_random_string(14)

        orgs = {}
        for username, org_name in ORGS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"email": f"{username}@example.com", "role": User.Role.ORGANIZATION,
                          "organization_name": org_name},
            )
            if created or self._is_old_demo(user, env_password):
                user.set_password(password)
                user.save()
            orgs[username] = user

        volunteers = {}
        for username, first, last, skills in VOLUNTEERS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"email": f"{username}@example.com", "role": User.Role.VOLUNTEER,
                          "first_name": first, "last_name": last},
            )
            if created or self._is_old_demo(user, env_password):
                user.set_password(password)
                user.save()
            for skill in SkillTag.objects.filter(name__in=skills):
                UserSkill.objects.get_or_create(user=user, skill=skill)
            volunteers[username] = user

        created_tasks = {}
        for org_username, title, category, minutes, description, content, skills in TASKS:
            task, created = MicroTask.objects.get_or_create(
                organization=orgs[org_username],
                title=title,
                defaults={
                    "category": Category.objects.get(name=category),
                    "description": description,
                    "task_content": content,
                    "estimated_minutes": minutes,
                    "max_volunteers": 10,
                },
            )
            if created:
                for skill in SkillTag.objects.filter(name__in=skills):
                    TaskSkill.objects.get_or_create(task=task, skill=skill)
            created_tasks[title] = task

        # Örnek bir onaylı ve bir bekleyen katkı
        first = created_tasks["Sahiplendirme duyurusunu düzelt"]
        second = created_tasks["Ses dökümünü doğrula"]
        TaskCompletion.objects.get_or_create(
            task=first, volunteer=volunteers["ayse"],
            defaults={"submission_text": "Düzeltilmiş metin: Barınağımızda yeni yuva bekleyen 12 kedi ve 8 köpek var. "
                                         "Hepsi aşılanmış, kısırlaştırılmış ve çipli.",
                      "status": TaskCompletion.Status.APPROVED, "feedback": "Teşekkürler, harika iş!",
                      "reviewed_at": timezone.now()},
        )
        TaskCompletion.objects.get_or_create(
            task=second, volunteer=volunteers["mehmet"],
            defaults={"submission_text": "Metinde 'evvel zaman içinde' ifadesi doğru yazılmış; 'tıngır mıngır' kısmında hata yok."},
        )
        for volunteer in volunteers.values():
            services.recalculate_impact(volunteer)

        self.stdout.write(self.style.SUCCESS("Demo verisi hazır."))
        self.stdout.write(f"Kurumlar: {', '.join(u for u, _ in ORGS)}")
        self.stdout.write(f"Gönüllüler: {', '.join(v[0] for v in VOLUNTEERS)}")
        if env_password:
            self.stdout.write("Parola: DEMO_PASSWORD değişkenindeki değer.")
        else:
            self.stdout.write(f"Yeni hesapların parolası (yerel): {password}")
