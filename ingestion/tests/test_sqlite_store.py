import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase as DjangoTestCase, override_settings

from ingestion.pipeline.sqlite_store import SQLiteStore
from ingestion.pipeline.store import VectorRecord


class SQLiteStoreTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "vectors.sqlite3"

    def record(self, cid, text):
        return VectorRecord(cid, cid, text, text, {"title": text, "url": "https://ftc.gov/", "publisher": "FTC"})

    def test_persistence_upsert_filter_delete_and_clear(self):
        store = SQLiteStore(self.path, "lexical")
        store.add([self.record(1, "gift card scam"), self.record(2, "weather forecast")])
        reopened = SQLiteStore(self.path, "lexical")
        self.assertEqual(reopened.count(), 2)
        self.assertEqual(reopened.search("gift card", k=1)[0].chunk_id, 1)
        self.assertEqual(reopened.search("gift", where={"publisher": "FBI"}), [])
        reopened.add([self.record(1, "replacement")])
        self.assertEqual(reopened.count(), 2)
        reopened.delete_document(1)
        self.assertEqual([h.chunk_id for h in reopened.search("weather")], [2])
        reopened.clear()
        self.assertEqual(SQLiteStore(self.path, "lexical").search("anything"), [])

    def test_embedding_mode_cannot_silently_change(self):
        SQLiteStore(self.path, "lexical")
        with self.assertRaises(ValueError):
            SQLiteStore(self.path, "openai")

    @mock.patch.dict(os.environ, {"OPENAI_API_KEY": "test-only"})
    def test_openai_cosine_and_response_order(self):
        store = SQLiteStore(self.path, "openai")
        with mock.patch("openai.OpenAI") as client:
            api = client.return_value.__enter__.return_value
            api.embeddings.create.side_effect = [
                SimpleNamespace(data=[SimpleNamespace(index=1, embedding=[0, 1]),
                                      SimpleNamespace(index=0, embedding=[1, 0])]),
                SimpleNamespace(data=[SimpleNamespace(index=0, embedding=[1, 0])]),
            ]
            store.add([self.record(1, "gift"), self.record(2, "weather")])
            hits = SQLiteStore(self.path, "openai").search("gift")
        self.assertEqual([h.chunk_id for h in hits], [1, 2])
        self.assertAlmostEqual(hits[0].score, 0)
        self.assertAlmostEqual(hits[1].score, 1)


class SQLiteIntegrationTests(DjangoTestCase):
    def test_missing_optional_libraries_do_not_break_home_page(self):
        from ingestion.pipeline.loaders import LoaderError, html_to_rawdoc, load_pdf
        with mock.patch.dict("sys.modules", {"pymupdf": None, "trafilatura": None}):
            self.assertEqual(self.client.get("/").status_code, 200)
            with self.assertRaisesRegex(LoaderError, "PDF uploads require"):
                load_pdf(b"not a pdf")
            with self.assertRaisesRegex(LoaderError, "Web ingestion requires"):
                html_to_rawdoc("<p>article</p>")

    @mock.patch.dict(os.environ, {"OPENAI_API_KEY": ""})
    def test_ingest_reopen_answer_and_safe_index_build(self):
        from chat.answer import EXTRACTIVE, answer_question
        from ingestion.models import Chunk, Document
        from ingestion.pipeline.ingest import ingest_rawdoc
        from ingestion.pipeline.types import RawDoc

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "index.sqlite3"
            store = SQLiteStore(path, "lexical")
            text = "Gift cards are for gifts. Never pay a scammer with gift cards. " * 15
            ingest_rawdoc(RawDoc(pages=[text], title="Gift cards", source_type="scrape",
                                 url="https://consumer.ftc.gov/", publisher="FTC"), store=store)
            reopened = SQLiteStore(path, "lexical")
            with override_settings(RELEVANCE_MAX_DISTANCE=0.70):
                result = answer_question("gift cards scammer", store=reopened)
            self.assertEqual(result.mode, EXTRACTIVE)
            self.assertEqual(result.sources[0].publisher, "FTC")
            output = Path(folder) / "rebuilt.sqlite3"
            call_command("build_sqlite_index", output=str(output), mode="lexical", verbosity=0)
            self.assertEqual(SQLiteStore(output, "lexical").count(), Chunk.objects.count())
            with self.assertRaises(CommandError):
                call_command("build_sqlite_index", output=str(output), mode="lexical")
            self.assertEqual(Document.objects.count(), 1)
