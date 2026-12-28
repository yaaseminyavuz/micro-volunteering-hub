# Micro-Volunteering Hub

5-15 dakikada tamamlanabilen kısa dijital gönüllülük görevlerini bir araya getiren web uygulaması.
Yazılım Mühendisliği dönem projesi · Yasemin Yavuz (230201073)

**Teknoloji:** Python 3 · Django 5.2 · PostgreSQL · HTML/CSS/JavaScript · Gunicorn + WhiteNoise · Render

---

## 1. Özellikler

| Rol | Yapabilecekleri |
|---|---|
| **Gönüllü** | Kayıt/giriş, profil ve yetenek seçimi, görev arama ve filtreleme (kategori, yetenek, süre), **yeteneğe göre önerilen görevler**, katkı gönderme (reddedilirse düzeltip yeniden gönderme), katkı geçmişi, etki istatistikleri, rozetler |
| **Kurum** | Kurum profili, görev yayınlama/düzenleme/kapatma/silme, gerekli yetenek ve süre belirleme, gönüllü katkılarını inceleyip **onaylama/reddetme** (gerekçe ile) |
| **Yönetici** | Kullanıcıları listeleme/devre dışı bırakma, tüm görevleri izleme/kapatma/silme, kategori-yetenek-rozet yönetimi (Django admin) |

Güvenlik: Argon2 ile parola özetleme, rol bazlı yetkilendirme, CSRF koruması, girdi doğrulama, canlıda HTTPS yönlendirmesi ve güvenli çerezler.

## 2. Yerelde çalıştırma

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt

python manage.py migrate
python manage.py seed_demo        # örnek veri; parola DEMO_PASSWORD'den alınır, yoksa üretilip ekrana yazılır
python manage.py createsuperuser  # yönetici hesabı
python manage.py runserver
```

Tarayıcıda http://127.0.0.1:8000 adresini aç. Demo hesaplar: kurum `patidostlari`, `acikses`, `ceviritopluluk`; gönüllü `ayse`, `mehmet`, `elif` (parola: `DEMO_PASSWORD` değeri veya komutun yazdırdığı parola).

Testler: `python manage.py test`

Yerelde varsayılan olarak SQLite kullanılır. PostgreSQL ile çalıştırmak için:
`export DATABASE_URL=postgres://kullanici:sifre@localhost:5432/mvh`

## 3. Canlıya alma (Render + PostgreSQL)

### 3.1 Kodu GitHub'a yükle
```bash
git init && git add . && git commit -m "Micro-Volunteering Hub"
# GitHub'da boş bir repo aç, sonra:
git remote add origin https://github.com/KULLANICI/micro-volunteering-hub.git
git branch -M main && git push -u origin main
```

