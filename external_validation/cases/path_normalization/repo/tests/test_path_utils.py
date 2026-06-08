from path_utils import normalize_report_path


def test_normalize_report_path_uses_forward_slashes():
    assert normalize_report_path(r"C:\repo\src\main.py") == "src/main.py"
