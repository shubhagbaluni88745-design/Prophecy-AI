"""
Reusable, zero-dependency CSV and XLSX readers plus official workbook normalizers
for RBI DBIE HPI, NHB RESIDEX, and MoSPI CPI Housing bulk files.
"""

import csv
import hashlib
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from data_engine.pipeline.normalizer import normalize_period_date


def _try_parse_rbi_webi_sections(raw_rows: List[List[str]]) -> Optional[List[Dict[str, str]]]:
    """
    Parses multi-section RBI DBIE SAP BusinessObjects House Price Index exports
    (stacked `Base Year : YYYY-YY = 100` tables on a single sheet) into long dicts.
    Returns None if the worksheet is a normal single-header tabular sheet.
    """
    has_base_marker = any(
        any(cell.lower().startswith("base year :") for cell in row if cell)
        for row in raw_rows[:20]
    )
    if not has_base_marker:
        return None

    out: List[Dict[str, str]] = []
    current_base_label = "FY 2022-23 = 100"
    current_base_slug = "2022_23"
    current_cities: Dict[int, str] = {}
    quarter_re = re.compile(r"^Q[1-4]\s*[:.\- ]?\s*(?:FY\s*)?\d{2,4}", re.IGNORECASE)

    for row in raw_rows:
        non_empty = [(idx, cell.strip()) for idx, cell in enumerate(row) if cell and cell.strip()]
        if not non_empty:
            continue

        joined = " ".join(v for _, v in non_empty)
        m_base = re.search(r"Base Year\s*:\s*([0-9]{4}-[0-9]{2})\s*=\s*100", joined, re.IGNORECASE)
        if m_base:
            yr_span = m_base.group(1)
            current_base_label = f"FY {yr_span} = 100"
            current_base_slug = yr_span.replace("-", "_")
            current_cities = {}
            continue

        first_idx, first_val = non_empty[0]
        if first_val.lower().startswith("note:") or first_val.lower() == "house price index":
            continue

        # Detect city header row inside a base-year block (e.g., Ahmedabad, Bangalore, ..., All India)
        if not quarter_re.match(first_val) and len(non_empty) >= 2 and any(
            v.lower() in {"mumbai", "delhi", "all india", "ahmedabad"} for _, v in non_empty
        ):
            current_cities = {idx: val for idx, val in non_empty}
            continue

        if current_cities and quarter_re.match(first_val):
            q_raw = first_val
            for col_idx, city_name in current_cities.items():
                val_str = row[col_idx].strip() if col_idx < len(row) else ""
                if not val_str:
                    continue
                c_slug = re.sub(r"[^A-Z0-9]+", "_", city_name.upper()).strip("_")
                out.append(
                    {
                        "quarter": q_raw,
                        "city": city_name,
                        "index_value": val_str,
                        "base_period": current_base_label,
                        "index_series": f"RBI_HPI_{c_slug}_{current_base_slug}",
                    }
                )

    return out if out else None


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _col_ref_to_idx(ref: str) -> int:
    col = "".join(ch for ch in ref if ch.isalpha()).upper()
    idx = 0
    for ch in col:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return max(0, idx - 1)


