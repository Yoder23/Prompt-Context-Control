from usernames import normalize_username


def test_normalize_username_lowercases_and_collapses_spaces():
    assert normalize_username(" Alice   Doe ") == "alice_doe"


def test_normalize_username_handles_simple_name():
    assert normalize_username("BOB") == "bob"


def test_normalize_username_collapses_punctuation():
    assert normalize_username("..Jane---Admin..") == "jane_admin"
