from decimal import Decimal

from django.utils.translation import get_language


def format_money(value, *, two_decimal=False):
    numeric = Decimal(value)
    value = (
        f"{numeric:,.0f}" if not two_decimal and numeric == numeric.to_integral_value() else f"{numeric:,.2f}"
    )
    if get_language() == "ar":
        return f"{value.translate(str.maketrans('0123456789,.', '٠١٢٣٤٥٦٧٨٩٬٫'))} ج.م."
    return f"{value} EGP"


def format_usd(value):
    return f"${value:,.2f} USD"
