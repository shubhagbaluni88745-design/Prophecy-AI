import hashlib
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import feedparser

from backend.app.core.config import get_settings
from backend.app.core.logging import redact_secrets
from backend.app.core.security import sanitize_untrusted_document
from data_engine.connectors.base import BaseConnector, ConnectorResult
from data_engine.connectors.bulk_parsers import (
    file_sha256,
    parse_mospi_cpi_rows,
    parse_nhb_residex_rows,
    parse_rbi_hpi_rows,
    read_tabular_file,
)


def _discover_workbooks(folder: Path) -> List[Path]:
    if not folder.exists():
        return []
    return sorted(
        p for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in {".csv", ".xlsx", ".json", ".xml"} and not p.name.startswith("~$")
    )


def _read_bulk_directory(
    folder: Path,
    prefix: str,
    parser_fn: Any,
    is_fixture: bool = False,
) -> Dict[str, Any]:
    files = _discover_workbooks(folder)
    records: List[Dict[str, Any]] = []
    file_hashes: List[str] = []
    file_checksums: List[Dict[str, Any]] = []
    for fp in files:
        sha = file_sha256(fp)
        file_hashes.append(sha)
        file_checksums.append({"file": fp.name, "sha256": sha, "size_bytes": int(fp.stat().st_size)})
        src_ref = f"{prefix}:{fp.name} [sha256:{sha[:12]}]"
        raw = read_tabular_file(fp)
        fix_flag = is_fixture or ("fixture" in fp.name.lower())
        records.extend(parser_fn(raw, source_ref=src_ref, is_fixture=fix_flag))
    return {
        "files": files,
        "records": records,
        "sha256": file_hashes,
        "file_checksums": file_checksums,
    }


def _raw_subdir(name: str) -> Path:
    return Path(get_settings().DATA_RAW_DIR) / name


