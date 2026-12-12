#!/usr/bin/env python3
"""
UFO / UAP feed aggregator for CTPIDM and CTP Space Systems.

Fetches the UFO/UAP RSS feeds listed in ufo-feeds.json (the same UFO/UAP
sources the CTP Magazine draws from — see ctp-magazine-hugo/rss-feeds.md,
topic "UFOs & UAPs", feeds #18-22, #59-61, #79, #80, #84, #85, #92, #93),
extracts title / link / excerpt / date per item, dedupes by link AND by
near-duplicate title, and writes data/ufo-feed.json for Hugo to render
into the "UFO & UAP — from the wider web" section under Our Articles.

Images: each item also gets an automatic thumbnail at aggregate time —
Wikimedia Commons public-domain / CC0 only (never the source feed's own
images; every feed here is a commercial excerpt+link source), NASA
own-images as fallback. Images are downscaled and stored in this repo
under static/assets/ufo-feed/, referenced by site-relative URL. No
match -> the item renders exactly as before, text-only. Best-effort:
an image failure never fails the aggregate run. See the "Automatic
images" section below, and ufo-feed-workflow-step.md for the workflow
steps the run needs (Pillow install; commit-step git-add extension).

Republication rule: every feed here is EXCERPT + LINK (per the Magazine's
clearance list, 2026-11-19) — title + the short excerpt the RSS feed
supplies, HARD ceiling 200 words, + prominent link back to the original
article. Never more. Aggregator links (Google News / Bing News) go through
the aggregator and redirect to the original article, as in the Magazine.

Stdlib only (urllib + xml.etree). No feedparser dependency, so the same
script runs unchanged in GitHub Actions with setup-python.

Usage:  python3 aggregate-ufo.py [--feeds ufo-feeds.json] [--out data/ufo-feed.json]
Exit code 0 even if individual feeds fail (failures are logged, the rest
of the run continues). Exit code 1 only if the feed list cannot be read
or no feed at all succeeded.
"""

import argparse
import concurrent.futures
import gzip
import hashlib
import html
import io
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from xml.etree import ElementTree as ET

BASE = Path(__file__).resolve().parent
FEEDS_JSON = BASE / "ufo-feeds.json"
OUT_JSON = BASE / "data" / "ufo_feed.json"

MAX_WORDS_EXCERPT = 200          # hard ceiling, Phys.org's own stated limit
MAX_PARAS_DISPLAY = 3            # card shows at most 3 paragraphs
MAX_WORDS_DISPLAY = 300          # card shows at most ~300 words
MAX_CHARS_DISPLAY = 1500         # card shows at most ~1500 characters
MAX_PARA_CHARS = 600             # no single paragraph over ~600 chars
MAX_ITEMS_PER_FEED = 25          # Google News returns ~100; take newest 25
MAX_ITEMS_TOTAL = 40             # feed section shows the newest 40
FETCH_TIMEOUT = 25
WORKERS = 8
USER_AGENT = "CTPUFOFeedAggregator/1.0 (+https://ctpidm.github.io/)"


# ---------------------------------------------------------------------------
# Fetching
# ---------------------------------------------------------------------------

def fetch_url(url: str) -> bytes:
    """Fetch with retries. Some servers drop the first connection
    (RemoteDisconnected) or reject the feed Accept header (415);
    retry with backoff, then with browser-like headers, and for
    http:// URLs also try the https:// variant as a last resort."""
    last_exc = None
    candidates = [url]
    if url.startswith("http://"):
        candidates.append("https://" + url[len("http://"):])
    for candidate in candidates:
        for attempt, headers in enumerate((
            _FEED_HEADERS,
            _BROWSER_HEADERS,
            _BROWSER_HEADERS,
        )):
            try:
                req = urllib.request.Request(candidate, headers=headers)
                with urllib.request.urlopen(req,
                                            timeout=FETCH_TIMEOUT) as resp:
                    raw = resp.read()
                if raw[:2] == b"\x1f\x8b":         # gzip magic bytes
                    raw = gzip.decompress(raw)
                return raw
            except urllib.error.HTTPError as exc:
                last_exc = exc
                if exc.code not in (403, 406, 415) or attempt == 2:
                    break
            except Exception as exc:              # timeouts, disconnects
                last_exc = exc
                if attempt == 2:
                    break
            time.sleep(2 * (attempt + 1))
    raise last_exc


_FEED_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "application/rss+xml, application/atom+xml, "
              "application/xml, text/xml, */*;q=0.8",
    "Accept-Encoding": "gzip",
}
_BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Encoding": "gzip",
}


# ---------------------------------------------------------------------------
# XML parsing (namespace-agnostic: RSS 2.0, Atom, RDF/RSS 1.0)
# ---------------------------------------------------------------------------

def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def child_text(elem, names) -> str:
    """First matching direct child's text (names = set of local names)."""
    for child in elem:
        if local(child.tag) in names and child.text:
            return child.text.strip()
    return ""


def child_attr(elem, names, attr) -> str:
    for child in elem:
        if local(child.tag) in names and child.get(attr):
            return child.get(attr).strip()
    return ""


def find_descendants(elem, name: str):
    return [e for e in elem.iter() if local(e.tag) == name]


def strip_html(text: str) -> str:
    """Strip HTML but PRESERVE paragraph breaks: block closers (</p>,
    </div>, </li>, headings, blockquote) and <br> become paragraph
    separators ("\\n\\n") before the tags are removed, and whitespace is
    collapsed only WITHIN a paragraph."""
    if not text:
        return ""
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text,
                  flags=re.S | re.I)
    text = re.sub(r"</(p|div|li|h[1-6]|blockquote|tr|section|article)>",
                  "\n\n", text, flags=re.I)
    text = re.sub(r"<br\s*/?>", "\n\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    paras = [re.sub(r"\s+", " ", p).strip()
             for p in text.split("\n\n")]
    paras = [p for p in paras if p]
    return clean_text("\n\n".join(paras))


_BOILERPLATE_SENT = re.compile(
    r"(?i)\b(the post|this post|this article)\b[^.!?]*"
    r"\b(appeared first on|first appeared on)\b[^.!?]*[.!?]")


def clean_text(text: str) -> str:
    """Grammatical/formatting cleanup for RSS-derived text (titles and
    excerpts). Preserves the \\n\\n paragraph separators strip_html()
    produces. Fixes spacing before punctuation, collapses whitespace,
    drops WordPress boilerplate trailer sentences, drops visibly broken
    URL tokens, normalises curly quotes to straight, and strips stray
    encoding artefacts. Wording and meaning are unchanged."""
    if not text:
        return ""
    out = []
    for para in text.split("\n\n"):
        p = para.replace("\ufffd", "")
        # Double-encoded entities survive one unescape pass.
        p = p.replace("&amp;", "&")
        p = re.sub(r"\s+", " ", p).strip()
        if not p:
            continue
        # Drop visibly broken URL tokens whose domain was mangled by
        # sanitisation (e.g. "https://www.: .com/..."): the token ends
        # in ":" and the next token is the orphaned domain continuation.
        # This MUST run before the space-before-punctuation fix, which
        # would otherwise glue the two fragments back together.
        toks = p.split(" ")
        kept = []
        skip_next = False
        for i, t in enumerate(toks):
            if skip_next:
                skip_next = False
                continue
            if re.match(r"https?://\S*[:]$", t):
                if i + 1 < len(toks) and toks[i + 1].startswith("."):
                    skip_next = True
                continue
            kept.append(t)
        p = " ".join(kept)
        # Space before punctuation ("TWZ ." -> "TWZ.").
        p = re.sub(r"\s+([.,;:!?])", r"\1", p)
        # WordPress boilerplate trailer sentences.
        p = _BOILERPLATE_SENT.sub("", p)
        # Normalise curly quotes to straight, collapse long dot runs.
        p = (p.replace("\u2018", "'").replace("\u2019", "'")
               .replace("\u201c", '"').replace("\u201d", '"'))
        p = re.sub(r"\.{4,}", "...", p)
        p = re.sub(r"\s+", " ", p).strip()
        if p:
            out.append(p)
    return "\n\n".join(out)


