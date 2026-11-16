# ScamSense under a 512 MB quota

These changes are local only. No GitHub push, live deployment, data deletion,
API calls, or account upgrade was performed.

## What changed

Use `requirements-pythonanywhere.lock`, not `requirements.txt`, on PythonAnywhere.
The latter preserves the optional Chroma installation for existing developers.
The deployment profile has six direct dependencies and pins all 37 transitive
and direct distributions. `requirements-dev.txt` adds no test-only tools because
the tests use Django/unittest and the runtime PDF library.

* Django 5.2.19: Python 3.12-compatible 5.2 patch release. Explicit BigAutoField
  matches the existing migration; it prevents 5.2 from proposing a PK change.
* PyMuPDF 1.26.7: supports `import pymupdf`, `open`, metadata and page text
  extraction used here. Unlike the 2.x family selected by `>=2.1`, it has no
  mandatory dependencies. This is a compatibility pin, not a claim that older
  releases receive all subsequent security fixes. Review updates before opening
  uploads to untrusted users. OCR was never implemented and remains unsupported.
* Trafilatura, Requests and dotenv remain. Trafilatura preserves article,
  heading and date extraction; its Babel/lxml dependencies are intentional.
* OpenAI SDK remains for embeddings and cited chat answers.
* Chroma, NumPy, ONNX Runtime, tokenizers, Hugging Face, Kubernetes, telemetry,
  uvloop and server tooling are absent from the deployment lock. They were
  Chroma transitive dependencies, not direct application imports.
* PDF and web-extraction libraries load at feature use, with actionable loader
  errors. This keeps unrelated pages available if an optional feature package
  is missing; that feature still requires installation.

The opt-in SQLite index persists chunks, vectors and source metadata on disk.
`SQLITE_EMBEDDING_MODE=openai` uses the same text-embedding-3-small embeddings
and cosine distance as Chroma, but performs a linear scan rather than ANN
indexing. It is intended for this small knowledge base, not a large corpus.
No NumPy or local embedding model is needed. An API key and API access are
required for both ingestion and querying in this mode, even if chat falls back
to showing passages after a generation error. Embedding errors are not a
no-key fallback.

`SQLITE_EMBEDDING_MODE=lexical` is an explicit offline alternative: persistent
word-count cosine search, followed by the existing cited-passage fallback when
no API key is configured. It loses semantic paraphrase matching and needs
separate relevance evaluation; the existing 0.70 threshold is not tuned for it.
Changing modes requires a separately built index, never silent conversion.
The default backend remains Chroma unless explicitly changed in `.env`.

Existing Chroma files, database and uploaded PDFs are not changed automatically.
`build_sqlite_index` rebuilds from saved Django chunks without re-scraping,
deleting documents, or overwriting an existing output. A failed build may be
partial; select its output only after successful completion. Separate Django
and vector databases retain the existing architecture's lack of cross-database
atomic commits; back up both together while ingestion is stopped.

