import hashlib
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional

import feedparser

from backend.app.core.config import get_settings
from backend.app.core.security import sanitize_untrusted_document
from data_engine.connectors.base import BaseConnector, ConnectorResult


class RBIDbieConnector(BaseConnector):
    slug = "rbi_dbie"
    name = "RBI Database on Indian Economy (DBIE)"
    category = "official_macro_index"
    base_url = "https://data.rbi.org.in/DBIE/"
    auth_required = False
    license_notes = (
        "Reserve Bank of India public statistical portal (HPI All-India & 10-city quarterly index, "
        "Repo Rate, Housing Credit). Programmatic API requires structured SDMX/DBIE export files; "
        "automated scraping of dynamic JS portal is avoided."
    )

    def check_health(self) -> ConnectorResult:
        return ConnectorResult(
            source_slug=self.slug,
            connection_status="adapter_only",
            error_message=(
                "RBI DBIE serves interactive JS/SDMX exports without an open unauthenticated REST JSON endpoint. "
                "Adapter expects official CSV/XLSX bulk downloads placed in data/raw/rbi/."
            ),
            metadata={"integration_mode": "manual_or_scheduled_bulk_export", "url": self.base_url},
        )

    def fetch(self) -> ConnectorResult:
        return self.check_health()


class NHBResidexConnector(BaseConnector):
    slug = "nhb_residex"
    name = "NHB RESIDEX Housing Price Index"
    category = "official_housing_index"
    base_url = "https://residex.nhbonline.org.in/"
    auth_required = False
    license_notes = (
        "National Housing Bank official quarterly HPI@Assessment and HPI@Market Prices across 50 Indian cities "
        "(including Delhi, Noida, Greater Noida, Ghaziabad, Gurugram). Requires official quarterly workbook ingestion."
    )

    def check_health(self) -> ConnectorResult:
        return ConnectorResult(
            source_slug=self.slug,
            connection_status="adapter_only",
            error_message=(
                "NHB RESIDEX publishes quarterly tabular bulletins without a public JSON REST API. "
                "Use the NHB CSV/XLSX ingestion adapter with verified quarterly releases."
            ),
            metadata={"integration_mode": "official_bulletin_adapter", "url": self.base_url},
        )

    def fetch(self) -> ConnectorResult:
        return self.check_health()


class UPReraConnector(BaseConnector):
    slug = "up_rera"
    name = "UP RERA Portal (Uttar Pradesh)"
    category = "regulatory_rera"
    base_url = "https://www.up-rera.in/"
    auth_required = False
    license_notes = (
        "Uttar Pradesh Real Estate Regulatory Authority project & agent registry covering Noida, Greater Noida, "
        "Ghaziabad, and Lucknow. Automated scraping is disabled unless explicit public dataset export or permission exists."
    )

    def check_health(self) -> ConnectorResult:
        return ConnectorResult(
            source_slug=self.slug,
            connection_status="adapter_only",
            error_message=(
                "UP RERA portal lacks a documented public REST API and uses session/anti-bot controls. "
                "Do not scrape without authorization; ingest via approved RERA data extracts."
            ),
            metadata={"integration_mode": "authorized_extract_adapter", "url": self.base_url},
        )

    def fetch(self) -> ConnectorResult:
        return self.check_health()


class DataGovInConnector(BaseConnector):
    slug = "data_gov_in"
    name = "Open Government Data (OGD) India"
    category = "open_gov_data"
    base_url = "https://api.data.gov.in/resource/"
    auth_required = True
    license_notes = (
        "Open Government Data Platform India (https://www.data.gov.in/). Requires free registered API key "
        "via DATA_GOV_IN_API_KEY under Government Open Data License - India."
    )

    def check_health(self) -> ConnectorResult:
        settings = get_settings()
        if not settings.DATA_GOV_IN_API_KEY:
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="auth_required",
                error_message="DATA_GOV_IN_API_KEY is not configured in environment.",
                metadata={"env_var": "DATA_GOV_IN_API_KEY"},
            )
        return ConnectorResult(
            source_slug=self.slug,
            connection_status="configured_ready",
            metadata={"env_var": "DATA_GOV_IN_API_KEY", "note": "Specify resource_id to fetch"},
        )

    def fetch(self, resource_id: Optional[str] = None, limit: int = 25) -> ConnectorResult:
        settings = get_settings()
        if not settings.DATA_GOV_IN_API_KEY:
            return self.check_health()
        if not resource_id:
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="configured_ready",
                error_message="No OGD resource_id supplied for query.",
            )
        try:
            resp = self.http_get_with_retry(
                f"{self.base_url}{resource_id}",
                params={"api-key": settings.DATA_GOV_IN_API_KEY, "format": "json", "limit": limit},
            )
            payload = resp.json()
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="connected",
                records=payload.get("records", []),
                metadata={"total": payload.get("total", 0), "resource_id": resource_id},
            )
        except Exception as exc:
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="error",
                error_message=str(exc),
            )


