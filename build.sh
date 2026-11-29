#!/usr/bin/env bash
# Render "Build Command": bash build.sh
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt

python manage.py collectstatic --no-input
python manage.py migrate --no-input
python manage.py seed_basics

# Render ücretsiz planda shell yok; yönetici hesabı ortam değişkenleriyle oluşturulur.
if [ -n "$DJANGO_SUPERUSER_USERNAME" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
  export DJANGO_SUPERUSER_EMAIL="${DJANGO_SUPERUSER_EMAIL:-admin@example.com}"
  python manage.py createsuperuser --no-input || echo "Yönetici hesabı zaten var, atlandı."
fi

# Sunum için örnek veri (isteğe bağlı): SEED_DEMO=1
if [ "$SEED_DEMO" = "1" ]; then
  python manage.py seed_demo
fi
