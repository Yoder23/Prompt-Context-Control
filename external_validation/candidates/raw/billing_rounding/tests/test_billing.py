from billing import calculate_invoice_total


def test_invoice_total_keeps_fractional_tax():
    assert calculate_invoice_total(100.00, 0.0825) == 108.25
