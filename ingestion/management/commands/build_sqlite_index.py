"""Create a new index from saved chunks without scraping or deleting anything."""
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from ingestion.models import Chunk
from ingestion.pipeline.chunking import ChunkData, text_for_embedding
from ingestion.pipeline.sqlite_store import SQLiteStore
from ingestion.pipeline.store import VectorRecord


class Command(BaseCommand):
    help = "Build a NEW SQLite index from existing chunks (does not modify Django data)."

    def add_arguments(self, parser):
        parser.add_argument("--output", required=True)
        parser.add_argument("--mode", choices=["openai", "lexical"], default="openai")

    def handle(self, *args, **options):
        path = Path(options["output"]).resolve()
        # Exclusive create: never overwrite an existing index or project database.
        try:
            with path.open("xb"):
                pass
        except FileExistsError as exc:
            raise CommandError("Output already exists; choose a new filename.") from exc
        store = SQLiteStore(path, options["mode"])
        batch = []
        for chunk in Chunk.objects.select_related("document").iterator(chunk_size=64):
            doc = chunk.document
            batch.append(VectorRecord(
                chunk_id=chunk.pk, document_id=doc.pk, text=chunk.text,
                embed_text=text_for_embedding(ChunkData(text=chunk.text, index=chunk.index, heading=chunk.heading), doc.title),
                metadata={"title": doc.title, "url": doc.url, "publisher": doc.publisher,
                          "heading": chunk.heading, "source_type": doc.source_type,
                          "published_date": doc.published_date.isoformat() if doc.published_date else ""},
            ))
            if len(batch) == 64:
                store.add(batch)
                batch = []
        store.add(batch)
        self.stdout.write(self.style.SUCCESS(f"Indexed {store.count()} chunks in {path}"))
        self.stdout.write("Only select this file after the command completes successfully; failed builds may be partial.")
