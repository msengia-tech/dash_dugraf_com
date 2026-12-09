# utils/formats.py
from babel.numbers import format_currency, format_decimal, format_percent


def fmt_currency(value: float, currency: str = "USD", locale: str = "pt_BR") -> str:
    return format_currency(value or 0.0, currency, locale=locale)


def fmt_percent(value: float | None, locale: str = "pt_BR", fmt: str = "#,##0.0%") -> str | None:
    if value is None:
        return None
    return format_percent(value, locale=locale, format=fmt)


def fmt_num(value: float, locale: str = "pt_BR", fmt: str = "#,##0") -> str:
    return format_decimal(value or 0.0, locale=locale, format=fmt)
