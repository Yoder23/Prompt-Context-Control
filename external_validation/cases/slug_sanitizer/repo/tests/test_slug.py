from slug import to_slug


def test_slug_is_lowercase_and_deduped():
    assert to_slug(" Hello,  World!! ") == "hello-world"


def test_slug_handles_simple_word():
    assert to_slug("Checkout") == "checkout"