Official references:
[PyMuPDF 1.26.7](https://pypi.org/project/PyMuPDF/1.26.7/),
[PyMuPDF 2.x packaging](https://pymupdf.io/blog/pymupdf-2-1),
[Trafilatura](https://pypi.org/project/trafilatura/2.3.0/),
[OpenAI SDK release](https://pypi.org/project/openai/1.109.1/),
[PythonAnywhere system packages](https://www.pythonanywhere.com/batteries_included/).

## Measured storage and limits

| Item | Measurement / status |
| --- | --- |
| Old incomplete PythonAnywhere environment | About 409 MB, reported by user |
| Project before changes | 492 KB, user-provided `du` |
| New Linux CPython 3.12 x86-64 runtime package files | **144.28 MiB**, measured locally from installed Linux wheels, no bytecode |
| Largest Linux packages | PyMuPDF 54.88, Babel 29.48, Django 22.34, lxml 11.19 MiB |
| Environment/pip overhead | Allow 15–25 MiB, not yet measured on PythonAnywhere |
| Downloaded embedding model with SQLite | **0 bytes** |
| SQLite index, Django DB, uploads, static files | Corpus-dependent; must measure on server |
| Actual replacement PythonAnywhere environment | Not installed or measured yet |

Linux wheels were unpacked for size measurement on Windows, not executed there.
`du` allocated sizes and server filesystem accounting may differ. Local Windows
tests used native Windows wheels of the same locked versions.

Budget about 170 MiB for the replacement environment, 100 MiB for application
data/static/uploads/index, 100 MiB for temporary installation/index journal
space, and 25 MiB for source/logs/other files: approximately 395 MiB total.
These are budgets, not measured final usage. JSON embeddings are roughly
30–40 KiB per 1536-dimensional chunk before SQLite overhead; measure with the
actual corpus. SQLite journals and building a second index require additional
space. Upload growth is not capped by this change.

**Conclusion:** the revised application is a plausible fit in steady state for
a small knowledge base; the original local embedding stack is not retained.
A complete live fit is unverified. Retaining a 409 MB old environment alongside
a 170 MiB replacement cannot fit under 512 MB. Do not delete the old environment
or project data to get around this. Reclaim unrelated storage if available, or
arrange a verified off-account backup/testing workflow before replacing it.
Simply renaming the old environment saves no space.

## Transfer without GitHub

Upload the supplied `scamsense-pythonanywhere.zip` through PythonAnywhere's Files
tab into `/home/rdhillon6`. It contains source, tests, lock and guide only, with
no environment file, databases, vectors, uploaded files or virtual environments.
Use the Files editor to preserve any intentional server-only code changes
before extracting over the checkout. The repository's production configuration
continues to come from the existing `.env`.

```bash
cd /home/rdhillon6/CS2340-Project-3
unzip -o /home/rdhillon6/scamsense-pythonanywhere.zip
```

No `git pull` or `git push` is needed.

## Read-only preflight on PythonAnywhere

```bash
cd /home/rdhillon6/CS2340-Project-3
du -sh ~/.virtualenvs/scamsense ~/.cache . ~/scamsense-pythonanywhere.zip
du -h --max-depth=1 ~ 2>/dev/null | sort -h
quota -s
getconf GNU_LIBC_VERSION
/usr/bin/python3.12 -m pip list --format=freeze
```

Check the dashboard quota as well. PyMuPDF 1.26.7's Linux wheel needs glibc
2.28 or newer. The commands below forbid source builds; if no compatible wheel
exists, stop and check the system image rather than compiling under quota.

PythonAnywhere's preinstalled packages depend on its system image. They cannot
be inspected from this local workspace. Do not assume the system Django,
NumPy, PDF or OpenAI versions match. An isolated replacement avoids their
conflicts and gives a reproducible install. If storage forces evaluating
`--system-site-packages`, compare the inventory against **every lock entry**,
measure only the required overlays, and run `pip check` and all validations;
that is a separate, unverified deployment option, not the default below.

## Clean replacement (only after space preflight passes)

Preserve the existing virtualenv and leave the Web tab pointing at it until
the replacement passes verification. The commands deliberately stop if there
isn't room. Quota tools may use MB or MiB; allow **at least 270 MiB free** for
this workflow, including package installation and disposable tests. Additional
corpus/index space may be required. The known 409 MB environment makes that
precondition impossible unless other arrangements have been made.

```bash
set -e
cd /home/rdhillon6/CS2340-Project-3
# STOP here unless dashboard/quota confirms at least 270 MiB free.
test ! -e /home/rdhillon6/.virtualenvs/scamsense-lite || exit 1
/usr/bin/python3.12 -m venv /home/rdhillon6/.virtualenvs/scamsense-lite
source /home/rdhillon6/.virtualenvs/scamsense-lite/bin/activate
export PYTHONDONTWRITEBYTECODE=1
export PIP_NO_CACHE_DIR=1
export PIP_DISABLE_PIP_VERSION_CHECK=1

# One locked wheel at a time limits temporary unpack/download overlap.
# --no-deps is safe here only because the full dependency lock is supplied.
while IFS= read -r requirement; do
    case "$requirement" in ''|'#'*) continue ;; esac
    python -m pip install --no-cache-dir --no-compile --only-binary=:all: \
        --no-deps "$requirement" || break
done < requirements-pythonanywhere.lock

# Do not continue unless this succeeds and all lock packages are installed.
python -m pip check
python - <<'PY'
from importlib.metadata import version
from pathlib import Path
for line in Path('requirements-pythonanywhere.lock').read_text().splitlines():
    if line and not line.startswith('#'):
        name, expected = line.split('==')
        assert version(name) == expected, name
print('All locked packages installed')
PY

python scripts/verify_deployment.py
OPENAI_API_KEY= python manage.py test ingestion chat
python scripts/audit_storage.py
du -sh /home/rdhillon6/.virtualenvs/scamsense-lite
quota -s
```

If a batch fails, stop. Do not reload the app or keep adding unpinned packages.
`verify_deployment.py` uses temporary databases/media/static and disables API
calls. The tests cover HTML extraction and authenticated PDF upload too.

## Index and production verification

In the Files editor, add these to the existing `.env` without printing secrets:

```dotenv
VECTOR_STORE_BACKEND=sqlite
SQLITE_EMBEDDING_MODE=openai
SQLITE_VECTOR_PATH=/home/rdhillon6/CS2340-Project-3/vectors-openai-v1.sqlite3
```

Keep the existing `OPENAI_API_KEY`, production secret, debug and host settings.
The following build makes paid embedding API calls using that configured key;
it does not use a newly created account or purchase an upgrade. Choose lexical
instead in both places if no API use is wanted.

```bash
source /home/rdhillon6/.virtualenvs/scamsense-lite/bin/activate
cd /home/rdhillon6/CS2340-Project-3
export PYTHONDONTWRITEBYTECODE=1
python manage.py check
python manage.py migrate --check
python manage.py collectstatic --noinput
python manage.py build_sqlite_index \
    --output /home/rdhillon6/CS2340-Project-3/vectors-openai-v1.sqlite3 \
    --mode openai
python manage.py smoke_retrieval
python manage.py shell -c "from chat.answer import answer_question; a=answer_question('What should I do if I paid a scammer with a gift card?'); print(a.mode, len(a.sources)); assert a.sources"
python scripts/audit_storage.py
du -sh ~/.virtualenvs/scamsense-lite db.sqlite3 vectors-*.sqlite3 media staticfiles
quota -s
```

The source assertion confirms passages, not generation: with a working key,
check that the mode printed is `llm` and inspect its citations in the browser.
If only extractive results appear, inspect API/network failures. No real API
generation has been tested locally. `smoke_retrieval` is a quality gate: inspect
every question, especially lexical mode; do not claim equivalent recall based
only on unit tests.

If no chunks exist yet, populate sources/ingestion normally after choosing the
backend. Free-account outbound restrictions can block scraping FTC/FBI pages
even when OpenAI is accessible. The source-build command avoids this when
chunks already exist. For new web ingestion, test a real enabled source and
inspect `IngestionRun` and `Source.last_error`; network access is not fixed by
reducing dependencies. See [outbound restrictions](https://help.pythonanywhere.com/pages/403ForbiddenError/).

After the successful checks and a final quota check, change **Web → Virtualenv**
to `/home/rdhillon6/.virtualenvs/scamsense-lite`, keep the prepared WSGI config
and `/static/` and `/media/` mappings, then Reload. Verify `/`, login/admin,
one real PDF upload, one web ingestion attempt, a known retrieval query and
its cited answer. Recheck disk usage after the upload/index update and after
the process has served requests (imports may create bytecode unless disabled
in WSGI via `sys.dont_write_bytecode = True`). Never reload into a partial install.

For rollback, restore the previous `.env` backend settings and Web virtualenv
path. Keep the old environment, `db.sqlite3`, `chroma_db/` and `media/` intact.
Do not run `ingest --clear` as part of this migration.

## Local verification results

* 52 tests passed, including PDF uploads, web extraction, ingestion, citation
  logic, SQLite persistence/upsert/delete/filtering, model mismatch protection,
  embedding response ordering, cosine distances, safe index build and no-key
  passage fallback, and page loading with missing optional loaders. OpenAI calls
  are mocked; no real key is used.
* Separate disposable integration check: Django checks, migrations, static
  collection, production-mode home page, PDF extraction, ingestion, reopening
  the persistent index and cited passage fallback all passed.
* `makemigrations --check --dry-run`: no changes. `pip check`: no conflicts.
* No live PythonAnywhere disk measurement, API generation, outbound web scrape,
  WSGI reload or browser verification has been performed from this workspace.