class MOSPIConnector(BaseConnector):
    slug = "mospi"
    name = "MOSPI (Ministry of Statistics & Programme Implementation)"
    category = "official_macro_index"
    base_url = "https://www.mospi.gov.in/"
    auth_required = False
    license_notes = (
        "MOSPI CPI Housing, Urban Inflation, and GDP Construction GVA releases. "
        "Ingest via official press release / eSankhyiki dataset exports."
    )

    def check_health(self) -> ConnectorResult:
        return ConnectorResult(
            source_slug=self.slug,
            connection_status="adapter_only",
            error_message=(
                "MOSPI eSankhyiki datasets require dataset-specific export integration; "
                "no unauthenticated unified housing REST feed verified."
            ),
            metadata={"integration_mode": "official_csv_adapter", "url": self.base_url},
        )

    def fetch(self) -> ConnectorResult:
        return self.check_health()


class LicensedListingsConnector(BaseConnector):
    slug = "licensed_listings_api"
    name = "Licensed Property Listings API Adapter"
    category = "listings_feed"
    base_url = "https://partner-api.example.invalid"
    auth_required = True
    license_notes = (
        "Commercial adapter for licensed Indian real-estate listing feeds (e.g., contracted portal partner API). "
        "Requires LICENSED_LISTINGS_API_URL and LICENSED_LISTINGS_API_KEY."
    )

    def check_health(self) -> ConnectorResult:
        settings = get_settings()
        if not settings.LICENSED_LISTINGS_API_URL or not settings.LICENSED_LISTINGS_API_KEY:
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="auth_required",
                error_message="LICENSED_LISTINGS_API_URL / LICENSED_LISTINGS_API_KEY not configured.",
            )
        return ConnectorResult(
            source_slug=self.slug,
            connection_status="configured_ready",
            metadata={"url": settings.LICENSED_LISTINGS_API_URL},
        )

    def fetch(self) -> ConnectorResult:
        settings = get_settings()
        if not settings.LICENSED_LISTINGS_API_URL or not settings.LICENSED_LISTINGS_API_KEY:
            return self.check_health()
        try:
            resp = self.http_get_with_retry(
                settings.LICENSED_LISTINGS_API_URL,
                headers={"Authorization": f"Bearer {settings.LICENSED_LISTINGS_API_KEY}"},
            )
            data = resp.json()
            records = data if isinstance(data, list) else data.get("listings", [])
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="connected",
                records=records,
            )
        except Exception as exc:
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="error",
                error_message=str(exc),
            )


