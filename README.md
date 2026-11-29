# Micro-Volunteering Hub

Django ve PostgreSQL tabanlı **Micro-Volunteering Hub** web uygulaması; kısa süreli mikro gönüllülük görevlerinin oluşturulmasını, keşfedilmesini, tamamlanmasını, onaylanmasını ve gönüllülerin katkı/etki metriklerinin takip edilmesini sağlar.

## Canlı Demo ve Kaynak Kod

* **Canlı Uygulama:** [https://micro-volunteering-hub.onrender.com/](https://micro-volunteering-hub.onrender.com/)
* **GitHub Deposu:** [https://github.com/yaaseminyavuz/micro-volunteering-hub](https://github.com/yaaseminyavuz/micro-volunteering-hub)

> **Not:** Ücretsiz Render planında uygulama belirli bir süre işlem yapılmadığında uyku moduna geçebilir; ilk açılış 30–50 saniye sürebilir.

## Temel Özellikler ve Roller

* **Roller:** *Volunteer* (Gönüllü), *Organization* (Kurum/Organizasyon) ve *Administrator* (Yönetici).
* **Görev Akışı:** Görev listeleme ve detay inceleme, beceri etiketlerine göre filtreleme, görev başvurusu/tamamlama ve organizasyon onay süreci.
* **Etki ve İstatistikler:** Katkı süresi (`minutes_contributed`), tamamlanan görevler ve rozet/etki metriklerinin takibi.

## Kullanılan Teknolojiler

* **Backend:** Python, Django
* **Veritabanı:** PostgreSQL (Bulutta **Neon**, yerelde geliştirme/test için yapılandırılabilir)
* **Canlı Yayın (Hosting):** Render (Gunicorn ile WSGI yayını)
* **Frontend:** HTML, CSS, Django Templates

## Veritabanı Yapısı

İlişkisel şema; kullanıcılar, mikro görevler, beceri etiketleri, görev tamamlama kayıtları, etki metrikleri ve ilişkili ara/destek tablolarından oluşan **8 tablolu** bir model üzerine kuruludur.

## Yerel Kurulum ve Çalıştırma

### 1. Depoyu Klonla ve Sanal Ortam Kur

```bash
git clone [https://github.com/yaaseminyavuz/micro-volunteering-hub.git](https://github.com/yaaseminyavuz/micro-volunteering-hub.git)
cd micro-volunteering-hub
python -m venv .venv
