"""Bounded extractive research. The worker receives URLs and query text, never document chunks."""

import json
import re
import resource
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from research_network import NetworkUsage, ResearchBlocked, ResearchUnavailable, fetch_public_https, public_https_url

MAX_SOURCES = 4
MAX_CANDIDATES = 10
SOURCE_BYTES = 256 * 1024
SEARCH_BYTES = 128 * 1024
MAX_REDIRECTS = 2
WALL_SECONDS = 18
SEARCH_HOST = "html.duckduckgo.com"
SEARCH_PROVIDER = "duckduckgo_html"
WIKIPEDIA_PROVIDER = "wikipedia"
SEARCH_PROVIDERS = frozenset({SEARCH_PROVIDER, WIKIPEDIA_PROVIDER})
STOP = frozenset(
    "about a an and are as at be can could compare did do does explain find for from how in is it its "
    "me of on or say should tell than that the their this to was were what when where which who why will with would".split()
)
WORD = re.compile(r"[^\W_]+")
BLOCKS = frozenset({"p", "div", "li", "section", "article", "br", "tr", "h1", "h2", "h3", "h4", "blockquote"})
OMIT = frozenset({"script", "style", "noscript", "template", "svg", "nav", "footer", "header", "head", "form"})
VALUE = re.compile(r"\d+(?:[.,:/-]\d+)*|\b(?:not|never|no)\b", re.IGNORECASE)


class SearchLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.matches = []
        self.active_link = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and "result__a" in (attrs.get("class") or "").split() and len(self.matches) < 40:
            self.active_link = ((attrs.get("href") or ""), [])

    def handle_data(self, data):
        if self.active_link is not None:
            self.active_link[1].append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.active_link is not None:
            href, words = self.active_link
            self.matches.append((href, " ".join("".join(words).split())[:200]))
            self.active_link = None


def primary_hint(url):
    host = urlsplit(url).hostname
    return host.endswith((".gov", ".edu", ".gov.uk")) or host.startswith(("docs.", "developer.")) or host in {
        "www.rfc-editor.org", "www.w3.org", "peps.python.org",
    }


def discover_wikipedia(query, usage):
    parameters = urlencode({
        "action": "query", "list": "search", "format": "json", "srnamespace": 0,
        "srlimit": MAX_SOURCES, "srprop": "", "srsearch": query,
    })
    response = fetch_public_https(
        f"https://en.wikipedia.org/w/api.php?{parameters}", max_redirects=0,
        max_bytes=SEARCH_BYTES, accepted_types={"application/json"}, usage=usage,
    )
    try:
        matches = json.loads(response.text)["query"]["search"]
        if not isinstance(matches, list):
            raise ValueError
        return [
            {
                "url": public_https_url("https://en.wikipedia.org/wiki/" + quote(match["title"].replace(" ", "_"), safe="")),
                "title": match["title"][:200],
            }
            for match in matches[:MAX_SOURCES] if match["ns"] == 0
        ]
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        raise ResearchUnavailable("unrecognized_search_response") from None


def discover_sources(query, usage, provider=SEARCH_PROVIDER):
    if provider == WIKIPEDIA_PROVIDER:
        return discover_wikipedia(query, usage)
    page = fetch_public_https(
        f"https://{SEARCH_HOST}/html/?" + urlencode({"q": query}),
        max_redirects=0, max_bytes=SEARCH_BYTES, accepted_types={"text/html"}, usage=usage,
    )
    parser = SearchLinks()
    parser.feed(page.text)
    results = []
    seen = set()
    for href, title in parser.matches:
        href = "https:" + href if href.startswith("//") else href
        try:
            parsed = urlsplit(href)
            if parsed.hostname in {"duckduckgo.com", "www.duckduckgo.com", SEARCH_HOST} and parsed.path == "/l/":
                href = parse_qs(parsed.query).get("uddg", [""])[0]
            url = public_https_url(href)
        except ValueError:
            continue
        if url not in seen:
            seen.add(url)
            results.append({"url": url, "title": title or urlsplit(url).hostname})
    # Genuine empty outcomes must have the provider's response marker.
    if not results and "result--no-result" not in page.text and "No results found" not in page.text:
        raise ResearchUnavailable("unrecognized_search_response")
    return sorted(results[:MAX_CANDIDATES], key=lambda candidate: not primary_hint(candidate["url"]))


class EvidenceHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.omitted = []
        self.parts = []
        self.title = []
        self.in_title = False
        self.dates = {}

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self.in_title = True
        if tag == "meta":
            attrs = dict(attrs)
            marker = (attrs.get("property") or attrs.get("name") or attrs.get("itemprop") or "").lower()
            if marker in {"article:published_time", "article:modified_time", "datepublished", "datemodified"}:
                self.dates[marker] = attrs.get("content") or ""
        if tag in OMIT:
            self.omitted.append(tag)
        if tag in BLOCKS and not self.omitted:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if self.omitted and self.omitted[-1] == tag:
            self.omitted.pop()
        if tag in BLOCKS and not self.omitted:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)
        if not self.omitted and not self.in_title:
            self.parts.append(data)


def iso_date(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).isoformat() if "T" in value else datetime.strptime(value, "%Y-%m-%d").date().isoformat()
    except ValueError:
        return None


def http_date(value):
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).isoformat()
    except (ValueError, TypeError, OverflowError):
        return None


