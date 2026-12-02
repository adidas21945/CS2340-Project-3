"""PDF upload (#6) and knowledge base management (#5, #11). Staff only."""
from django import forms
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import Chunk, Document, IngestionRun, Source
from .pipeline.ingest import clear_knowledge_base, prune_disabled, remove_source_documents, run_ingestion

MAX_UPLOAD_MB = 25


class PdfUploadForm(forms.ModelForm):
    class Meta:
        model = Source
        fields = ["name", "file", "publisher", "url", "published_date"]
        labels = {"name": "Title", "url": "Original URL (optional)"}
        widgets = {"published_date": forms.DateInput(attrs={"type": "date"})}

    def clean_file(self):
        f = self.cleaned_data.get("file")
        if not f:
            raise forms.ValidationError("Choose a PDF file.")
        if not f.name.lower().endswith(".pdf"):
            raise forms.ValidationError("Only PDF files are supported.")
        if f.size > MAX_UPLOAD_MB * 1024 * 1024:
            raise forms.ValidationError(f"PDF must be under {MAX_UPLOAD_MB} MB.")
        return f


@staff_member_required
def upload_pdf(request):
    if request.method == "POST":
        form = PdfUploadForm(request.POST, request.FILES)
        if form.is_valid():
            source = form.save(commit=False)
            source.source_type = Source.PDF
            source.save()
            run = run_ingestion([source], trigger="upload")
            if run.status == IngestionRun.SUCCESS:
                if run.docs_skipped:
                    messages.info(request, f"'{source.name}' is already in the knowledge base.")
                else:
                    messages.success(request, f"Ingested '{source.name}': {run.chunks_added} chunks added.")
            else:
                messages.error(request, f"Could not ingest '{source.name}': {run.errors[0]['error']}")
            return redirect("ingestion:upload_pdf")
    else:
        form = PdfUploadForm()

    recent = Source.objects.filter(source_type=Source.PDF).order_by("-created_at")[:10]
    return render(request, "ingestion/upload.html", {"form": form, "recent": recent})


class WebSourceForm(forms.ModelForm):
    class Meta:
        model = Source
        fields = ["name", "url", "publisher"]

    def clean_url(self):
        url = self.cleaned_data.get("url")
        if not url:
            raise forms.ValidationError("Enter the page URL.")
        if Source.objects.filter(url=url).exists():
            raise forms.ValidationError("That page is already a source.")
        return url


def report_run(request, run):
    text = (
        f"Run {run.pk} {run.status}: {run.docs_added} added, {run.docs_updated} updated, "
        f"{run.docs_skipped} unchanged, {len(run.errors)} failed."
    )
    if run.status == IngestionRun.SUCCESS:
        messages.success(request, text)
    else:
        messages.error(request, text)


@staff_member_required
def manage(request):
    form = WebSourceForm()
    if request.method == "POST":
        form = WebSourceForm(request.POST)
        if form.is_valid():
            source = form.save(commit=False)
            source.source_type = Source.SCRAPE
            source.save()
            report_run(request, run_ingestion([source], trigger="manage"))
            return redirect("ingestion:manage")

    context = {
        "form": form,
        "sources": Source.objects.all(),
        "runs": IngestionRun.objects.all()[:10],
        "doc_count": Document.objects.count(),
        "chunk_count": Chunk.objects.count(),
    }
    return render(request, "ingestion/manage.html", context)


@staff_member_required
@require_POST
def reload_all(request):
    if request.POST.get("clear"):
        clear_knowledge_base()
    else:
        prune_disabled()
    report_run(request, run_ingestion(Source.objects.filter(enabled=True), trigger="reload"))
    return redirect("ingestion:manage")


@staff_member_required
@require_POST
def clear_all(request):
    clear_knowledge_base()
    messages.success(request, "Knowledge base cleared. Reload to rebuild it.")
    return redirect("ingestion:manage")


@staff_member_required
@require_POST
def source_action(request, pk, action):
    source = get_object_or_404(Source, pk=pk)
    if action == "reload":
        report_run(request, run_ingestion([source], trigger="manage"))
    elif action == "toggle":
        source.enabled = not source.enabled
        source.save(update_fields=["enabled"])
        if source.enabled:
            report_run(request, run_ingestion([source], trigger="manage"))
        else:
            remove_source_documents(source)
            messages.success(request, f"Disabled '{source.name}' and removed it from the knowledge base.")
    elif action == "delete":
        source.delete()
        messages.success(request, f"Deleted '{source.name}'.")
    return redirect("ingestion:manage")