def parse_date(raw: str):
    """Return an aware datetime, or None if unparseable/missing."""
    if not raw:
        return None
    raw = raw.strip()
    try:
        dt = parsedate_to_datetime(raw)       # RFC 2822 (RSS pubDate)
        if dt is not None:
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        pass
    try:                                      # ISO 8601 (Atom)
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


_HTML_ENTITIES = {
    "nbsp": "&#160;", "rsquo": "&#8217;", "lsquo": "&#8216;",
    "rdquo": "&#8221;", "ldquo": "&#8220;", "mdash": "&#8212;",
    "ndash": "&#8211;", "hellip": "&#8230;", "copy": "&#169;",
    "reg": "&#174;", "trade": "&#8482;", "laquo": "&#171;",
    "raquo": "&#187;", "middot": "&#183;", "bull": "&#8226;",
    "deg": "&#176;", "plusmn": "&#177;", "times": "&#215;",
    "divide": "&#247;", "frac12": "&#189;", "frac14": "&#188;",
    "frac34": "&#190;", "eacute": "&#233;", "egrave": "&#232;",
    "agrave": "&#224;", "aacute": "&#225;", "ouml": "&#246;",
    "uuml": "&#252;", "auml": "&#228;", "szlig": "&#223;",
    "ccedil": "&#231;", "ntilde": "&#241;", "iexcl": "&#161;",
    "iquest": "&#191;", "sect": "&#167;", "para": "&#182;",
    "sup2": "&#178;", "sup3": "&#179;", "micro": "&#181;",
    "alpha": "&#945;", "beta": "&#946;", "gamma": "&#947;",
    "delta": "&#948;", "pi": "&#960;", "omega": "&#969;",
    "prime": "&#8242;", "Prime": "&#8243;", "larr": "&#8592;",
    "rarr": "&#8594;", "harr": "&#8596;", "darr": "&#8595;",
    "uarr": "&#8593;", "ne": "&#8800;", "le": "&#8804;",
    "ge": "&#8805;", "infin": "&#8734;", "asymp": "&#8776;",
    "sum": "&#8721;",
}
_BARE_AMP = re.compile(
    r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)")
_INVALID_XML_CHARS = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def sanitise_xml(text: str) -> bytes:
    """Second-chance parse for sloppy feeds: strip leading junk, fix
    bare & and HTML-only entities OUTSIDE CDATA sections, drop
    control characters that XML forbids. CDATA content is untouched."""
    parts = re.split(r"(<!\[CDATA\[.*?\]\]>)", text, flags=re.S)
    out = []
    for part in parts:
        if part.startswith("<![CDATA["):
            out.append(part)
            continue
        for name, ref in _HTML_ENTITIES.items():
            part = part.replace(f"&{name};", ref)
        part = _BARE_AMP.sub("&amp;", part)
        part = _INVALID_XML_CHARS.sub("", part)
        out.append(part)
    return "".join(out).encode("utf-8", "replace")


def parse_feed(xml_bytes: bytes, feed: dict) -> list[dict]:
    xml_bytes = xml_bytes.lstrip(b" \t\r\n\xef\xbb\xbf")
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        root = ET.fromstring(
            sanitise_xml(xml_bytes.decode("utf-8", "replace")))
    items = []
    nodes = [e for e in root.iter()
             if local(e.tag) in ("item", "entry")]
    for node in nodes[:MAX_ITEMS_PER_FEED]:
        title = strip_html(child_text(node, {"title"}))
        link = child_text(node, {"link"})
        if not link:                          # Atom: <link href="..."/>
            link = child_attr(node, {"link"}, "href")
        link = link.strip()
        if not title or not link:
            continue
        content = ""
        for c in find_descendants(node, "encoded"):
            if c.text:
                content = c.text
                break
        if not content:
            for c in find_descendants(node, "content"):
                if c.text and c.get("type", "text").lower() in (
                        "text", "html", "xhtml"):
                    content = c.text
                    break
        desc = child_text(node, {"description", "summary"})
        body = content or desc
        date_raw = (child_text(node, {"pubdate", "published", "updated",
                                      "date"})
                    or child_text(node, {"date"}))
        items.append({
            "title": title,
            "link": link,
            "raw_text": body,
            "date_raw": date_raw,
            "date": parse_date(date_raw),
        })
    return items


# ---------------------------------------------------------------------------
# Excerpt rules (excerpt-only feeds: 200-word hard ceiling)
# ---------------------------------------------------------------------------

def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[\"'“\(\[]?[A-Z0-9])", text)
    return [p.strip() for p in parts if p.strip()]


def break_long_paragraph(para: str, max_len: int = MAX_PARA_CHARS) -> list[str]:
    if len(para) <= max_len:
        return [para]
    sents = split_sentences(para)
    if len(sents) <= 1:
        words = para.split()
        chunks, cur = [], ""
        for w in words:
            if cur and len(cur) + 1 + len(w) > max_len:
                chunks.append(cur)
                cur = w
            else:
                cur = (cur + " " + w).strip() if cur else w
        if cur:
            chunks.append(cur)
        return chunks
    chunks, cur = [], ""
    for s in sents:
        if cur and len(cur) + 1 + len(s) > max_len:
            chunks.append(cur)
            cur = s
        else:
            cur = (cur + " " + s).strip() if cur else s
    if cur:
        chunks.append(cur)
    return chunks


def to_display_paragraphs(text: str, max_paras: int, max_words: int,
                          max_chars: int) -> str:
    src_paras = [p.strip() for p in text.split("\n\n") if p.strip()]
    if not src_paras:
        return ""
    kept, words, truncated = [], 0, False
    for p in src_paras:
        pw = p.split()
        room = max_words - words
        if room <= 0:
            truncated = True
            break
        if len(pw) > room:
            kept.append(" ".join(pw[:room]))
            words += room
            truncated = True
            break
        kept.append(p)
        words += len(pw)
    disp = []
    for p in kept:
        disp.extend(break_long_paragraph(p))
    if len(disp) > max_paras:
        disp = disp[:max_paras]
        truncated = True
    out = "\n\n".join(disp)
    if len(out) > max_chars:
        cut = out[:max_chars - 1]
        idx = max(cut.rfind(" "), cut.rfind("\n"))
        if idx > 0:
            cut = cut[:idx]
        out = cut.rstrip(" .,;:\n") + "…"
        truncated = True
    elif truncated:
        out = out.rstrip(" .,;:\n") + "…"
    return out


def apply_excerpt(raw_text: str) -> tuple[str, int]:
    """Excerpt-only rule: the short excerpt the RSS feed supplies, HARD
    ceiling 200 words; the card shows a readable teaser (first 3
    paragraphs / ~300 words / ~1500 characters, tighter limit wins)."""
    text = strip_html(raw_text)
    limit = min(MAX_WORDS_EXCERPT, MAX_WORDS_DISPLAY)
    text = to_display_paragraphs(text, MAX_PARAS_DISPLAY, limit,
                                 MAX_CHARS_DISPLAY)
    return text, len(text.split())