class RBIDbieConnector(BaseConnector):
    slug = "rbi_dbie"
    name = "RBI Database on Indian Economy (DBIE)"
    category = "official_macro_index"
    base_url = "https://data.rbi.org.in/DBIE/"
    auth_required = False

    @property
    def default_dir(self) -> Path:
        return _raw_subdir("rbi")
    license_notes = (
        "Reserve Bank of India public statistical portal (HPI All-India & 18-city quarterly index, "
        "Repo Rate, Housing Credit). Attribution to RBI required; ingests CSV/XLSX bulk exports."
    )

    def check_health(self, data_dir: Optional[Path] = None) -> ConnectorResult:
        folder = data_dir or self.default_dir
        files = _discover_workbooks(folder)
        if not files:
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="adapter_only",
                error_message=(
                    f"RBI DBIE serves interactive JS/SDMX exports without an unauthenticated JSON REST API; "
                    f"no CSV/XLSX files found in {folder.as_posix()}/."
                ),
                metadata={"integration_mode": "bulk_file_adapter", "url": self.base_url, "watch_dir": str(folder)},
            )
        return ConnectorResult(
            source_slug=self.slug,
            connection_status="configured_ready",
            metadata={"integration_mode": "bulk_file_adapter", "file_count": len(files), "files": [f.name for f in files]},
        )

    def fetch_api(
        self,
        series: str = "Current_series_2012",
        year: Optional[str] = None,
        month: Optional[str] = None,
        limit: int = 50,
    ) -> ConnectorResult:
        """
        Separate authenticated REST path for MoSPI eSankhyiki (`https://api.mospi.gov.in/api/cpi/getCPIIndex`).
        Public CSV/Excel downloads remain independently supported via `fetch(data_dir=...)` without a token.
        """
        settings = get_settings()
        token = getattr(settings, "MOSPI_API_TOKEN", "")
        if not token:
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="auth_required",
                error_message="MOSPI_API_TOKEN is not configured for paginated eSankhyiki API queries.",
                metadata={"outcome_status": "blocked_missing_credentials", "env_var": "MOSPI_API_TOKEN"},
            )
        api_url = "https://api.mospi.gov.in/api/cpi/getCPIIndex"
        params: Dict[str, Any] = {"Series": series, "limit": min(max(1, limit), 500)}
        if year:
            params["Year"] = year
        if month:
            params["Month"] = month
        try:
            timeout_sec = float(getattr(settings, "REQUEST_TIMEOUT_SECONDS", 10) or 10)
            resp = self.http_get_with_retry(
                api_url,
                params=params,
                headers={"Authorization": f"Bearer {token}"},
                timeout=timeout_sec,
            )
            payload = resp.json()
            rows_raw = payload.get("data") if isinstance(payload, dict) else (payload if isinstance(payload, list) else None)
            if not isinstance(rows_raw, list):
                return ConnectorResult(
                    source_slug=self.slug,
                    connection_status="error",
                    error_message="Unexpected schema from MoSPI eSankhyiki CPI API (missing data array).",
                    metadata={"outcome_status": "schema_validation_failed"},
                )
            if not rows_raw:
                return ConnectorResult(
                    source_slug=self.slug,
                    connection_status="connected",
                    records=[],
                    error_message="MoSPI eSankhyiki CPI API returned zero rows.",
                    metadata={"outcome_status": "no_relevant_records"},
                )
            parsed = parse_mospi_cpi_rows(rows_raw, source_ref=f"mospi_api:{series}")
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="connected",
                records=parsed,
                metadata={"outcome_status": "success", "series": series, "row_count": len(parsed)},
            )
        except Exception as exc:
            safe_err = redact_secrets(str(exc)).replace(token, "[REDACTED]")
            err_low = safe_err.lower()
            out_stat = "blocked_access_restricted" if ("401" in err_low or "403" in err_low) else "source_unavailable"
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="error",
                error_message=safe_err,
                metadata={"outcome_status": out_stat},
            )

    def fetch(self, data_dir: Optional[Path] = None, is_fixture: bool = False) -> ConnectorResult:
        folder = data_dir or self.default_dir
        files = _discover_workbooks(folder)
        if not files:
            return self.check_health(data_dir=folder)

        try:
            bundle = _read_bulk_directory(folder, "rbi", parse_rbi_hpi_rows, is_fixture=is_fixture)
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="connected",
                records=bundle["records"],
                metadata={
                    "files_parsed": [f.name for f in bundle["files"]],
                    "sha256": bundle["sha256"],
                    "file_checksums": bundle["file_checksums"],
                    "row_count": len(bundle["records"]),
                },
            )
        except Exception as exc:
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="error",
                records=[],
                error_message=redact_secrets(f"RBI bulk parse failed: {exc}"),
            )