def read_xlsx_rows(path: Path) -> List[Dict[str, str]]:
    """
    Lightweight stdlib XLSX reader (handles sharedStrings & inline strings)
    so CI/runtime environments without openpyxl can ingest official .xlsx releases.
    """
    ns = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path, "r") as zf:
        shared: List[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root.findall("main:si", ns):
                parts = [t.text or "" for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")]
                shared.append("".join(parts))

        sheet_names = sorted(n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
        if not sheet_names:
            return []
        sheet_root = ET.fromstring(zf.read(sheet_names[0]))
        raw_rows: List[List[str]] = []
        for row_el in sheet_root.findall(".//main:sheetData/main:row", ns):
            cells: Dict[int, str] = {}
            max_idx = -1
            for c_el in row_el.findall("main:c", ns):
                ref = c_el.attrib.get("r", "")
                col_idx = _col_ref_to_idx(ref) if ref else (max_idx + 1)
                max_idx = max(max_idx, col_idx)
                ctype = c_el.attrib.get("t", "")
                val = ""
                if ctype == "s":
                    v_el = c_el.find("main:v", ns)
                    if v_el is not None and v_el.text is not None:
                        s_idx = int(v_el.text)
                        val = shared[s_idx] if 0 <= s_idx < len(shared) else ""
                elif ctype == "inlineStr":
                    is_el = c_el.find("main:is", ns)
                    if is_el is not None:
                        val = "".join(t.text or "" for t in is_el.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"))
                else:
                    v_el = c_el.find("main:v", ns)
                    if v_el is not None and v_el.text is not None:
                        val = v_el.text
                cells[col_idx] = val.strip()
            if max_idx >= 0:
                raw_rows.append([cells.get(i, "") for i in range(max_idx + 1)])

    if len(raw_rows) < 2:
        return []
    rbi_sections = _try_parse_rbi_webi_sections(raw_rows)
    if rbi_sections is not None:
        return rbi_sections
    headers = [h.strip() for h in raw_rows[0]]
    out: List[Dict[str, str]] = []
    for row in raw_rows[1:]:
        if not any(cell.strip() for cell in row):
            continue
        out.append({headers[i]: (row[i] if i < len(row) else "") for i in range(len(headers)) if headers[i]})
    return out


def read_json_rows(path: Path) -> List[Dict[str, Any]]:
    """Reads official JSON datasets supporting list-of-dicts or `{records|data|rows: [...]}` wrappers."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, list):
        return [dict(r) for r in payload if isinstance(r, dict)]
    if isinstance(payload, dict):
        for key in ("records", "data", "rows", "items", "series"):
            if isinstance(payload.get(key), list):
                return [dict(r) for r in payload[key] if isinstance(r, dict)]
    raise ValueError(f"Unsupported JSON tabular structure in {path.name}")


def read_xml_rows(path: Path) -> List[Dict[str, str]]:
    """Reads simple flat XML row collections (`<root><row|record|item>...</row></root>`)."""
    tree = ET.parse(path)
    root = tree.getroot()
    rows: List[Dict[str, str]] = []
    for child in root:
        row: Dict[str, str] = {}
        for elem in child:
            tag = elem.tag.split("}")[-1].strip()
            row[tag] = (elem.text or "").strip()
        if row:
            rows.append(row)
    return rows


def read_tabular_file(path: Path) -> List[Dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            return [{(k or "").strip(): (v or "").strip() for k, v in row.items() if k} for row in reader]
    if suffix == ".xlsx":
        return read_xlsx_rows(path)
    if suffix == ".xls":
        raw_head = path.read_bytes()[:256].lstrip()
        if raw_head.startswith(b"<?xml") or raw_head.startswith(b"<Workbook"):
            return read_xml_rows(path)
        raise ValueError(
            "Legacy binary BIFF .xls files require xlrd or prior conversion to .xlsx/.csv cleanly before ingestion."
        )
    if suffix == ".json":
        return read_json_rows(path)
    if suffix == ".xml":
        return read_xml_rows(path)
    raise ValueError(f"Unsupported dataset file format: {path.suffix}")


def _lower_key_map(row: Dict[str, Any]) -> Dict[str, Any]:
    return {str(k).strip().lower(): v for k, v in row.items() if k is not None}


def _pick(lm: Dict[str, Any], *keys: str) -> Any:
    for k in keys:
        if k in lm and str(lm[k]).strip() != "":
            return lm[k]
    return None


def _safe_float(val: Any) -> Optional[float]:
    if val is None or str(val).strip() in {"", "-", "NA", "N/A", "..", "null"}:
        return None
    try:
        return float(str(val).replace(",", "").strip())
    except ValueError:
        return None


def parse_rbi_hpi_rows(
    raw_rows: List[Dict[str, Any]],
    source_ref: str,
    is_fixture: bool = False,
) -> List[Dict[str, Any]]:
    """
    Supports both normalized long-format CSV/XLSX and RBI DBIE wide tables
    where columns represent cities/All-India and rows are quarters.
    """
    parsed: List[Dict[str, Any]] = []
    if not raw_rows:
        return parsed

    sample_keys = {str(k).strip().lower() for k in raw_rows[0].keys()}
    is_long = bool({"index_value", "value", "hpi"} & sample_keys) and bool(
        {"city", "city_name", "centre", "index_series", "geography"} & sample_keys
    )

    for idx, row in enumerate(raw_rows, start=1):
        lm = _lower_key_map(row)
        raw_period = _pick(lm, "period_date", "quarter", "period", "date")
        pdate = normalize_period_date(raw_period)
        pub_date = normalize_period_date(_pick(lm, "publication_date", "release_date"))
        base_period = str(_pick(lm, "base_period", "base_year") or "FY 2022-23 = 100")

        if is_long:
            city_raw = _pick(lm, "city", "city_name", "centre", "geography")
            if not city_raw:
                series_hint = f"{_pick(lm, 'index_series') or ''} {_pick(lm, 'index_name') or ''}".lower()
                if "all_india" in series_hint or "all-india" in series_hint:
                    city_raw = "All-India"
            val = _safe_float(_pick(lm, "index_value", "value", "hpi"))
            yoy = _safe_float(_pick(lm, "yoy_change_pct", "yoy_pct", "yoy"))
            prop_cat = str(_pick(lm, "property_category", "segment") or "residential").strip().lower()
            idx_cat = (
                "official_commercial_index"
                if "commercial" in prop_cat or "commercial" in str(_pick(lm, "index_category") or "").lower()
                else "official_residential_index"
            )
            series = str(_pick(lm, "index_series") or f"RBI_HPI_{str(city_raw or 'UNKNOWN').upper().replace(' ', '_')}")
            parsed.append(
                {
                    "row_num": idx,
                    "raw_city": str(city_raw or ""),
                    "index_name": str(_pick(lm, "index_name") or f"RBI House Price Index — {city_raw}"),
                    "index_series": series,
                    "index_category": idx_cat,
                    "property_category": prop_cat,
                    "period_date": pdate,
                    "publication_date": pub_date,
                    "index_value": val,
                    "base_period": base_period,
                    "yoy_change_pct": yoy,
                    "source_reference": str(_pick(lm, "source_reference") or source_ref),
                    "is_fixture": is_fixture or str(_pick(lm, "is_fixture") or "").lower() in {"1", "true", "yes"},
                    "raw_payload": dict(row),
                }
            )
        else:
            # Wide RBI DBIE format: quarter column + city columns
            ignore_cols = {"period_date", "quarter", "period", "date", "base_period", "base_year", "publication_date", "release_date", "is_fixture"}
            for orig_k, orig_v in row.items():
                if orig_k.strip().lower() in ignore_cols:
                    continue
                val = _safe_float(orig_v)
                parsed.append(
                    {
                        "row_num": idx,
                        "raw_city": orig_k.strip(),
                        "index_name": f"RBI House Price Index — {orig_k.strip()}",
                        "index_series": f"RBI_HPI_{orig_k.strip().upper().replace(' ', '_').replace('-', '_')}",
                        "index_category": "official_residential_index",
                        "property_category": "residential",
                        "period_date": pdate,
                        "publication_date": pub_date,
                        "index_value": val,
                        "base_period": base_period,
                        "yoy_change_pct": None,
                        "source_reference": source_ref,
                        "is_fixture": is_fixture or str(_pick(lm, "is_fixture") or "").lower() in {"1", "true", "yes"},
                        "raw_payload": {"quarter": raw_period, "city": orig_k, "value": orig_v},
                    }
                )
    return parsed


def parse_nhb_residex_rows(
    raw_rows: List[Dict[str, Any]],
    source_ref: str,
    is_fixture: bool = False,
) -> List[Dict[str, Any]]:
    """
    Parses NHB RESIDEX HPI@Assessment and HPI@Market Prices records, preserving methodology,
    property bucket/category, and partial per-city date spans without interpolating gaps.
    """
    parsed: List[Dict[str, Any]] = []
    for idx, row in enumerate(raw_rows, start=1):
        lm = _lower_key_map(row)
        city_raw = _pick(lm, "city", "city_name", "urban_centre")
        pdate = normalize_period_date(_pick(lm, "period_date", "quarter", "period", "date"))
        pub_date = normalize_period_date(_pick(lm, "publication_date", "release_date"))
        methodology = str(_pick(lm, "methodology", "index_type") or "HPI@Assessment").strip()
        prop_cat = str(_pick(lm, "property_category", "carpet_bracket", "category") or "residential_under_construction_or_resale").strip()
        base_period = str(_pick(lm, "base_period", "base_year") or "FY 2017-18 = 100")
        unit = str(_pick(lm, "measurement_unit", "unit") or "index_points").strip()
        val = _safe_float(_pick(lm, "index_value", "value", "hpi", "price_per_sqft_inr"))
        yoy = _safe_float(_pick(lm, "yoy_change_pct", "yoy_pct", "yoy"))

        meth_slug = "ASSESSMENT" if "assess" in methodology.lower() else ("MARKET" if "market" in methodology.lower() else "HPI")
        city_slug = str(city_raw or "UNKNOWN").upper().replace(" ", "_").replace("-", "_")

        parsed.append(
            {
                "row_num": idx,
                "raw_city": str(city_raw or ""),
                "index_name": f"NHB RESIDEX ({methodology}) — {city_raw}",
                "index_series": str(_pick(lm, "index_series") or f"NHB_RESIDEX_{meth_slug}_{city_slug}"),
                "index_category": "official_residential_index",
                "property_category": prop_cat,
                "methodology": methodology,
                "period_date": pdate,
                "publication_date": pub_date,
                "index_value": val,
                "base_period": base_period,
                "measurement_unit": unit,
                "currency": "INR" if "inr" in unit.lower() or "sqft" in unit.lower() else None,
                "yoy_change_pct": yoy,
                "source_reference": str(_pick(lm, "source_reference") or source_ref),
                "is_fixture": is_fixture or str(_pick(lm, "is_fixture") or "").lower() in {"1", "true", "yes"},
                "raw_payload": dict(row),
            }
        )
    return parsed


def parse_mospi_cpi_rows(
    raw_rows: List[Dict[str, Any]],
    source_ref: str,
    is_fixture: bool = False,
) -> List[Dict[str, Any]]:
    """
    Parses MoSPI CPI Housing observations into EconomicIndicator format ONLY.
    Never converts CPI index values into INR property prices or rents.
    """
    parsed: List[Dict[str, Any]] = []
    for idx, row in enumerate(raw_rows, start=1):
        lm = _lower_key_map(row)
        geo = str(_pick(lm, "geography", "state", "region") or "All India").strip()
        sector = str(_pick(lm, "sector") or "").strip().lower()
        pdate = normalize_period_date(_pick(lm, "period_date", "period", "date"))
        if pdate is None:
            raw_month = _pick(lm, "month")
            pdate = normalize_period_date(raw_month)
        if pdate is None and lm.get("year") is not None:
            yr_val = str(lm.get("year")).strip()
            mcode = _pick(lm, "month_code")
            mname = _pick(lm, "month")
            if mcode is not None and str(mcode).strip().isdigit():
                pdate = normalize_period_date(f"{yr_val}-{int(str(mcode).strip()):02d}")
            elif mname:
                pdate = normalize_period_date(f"{str(mname).strip()}-{yr_val}")
        pub_date = normalize_period_date(_pick(lm, "publication_date", "release_date"))
        val = _safe_float(_pick(lm, "value", "index_value", "cpi_housing", "index"))
        geo_slug = geo.upper().replace(" ", "_").replace("-", "_").replace("&", "AND")
        sec_part = f"_{sector.upper()}" if sector in {"urban", "rural", "combined"} else ""
        base_yr = str(_pick(lm, "baseyear", "base_year") or "2012").strip()
        base_part = f"_{base_yr}" if base_yr and base_yr != "2012" else ""
        code = str(_pick(lm, "indicator_code") or f"MOSPI_CPI_HOUSING{base_part}{sec_part}_{geo_slug}")
        sec_label = f" [{sector.title()}]" if sector else ""
        name = str(_pick(lm, "indicator_name") or f"MoSPI CPI Housing{sec_label} — {geo}")
        unit = str(_pick(lm, "unit") or f"index_{base_yr}_100").strip()
        parsed.append(
            {
                "row_num": idx,
                "indicator_code": code,
                "indicator_name": name,
                "geography": geo,
                "sector": sector or "unspecified",
                "period_date": pdate,
                "publication_date": pub_date,
                "value": val,
                "unit": unit,
                "source_reference": str(_pick(lm, "source_reference") or source_ref),
                "is_fixture": is_fixture or str(_pick(lm, "is_fixture") or "").lower() in {"1", "true", "yes"},
                "raw_payload": dict(row),
            }
        )
    return parsed
