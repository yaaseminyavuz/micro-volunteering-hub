from django import template

from ..privacy import mask_email

register = template.Library()
register.filter("mask_email", mask_email)
