"""Offline integration check using disposable databases, files and no API key.

Does not modify the deployed database, indexes, uploads, or environment file.
"""
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "scamsense.settings")
os.environ["OPENAI_API_KEY"] = ""
os.environ["VECTOR_STORE_BACKEND"] = "sqlite"
os.environ["SQLITE_EMBEDDING_MODE"] = "lexical"

from django.conf import settings

with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    settings.DATABASES["default"]["NAME"] = root / "db.sqlite3"
    settings.SQLITE_VECTOR_PATH = root / "vectors.sqlite3"
    settings.MEDIA_ROOT = root / "media"
    settings.STATIC_ROOT = root / "static"
    settings.ALLOWED_HOSTS = ["testserver"]
    settings.DEBUG = False
    import django
    django.setup()
    from django.core.management import call_command
    from django.test import Client
    from ingestion.pipeline.ingest import ingest_rawdoc
    from ingestion.pipeline.loaders import load_pdf
    from ingestion.pipeline.store import get_store
    from chat.answer import answer_question, EXTRACTIVE
    import pymupdf

    call_command("check")
    call_command("migrate", verbosity=0, interactive=False)
    call_command("collectstatic", verbosity=0, interactive=False)
    assert list(settings.STATIC_ROOT.rglob("*.css")), "No collected CSS"
    assert Client().get("/").status_code == 200
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_textbox(pymupdf.Rect(30, 30, 550, 800),
                            "Gift cards are for gifts. Never pay a scammer with gift cards. " * 15)
        raw = load_pdf(pdf.tobytes(), title="Gift cards", publisher="FTC")
    ingest_rawdoc(raw)
    expected = get_store().count()
    assert expected > 0
    get_store.cache_clear()
    assert get_store().count() == expected
    assert answer_question("gift cards scammer").mode == EXTRACTIVE
    from django.db import connections
    connections.close_all()
    get_store.cache_clear()
    print("PASS: checks, migrations, static files, home page, PDF extraction, ingestion,")
    print("persistent retrieval after reopen, and no-key cited passage fallback.")