def terms(text):
    return {word for word in WORD.findall(text.casefold()) if len(word) >= 2 and word not in STOP}


def extract_evidence(page, question):
    title = urlsplit(page.url).hostname
    metadata = {}
    body = page.text
    if page.content_type in {"text/html", "application/xhtml+xml"}:
        parser = EvidenceHTML()
        parser.feed(body)
        parser.close()
        body = "".join(parser.parts)
        title = " ".join("".join(parser.title).split())[:200] or title
        metadata = parser.dates

    if page.content_type == "text/plain":
        body = "\n".join(" ".join(paragraph.split()) for paragraph in re.split(r"\n[ \t]*\n", body))
    query = terms(question)
    ranked = []
    for block in re.split(r"\n+|(?<=[.!?])\s+", body):
        normalized = " ".join(block.split())
        if not 20 <= len(normalized):
            continue
        # Slice long blocks with overlap until there is a passage that actually matches.
        words = normalized.split()
        for start in range(0, len(words), 45):
            excerpt = " ".join(words[start:start + 65])[:540].strip()
            matches = len(query & terms(excerpt))
            if query and matches >= min(2, len(query)):
                ranked.append((matches, excerpt))
            if start + 65 >= len(words):
                break
    ranked.sort(key=lambda pair: -pair[0])
    snippets = []
    for _, excerpt in ranked:
        if excerpt not in snippets:
            snippets.append(excerpt)
        if len(snippets) >= 2:
            break
    if not snippets:
        return None
    dates = {
        "published_at_claimed": iso_date(metadata.get("article:published_time") or metadata.get("datepublished")),
        "modified_at_claimed": iso_date(metadata.get("article:modified_time") or metadata.get("datemodified")),
        "http_last_modified": http_date(page.last_modified),
    }
    return {
        "kind": "web", "url": page.url, "title": title, "sha256": page.sha256,
        "retrieved_at": datetime.now(timezone.utc).isoformat(), **dates,
        "snippets": snippets, "likely_primary_domain": primary_hint(page.url),
    }


def potential_conflicts(citations):
    """Flag near-identical statements with a changed number or explicit negation."""
    conflicts = []
    seen = {}
    for source in citations:
        for snippet in source["snippets"]:
            for sentence in re.split(r"(?<=[.!?])\s+", snippet.casefold()):
                values = VALUE.findall(sentence)
                if not values:
                    continue
                skeleton = " ".join(VALUE.sub(" ", sentence).split()).strip(".?!")
                if len(terms(skeleton)) < 3:
                    continue
                previous = seen.get(skeleton)
                if previous and previous[0] != source["id"] and previous[1] != values:
                    conflicts.append({
                        "citation_ids": [previous[0], source["id"]],
                        "reason": "Similar wording reports different values or polarity.",
                    })
                elif previous is None:
                    seen[skeleton] = (source["id"], values)
    return conflicts[:4]


def collect_web_evidence(question, public_query, source_urls, provider):
    usage = NetworkUsage()
    search_calls = 0
    search_failure = None
    search_status = "not_requested"
    candidates = list(dict.fromkeys(source_urls))
    if public_query:
        if provider not in SEARCH_PROVIDERS:
            search_status = "not_configured"
        else:
            search_calls = 1
            try:
                matches = discover_sources(public_query, usage, provider)
                search_status = "available" if matches else "no_results"
                candidates.extend(candidate["url"] for candidate in matches if candidate["url"] not in candidates)
            except ResearchBlocked as exc:
                search_status, search_failure = "blocked", exc.reason
            except ResearchUnavailable as exc:
                search_status, search_failure = "unavailable", exc.reason

    citations, failures = [], []
    visited = set()
    attempts = 0
    for url in candidates[:MAX_SOURCES]:
        attempts += 1
        try:
            page = fetch_public_https(url, max_redirects=MAX_REDIRECTS, max_bytes=SOURCE_BYTES, usage=usage)
            if page.url in visited:
                continue
            visited.add(page.url)
            evidence = extract_evidence(page, question)
            if evidence is None:
                failures.append("no_relevant_text")
                continue
            citations.append(evidence | {"id": f"W{len(citations) + 1}"})
        except (ResearchBlocked, ResearchUnavailable) as exc:
            failures.append(exc.reason)

    if citations:
        status = "partial_evidence" if failures or search_status in {"not_configured", "blocked", "unavailable"} else "evidence_found"
    elif search_status in {"not_configured", "unavailable", "blocked"}:
        status = {"not_configured": "provider_not_configured", "blocked": "provider_blocked"}.get(search_status, "provider_unavailable")
    elif failures and all(failure != "no_relevant_text" for failure in failures):
        status = "sources_unavailable"
    else:
        status = "insufficient_evidence"
    return {
        "status": status, "web_citations": citations, "possible_conflicts": potential_conflicts(citations),
        "provider": {"name": provider if provider in SEARCH_PROVIDERS else None, "status": search_status,
                     "reason": search_failure},
        "source_failures": failures,
        "usage": asdict(usage) | {"search_queries": search_calls, "source_attempts": attempts},
    }


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU, (5, 6))
    arguments = json.loads(sys.stdin.buffer.read(20_000))
    if "discover_only" in arguments:
        result = discover_sources(arguments["discover_only"], NetworkUsage())
    else:
        result = collect_web_evidence(**arguments)
    print(json.dumps(result))