def normalise_link(link: str) -> str:
    link = link.strip().split("#")[0]
    if link.endswith("/"):
        link = link[:-1]
    return link


# ---------------------------------------------------------------------------
# Near-duplicate detection (same story, different feed/headline)
# ---------------------------------------------------------------------------

TITLE_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with",
    "at", "by", "from", "its", "it", "is", "are", "as", "new", "this",
    "that", "these", "those", "will", "would", "can", "could", "has",
    "have", "had", "be", "been", "was", "were", "into", "over", "under",
    "after", "before", "between", "about", "against", "through", "during",
    "per", "via", "vs",
}
NEAR_DUP_JACCARD = 0.50
NEAR_DUP_JACCARD_MIN = 4
NEAR_DUP_OVERLAP = 0.80
NEAR_DUP_OVERLAP_MIN = 5
AGGREGATOR_WINDOW_MIN = 120


def title_word_set(title: str) -> frozenset:
    t = (title or "").strip()
    for sep in (" | ", " - "):
        idx = t.rfind(sep)
        if idx > 0 and len(t[idx + len(sep):].split()) <= 5:
            t = t[:idx]
            break
    t = t.lower()
    t = re.sub(r"[^a-z0-9 ]", " ", t)
    words = set()
    for w in t.split():
        if w in TITLE_STOPWORDS:
            continue
        if len(w) == 1 and w.isalpha():
            continue
        words.add(w)
    return frozenset(words)


def titles_near_duplicate(a: frozenset, b: frozenset) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    if len(a) >= 6 and len(b) >= 6 and len(a ^ b) <= 2:
        return False
    inter = len(a & b)
    if inter == 0:
        return False
    jaccard = inter / len(a | b)
    if jaccard >= NEAR_DUP_JACCARD and inter >= NEAR_DUP_JACCARD_MIN:
        return True
    overlap = inter / min(len(a), len(b))
    if overlap >= NEAR_DUP_OVERLAP and inter >= NEAR_DUP_OVERLAP_MIN:
        return True
    return False


def same_event_aggregator(a: dict, kept_a: dict, ws, ks,
                          freq: dict) -> bool:
    feed = a["feed"]
    if not (feed.startswith("Google News")
            or feed.startswith("Bing News")):
        return False
    if feed != kept_a["feed"]:
        return False
    da, db = a["date"], kept_a["date"]
    if not da or not db or da[:10] != db[:10]:
        return False
    if abs((a["_date_sort"] - kept_a["_date_sort"]).total_seconds()) \
            > AGGREGATOR_WINDOW_MIN * 60:
        return False
    shared = ws & ks
    if len(shared) >= 3:
        return True
    rare = [w for w in shared if freq.get(w, 0) <= 2]
    return len(shared) >= 2 and len(rare) >= 2


# ---------------------------------------------------------------------------
# Per-feed worker
# ---------------------------------------------------------------------------

def process_feed(feed: dict) -> dict:
    result = {"feed": feed, "items": [], "error": None, "count": 0}
    try:
        raw = fetch_url(feed["url"])
        if not raw.strip():
            raise ValueError("empty response")
        head = raw.lstrip()[:200].lower()
        if head.startswith(b"<html") or head.startswith(b"<!doctype html"):
            raise ValueError("returned an HTML page, not a feed")
        parsed = parse_feed(raw, feed)
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
        return result
    # Relevance filter (optional, per feed): The War Zone covers UAP as
    # one beat among general defense reporting, so only its UFO/UAP
    # items belong in this section. Other feeds are UAP-first or
    # topic-query feeds, so they need no filter.
    filt = feed.get("filter")
    if filt:
        rx = re.compile(filt, re.I)
        before = len(parsed)
        parsed = [it for it in parsed if rx.search(it["title"])]
        result["filtered"] = before - len(parsed)
    articles = []
    for it in parsed:
        excerpt, wc = apply_excerpt(it["raw_text"])
        articles.append({
            "title": it["title"],
            "link": it["link"],
            "source": feed["publisher"],
            "publisher": feed["publisher"],
            "feed": feed["name"],
            "topic": "UFOs & UAPs",
            "date": it["date"].isoformat() if it["date"] else None,
            "_date_sort": it["date"] or datetime.min.replace(
                tzinfo=timezone.utc),
            "excerpt": excerpt,
            "_words": wc,
        })
    result["items"] = articles
    result["count"] = len(articles)
    return result


# ---------------------------------------------------------------------------
# Automatic images — Wikimedia Commons public-domain / CC0 only
# ---------------------------------------------------------------------------
# Ported from the CTP Magazine picker (ctp-magazine-hugo/tools/
# fetch-images.py), self-contained here because this script runs in the
# CTPIDM / Space Systems repos and cannot import the Magazine repo.
#
# LICENCE RULE (absolute): NEVER use the source feed's own images — every
# feed here is a commercial excerpt+link source. Only a Commons file
# whose licence is Public domain or CC0, or a NASA own-image (public
# domain, NASA centres only, no third-party credit), is ever attached.
# No AI images, no hotlinks to publishers. Images are downloaded,
# downscaled (max 600 px wide — they render as 120 px thumbnails),
# stored in THIS repo under static/assets/ufo-feed/, and referenced by
# site-relative URL. No match -> the item renders exactly as before,
# text-only (correct fallback).
#
# Relevance gate (ported from the Magazine picker, Dec 6, 2026):
# a Commons result only counts if its file TITLE shares (stemmed)
# words with the search query — at least 2 for a 3+ word query, all
# words for a 1-2 word query — AND the candidate then passes
# relevance_score() against the ARTICLE title + topic: at least one
# shared distinctive word (length >= 4, or ufo/uap/sun/esa) or one
# shared two-word phrase. A single shared generic token is never
# enough (the Magazine hook once put an Army "BRIGHT STAR 25" photo
# on a Geminid meteor-shower article on the word "display"). A failed
# candidate tries the next one (max MAX_RELEVANCE_TRIES); if none
# passes the item stays a text-only card. No image beats a wrong
# image, so when in doubt the gate rejects.
#
# Same-name guard: a phrase-only match (the relevance pass rests
# entirely on one adjacent two-word phrase) on a file the metadata
# marks as a historical document/record is a collision risk — a
# different Richard Beckwith's Civil War militia record once
# attached to a Tranche 8 story by the modern Richard Beckwith,
# and a "military record" file once matched a drone story on those
# two words alone. Such a candidate is rejected. A portrait of the
# named person carries no such markers and still passes. A
# same-named portrait of a different person would still pass — that
# is the limit of deterministic text scoring, and the gate fails
# toward no image, never toward a wrong one.
#
# Persistence: data/ufo-image-log.json maps item slug -> outcome, so a
# run never re-searches an item it already decided. The log must be
# committed by the workflow (see ufo-feed-workflow-step.md) or each run
# starts fresh (bounded by IMAGE_CAP, so the cost stays small).
#
# Pillow is imported lazily inside download_and_store: if it is missing
# (the workflow has no pip step yet), image attach fails soft and the
# feed still aggregates imageless. Nothing in this section may ever
# fail the aggregate run.

IMAGE_CAP = 10               # image attempts per run; the feed turns
                             # over slowly, the next 12h run catches up
