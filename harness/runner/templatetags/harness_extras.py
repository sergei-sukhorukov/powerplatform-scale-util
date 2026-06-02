from django import template
from django.template.defaultfilters import filesizeformat

register = template.Library()


@register.filter
def get(d, key):
    """Dict lookup by a variable key: {{ mydict|get:keyvar }}."""
    try:
        return d.get(key)
    except AttributeError:
        return None


@register.filter
def filesizeformat_safe(value):
    """filesizeformat that renders an em-dash for None/empty instead of erroring."""
    if value in (None, "", 0):
        return "–" if value is None or value == "" else "0 B"
    try:
        return filesizeformat(value)
    except (ValueError, TypeError):
        return "–"
