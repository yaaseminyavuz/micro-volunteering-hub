"""Kullanıcı girdisi için ortak doğrulama ve temizleme."""
import re

from django import forms

HTML_TAG = re.compile(r"<\s*[/!?]?\s*[a-zA-Z][^>]*>|<!--")
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(value, max_length=None):
    """Kontrol karakterlerini temizler; HTML etiketi içeren veya çok uzun girdiyi reddeder."""
    value = CONTROL_CHARS.sub("", value or "").strip()
    if HTML_TAG.search(value):
        raise forms.ValidationError("Güvenlik nedeniyle HTML etiketi kullanılamaz.")
    if max_length and len(value) > max_length:
        raise forms.ValidationError(f"En fazla {max_length} karakter yazabilirsin.")
    return value


class SanitizedTextMixin:
    """`sanitized_fields` içindeki her alanı clean_text'ten geçirir: {alan: üst sınır}."""

    sanitized_fields = {}

    def _clean_fields(self):
        super()._clean_fields()
        for name, limit in self.sanitized_fields.items():
            if name in self.cleaned_data:
                try:
                    self.cleaned_data[name] = clean_text(self.cleaned_data[name], limit)
                except forms.ValidationError as error:
                    self.add_error(name, error)