IMAGE_DIR = BASE / "static" / "assets" / "ufo-feed"
IMAGE_LOG_JSON = BASE / "data" / "ufo-image-log.json"
IMAGE_MAX_WIDTH = 600        # thumbnails render at 120 px; 600 is plenty
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
NASA_API = "https://images-api.nasa.gov/search"
IMAGE_UA = {
    "User-Agent": "CTPUFOFeedAggregator/1.0 (public-domain image "
                  "fetcher; contact info@ctp-energy.com)",
}
ACCEPTED_LICENSES = {"public domain", "cc0"}
MAX_ORIGINAL_BYTES = 12_000_000
MAX_PIXELS = 60_000_000

STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "with",
    "by", "at", "from", "is", "are", "was", "were", "be", "been", "it",
    "its", "this", "that", "these", "those", "as", "but", "not", "no",
    "new", "more", "how", "why", "what", "when", "could", "would", "can",
    "may", "might", "than", "then", "after", "before", "over", "under",
    "into", "about", "between", "says", "say", "said", "report", "study",
    "finds", "found", "shows", "show", "reveals", "first", "next", "just",
    "also", "here", "there", "their", "his", "her", "our", "your", "one",
    "two", "three", "per", "via", "using", "used", "use", "among",
    "el", "la", "los", "las", "de", "del", "en", "un", "una", "et", "le",
    "der", "die", "das",
    # Generic headline words — never the subject of a picture. They must not
    # drive queries or count as title overlap, or a "scientists discover"
    # query picks a supernova photo for a Mars article and a "making"
    # query picks a decision-model diagram for an El Niño article.
    "scientists", "scientist", "discover", "discovers", "discovered",
    "discovery", "studies", "research", "researchers", "researcher",
    "reveal", "find", "reports", "making", "makes", "made", "comes",
    "coming", "goes", "going", "takes", "taking", "gets", "getting",
    "gives", "giving", "puts", "putting", "situation", "worse", "bad",
    "unprecedented", "danger", "awaiting", "soon", "tonight", "today",
    "tomorrow", "ahead", "around", "between", "within", "without",
    "across", "through", "during", "update", "news", "watch", "peak",
    "eyes", "great", "calendar", "see", "sees", "seen", "look", "looks",
    "looking", "way", "ways", "thing", "things", "part", "parts",
    "year", "years", "month", "months", "week", "weeks", "day", "days",
    "time", "times", "world",
    # Contraction fragments and auxiliaries that leak through tokenising
    # ("Here's" -> "heres", "will" is not a subject word).
    "will", "shall", "heres", "theres", "whats", "thats", "dont", "cant",
    "wont", "isnt", "arent", "doesnt", "didnt", "couldnt", "shouldnt",
    "wouldnt", "aint", "lets", "hows", "whens", "wheres", "whys",
    # Adjectives and filler that are never a picture's subject.
    "fast", "powerful", "strong", "massive", "huge", "giant", "tiny",
    "little", "big", "small", "best", "top", "worst", "key", "main",
    "prime", "super", "ultra", "mega", "major", "extreme",
    "meet", "meets", "met", "miss", "mr", "mrs", "ms", "dr", "st",
    "ive", "youre", "theyre", "weve",
}

NASA_CENTERS = {"JPL", "GSFC", "JSC", "KSC", "MSFC", "ARC", "GRC", "LaRC",
                "HQ", "AFRC", "SSC", "NACA"}
THIRD_PARTY_MARKERS = ("getty", "reuters", "associated press", "ap photo",
                       "shutterstock", "alamy", "spacex", "esa",
                       "european space agency", "roscosmos", "cnes",
                       "jaxa", "blue origin", "boeing", "lockheed")
# A picture of a machine NAMED after the subject is not a picture of the
# subject (a Gloster Meteor jet for a meteor-shower article). Exclude
# vehicle-titled results unless the query itself is about a vehicle.
VEHICLE_WORDS = {"aircraft", "airplane", "plane", "jet", "fighter", "bomber",
                 "gloster", "helicopter", "car", "truck", "ship", "boat",
                 "tank", "train", "airliner", "warplane", "express",
                 "station", "railway", "railroad", "locomotive", "depot",
                 "transit", "subway", "metro", "bus", "tram", "ferry",
                 "yacht", "sailboat", "motorboat", "automobile"}


def stem(w):
    """Light stem so 'geminids' matches 'geminid', 'showers' -> 'shower'."""
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def slugify(title, link):
    """Stable item slug: title words + short hash of the article URL."""
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    base = re.sub(r"-+", "-", base)[:60].strip("-")
    if not base:
        base = "story"
    h = hashlib.md5(link.encode("utf-8")).hexdigest()[:8]
    return f"{base}-{h}"


def content_words(text):
    # Strip accents so "El Niño" -> "nino", "café" -> "cafe".
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    words = re.findall(r"[a-z0-9][a-z0-9']*", text.lower())
    out = []
    for w in words:
        w = w.strip("'")
        if len(w) < 3 or w in STOPWORDS or w.isdigit():
            continue
        out.append(w)
    return out


# Relevance gate (Dec 6, 2026 — ported verbatim from the Magazine's
# tools/fetch-images.py; self-contained here, this script cannot
# import the Magazine repo). Words that turn up in almost any image
# title, description or category and say nothing about the subject.
# A match on one of these alone is NEVER relevance. Compared stemmed
# (see _GENERIC_STEMS), so both "display" and "displays" are covered.
RELEVANCE_GENERIC_WORDS = STOPWORDS | {
    "star", "stars", "photo", "photos", "photograph", "photographs",
    "photography", "picture", "pictures", "image", "images",
    "display", "displays", "displayed", "bright", "brightness",
    "view", "views", "viewed", "day", "days", "show", "shows", "shown",
    "shot", "shots", "scene", "scenes", "sky", "night", "light",
    "lights", "lighting", "dark", "black", "white", "blue", "red",
    "green", "yellow", "orange", "purple", "pink", "brown", "gray",
    "grey", "color", "colour", "colors", "colours", "full", "close",
    "closeup", "detail", "details", "taken", "general",
    "illustration", "illustrations", "diagram", "diagrams",
    "map", "maps", "chart", "charts", "graph", "graphs",
    "file", "files", "uploaded", "upload", "created", "creator",
    "original", "version", "versions", "derivative", "featured",
    "public", "domain", "copyright", "license", "licensed",
    "space", "science", "nasa",
    "work", "works", "campaign", "competition", "self", "published",
    "category", "categories", "aerial", "future",
}
# Short words that are distinctive anyway: "ufo" is the feed's core
# topic word and is only 3 letters, so the length>=4 rule below would
# wrongly drop it. These count as distinctive despite their length.
RELEVANCE_SHORT_DISTINCTIVE = {"ufo", "uap", "sun", "esa"}
# Subject phrases made of generic words ("night sky" is two generic
# words, but it is a real subject). A shared phrase from this list
# counts even though its words are generic.
RELEVANCE_SUBJECT_PHRASES = {"night sky", "dark sky", "full moon"}
# How many relevance-failed candidates to try before giving up and
# leaving the item a text-only card.
MAX_RELEVANCE_TRIES = 3

