#!/usr/bin/env python
"""Django'nun komut satırı yardımcı programı."""
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Django bulunamadı. Önce sanal ortamı etkinleştirip "
            "'pip install -r requirements.txt' komutunu çalıştırın."
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
