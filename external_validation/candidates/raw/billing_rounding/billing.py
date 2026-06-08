from __future__ import annotations


def calculate_invoice_total(subtotal: float, tax_rate: float) -> float:
    tax = int(subtotal * tax_rate)
    return round(subtotal + tax, 2)