# Same-name guard (Dec 6, 2026): a phrase-only match on a file that
# is a historical document/record is not trustworthy evidence of
# relevance. The common case is a same-name collision — e.g. a Civil
# War militia service record for a Richard M. Beckwith attached to a
# Tranche 8 story by the modern Richard Beckwith. The same mechanism
# also catches a generic-phrase collision ("military record" matching
# a drone story on those two words alone). Markers are stem-compared
# against the image title + description + categories. A portrait
# carries none of these and is unaffected, and a match that shares
# more than the one phrase is unaffected too.
SAME_NAME_RECORD_MARKERS = {
    "document", "record", "regiment", "militia", "enlistment",
    "discharge", "muster", "roster", "census", "certificate",
    "manuscript", "correspondence", "deed", "probate",
}


_GENERIC_STEMS = set(stem(w) for w in RELEVANCE_GENERIC_WORDS)


def _distinctive_stems(text):
    """Stemmed content words minus the relevance-generic list."""
    return [stem(w) for w in content_words(text)
            if stem(w) not in _GENERIC_STEMS]


def _phrase_set(text):
    """Stemmed adjacent word pairs from content words.

    Generic words are KEPT here: a subject phrase like "night sky" is
    two generic words, and the phrase check below decides whether it
    counts. Stopwords are already removed by content_words.
    """
    words = [stem(w) for w in content_words(text)]
    return {" ".join(words[i:i + 2]) for i in range(len(words) - 1)}


def relevance_score(article_title, topic, image_meta):
    """Score a candidate image against the ARTICLE (not the query).

    Second gate after pick_commons' title gate: the picker scores a
    candidate against the search query, and a 2-word query can still
    land a wholly unrelated file. Scoring against the article title +
    topic catches that class.

    image_meta: dict with "title", "description", "categories" (any may
    be missing or empty). Deterministic text scoring only — no AI, no
    extra credits, no network calls.

    Returns (score, detail) where detail is
    {"score", "shared_words", "shared_phrases", "passed", "reason"}.
    Pass rule: at least one shared distinctive word (length >= 4, or
    in RELEVANCE_SHORT_DISTINCTIVE) or one shared two-word phrase
    (both words distinctive, or in RELEVANCE_SUBJECT_PHRASES).
    Score = shared words + 2 per shared phrase (for logging only;
    the pass/fail is the rule above, not a threshold).
    """
    meta = image_meta or {}
    article_text = " ".join([article_title or "", topic or ""])
    a_words = set(_distinctive_stems(article_text))
    a_phrases = _phrase_set(article_text)
    image_text = " ".join([(meta.get(k) or "") for k in
                           ("title", "description", "categories")])
    i_words = set(_distinctive_stems(image_text))
    i_phrases = _phrase_set(image_text)
    shared_words = sorted(
        w for w in a_words & i_words
        if len(w) >= 4 or w in RELEVANCE_SHORT_DISTINCTIVE)
    shared_phrases = sorted(
        p for p in a_phrases & i_phrases
        if p in RELEVANCE_SUBJECT_PHRASES
        or all(w not in _GENERIC_STEMS for w in p.split(" ")))
    score = len(shared_words) + 2 * len(shared_phrases)
    passed = bool(shared_words) or bool(shared_phrases)
    if passed:
        bits = shared_words + shared_phrases
        reason = "shared: " + ", ".join(bits)
    else:
        reason = "no shared distinctive word or phrase"
    return score, {"score": score, "shared_words": shared_words,
                   "shared_phrases": shared_phrases, "passed": passed,
                   "reason": reason}


def same_name_record_reject(article_title, image_meta, detail):
    """Same-name / generic-phrase guard. Returns a reject reason, or None.

    Fires only when the relevance pass rests ENTIRELY on one adjacent
    two-word phrase in both the article title and the image title,
    with no other shared word or phrase — and the image metadata
    marks the file as a historical document/record. A portrait of the
    named person has no record markers and passes; a document about
    a different same-named person is rejected, as is a document that
    matched only on a generic phrase ("military record" for a drone
    story). A same-named portrait of a different person would still
    pass — the limit of deterministic text scoring, reported honestly,
    not hidden.
    """
    shared_words = detail.get("shared_words") or []
    shared_phrases = detail.get("shared_phrases") or []
    # The pass must rest ENTIRELY on one person's name: exactly two
    # shared distinctive words, sitting next to each other (one
    # adjacent phrase) in both titles, and no other shared phrase.
    # The name phrase itself is in shared_phrases (both words
    # distinctive), so "no other phrase" means every shared phrase
    # is that name phrase.
    if len(shared_words) != 2:
        return None
    shared = set(shared_words)

    def adjacent_pairs(text):
        words = [stem(w) for w in content_words(text)]
        return {" ".join(words[i:i + 2]) for i in range(len(words) - 1)}

    def has_name_pair(pairs):
        # Either order counts: archival records list "Beckwith, Richard"
        # while the article writes "Richard Beckwith".
        return any(set(p.split(" ")) == shared for p in pairs)

    a_pairs = adjacent_pairs(article_title or "")
    i_pairs = adjacent_pairs((image_meta or {}).get("title", ""))
    if not has_name_pair(a_pairs) or not has_name_pair(i_pairs):
        return None
    name_pair = next(p for p in a_pairs
                     if set(p.split(" ")) == shared)
    if any(p != name_pair and set(p.split(" ")) != shared
           for p in shared_phrases):
        return None
    image_text = " ".join([(image_meta or {}).get(k) or "" for k in
                          ("title", "description", "categories")])
    i_words = set(stem(w) for w in content_words(image_text))
    if i_words & SAME_NAME_RECORD_MARKERS:
        return ("phrase-only match on a historical document/record "
                "(same-name or generic-phrase collision)")
    return None


def derive_queries(title):
    """Ordered search phrases from a title: core phrase first, then shorter.

    Longest first, then adjacent pairs, then single distinctive words.
    No image is better than a wrong one, so the picker (pick_commons)
    only accepts a result whose file title actually shares words with
    the query — junk first-results get rejected and the next query is tried.
    """
    words = content_words(title)
    # Dedupe, preserving order ("Full Moon ... Full Moon" -> one pair).
    words = list(dict.fromkeys(words))
    candidates = []
    if not words:
        return candidates

    def add(phrase):
        phrase = " ".join(phrase)
        if phrase and phrase not in candidates:
            candidates.append(phrase)

    add(words[:4])
    add(words[:3])
    add(words[:2])
    add(words[-2:])
    # Per-segment phrases (headlines often put the subject before a colon).
    for seg in re.split(r"[:\u2014\u2013]", title):
        seg_words = content_words(seg)
        if len(seg_words) >= 2:
            add(seg_words[:3])
            add(seg_words[:2])
    # Adjacent pairs (last resort). Single-word queries are NOT used
    # here — a lone word matches any file with that word in its title,
    # which is how a "strange" query picks a portrait of Senator Luther
    # Strange for a UFO story, or a "question" query picks a census form.
    # No image beats a wrong image.
    for i in range(len(words) - 1):
        add(words[i:i + 2])
    return candidates[:12]


def strip_source_suffix(title):
    """Drop a trailing " - Daily Mail" / " | AOL.com" source tag from a
    headline before deriving queries: aggregator titles carry the
    outlet name, and without this the outlet's name becomes a query
    phrase ("daily mail" once picked an anti-racism protest photo for a
    UFO story). Same tail rule the aggregator uses for dedupe."""
    for sep in (" | ", " - ", " \u2014 ", " \u2013 "):
        idx = title.rfind(sep)
        if idx > 0 and len(title[idx + len(sep):].split()) <= 5:
            return title[:idx]
    return title


