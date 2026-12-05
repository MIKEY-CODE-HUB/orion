"""Legacy voice dossier adapter backed by the shared pinned research worker."""

import re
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
    subprocess.run(["/usr/bin/open", str(target)], check=False)
    return {
        "success": True, "path": str(target), "size_bytes": size, "sources_count": len(sources),
        "research_status": research["status"],
        "message": f"Saved a research report with {len(sources)} retrieved sources. Status: {research['status']}.",
    }
