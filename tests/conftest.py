"""Pytest session setup for external NLP test resources."""

import pytest


def _ensure_spacy_model() -> None:
    import spacy
    from spacy.cli import download

    try:
        spacy.load("en_core_web_sm")
    except OSError:
        download("en_core_web_sm")
        spacy.load("en_core_web_sm")


def _ensure_nltk_resource(resource_path: str, download_name: str) -> None:
    import nltk

    try:
        nltk.data.find(resource_path)
    except LookupError:
        nltk.download(download_name, quiet=True)
        nltk.data.find(resource_path)


@pytest.fixture(scope="session", autouse=True)
def ensure_test_resources() -> None:
    _ensure_spacy_model()

    resources = (
        ("tokenizers/punkt", "punkt"),
        ("tokenizers/punkt_tab", "punkt_tab"),
        ("corpora/stopwords", "stopwords"),
        (
            "taggers/averaged_perceptron_tagger",
            "averaged_perceptron_tagger",
        ),
        (
            "taggers/averaged_perceptron_tagger_eng",
            "averaged_perceptron_tagger_eng",
        ),
    )
    for resource_path, download_name in resources:
        _ensure_nltk_resource(resource_path, download_name)