# A thumbnail for this feed must be justifiable as UFO-related. A
# result passes only if the words it shares with the query include a
# UFO-domain word, or two words that sit next to each other in the
# file's title (a real phrase, not two coincidental words — "ask" +
# "six" once picked a Brennabor limousine for a UFO-reports story,
# "wants" + "answers" a fly-spray advert). Person portraits pass the
# phrase test ("Eric Burlison" in both headline and file title).
UFO_DOMAIN = {"ufo", "uap", "alien", "extraterrestrial", "saucer",
              "disc", "sighting", "sightings", "unidentified",
              "spacecraft", "abduction", "encounter", "phenomenon",
              "phenomena", "disclosure", "orb", "orbs"}


# Generic institutional words: a two-word phrase made ONLY of these
# ("reporting system", "government release") collides across domains —
# a medical cytology reporting system, an Indonesian government letter
# — so a phrase match needs at least one non-generic word in the pair.
# Domain-anchored matches are unaffected ("ufo files" still passes on
# "ufo"; "uap data" on "uap").
GENERIC_PAIR_WORDS = {"system", "systems", "report", "reports", "release",
    "releases", "government", "department", "committee", "hearing",
    "investigation", "investigations", "meeting", "announcement",
    "statement", "letter", "document", "documents", "file", "files",
    "data", "study", "studies", "program", "office", "agency",
    "administration", "council", "panel", "group", "briefing", "record",
    "records", "paper", "papers", "memo", "policy", "plan", "project",
    "operation", "mission", "center", "centre", "facility", "team",
    "unit", "review", "update", "question", "questions", "answer",
    "answers", "claim", "claims"}


def _ufo_relevant(overlap_words, title_list):
    """True if the overlap is UFO-anchored: a domain word, or an
    adjacent pair in the file title with at least one non-generic word."""
    if overlap_words & UFO_DOMAIN:
        return True
    stems = [stem(w) for w in title_list]
    for i in range(len(stems) - 1):
        if stems[i] in overlap_words and stems[i + 1] in overlap_words:
            if stems[i] not in GENERIC_PAIR_WORDS or \
                    stems[i + 1] not in GENERIC_PAIR_WORDS:
                return True
    return False


def _image_get_json(url):
    req = urllib.request.Request(url, headers=IMAGE_UA)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def commons_search(query):
    params = {
        "action": "query", "format": "json",
        "generator": "search", "gsrsearch": query,
        "gsrnamespace": 6, "gsrlimit": 12,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata|size|mime",
        "iiurlwidth": IMAGE_MAX_WIDTH,
    }
    url = COMMONS_API + "?" + urllib.parse.urlencode(params)
    data = _image_get_json(url)
    pages = (data.get("query") or {}).get("pages") or {}
    results = []
    for p in pages.values():
        ii = (p.get("imageinfo") or [{}])[0]
        em = ii.get("extmetadata") or {}
        lic = (em.get("LicenseShortName") or {}).get("value", "").strip()
        mime = ii.get("mime", "")
        results.append({
            "source": "commons",
            "title": p.get("title", ""),
            "page_url": "https://commons.wikimedia.org/wiki/" + urllib.parse.quote(
                p.get("title", "").replace(" ", "_")),
            "url": ii.get("url", ""),
            "thumburl": ii.get("thumburl", ""),
            "width": ii.get("width", 0),
            "height": ii.get("height", 0),
            "size": ii.get("size", 0),
            "mime": mime,
            "license": lic,
            "artist": re.sub(r"<[^>]+>", "", (em.get("Artist") or {}).get("value", "")).strip(),
            # Relevance gate evidence (Dec 6, 2026): the file's own
            # description + categories, fetched in the same call — no
            # extra request. HTML stripped; categories are |-separated.
            "description": html.unescape(re.sub(
                r"<[^>]+>", " ",
                (em.get("ImageDescription") or {}).get("value", ""))).strip(),
            "categories": (em.get("Categories") or {}).get("value", ""),
        })
    return results


def is_public_domain(lic):
    return lic.lower().strip() in ACCEPTED_LICENSES or \
        lic.lower().strip().startswith("public domain")


def pick_commons(query, exclude=None):
    """Best Public-domain/CC0 jpeg/png for this query, or None.

    `exclude`: titles (as returned in "title") to skip — the relevance
    gate uses it to try the next candidate after rejecting one.

    Relevance gate: the file's TITLE must share (stemmed) words with the
    query — at least 2 for a 3+ word query, at least 1 for a shorter one
    (generic headline words are stopwords, so any overlap word is a
    subject word). Commons full-text search ranks loosely, and the first
    public-domain hit is often unrelated (a tiger for a meteor-shower
    query, a supercomputer for a Mars query, a jet aircraft named
    "Meteor" for a meteor query). No image beats a wrong image, so a
    query with no title-matching result returns None and the caller
    tries the next, shorter query.
    """
    qwords = set(stem(w) for w in content_words(query))
    if not qwords:
        return None
    # Short queries must match every word (a 2-word query matching only
    # one word is how a "meteor shower" search returns a jet or a
    # "personality meets" search returns a politician). Longer queries
    # need any 2 subject words.
    need = len(qwords) if len(qwords) <= 2 else 2
    query_is_vehicle = bool(qwords & VEHICLE_WORDS)
    best = None
    best_score = None
    for r in commons_search(query):
        if exclude and r["title"] in exclude:
            continue
        if not is_public_domain(r["license"]):
            continue
        if r["mime"] not in ("image/jpeg", "image/png"):
            continue
        if r["width"] < 400:
            continue
        if not r["url"]:
            continue
        if r["width"] * max(r["height"], 1) > MAX_PIXELS:
            continue
        title_list = content_words(r["title"].replace("File:", ""))
        title_words = set(stem(w) for w in title_list)
        if not query_is_vehicle and title_words & VEHICLE_WORDS:
            continue
        overlap_words = qwords & title_words
        if len(overlap_words) < need:
            continue
        if not _ufo_relevant(overlap_words, title_list):
            continue
        # Highest overlap wins; widest breaks ties; largest file (least
        # compressed) breaks the rest — deterministic, no coin flips.
        score = (len(overlap_words), r["width"], r.get("size", 0))
        if best is None or score > best_score:
            best, best_score = r, score
    return best

def nasa_search(query):
    params = {"q": query, "media_type": "image", "page_size": 5}
    url = NASA_API + "?" + urllib.parse.urlencode(params)
    data = _image_get_json(url)
    items = ((data.get("collection") or {}).get("items") or [])
    results = []
    for it in items:
        d = (it.get("data") or [{}])[0]
        links = it.get("links") or []
        href = links[0].get("href", "") if links else ""
        if not href:
            continue
        text = " ".join(str(d.get(k, "")) for k in
                        ("title", "description", "photographer", "center"))
        low = text.lower()
        if any(m in low for m in THIRD_PARTY_MARKERS):
            continue
        center = d.get("center", "")
        if center and center not in NASA_CENTERS:
            continue
        results.append({
            "source": "nasa",
            "title": d.get("title", ""),
            "page_url": "https://images.nasa.gov/details/" + (d.get("nasa_id", "") or ""),
            "url": href,
            "width": 0, "height": 0,
            "license": "Public domain",
            "artist": (d.get("photographer") or d.get("center") or "NASA").strip(),
        })
    return results


def clean_filename(commons_title):
    name = commons_title.replace("File:", "")
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-")
    name = re.sub(r"-+", "-", name)
    name = re.sub(r"\.(jpeg|png|jpg)$", "", name, flags=re.I)
    return (name[:80] or "image") + ".jpg"