class NewsRSSConnector(BaseConnector):
    slug = "india_real_estate_rss"
    name = "Permitted Indian Real Estate & Economy RSS Feeds"
    category = "news_rss"
    base_url = "https://economictimes.indiatimes.com/wealth/real-estate/rssfeeds/49983862.cms"
    auth_required = False
    license_notes = "Publicly syndicated RSS feeds for real estate, housing policy, and infrastructure news."

    CITY_KEYWORDS = {
        "Delhi": ["delhi", "dwarka", "saket", "dda"],
        "Noida": ["noida", "jewar", "yamuna expressway"],
        "Greater Noida": ["greater noida", "noida extension"],
        "Ghaziabad": ["ghaziabad", "indirapuram", "hindon", "rrts"],
        "Gurugram": ["gurugram", "gurgaon", "dwarka expressway", "sohna"],
        "Mumbai": ["mumbai", "mmr", "navi mumbai", "thane"],
        "Bengaluru": ["bengaluru", "bangalore"],
        "Pune": ["pune"],
        "Hyderabad": ["hyderabad"],
    }

    CATEGORY_KEYWORDS = {
        "infrastructure": ["metro", "expressway", "airport", "rrts", "corridor", "rail", "highway"],
        "policy_regulatory": ["rera", "stamp duty", "circle rate", "gst", "policy", "rbi", "repo rate"],
        "housing_market": ["housing", "home sales", "residential", "apartment", "real estate", "prices"],
    }

    def _classify_location(self, text: str) -> str:
        lower = text.lower()
        for city, kws in self.CITY_KEYWORDS.items():
            if any(k in lower for k in kws):
                return city
        return "India"

    def _classify_category(self, text: str) -> str:
        lower = text.lower()
        for cat, kws in self.CATEGORY_KEYWORDS.items():
            if any(k in lower for k in kws):
                return cat
        return "economic_development"

    def check_health(self) -> ConnectorResult:
        settings = get_settings()
        feeds = settings.news_rss_feeds_list
        if not feeds:
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="unconfigured",
                error_message="NEWS_RSS_FEEDS is empty.",
            )
        return ConnectorResult(
            source_slug=self.slug,
            connection_status="configured_ready",
            metadata={"feed_count": len(feeds), "feeds": feeds},
        )

    def fetch(self) -> ConnectorResult:
        settings = get_settings()
        feeds = settings.news_rss_feeds_list
        if not feeds:
            return self.check_health()

        collected: List[Dict[str, Any]] = []
        errors: List[str] = []

        for feed_url in feeds:
            try:
                if not self.check_robots_allowed(feed_url):
                    errors.append(f"Blocked by robots.txt or unreachable: {feed_url}")
                    continue
                resp = self.http_get_with_retry(feed_url, timeout=8.0)
                parsed = feedparser.parse(resp.text)
                source_title = sanitize_untrusted_document(
                    getattr(parsed.feed, "title", feed_url), max_len=150
                )
                for entry in parsed.entries[:15]:
                    headline = sanitize_untrusted_document(getattr(entry, "title", ""), max_len=380)
                    link = str(getattr(entry, "link", "")).strip()
                    summary = sanitize_untrusted_document(getattr(entry, "summary", ""), max_len=1000)
                    if not headline or not link:
                        continue
                    pub_dt: Optional[datetime] = None
                    if getattr(entry, "published", None):
                        try:
                            pub_dt = parsedate_to_datetime(entry.published)
                            if pub_dt.tzinfo is None:
                                pub_dt = pub_dt.replace(tzinfo=timezone.utc)
                        except Exception:
                            pub_dt = None
                    combined = f"{headline} {summary}"
                    content_hash = hashlib.sha256(f"{headline}|{link}".encode("utf-8")).hexdigest()
                    collected.append(
                        {
                            "headline": headline,
                            "summary": summary,
                            "original_source": source_title or "RSS Feed",
                            "published_at": pub_dt,
                            "retrieved_at": datetime.now(timezone.utc),
                            "location": self._classify_location(combined),
                            "category": self._classify_category(combined),
                            "source_url": link,
                            "verification_status": "rss_syndicated",
                            "is_synthetic": False,
                            "data_origin": "rss_feed",
                            "content_hash": content_hash,
                        }
                    )
            except Exception as exc:
                errors.append(f"{feed_url}: {exc}")

        if collected:
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="connected",
                records=collected,
                error_message="; ".join(errors) if errors else None,
                metadata={"feeds_checked": len(feeds), "articles_parsed": len(collected)},
            )
        return ConnectorResult(
            source_slug=self.slug,
            connection_status="unreachable",
            records=[],
            error_message="; ".join(errors) if errors else "No RSS articles retrieved.",
        )


ALL_CONNECTORS = [
    RBIDbieConnector(),
    NHBResidexConnector(),
    UPReraConnector(),
    DataGovInConnector(),
    MOSPIConnector(),
    LicensedListingsConnector(),
    NewsRSSConnector(),
]
