"""Language detection tests."""

from app.rag.language import detect_language


def test_detect_english() -> None:
    assert detect_language("What is the CSE100 syllabus?") == "en"


def test_detect_hindi() -> None:
    assert detect_language("मेरे अंक क्या हैं?") == "hi"


def test_detect_hinglish() -> None:
    assert detect_language("mera attendance kitna hai?") == "hinglish"