def credit_parts(result):
    """Structured credit: source name, licence, link to the file page.

    The template renders these visibly under the thumbnail as:
        Image: <credit> — <license>, via <a href="<source_url>"><source_label></a>
    """
    if result["source"] == "nasa":
        who = result.get("artist", "").strip() or "NASA"
        return {"credit": who, "license": "Public domain",
                "source_url": result["page_url"],
                "source_label": "NASA Image Library"}
    artist = result.get("artist", "").strip()
    return {"credit": artist or "Wikimedia Commons contributor",
            "license": result["license"],
            "source_url": result["page_url"],
            "source_label": "Wikimedia Commons"}


def download_and_store(url, slug, filename, thumburl=""):
    """Download, downscale to max IMAGE_MAX_WIDTH px wide, save as JPEG
    in this repo under static/assets/ufo-feed/<slug>/.

    Pillow is imported lazily: if it is missing (workflow has no pip
    step yet), this raises and the caller treats the item as imageless
    — the aggregate run itself is never affected. Big originals (over
    ~12 MB) are fetched as Wikimedia's thumbnail instead — same image,
    far smaller. Retries once on a truncated download.
    """
    try:
        from PIL import Image
    except Exception as exc:
        raise RuntimeError(f"Pillow not available: {exc}")
    raw = None
    last_err = None
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers=IMAGE_UA, method="GET")
            with urllib.request.urlopen(req, timeout=60) as resp:
                size = resp.headers.get("Content-Length")
                if size and int(size) > MAX_ORIGINAL_BYTES and thumburl:
                    raise ValueError("original too large; use thumbnail")
                raw = resp.read()
            break
        except Exception as e:
            last_err = e
            if thumburl and "too large" in str(e):
                url, thumburl = thumburl, ""
                continue
            time.sleep(1)
    if raw is None:
        raise RuntimeError(f"download failed after retries: {last_err}")
    with Image.open(io.BytesIO(raw)) as im:
        if im.mode in ("RGBA", "LA", "P"):
            bg = Image.new("RGB", im.size, (255, 255, 255))
            if im.mode == "P":
                im = im.convert("RGBA")
            bg.paste(im, mask=im.split()[-1] if im.mode in ("RGBA", "LA") else None)
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")
        if im.width > IMAGE_MAX_WIDTH:
            im = im.resize((IMAGE_MAX_WIDTH,
                            int(im.height * IMAGE_MAX_WIDTH / im.width)),
                           Image.LANCZOS)
        dest_dir = IMAGE_DIR / slug
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / filename
        im.save(dest, "JPEG", quality=85, optimize=True)
        width, height = im.size
    return dest, width, height, dest.stat().st_size


def find_image_for_article(title, link, slug, dry_run=False):
    """Search -> relevance gate -> download -> store. Returns log entry dict.

    Every candidate is scored by relevance_score against the ARTICLE
    title + topic before download (Dec 6, 2026), then by the
    same-name guard. A failed candidate tries the next one (max
    MAX_RELEVANCE_TRIES total); if none passes the item stays a
    text-only card (status no_match, reason weak_match). A scorer
    error never fails the aggregate run: it is treated as no match
    and logged.

    NASA fallback is ON for this feed: UFO/UAP stories are sky/space
    stories, and NASA own-images are public domain. Same title gate as
    Commons — the NASA item's title must share a word with the query —
    then the same relevance gate as Commons candidates.
    """
    queries = derive_queries(strip_source_suffix(title))
    tried = []
    result = None
    used_query = None
    relevance = None
    rejected = []
    excluded = set()
    tries = 0

    def check(candidate, query):
        """Score one candidate. Returns (passed, detail)."""
        nonlocal tries
        try:
            score, detail = relevance_score(title, "UFOs & UAPs", candidate)
        except Exception as e:  # noqa: BLE001 - scorer is best-effort
            print(f"  relevance check failed ({e}); treating as no match")
            detail = {"score": None, "shared_words": [],
                      "shared_phrases": [], "passed": False,
                      "reason": "scorer_error"}
            rejected.append({"title": candidate.get("title", ""),
                             "score": None, "reason": "scorer_error",
                             "query": query})
            excluded.add(candidate.get("title", ""))
            tries += 1
            return False, detail
        # Same-name guard: a name-only match on a historical
        # document/record is a same-name collision, not relevance.
        guard = same_name_record_reject(title, candidate, detail)
        if guard:
            detail = dict(detail, passed=False, reason=guard)
        if detail["passed"]:
            return True, detail
        rejected.append({"title": candidate.get("title", ""),
                         "score": score, "reason": detail["reason"],
                         "query": query})
        excluded.add(candidate.get("title", ""))
        tries += 1
        print(f"  rejected weak match (score {score}): "
              f"{candidate.get('title', '')[:70]}")
        return False, detail

    for q in queries:
        tried.append(q)
        while tries < MAX_RELEVANCE_TRIES:
            try:
                result = pick_commons(q, exclude=excluded)
            except Exception as e:
                print(f"  Commons query {q!r} failed: {e}")
                result = None
            if not result:
                break
            ok, detail = check(result, q)
            if ok:
                used_query = q
                relevance = detail
                break
            result = None
            if tries >= MAX_RELEVANCE_TRIES:
                break
            time.sleep(0.6)
        if result:
            break
        if tries >= MAX_RELEVANCE_TRIES:
            break
        time.sleep(0.6)
    if not result and tries < MAX_RELEVANCE_TRIES:
        for q in queries[:2]:
            tried.append("nasa:" + q)
            try:
                nasa = nasa_search(q)
            except Exception as e:
                print(f"  NASA query {q!r} failed: {e}")
                nasa = []
            qwords = set(content_words(q))
            nasa = [n for n in nasa
                    if qwords & set(content_words(n["title"]))]
            for n in nasa:
                if tries >= MAX_RELEVANCE_TRIES:
                    break
                ok, detail = check(n, "nasa:" + q)
                if ok:
                    result = n
                    used_query = "nasa:" + q
                    relevance = detail
                    break
            if result or tries >= MAX_RELEVANCE_TRIES:
                break
            time.sleep(0.6)
    if not result:
        entry = {"slug": slug, "title": title, "status": "no_match",
                 "queries_tried": tried,
                 "date_checked": time.strftime("%Y-%m-%d")}
        if rejected:
            entry["no_match_reason"] = "weak_match"
            entry["rejected"] = rejected
        return entry
    filename = clean_filename(result["title"]) if result["source"] == "commons" \
        else re.sub(r"[^A-Za-z0-9._-]+", "-", result["title"].lower())[:60].strip("-") + ".jpg"
    rel = f"{slug}/{filename}"
    parts = credit_parts(result)
    entry = {
        "slug": slug, "title": title, "status": "ok",
        "source": result["source"], "query": used_query,
        "relevance": relevance,
        "file": rel, "image_url": "/assets/ufo-feed/" + rel,
        "license": result["license"],
        "credit": (f"Image: {parts['credit']} — {parts['license']}, "
                   f"via {parts['source_label']}"),
        "credit_parts": parts,
        "date_checked": time.strftime("%Y-%m-%d"),
    }
    if dry_run:
        entry["dry_run"] = True
        entry["candidate_url"] = result["url"]
        return entry
    try:
        dest, w, h, nbytes = download_and_store(
            result["url"], slug, filename,
            thumburl=result.get("thumburl", ""))
    except Exception as e:
        print(f"  download failed ({e}); leaving item imageless")
        return {"slug": slug, "title": title, "status": "download_failed",
                "queries_tried": tried, "query": used_query,
                "candidate_url": result["url"],
                "date_checked": time.strftime("%Y-%m-%d")}
    entry.update({"width": w, "height": h, "bytes": nbytes,
                  "local_path": str(dest)})
    return entry


