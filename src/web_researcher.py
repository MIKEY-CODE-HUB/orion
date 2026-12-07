"""Legacy voice dossier adapter backed by the shared pinned research worker."""

import os
import re
import tempfile
import subprocess
from datetime import datetime
from pathlib import Path

from research_runner import run_research_sync
from research_worker import SEARCH_PROVIDER

DOCS_DIR = Path.home() / "Documents"
DESKTOP_DIR = Path.home() / "Desktop"


def search_web(query, max_results=5):
    """Return discovery candidates. Only a fetched page can support a citation."""
    query = query.strip()[:400]
    try:
        candidates = run_research_sync({"discover_only": query})
    except (subprocess.SubprocessError, OSError, ValueError):
        return []
    return [candidate | {"query": query} for candidate in candidates[:max(0, max_results)]]


def open_saved_report(path):
    """Avoid handoff of scratch artifacts whose owner is about to remove them."""
    try:
        target = Path(path).resolve(strict=True)
        if not target.is_file():
            return "artifact_unavailable"
        if os.environ.get("ORION_TEST_MODE") == "1" or target.is_relative_to(Path(tempfile.gettempdir()).resolve()):
            return "saved"
        result = subprocess.run(["/usr/bin/open", str(target)], check=False, timeout=5)
        return "opened" if result.returncode == 0 else "saved"
    except FileNotFoundError:
        return "artifact_unavailable" if not Path(path).is_file() else "saved"
    except (OSError, subprocess.SubprocessError):
        return "saved"


def compile_live_research_report(topic, destination=None):
    """Save a truthful evidence dossier or a disk-verified unavailable report."""
    topic = topic.strip()[:400]
    now = datetime.now()
    safe_topic = re.sub(r"[^\w-]+", "_", topic).strip("_").upper()[:100] or "TOPIC"
    filename = f"ORION_RESEARCH_{safe_topic}_{now.strftime('%Y%m%d_%H%M%S')}.md"
    directory = DOCS_DIR
    if destination:
        if "desktop" in destination.lower():
            directory = DESKTOP_DIR
        elif "downloads" in destination.lower():
            directory = Path.home() / "Downloads"
        elif Path(destination).is_dir():
            directory = Path(destination)

    try:
        research = run_research_sync({
            "question": topic, "public_query": topic, "source_urls": [], "provider": SEARCH_PROVIDER,
        })
    except (subprocess.SubprocessError, OSError, ValueError):
        research = {"status": "provider_unavailable", "web_citations": []}

    sources = research["web_citations"]
    body = [
        f"# RESEARCH DOSSIER: {topic}", "", f"Report generated: {now.isoformat()}",
        f"Research status: {research['status']}", "",
        "The report includes excerpts from retrieved HTTPS pages. Compare the excerpts with their source context before drawing conclusions.",
        "", "## Primary Sources & References", "",
    ]
    for source in sources:
        body.extend((source["url"], f"Retrieved: {source['retrieved_at']}", ""))
        # Fenced text prevents untrusted HTML, images and links in excerpts from rendering.
        for snippet in source["snippets"]:
            fence = "`" * max(3, 1 + max((len(run) for run in re.findall(r"`+", snippet)), default=0))
            body.extend((fence, snippet, fence, ""))
    if not sources:
        body.append("No relevant source evidence could be verified for this request.")

    target = directory / filename
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(body), encoding="utf-8")
    except OSError:
        return {"success": False, "path": str(target), "message": "Could not save the research report."}

    size = target.stat().st_size
    presentation = open_saved_report(target)
    if presentation == "artifact_unavailable":
        return {"success": False, "research_status": "artifact_unavailable", "message": "The saved report is unavailable."}
    return {
        "success": True, "path": str(target), "size_bytes": size, "sources_count": len(sources),
        "research_status": research["status"], "presentation": presentation,
        "message": f"Saved a research report with {len(sources)} retrieved sources. Status: {research['status']}.",
    }