class NHBResidexConnector(BaseConnector):
    slug = "nhb_residex"
    name = "NHB RESIDEX Housing Price Index"
    category = "official_housing_index"
    base_url = "https://residex.nhbonline.org.in/"
    auth_required = False

    @property
    def default_dir(self) -> Path:
        return _raw_subdir("nhb")
    license_notes = (
        "National Housing Bank official quarterly HPI@Assessment and HPI@Market Prices across 50 Indian cities "
        "(including Visakhapatnam and NCR). Attribution to NHB required; ingests verified quarterly workbooks."
    )

    def check_health(self, data_dir: Optional[Path] = None) -> ConnectorResult:
        folder = data_dir or self.default_dir
        files = _discover_workbooks(folder)
        if not files:
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="adapter_only",
                error_message=(
                    f"NHB RESIDEX publishes quarterly bulletins without a public JSON REST API; "
                    f"no CSV/XLSX files found in {folder.as_posix()}/."
                ),
                metadata={"integration_mode": "official_bulletin_adapter", "url": self.base_url, "watch_dir": str(folder)},
            )
        return ConnectorResult(
            source_slug=self.slug,
            connection_status="configured_ready",
            metadata={"integration_mode": "official_bulletin_adapter", "file_count": len(files), "files": [f.name for f in files]},
        )

    def fetch_api(
        self,
        series: str = "Current_series_2012",
        year: Optional[str] = None,
        month: Optional[str] = None,
        limit: int = 50,
    ) -> ConnectorResult:
        """
        Separate authenticated REST path for MoSPI eSankhyiki (`https://api.mospi.gov.in/api/cpi/getCPIIndex`).
        Public CSV/Excel downloads remain independently supported via `fetch(data_dir=...)` without a token.
        """
        settings = get_settings()
        token = getattr(settings, "MOSPI_API_TOKEN", "")
        if not token:
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="auth_required",
                error_message="MOSPI_API_TOKEN is not configured for paginated eSankhyiki API queries.",
                metadata={"outcome_status": "blocked_missing_credentials", "env_var": "MOSPI_API_TOKEN"},
            )
        api_url = "https://api.mospi.gov.in/api/cpi/getCPIIndex"
        params: Dict[str, Any] = {"Series": series, "limit": min(max(1, limit), 500)}
        if year:
            params["Year"] = year
        if month:
            params["Month"] = month
        try:
            timeout_sec = float(getattr(settings, "REQUEST_TIMEOUT_SECONDS", 10) or 10)
            resp = self.http_get_with_retry(
                api_url,
                params=params,
                headers={"Authorization": f"Bearer {token}"},
                timeout=timeout_sec,
            )
            payload = resp.json()
            rows_raw = payload.get("data") if isinstance(payload, dict) else (payload if isinstance(payload, list) else None)
            if not isinstance(rows_raw, list):
                return ConnectorResult(
                    source_slug=self.slug,
                    connection_status="error",
                    error_message="Unexpected schema from MoSPI eSankhyiki CPI API (missing data array).",
                    metadata={"outcome_status": "schema_validation_failed"},
                )
            if not rows_raw:
                return ConnectorResult(
                    source_slug=self.slug,
                    connection_status="connected",
                    records=[],
                    error_message="MoSPI eSankhyiki CPI API returned zero rows.",
                    metadata={"outcome_status": "no_relevant_records"},
                )
            parsed = parse_mospi_cpi_rows(rows_raw, source_ref=f"mospi_api:{series}")
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="connected",
                records=parsed,
                metadata={"outcome_status": "success", "series": series, "row_count": len(parsed)},
            )
        except Exception as exc:
            safe_err = redact_secrets(str(exc)).replace(token, "[REDACTED]")
            err_low = safe_err.lower()
            out_stat = "blocked_access_restricted" if ("401" in err_low or "403" in err_low) else "source_unavailable"
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="error",
                error_message=safe_err,
                metadata={"outcome_status": out_stat},
            )

    def fetch(self, data_dir: Optional[Path] = None, is_fixture: bool = False) -> ConnectorResult:
        folder = data_dir or self.default_dir
        files = _discover_workbooks(folder)
        if not files:
            return self.check_health(data_dir=folder)

        try:
            bundle = _read_bulk_directory(folder, "nhb", parse_nhb_residex_rows, is_fixture=is_fixture)
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="connected",
                records=bundle["records"],
                metadata={
                    "files_parsed": [f.name for f in bundle["files"]],
                    "sha256": bundle["sha256"],
                    "file_checksums": bundle["file_checksums"],
                    "row_count": len(bundle["records"]),
                },
            )
        except Exception as exc:
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="error",
                records=[],
                error_message=redact_secrets(f"NHB RESIDEX parse failed: {exc}"),
            )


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

    def fetch(self, resource_id: Optional[str] = None, limit: int = 25, offset: int = 0) -> ConnectorResult:
        settings = get_settings()
        if not settings.DATA_GOV_IN_API_KEY:
            res = self.check_health()
            res.metadata = {**(res.metadata or {}), "outcome_status": "blocked_missing_credentials"}
            return res
        clean_rid = sanitize_untrusted_document((resource_id or "").strip(), max_len=64)
        if not clean_rid or not clean_rid.replace("-", "").isalnum():
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="configured_ready",
                error_message="Valid OGD resource_id is required before querying data.gov.in.",
                metadata={"outcome_status": "not_attempted"},
            )
        try:
            timeout_sec = float(getattr(settings, "REQUEST_TIMEOUT_SECONDS", 10) or 10)
            resp = self.http_get_with_retry(
                f"{self.base_url}{clean_rid}",
                params={
                    "api-key": settings.DATA_GOV_IN_API_KEY,
                    "format": "json",
                    "limit": min(max(1, limit), 500),
                    "offset": max(0, int(offset)),
                },
                timeout=timeout_sec,
            )
            payload = resp.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
                return ConnectorResult(
                    source_slug=self.slug,
                    connection_status="error",
                    error_message="Unexpected schema from data.gov.in OGD API (missing records array).",
                    metadata={"outcome_status": "schema_validation_failed"},
                )
            records = [r for r in payload["records"] if isinstance(r, dict)]
            pub_date = payload.get("updated_date") or payload.get("created_date")
            title = sanitize_untrusted_document(str(payload.get("title") or clean_rid), max_len=160)
            if not records:
                return ConnectorResult(
                    source_slug=self.slug,
                    connection_status="connected",
                    records=[],
                    error_message="OGD API returned zero records for requested resource/offset.",
                    metadata={"outcome_status": "no_relevant_records", "resource_id": clean_rid, "total": payload.get("total", 0)},
                )
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="connected",
                records=records,
                metadata={
                    "outcome_status": "success",
                    "total": payload.get("total", len(records)),
                    "resource_id": clean_rid,
                    "title": title,
                    "publication_date": pub_date,
                    "license_classification": "open_gov_ndsap",
                },
            )
        except Exception as exc:
            safe_err = redact_secrets(str(exc)).replace(settings.DATA_GOV_IN_API_KEY, "[REDACTED]")
            err_low = safe_err.lower()
            if "401" in err_low or "403" in err_low:
                out_stat = "blocked_access_restricted"
            elif "timed out" in err_low or "timeout" in err_low:
                out_stat = "source_unavailable"
            else:
                out_stat = "source_unavailable"
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="error",
                error_message=safe_err,
                metadata={"outcome_status": out_stat},
            )