### 3.2 PostgreSQL veritabanı
Render'ın ücretsiz Postgres'i **oluşturulduktan 30 gün sonra sona erer** ([Render docs](https://render.com/docs/free)). Dönem sonuna kadar dayanması için şunlardan birini öner:
- **Neon** (neon.tech) veya **Supabase**: ücretsiz bir PostgreSQL projesi aç, **Connection string**'i kopyala (`postgresql://...?sslmode=require`).
- Ücretli Render Postgres (küçük plan) kullanmak da mümkündür.

### 3.3 Render'da web servisi
1. render.com → **New → Blueprint** → GitHub reposunu seç (`render.yaml` otomatik okunur). Alternatif: **New → Web Service** ve ayarları elle gir:
   - Build Command: `bash build.sh`
   - Start Command: `gunicorn config.wsgi:application --log-file -`
2. Ortam değişkenleri (Environment):

| Değişken | Değer |
|---|---|
| `DATABASE_URL` | 3.2'de kopyaladığın PostgreSQL adresi |
| `DJANGO_ENV` | `production` |
| `DJANGO_SECRET_KEY` | Uzun rastgele metin (Blueprint otomatik üretir) |
| `PYTHON_VERSION` | `3.12.8` |
| `DJANGO_SUPERUSER_USERNAME` / `DJANGO_SUPERUSER_EMAIL` / `DJANGO_SUPERUSER_PASSWORD` | İlk yönetici hesabı (ilk deploy'da oluşturulur) |
| `SEED_DEMO` | Sunumda örnek veri istiyorsan `1` (sonra `0` yap) |
| `DEMO_PASSWORD` | Demo hesaplarının parolası (`SEED_DEMO=1` ise zorunlu) |
| `SIMULATE_DB_FAILURE` | Normalde `0`; hata senaryosunu gösterirken `1` |
| `DJANGO_ALLOWED_HOSTS` | Özel alan adın, örn. `alanadim.com,www.alanadim.com` |

3. **Deploy**. Build sırasında bağımlılıklar kurulur, statik dosyalar toplanır, **veritabanı tabloları oluşturulur** (`migrate`), kategori/yetenek/rozet tanımları yüklenir. Bittiğinde `https://micro-volunteering-hub.onrender.com` benzeri bir adres alırsın.

> Ücretsiz web servisi 15 dakika trafik almazsa uyur; ilk istek ~1 dakika sürebilir. Sunumdan önce siteyi bir kez açıp uyandır.

### 3.4 Alan adı (domain) bağlama
1. Alan adını bir kayıt şirketinden satın al (Namecheap, GoDaddy, Natro, Turhost vb.). `.xyz`, `.site`, `.online` gibi uzantılar genelde ucuzdur. GitHub Student Developer Pack'in sunduğu ücretsiz alan adı kampanyasını da kontrol et (koşullar değişebilir).
2. Render → servisin **Settings → Custom Domains → Add Custom Domain** → alan adını yaz (hem `alanadim.com` hem `www.alanadim.com`).
3. Render'ın ekranda gösterdiği **DNS kayıtlarını** (CNAME / A) alan adı sağlayıcının DNS paneline gir.
4. Render ücretsiz **SSL sertifikasını** otomatik verir (DNS yayılımı birkaç dakika–birkaç saat sürebilir).
5. `DJANGO_ALLOWED_HOSTS` değişkenine alan adlarını yaz → servis yeniden başlar. (CSRF için `https://` kaynakları otomatik eklenir.)

## Mimari

```mermaid
flowchart TD
    B[Tarayıcı: HTML, CSS, JS] -->|HTTPS| G[Gunicorn + WhiteNoise / Render]
    G --> M[Middleware: güvenlik, CSRF, oturum, CSP, DB hata yakalama]
    M --> U[urls.py] --> V[views.py: rol kontrolü]
    V --> F[forms.py + validators.py]
    V --> S[services.py: eşleştirme, istatistik, rozet]
    V --> T[templates/]
    F --> O[models.py: Django ORM]
    S --> O
    O --> P[(PostgreSQL / Neon)]
```

## Uç noktalar (endpoints)

Uygulama sunucu taraflı HTML üretir; ayrı bir JSON API yoktur.

| Yöntem | Yol | Rol | Açıklama |
|---|---|---|---|
| GET | `/`, `/gorevler/`, `/gizlilik/`, `/healthz/` | Herkes | Ana sayfa, görev listesi, gizlilik, sağlık kontrolü |
| GET, POST | `/kayit/`, `/giris/` | Herkes | Kayıt ve giriş |
| POST | `/cikis/` | Giriş yapmış | Çıkış |
| GET, POST | `/profil/`, `/parola-degistir/`, `/profil/sil/` | Giriş yapmış | Profil, parola, hesap silme |
| GET | `/panel/` | Giriş yapmış | Role göre panel |
| GET, POST | `/gorevler/<id>/` | Herkes / Gönüllü (POST) | Görev ayrıntısı, katkı gönderme |
| GET, POST | `/gorevler/yeni/`, `/gorevler/<id>/duzenle/` | Kurum | Görev oluşturma, düzenleme |
| GET, POST | `/gorevler/<id>/sil/` | Kurum, Yönetici | Silme |
| POST | `/gorevler/<id>/durum/` | Kurum, Yönetici | Açma/kapatma |
| GET | `/gorevler/<id>/katkilar/` | Kurum | Katkıları listeleme |
| POST | `/katkilar/<id>/degerlendir/` | Kurum | Onay/ret |
| GET | `/katkilarim/`, `/rozetler/` | Gönüllü | Geçmiş ve rozetler |
| GET, POST | `/yonetim/...`, `/admin/` | Yönetici | Yönetim |

## Güvenlik, hata dayanıklılığı ve etik

- **Girdi temizleme:** `hub/validators.py` HTML etiketlerini ve aşırı uzun girdiyi reddeder; şablonlar çıktıyı otomatik kaçışlar; CSP harici/satır içi script'i engeller. Sorgular ORM ile parametrelidir (SQL Injection).
- **Sırlar:** tüm anahtar ve parolalar ortam değişkenlerinden okunur.
- **Rollback:** çok adımlı yazmalar `transaction.atomic` içindedir. `SIMULATE_DB_FAILURE=1` iken bir katkıyı onaylamak hatayı tetikler: işlem geri alınır, hata loglanır, kullanıcıya mesaj gösterilir.
- **PII:** Argon2 parola özeti, yönetici listelerinde maskeli e-posta, hesap silme, ön işaretsiz onay kutusu.
- **Algoritmik yanlılık:** öneri kural tabanlıdır ve yalnızca yetenekleri kullanır. Sınırları: çok yetenek seçen gönüllü daha fazla öneri görür; çok yetenek isteyen görevler üste çıkabilir; yetenek seçmeyen öneri alamaz (tüm görevler listede görünür).

## 4. Veritabanı şeması

Öneri raporundaki 8 tabloya ek olarak `categories` (yönetilebilir kategoriler) ve `user_badges` (kazanılan rozetler) vardır; toplam 10 tablo.

```mermaid
erDiagram
    users ||--o{ micro_tasks : "kurum yayınlar"
    users ||--o{ user_skills : ""
    skill_tags ||--o{ user_skills : ""
    micro_tasks ||--o{ task_skills : ""
    skill_tags ||--o{ task_skills : ""
    users ||--o{ task_completions : "gönüllü"
    micro_tasks ||--o{ task_completions : ""
    users ||--|| impact_metrics : ""
    users ||--o{ user_badges : ""
    badges ||--o{ user_badges : ""
    categories ||--o{ micro_tasks : ""
```

- `user_skills` ve `task_skills`: kullanıcı↔yetenek ve görev↔yetenek çoka-çok ilişkileri (benzersiz kısıtlı).
- `task_completions`: kullanıcı↔görev katılımı; (görev, gönüllü) çifti benzersizdir. Durumlar: `submitted`, `approved`, `rejected`.
- `impact_metrics`: onaylı katkılardan **yeniden hesaplanır**; böylece tutarlılık bozulmaz.

## 5. Kural tabanlı görev eşleştirme

`hub/services.py` içinde: gönüllünün yetenekleri ile görevin gerekli yetenekleri karşılaştırılır; her görev için `match_count` (eşleşen) ve `required_count` (gerekli) hesaplanır. Panelde en az bir yeteneği eşleşen açık görevler, eşleşmesi çok olandan başlayarak önerilir. Görev listesinde "Bana uygun olanlar" sıralaması aynı mantığı kullanır.

## 6. Proje yapısı

```
config/            Django ayarları, ana URL, WSGI
hub/models.py      10 tablo
hub/validators.py  girdi doğrulama ve temizleme
hub/middleware.py  CSP ve veritabanı hata yakalama
hub/services.py    eşleştirme, etki istatistiği, rozet mantığı
hub/views.py       görünümler (rol kontrolleri decorators.py içinde)
hub/forms.py       doğrulamalı formlar
hub/tests.py       birim + entegrasyon + işlevsel testler
hub/management/    seed_basics, seed_demo komutları
templates/ static/ arayüz
render.yaml build.sh Procfile    dağıtım
```