def load_image_log():
    try:
        if IMAGE_LOG_JSON.exists():
            return json.loads(IMAGE_LOG_JSON.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def save_image_log(log):
    try:
        IMAGE_LOG_JSON.parent.mkdir(parents=True, exist_ok=True)
        IMAGE_LOG_JSON.write_text(
            json.dumps(log, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8")
    except Exception as exc:
        print(f"  image log not saved: {exc}")


def attach_images(articles):
    """Attach a Commons public-domain/CC0 image to each item that has
    none. Best-effort: any failure is recorded, never raised. Items the
    log already decided (ok with the file present, or no_match /
    download_failed) are not re-searched; new items are attempted until
    IMAGE_CAP, the rest wait for the next 12h run."""
    stats = {"attached": 0, "reused": 0, "no_match": 0, "failed": 0,
             "skipped_by_cap": 0, "skipped_known": 0,
             "rejected_weak_match": 0}
    log = load_image_log()
    attempts = 0
    dirty = False
    for a in articles:
        slug = slugify(a["title"], a["link"])
        prev = log.get(slug)
        if prev and prev.get("status") == "ok":
            rel = prev.get("file", "")
            if rel and (IMAGE_DIR / rel).exists():
                a["image"] = "/assets/ufo-feed/" + rel
                cp = prev.get("credit_parts") or {}
                a["image_credit"] = cp.get("credit", "")
                a["image_license"] = cp.get("license", "")
                a["image_source_url"] = cp.get("source_url", "")
                a["image_source_label"] = cp.get("source_label", "")
                stats["reused"] += 1
                continue
            # File gone (e.g. workflow not committing images yet) —
            # search again below.
        elif prev and prev.get("status") in ("no_match", "download_failed"):
            stats["skipped_known"] += 1
            continue
        if attempts >= IMAGE_CAP:
            stats["skipped_by_cap"] += 1
            continue
        attempts += 1
        try:
            entry = find_image_for_article(a["title"], a["link"], slug)
        except Exception as exc:  # noqa: BLE001 - never fail the run
            print(f"  [{slug}] image search error: {exc}")
            stats["failed"] += 1
            continue
        log[slug] = entry
        dirty = True
        if entry["status"] == "ok":
            a["image"] = entry["image_url"]
            cp = entry["credit_parts"]
            a["image_credit"] = cp["credit"]
            a["image_license"] = cp["license"]
            a["image_source_url"] = cp["source_url"]
            a["image_source_label"] = cp["source_label"]
            stats["attached"] += 1
            print(f"  [{slug}] image: {entry['source']} | "
                  f"{entry['license']} | {entry['file']}")
        elif entry["status"] == "no_match":
            stats["no_match"] += 1
            if entry.get("no_match_reason") == "weak_match":
                stats["rejected_weak_match"] += len(
                    entry.get("rejected", []))
        else:
            stats["failed"] += 1
    if dirty:
        save_image_log(log)
    return stats


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description="UFO / UAP RSS aggregator")
    ap.add_argument("--feeds", default=str(FEEDS_JSON))
    ap.add_argument("--out", default=str(OUT_JSON))
    ap.add_argument("--no-images", action="store_true",
                    help="skip the automatic image step")
    args = ap.parse_args()

    try:
        cfg = json.loads(Path(args.feeds).read_text(encoding="utf-8"))
        feeds = cfg["feeds"] if isinstance(cfg, dict) else cfg
    except Exception as exc:
        print(f"FATAL: cannot read feed list {args.feeds}: {exc}",
              file=sys.stderr)
        return 1
    print(f"Feeds in list: {len(feeds)}")

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for res in ex.map(process_feed, feeds):
            results.append(res)

    succeeded = [r for r in results if r["error"] is None]
    failed = [r for r in results if r["error"] is not None]
    print(f"Feeds succeeded: {len(succeeded)} / {len(feeds)}")
    for r in results:
        if r.get("filtered"):
            print(f"  Filtered {r['filtered']} off-topic items from "
                  f"{r['feed']['name']}")
    for r in failed:
        print(f"  FAILED {r['feed']['name']} "
              f"({r['feed']['url']}): {r['error']}")

    all_items = [a for r in succeeded for a in r["items"]]
    all_items.sort(key=lambda a: a["_date_sort"], reverse=True)
    seen, deduped = set(), []
    dupes = 0
    for a in all_items:
        key = normalise_link(a["link"])
        if key in seen:
            dupes += 1
            continue
        seen.add(key)
        deduped.append(a)
    print(f"Items fetched: {len(all_items)}; duplicates removed: {dupes}; "
          f"unique: {len(deduped)}")

    deduped = deduped[:MAX_ITEMS_TOTAL]
    print(f"Capped at newest {MAX_ITEMS_TOTAL}: {len(deduped)} articles")

    from collections import defaultdict
    _word_feeds = defaultdict(set)
    for _a in deduped:
        for _w in title_word_set(_a["title"]):
            _word_feeds[_w].add(_a["feed"])
    _freq = {w: len(fs) for w, fs in _word_feeds.items()}
    kept_sets, kept_arts, final = [], [], []
    near_dupes = 0
    for a in deduped:
        ws = title_word_set(a["title"])
        hit = None
        for i, ks in enumerate(kept_sets):
            if titles_near_duplicate(ws, ks):
                hit = i
                break
            if same_event_aggregator(a, kept_arts[i], ws, ks, _freq):
                hit = i
                break
        if hit is None:
            kept_sets.append(ws)
            kept_arts.append(a)
            final.append(a)
        else:
            near_dupes += 1
    deduped = final
    print(f"Near-duplicates removed: {near_dupes}; "
          f"articles after dedupe: {len(deduped)}")

    over = [a for a in deduped if a["_words"] > MAX_WORDS_EXCERPT]
    print(f"Excerpt-feed items over {MAX_WORDS_EXCERPT} words: {len(over)}")

    articles = []
    for a in deduped:
        articles.append({
            "title": a["title"],
            "link": a["link"],
            "source": a["source"],
            "publisher": a["publisher"],
            "feed": a["feed"],
            "topic": a["topic"],
            "date": a["date"],
            "excerpt": a["excerpt"],
        })

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # Automatic images: Commons public-domain / CC0 match per item, best
    # effort, capped per run. Never the source feed's own images (those
    # are commercial excerpt+link sources). Never fails the run.
    if not args.no_images:
        try:
            img = attach_images(articles)
        except Exception as exc:  # noqa: BLE001 - images are best-effort
            print(f"Image attach failed (feed continues imageless): {exc}")
            img = {"attached": 0, "reused": 0, "no_match": 0, "failed": 0,
                   "skipped_by_cap": 0, "skipped_known": 0,
                   "rejected_weak_match": 0}
        print(f"Images: attached {img['attached']}, reused {img['reused']}, "
              f"no match {img['no_match']}, failed {img['failed']}, "
              f"skipped by cap {img['skipped_by_cap']}, "
              f"skipped (known) {img['skipped_known']}, "
              f"weak-match rejections {img['rejected_weak_match']}")
    out_path.write_text(
        json.dumps(articles, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    print(f"Wrote {args.out}: {len(articles)} articles")
    if not succeeded:
        print("FATAL: no feed succeeded", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
