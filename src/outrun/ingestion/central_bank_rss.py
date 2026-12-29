"""Authoritative central bank press release RSS adapters (Federal Reserve & ECB)."""

from __future__ import annotations

import hashlib
import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx

from outrun.config import Settings
from outrun.domain import EvidenceStatus, InformationKind

from .base import IngestionAdapter, IngestionBatch, NormalizedEvent, retry_with_backoff

FED_PRESS_RSS_URL = "https://www.federalreserve.gov/feeds/press_all.xml"
ECB_PRESS_RSS_URL = "https://www.ecb.europa.eu/rss/press.html"

_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _clean_text(raw: str | None) -> str:
    if not raw:
        return ""
    stripped = _HTML_TAG_RE.sub(" ", html.unescape(raw))
    return " ".join(stripped.split())


def _parse_rss_datetime(raw: str | None) -> datetime:
    if not raw:
        return datetime.now(timezone.utc)
    text = raw.strip()
    try:
        dt = parsedate_to_datetime(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return datetime.now(timezone.utc)


def _classify_central_bank_title(title: str, summary: str) -> tuple[str, str]:
    blob = f"{title} {summary}".lower()
    if any(
        kw in blob
        for kw in (
            "fomc",
            "interest rate",
            "monetary policy",
            "policy rate",
            "governing council",
            "key ecb",
            "inflation",
            "federal funds",
            "beige book",
            "minutes",
        )
    ):
        return "monetary_policy", "high"
    if any(kw in blob for kw in ("enforcement", "bank", "supervis", "capital", "stress test")):
        return "regulatory", "medium"
    if any(kw in blob for kw in ("gdp", "employment", "credit", "industrial", "economy")):
        return "macroeconomics", "medium"
    return "central_bank_announcement", "low"


def _parse_rss_events(
    xml_text: str,
    *,
    prefix: str,
    region: str,
    institution_name: str,
    max_items: int = 10,
) -> list[NormalizedEvent]:
    # Strip UTF-8 BOM if present
    cleaned = xml_text.lstrip("\ufeff").strip()
    root = ET.fromstring(cleaned)
    events: list[NormalizedEvent] = []

    items = [el for el in root.iter() if el.tag.rsplit("}", 1)[-1] in ("item", "entry")]
    for item in items[:max_items]:
        fields: dict[str, str] = {}
        for child in item:
            tag = child.tag.rsplit("}", 1)[-1].lower()
            text = (child.text or "").strip()
            if tag == "link" and not text and "href" in child.attrib:
                text = child.attrib["href"]
            if text and tag not in fields:
                fields[tag] = text

        title = _clean_text(fields.get("title"))
        if not title:
            continue
        link = fields.get("link") or fields.get("guid") or ""
        summary = _clean_text(fields.get("description") or fields.get("summary")) or title
        pub_raw = fields.get("pubdate") or fields.get("published") or fields.get("updated")
        occurred_at = _parse_rss_datetime(pub_raw)
        category, severity = _classify_central_bank_title(title, summary)

        digest = hashlib.sha256(f"{prefix}:{link or title}".encode()).hexdigest()[:14]
        events.append(
            NormalizedEvent(
                id=f"event:{prefix}-{digest}",
                title=title[:500],
                category=category,
                summary=summary[:2000],
                occurred_at=occurred_at,
                region=region,
                severity=severity,
                evidence_status=EvidenceStatus.INDEPENDENTLY_VERIFIED,
                information_kind=InformationKind.OBSERVED_FACT,
                reference_url=link or None,
                excerpt=summary[:400],
                metadata={
                    "institution": institution_name,
                    "feed_category": fields.get("category"),
                    "guid": fields.get("guid"),
                },
            )
        )
    return events


class FedPressEventsAdapter(IngestionAdapter):
    job_id = "job:fed-press-events"
    adapter_name = "federal_reserve_press_rss"
    source_id = "source:federal-reserve-rss"
    description = (
        "Ingests official press releases, monetary policy statements, and supervisory "
        "announcements from the Board of Governors of the Federal Reserve System."
    )
    interval_seconds = 900
    requires_credentials = False
    min_request_interval_seconds = 1.0

    def fetch(self, settings: Settings, client: httpx.Client | None = None) -> IngestionBatch:
        owns_client = client is None
        http = client or self.build_http_client(settings)
        batch = IngestionBatch()
        try:

            def _get_feed() -> str:
                resp = http.get(FED_PRESS_RSS_URL)
                resp.raise_for_status()
                return resp.text

            xml_text = retry_with_backoff(_get_feed, rate_limiter=self.rate_limiter)
            batch.events = _parse_rss_events(
                xml_text,
                prefix="fed",
                region="US",
                institution_name="Federal Reserve System",
                max_items=10,
            )
            batch.details = {"feed_url": FED_PRESS_RSS_URL, "events_parsed": len(batch.events)}
            return batch
        finally:
            if owns_client:
                http.close()


class EcbPressEventsAdapter(IngestionAdapter):
    job_id = "job:ecb-press-events"
    adapter_name = "ecb_press_rss"
    source_id = "source:ecb-press-rss"
    description = (
        "Ingests official monetary policy and banking supervision announcements "
        "from the European Central Bank."
    )
    interval_seconds = 900
    requires_credentials = False
    min_request_interval_seconds = 1.0

    def fetch(self, settings: Settings, client: httpx.Client | None = None) -> IngestionBatch:
        owns_client = client is None
        http = client or self.build_http_client(settings)
        batch = IngestionBatch()
        try:

            def _get_feed() -> str:
                resp = http.get(ECB_PRESS_RSS_URL)
                resp.raise_for_status()
                return resp.text

            xml_text = retry_with_backoff(_get_feed, rate_limiter=self.rate_limiter)
            batch.events = _parse_rss_events(
                xml_text,
                prefix="ecb",
                region="EU",
                institution_name="European Central Bank",
                max_items=10,
            )
            batch.details = {"feed_url": ECB_PRESS_RSS_URL, "events_parsed": len(batch.events)}
            return batch
        finally:
            if owns_client:
                http.close()