class MOSPIConnector(BaseConnector):
    slug = "mospi"
    name = "MOSPI (Ministry of Statistics & Programme Implementation)"
    category = "official_macro_index"
    base_url = "https://www.mospi.gov.in/"
    auth_required = False

    @property
    def default_dir(self) -> Path:
        return _raw_subdir("mospi")
    license_notes = (
        "MOSPI CPI Housing, Urban Inflation, and GDP Construction GVA releases under Government Open Data terms. "
        "Stored strictly as economic/housing macro indicators (never as property prices or rents)."
    )

    def check_health(self, data_dir: Optional[Path] = None) -> ConnectorResult:
        folder = data_dir or self.default_dir
        files = _discover_workbooks(folder)
        settings = get_settings()
        if not files and not getattr(settings, "MOSPI_API_TOKEN", ""):
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="adapter_only",
                error_message=(
                    f"MOSPI eSankhyiki requires dataset export files or MOSPI_API_TOKEN; "
                    f"no CSV/XLSX/JSON files found in {folder.as_posix()}/."
                ),
                metadata={"integration_mode": "official_csv_adapter", "url": self.base_url, "watch_dir": str(folder), "env_var": "MOSPI_API_TOKEN"},
            )
        return ConnectorResult(
            source_slug=self.slug,
            connection_status="configured_ready",
            metadata={
                "integration_mode": "official_csv_adapter" if files else "official_rest_api",
                "file_count": len(files),
                "files": [f.name for f in files],
                "token_configured": bool(getattr(settings, "MOSPI_API_TOKEN", "")),
            },
        )

    def fetch_api(
        self,
        series: str = "Current_series_2012",
        year: Optional[str] = None,
        month: Optional[str] = None,
        limit: int = 50,
    ) -> ConnectorResult:
        """
        Separate authenticated REST path for MoSPI eSankhyiki (`https://api.mospi.gov.in/api/cpi/getCPIIndex`).
        Public CSV/Excel downloads remain independently supported via `fetch(data_dir=...)` without a token.
        """
        settings = get_settings()
        token = getattr(settings, "MOSPI_API_TOKEN", "")
        if not token:
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="auth_required",
                error_message="MOSPI_API_TOKEN is not configured for paginated eSankhyiki API queries.",
                metadata={"outcome_status": "blocked_missing_credentials", "env_var": "MOSPI_API_TOKEN"},
            )
        api_url = "https://api.mospi.gov.in/api/cpi/getCPIIndex"
        params: Dict[str, Any] = {"Series": series, "limit": min(max(1, limit), 500)}
        if year:
            params["Year"] = year
        if month:
            params["Month"] = month
        try:
            timeout_sec = float(getattr(settings, "REQUEST_TIMEOUT_SECONDS", 10) or 10)
            resp = self.http_get_with_retry(
                api_url,
                params=params,
                headers={"Authorization": f"Bearer {token}"},
                timeout=timeout_sec,
            )
            payload = resp.json()
            rows_raw = payload.get("data") if isinstance(payload, dict) else (payload if isinstance(payload, list) else None)
            if not isinstance(rows_raw, list):
                return ConnectorResult(
                    source_slug=self.slug,
                    connection_status="error",
                    error_message="Unexpected schema from MoSPI eSankhyiki CPI API (missing data array).",
                    metadata={"outcome_status": "schema_validation_failed"},
                )
            if not rows_raw:
                return ConnectorResult(
                    source_slug=self.slug,
                    connection_status="connected",
                    records=[],
                    error_message="MoSPI eSankhyiki CPI API returned zero rows.",
                    metadata={"outcome_status": "no_relevant_records"},
                )
            parsed = parse_mospi_cpi_rows(rows_raw, source_ref=f"mospi_api:{series}")
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="connected",
                records=parsed,
                metadata={"outcome_status": "success", "series": series, "row_count": len(parsed)},
            )
        except Exception as exc:
            safe_err = redact_secrets(str(exc)).replace(token, "[REDACTED]")
            err_low = safe_err.lower()
            out_stat = "blocked_access_restricted" if ("401" in err_low or "403" in err_low) else "source_unavailable"
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="error",
                error_message=safe_err,
                metadata={"outcome_status": out_stat},
            )

    def fetch(self, data_dir: Optional[Path] = None, is_fixture: bool = False) -> ConnectorResult:
        folder = data_dir or self.default_dir
        files = _discover_workbooks(folder)
        if not files:
            settings = get_settings()
            token = getattr(settings, "MOSPI_API_TOKEN", "")
            if not token:
                return ConnectorResult(
                    source_slug=self.slug,
                    connection_status="auth_required" if data_dir is None else "adapter_only",
                    error_message=(
                        f"MOSPI eSankhyiki requires MOSPI_API_TOKEN or local export files in {folder.as_posix()}/."
                    ),
                    metadata={"env_var": "MOSPI_API_TOKEN", "endpoint": "https://api.mospi.gov.in/api/getCPIIndex"},
                )
            return self.check_health(data_dir=folder)

        try:
            bundle = _read_bulk_directory(folder, "mospi", parse_mospi_cpi_rows, is_fixture=is_fixture)
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="connected",
                records=bundle["records"],
                metadata={
                    "files_parsed": [f.name for f in bundle["files"]],
                    "sha256": bundle["sha256"],
                    "file_checksums": bundle["file_checksums"],
                    "row_count": len(bundle["records"]),
                },
            )
        except Exception as exc:
            return ConnectorResult(
                source_slug=self.slug,
                connection_status="error",
                records=[],
                error_message=redact_secrets(f"MOSPI parse failed: {exc}"),
            )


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
        "Navi Mumbai": ["navi mumbai", "kharghar", "vashi", "panvel"],
        "Thane": ["thane", "ghodbunder"],
        "Mumbai": ["mumbai", "bandra", "andheri", "worli", "mmr"],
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
