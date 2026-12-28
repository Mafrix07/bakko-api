def fmt_f(amount: int) -> str:
    """2500 → « 2 500 F » (espaces insécables), comme la fonction SQL fmt_f."""
    return f"{amount:,}".replace(",", "\u00a0") + "\u00a0F"
