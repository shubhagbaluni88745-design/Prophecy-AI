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
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from data_engine.pipeline.normalizer import (
    convert_area_to_sqft,
    normalize_indian_currency_to_inr,
    normalize_period_date,
    normalize_property_type,
)

MAX_IMPORT_FILE_BYTES = 10 * 1024 * 1024
MAX_IMPORT_ROWS = 25_000
MAX_XLSX_ZIP_ENTRIES = 256
MAX_XLSX_UNCOMPRESSED_BYTES = 25 * 1024 * 1024
MAX_XLSX_ZIP_RATIO = 50.0

ALLOWED_UPLOAD_EXTENSIONS = {".csv", ".json", ".xlsx"}
ALLOWED_UPLOAD_MIMES = {
    "text/csv",
    "application/csv",
    "text/plain",
    "application/vnd.ms-excel",
    "application/json",
    "text/json",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/octet-stream",
}

_XXE_DECL_RE = re.compile(rb"<!(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)
_MACRO_PART_RE = re.compile(r"(?:vbaproject\.bin|vbadata\.xml|activex|xl/embeddings/)", re.IGNORECASE)
_FORMULA_PREFIX_RE = re.compile(r"^(?:[=@\t\r]|(?:\+|-)(?!$|\d+(?:\.\d+)?%?$|-+$))")
_FORMULA_EXEC_RE = re.compile(r"(?:^|\s)[=+\-@](?:cmd|system|powershell|mshta|wscript|cscript|hyperlink|dde|importxml|webservice)\b", re.IGNORECASE)


def _safe_xml_frombytes(raw_bytes: bytes, source_label: str = "xml") -> ET.Element:
    if _XXE_DECL_RE.search(raw_bytes[:65536]):
        raise ValueError(f"Security guardrail: unsafe XML DOCTYPE/ENTITY declaration rejected in {source_label}.")
    return ET.fromstring(raw_bytes)


def _assert_safe_cell_text(val: Any, context: str = "cell") -> None:
    if not isinstance(val, str):
        return
    s = val.strip()
    if not s:
        return
    if val[0] in {"\t", "\r"} or _FORMULA_PREFIX_RE.match(s) or _FORMULA_EXEC_RE.search(s):
        raise ValueError(
            f"Security guardrail: potential spreadsheet formula/DDE injection blocked in {context}."
        )


def _validate_rows_safety(rows: List[Dict[str, Any]], source_name: str) -> List[Dict[str, Any]]:
    if len(rows) > MAX_IMPORT_ROWS:
        raise ValueError(f"File '{source_name}' exceeds maximum row limit ({len(rows)} > {MAX_IMPORT_ROWS}).")
    for r_idx, row in enumerate(rows, start=1):
        for k, v in row.items():
            _assert_safe_cell_text(k, f"{source_name} header")
            if isinstance(v, str):
                _assert_safe_cell_text(v, f"{source_name} row {r_idx} col '{k}'")
    return rows


def validate_safe_tabular_bytes(
    filename: str,
    content_bytes: bytes,
    mime_type: Optional[str] = None,
) -> Tuple[str, str]:
    """
    Validates upload filename, byte cap, optional MIME type, and file magic bytes BEFORE staging to disk.
    Returns (safe_basename, lowercase_suffix).
    """
    if not filename or "\x00" in filename:
        raise ValueError("Invalid uploaded filename.")
    if not content_bytes:
        raise ValueError("Uploaded file is empty.")
    if len(content_bytes) > MAX_IMPORT_FILE_BYTES:
        raise ValueError(f"Uploaded file exceeds {MAX_IMPORT_FILE_BYTES // (1024 * 1024)} MB safety limit.")

    base_name = Path(filename).name
    safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", base_name).strip("_")
    suffix = Path(safe_name).suffix.lower()
    if suffix not in ALLOWED_UPLOAD_EXTENSIONS or not Path(safe_name).stem:
        raise ValueError(f"Unsupported upload format '{suffix}'. Allowed: .csv, .json, .xlsx")

    if mime_type:
        norm_mime = mime_type.split(";")[0].strip().lower()
        if norm_mime and norm_mime not in ALLOWED_UPLOAD_MIMES:
            raise ValueError(f"Unsupported uploaded MIME type '{norm_mime}'.")
        if suffix == ".json" and norm_mime in {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}:
            raise ValueError("MIME type mismatch for .json upload.")
        if suffix == ".xlsx" and norm_mime in {"text/csv", "application/json", "text/json"}:
            raise ValueError("MIME type mismatch for .xlsx upload.")

    if suffix == ".xlsx":
        if not content_bytes.startswith((b"PK\x03\x04", b"PK\x05\x06")):
            raise ValueError("Invalid .xlsx file signature (expected OOXML ZIP magic header).")
    else:
        if b"\x00" in content_bytes or content_bytes.startswith((b"PK\x03\x04", b"MZ", b"\x7fELF", b"%PDF-")):
            raise ValueError(f"Binary or mismatched file signature rejected for '{suffix}' upload.")
        try:
            text_val = content_bytes.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError(f"Uploaded '{suffix}' file must be valid UTF-8 text: {exc}")
        if suffix == ".json":
            try:
                parsed = json.loads(text_val)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON payload: {exc}")
            if not isinstance(parsed, (list, dict)):
                raise ValueError("JSON upload must be a list of objects or a dictionary wrapper.")

    return safe_name, suffix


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
    Lightweight, hardened stdlib XLSX reader (handles sharedStrings & inline strings)
    enforcing ZIP-bomb limits, macro/XXE rejection, formula-cell rejection, and row caps.
    """
    file_sz = path.stat().st_size
    if file_sz > MAX_IMPORT_FILE_BYTES:
        raise ValueError(f"XLSX file exceeds {MAX_IMPORT_FILE_BYTES // (1024 * 1024)} MB safety limit.")
    head = path.read_bytes()[:8]
    if not head.startswith((b"PK\x03\x04", b"PK\x05\x06")):
        raise ValueError(f"Invalid .xlsx file signature in {path.name}.")

    ns = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path, "r") as zf:
        infos = zf.infolist()
        if len(infos) > MAX_XLSX_ZIP_ENTRIES:
            raise ValueError(f"Unsafe XLSX archive: too many ZIP entries ({len(infos)} > {MAX_XLSX_ZIP_ENTRIES}).")
        total_uncompressed = sum(max(0, info.file_size) for info in infos)
        if total_uncompressed > MAX_XLSX_UNCOMPRESSED_BYTES:
            raise ValueError(
                f"Unsafe XLSX archive: uncompressed payload exceeds {MAX_XLSX_UNCOMPRESSED_BYTES // (1024 * 1024)} MB limit (ZIP bomb guard)."
            )
        if file_sz > 0 and (total_uncompressed / max(1, file_sz)) > MAX_XLSX_ZIP_RATIO and total_uncompressed > 2 * 1024 * 1024:
            raise ValueError("Unsafe XLSX archive compression ratio rejected (ZIP bomb guard).")
        for info in infos:
            if _MACRO_PART_RE.search(info.filename):
                raise ValueError(f"Security guardrail: macro-enabled or embedded binary XLSX part '{info.filename}' is blocked.")

        shared: List[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = _safe_xml_frombytes(zf.read("xl/sharedStrings.xml"), "xl/sharedStrings.xml")
            for si in root.findall("main:si", ns):
                parts = [t.text or "" for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")]
                shared.append("".join(parts))

        sheet_names = sorted(n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
        if not sheet_names:
            return []
        sheet_root = _safe_xml_frombytes(zf.read(sheet_names[0]), sheet_names[0])
        raw_rows: List[List[str]] = []
        for row_el in sheet_root.findall(".//main:sheetData/main:row", ns):
            if len(raw_rows) > MAX_IMPORT_ROWS + 25:
                raise ValueError(f"XLSX worksheet '{path.name}' exceeds maximum row limit ({MAX_IMPORT_ROWS}).")
            cells: Dict[int, str] = {}
            max_idx = -1
            for c_el in row_el.findall("main:c", ns):
                if c_el.find("main:f", ns) is not None:
                    raise ValueError("Security guardrail: XLSX formula cells (<f>) are blocked; export static values only.")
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
        return _validate_rows_safety(rbi_sections, path.name)
    headers = [h.strip() for h in raw_rows[0]]
    out: List[Dict[str, str]] = []
    for row in raw_rows[1:]:
        if not any(cell.strip() for cell in row):
            continue
        out.append({headers[i]: (row[i] if i < len(row) else "") for i in range(len(headers)) if headers[i]})
    return _validate_rows_safety(out, path.name)


def read_json_rows(path: Path) -> List[Dict[str, Any]]:
    """Reads official JSON datasets supporting list-of-dicts or `{records|data|rows: [...]}` wrappers."""
    if path.stat().st_size > MAX_IMPORT_FILE_BYTES:
        raise ValueError(f"JSON file '{path.name}' exceeds {MAX_IMPORT_FILE_BYTES // (1024 * 1024)} MB safety limit.")
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    rows: Optional[List[Dict[str, Any]]] = None
    if isinstance(payload, list):
        rows = [dict(r) for r in payload if isinstance(r, dict)]
    elif isinstance(payload, dict):
        for key in ("records", "data", "rows", "items", "series"):
            if isinstance(payload.get(key), list):
                rows = [dict(r) for r in payload[key] if isinstance(r, dict)]
                break
    if rows is None:
        raise ValueError(f"Unsupported JSON tabular structure in {path.name}")
    return _validate_rows_safety(rows, path.name)


def read_xml_rows(path: Path) -> List[Dict[str, str]]:
    """Reads simple flat XML row collections (`<root><row|record|item>...</row></root>`) with XXE protection."""
    raw = path.read_bytes()
    if len(raw) > MAX_IMPORT_FILE_BYTES:
        raise ValueError(f"XML file '{path.name}' exceeds {MAX_IMPORT_FILE_BYTES // (1024 * 1024)} MB safety limit.")
    root = _safe_xml_frombytes(raw, path.name)
    rows: List[Dict[str, str]] = []
    for child in root:
        row: Dict[str, str] = {}
        for elem in child:
            tag = elem.tag.split("}")[-1].strip()
            row[tag] = (elem.text or "").strip()
        if row:
            rows.append(row)
    return _validate_rows_safety(rows, path.name)


def read_tabular_file(path: Path) -> List[Dict[str, Any]]:
    if path.stat().st_size > MAX_IMPORT_FILE_BYTES:
        raise ValueError(f"File '{path.name}' exceeds {MAX_IMPORT_FILE_BYTES // (1024 * 1024)} MB safety limit.")
    suffix = path.suffix.lower()
    if suffix == ".csv":
        raw_head = path.read_bytes()[:4096]
        if b"\x00" in raw_head or raw_head.startswith((b"PK\x03\x04", b"MZ", b"\x7fELF", b"%PDF-")):
            raise ValueError(f"Binary or mismatched file content rejected for CSV '{path.name}'.")
        rows: List[Dict[str, Any]] = []
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            for idx, row in enumerate(reader, start=1):
                if idx > MAX_IMPORT_ROWS:
                    raise ValueError(f"CSV '{path.name}' exceeds maximum row limit ({MAX_IMPORT_ROWS}).")
                rows.append({(k or "").strip(): (v or "").strip() for k, v in row.items() if k})
        return _validate_rows_safety(rows, path.name)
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


def _parse_bool_flag(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val or "").strip().lower() in {"1", "true", "yes"}


def _row_provenance_fields(
    lm: Dict[str, Any],
    source_ref: str,
    is_fixture: bool,
    default_origin: str,
    default_license: str = "authorized_import",
) -> Dict[str, Any]:
    raw_origin = str(_pick(lm, "data_origin") or default_origin).strip()
    raw_ver = str(_pick(lm, "verification_status") or ("fixture_only" if is_fixture else "verified_licensed")).strip()
    raw_lic = str(_pick(lm, "license_classification", "license_status") or ("fixture_test" if is_fixture else default_license)).strip()
    if "source_reference" in lm:
        resolved_src_ref = str(lm.get("source_reference") or "").strip()
    else:
        resolved_src_ref = str(source_ref).strip()
    return {
        "source_reference": resolved_src_ref,
        "data_origin": raw_origin,
        "verification_status": raw_ver,
        "license_classification": raw_lic,
        "is_synthetic": _parse_bool_flag(_pick(lm, "is_synthetic")),
        "is_fixture": is_fixture or _parse_bool_flag(_pick(lm, "is_fixture")),
    }


def _row_hash(payload: Dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def parse_property_listing_rows(
    raw_rows: List[Dict[str, Any]],
    source_ref: str,
    is_fixture: bool = False,
) -> List[Dict[str, Any]]:
    """Normalizes authorized CSV/JSON/XLSX property asking listing rows into PropertyListing candidates."""
    parsed: List[Dict[str, Any]] = []
    for idx, row in enumerate(raw_rows, start=1):
        lm = _lower_key_map(row)
        area_unit = str(_pick(lm, "area_unit", "measurement_unit", "unit") or "sqft")
        built_up_raw = _safe_float(_pick(lm, "built_up_area_sqft", "built_up_area", "super_area", "area_sqft", "area"))
        built_up = convert_area_to_sqft(built_up_raw, area_unit) if built_up_raw is not None else None
        carpet_raw = _safe_float(_pick(lm, "carpet_area_sqft", "carpet_area"))
        carpet = convert_area_to_sqft(carpet_raw, area_unit) if carpet_raw is not None else None

        raw_price = _pick(lm, "asking_price_inr", "asking_price", "price_inr", "price")
        price_inr = normalize_indian_currency_to_inr(raw_price) if raw_price is not None else None
        if price_inr is None:
            price_inr = _safe_float(raw_price)
        ppsf = _safe_float(_pick(lm, "price_per_sqft_inr", "price_per_sqft", "psf"))
        if ppsf is None and price_inr and built_up and built_up > 0:
            ppsf = round(price_inr / built_up, 2)

        ev_date = normalize_period_date(_pick(lm, "event_timestamp", "observation_date", "listing_date", "period_date", "date"))
        ev_ts = datetime(ev_date.year, ev_date.month, ev_date.day, tzinfo=timezone.utc) if ev_date else None
        pub_date = normalize_period_date(_pick(lm, "publication_timestamp", "publication_date"))
        pub_ts = datetime(pub_date.year, pub_date.month, pub_date.day, tzinfo=timezone.utc) if pub_date else None

        prop_type = normalize_property_type(str(_pick(lm, "property_type", "property_category") or "apartment"))
        prov = _row_provenance_fields(lm, source_ref, is_fixture, default_origin="licensed_partner_feed")
        city_str = str(_pick(lm, "city", "city_name") or "").strip()
        loc_str = str(_pick(lm, "locality", "locality_name", "micro_market") or "").strip()
        src_rec_id = _pick(lm, "source_record_id", "listing_id", "external_id", "id")

        bed_f = _safe_float(_pick(lm, "bedrooms", "bhk"))
        bath_f = _safe_float(_pick(lm, "bathrooms"))
        floor_f = _safe_float(_pick(lm, "floor_number", "floor"))
        total_fl_f = _safe_float(_pick(lm, "total_floors"))
        age_f = _safe_float(_pick(lm, "property_age_years", "age_years"))

        rec: Dict[str, Any] = {
            "row_num": idx,
            "raw_city": city_str,
            "raw_locality": loc_str,
            "district_name": str(_pick(lm, "district", "district_name") or "").strip() or None,
            "source_record_id": str(src_rec_id).strip() if src_rec_id is not None else None,
            "property_segment": str(_pick(lm, "property_segment", "segment") or "residential").strip().lower(),
            "property_type": prop_type,
            "title": str(_pick(lm, "title", "project_name") or f"{prop_type.title()} Listing in {loc_str or city_str}")[:240],
            "asking_price_inr": price_inr,
            "built_up_area_sqft": built_up,
            "carpet_area_sqft": carpet,
            "price_per_sqft_inr": ppsf,
            "bedrooms": int(bed_f) if bed_f is not None else None,
            "bathrooms": int(bath_f) if bath_f is not None else (int(bed_f) if bed_f is not None else 2),
            "property_age_years": float(age_f) if age_f is not None else 0.0,
            "floor_number": int(floor_f) if floor_f is not None else 1,
            "total_floors": int(total_fl_f) if total_fl_f is not None else 4,
            "condition": str(_pick(lm, "condition") or "good").strip().lower(),
            "event_timestamp": ev_ts,
            "period_date": ev_date,
            "publication_timestamp": pub_ts,
            "raw_payload": dict(row),
            **prov,
        }
        rec["record_hash"] = _row_hash(
            {
                "kind": "property_listing",
                "city": city_str.lower(),
                "locality": loc_str.lower(),
                "property_type": prop_type,
                "asking_price_inr": price_inr,
                "built_up_area_sqft": built_up,
                "bedrooms": rec["bedrooms"],
                "event_date": str(ev_date),
                "source_record_id": rec["source_record_id"],
            }
        )
        parsed.append(rec)
    return parsed


def parse_transaction_rows(
    raw_rows: List[Dict[str, Any]],
    source_ref: str,
    is_fixture: bool = False,
) -> List[Dict[str, Any]]:
    """Normalizes authorized CSV/JSON/XLSX registered sale deed rows into Transaction candidates."""
    parsed: List[Dict[str, Any]] = []
    for idx, row in enumerate(raw_rows, start=1):
        lm = _lower_key_map(row)
        area_unit = str(_pick(lm, "area_unit", "measurement_unit", "unit") or "sqft")
        built_up_raw = _safe_float(_pick(lm, "built_up_area_sqft", "built_up_area", "area_sqft", "area"))
        built_up = convert_area_to_sqft(built_up_raw, area_unit) if built_up_raw is not None else None
        carpet_raw = _safe_float(_pick(lm, "carpet_area_sqft", "carpet_area"))
        carpet = convert_area_to_sqft(carpet_raw, area_unit) if carpet_raw is not None else None

        raw_price = _pick(lm, "registered_price_inr", "consideration_inr", "sale_price_inr", "price_inr", "price")
        price_inr = normalize_indian_currency_to_inr(raw_price) if raw_price is not None else None
        if price_inr is None:
            price_inr = _safe_float(raw_price)
        ppsf = _safe_float(_pick(lm, "price_per_sqft_inr", "price_per_sqft", "psf"))
        if ppsf is None and price_inr and built_up and built_up > 0:
            ppsf = round(price_inr / built_up, 2)

        reg_date = normalize_period_date(_pick(lm, "registration_date", "deed_date", "observation_date", "period_date", "date"))
        pub_date = normalize_period_date(_pick(lm, "publication_date", "release_date"))
        prop_type = normalize_property_type(str(_pick(lm, "property_type", "property_category") or "apartment"))
        prov = _row_provenance_fields(lm, source_ref, is_fixture, default_origin="official_registration_extract")
        city_str = str(_pick(lm, "city", "city_name") or "").strip()
        loc_str = str(_pick(lm, "locality", "locality_name", "village", "sub_registrar_zone") or "").strip()
        src_rec_id = _pick(lm, "source_record_id", "deed_number", "document_no", "transaction_id", "id")

        rec: Dict[str, Any] = {
            "row_num": idx,
            "raw_city": city_str,
            "raw_locality": loc_str,
            "district_name": str(_pick(lm, "district", "district_name") or "").strip() or None,
            "source_record_id": str(src_rec_id).strip() if src_rec_id is not None else None,
            "property_segment": str(_pick(lm, "property_segment", "segment") or "residential").strip().lower(),
            "property_type": prop_type,
            "registered_price_inr": price_inr,
            "built_up_area_sqft": built_up,
            "carpet_area_sqft": carpet,
            "price_per_sqft_inr": ppsf,
            "registration_date": reg_date,
            "period_date": reg_date,
            "publication_date": pub_date,
            "raw_payload": dict(row),
            **prov,
        }
        rec["record_hash"] = _row_hash(
            {
                "kind": "transaction",
                "city": city_str.lower(),
                "locality": loc_str.lower(),
                "property_type": prop_type,
                "registered_price_inr": price_inr,
                "built_up_area_sqft": built_up,
                "registration_date": str(reg_date),
                "source_record_id": rec["source_record_id"],
            }
        )
        parsed.append(rec)
    return parsed


def parse_market_observation_rows(
    raw_rows: List[Dict[str, Any]],
    source_ref: str,
    is_fixture: bool = False,
) -> List[Dict[str, Any]]:
    """Normalizes authorized CSV/JSON/XLSX locality-period observation rows into MarketObservation candidates."""
    parsed: List[Dict[str, Any]] = []
    for idx, row in enumerate(raw_rows, start=1):
        lm = _lower_key_map(row)
        pdate = normalize_period_date(_pick(lm, "period_date", "observation_date", "month", "date"))
        pub_date = normalize_period_date(_pick(lm, "publication_date", "release_date"))
        obs_type = str(_pick(lm, "observation_type") or "asking_price").strip().lower()
        prop_cat = normalize_property_type(str(_pick(lm, "property_category", "property_type") or "apartment"))
        prov = _row_provenance_fields(lm, source_ref, is_fixture, default_origin="licensed_partner_feed")
        city_str = str(_pick(lm, "city", "city_name") or "").strip()
        loc_str = str(_pick(lm, "locality", "locality_name") or "").strip()
        src_rec_id = _pick(lm, "source_record_id", "observation_id", "id")

        parsed.append(
            {
                "row_num": idx,
                "raw_city": city_str,
                "raw_locality": loc_str,
                "district_name": str(_pick(lm, "district", "district_name") or "").strip() or None,
                "source_record_id": str(src_rec_id).strip() if src_rec_id is not None else None,
                "property_segment": str(_pick(lm, "property_segment", "segment") or "residential").strip().lower(),
                "property_category": prop_cat,
                "observation_type": obs_type,
                "period_date": pdate,
                "publication_date": pub_date,
                "median_price_sqft_inr": _safe_float(_pick(lm, "median_price_sqft_inr", "median_psf", "price_per_sqft_inr")),
                "p25_price_sqft_inr": _safe_float(_pick(lm, "p25_price_sqft_inr", "p25_psf")),
                "p75_price_sqft_inr": _safe_float(_pick(lm, "p75_price_sqft_inr", "p75_psf")),
                "listing_count": int(_safe_float(_pick(lm, "listing_count")) or 0),
                "transaction_count": int(_safe_float(_pick(lm, "transaction_count")) or 0),
                "yoy_change_pct": _safe_float(_pick(lm, "yoy_change_pct")),
                "qoq_change_pct": _safe_float(_pick(lm, "qoq_change_pct")),
                "raw_payload": dict(row),
                **prov,
            }
        )
    return parsed


def parse_rental_observation_rows(
    raw_rows: List[Dict[str, Any]],
    source_ref: str,
    is_fixture: bool = False,
) -> List[Dict[str, Any]]:
    """Normalizes authorized CSV/JSON/XLSX residential/commercial rent rows into RentalObservation candidates."""
    parsed: List[Dict[str, Any]] = []
    for idx, row in enumerate(raw_rows, start=1):
        lm = _lower_key_map(row)
        pdate = normalize_period_date(_pick(lm, "period_date", "observation_date", "month", "date"))
        pub_date = normalize_period_date(_pick(lm, "publication_date", "release_date"))
        obs_type = str(_pick(lm, "observation_type") or "rental_asking").strip().lower()
        prop_cat = normalize_property_type(str(_pick(lm, "property_category", "property_type") or "apartment"))
        prov = _row_provenance_fields(lm, source_ref, is_fixture, default_origin="licensed_partner_feed")
        city_str = str(_pick(lm, "city", "city_name") or "").strip()
        loc_str = str(_pick(lm, "locality", "locality_name") or "").strip()
        src_rec_id = _pick(lm, "source_record_id", "rental_id", "id")

        raw_rent = _pick(lm, "monthly_rent_inr", "monthly_rent", "rent_inr")
        monthly_rent = normalize_indian_currency_to_inr(raw_rent) if raw_rent is not None else None
        if monthly_rent is None:
            monthly_rent = _safe_float(raw_rent)

        parsed.append(
            {
                "row_num": idx,
                "raw_city": city_str,
                "raw_locality": loc_str,
                "district_name": str(_pick(lm, "district", "district_name") or "").strip() or None,
                "source_record_id": str(src_rec_id).strip() if src_rec_id is not None else None,
                "property_segment": str(_pick(lm, "property_segment", "segment") or "residential").strip().lower(),
                "property_category": prop_cat,
                "observation_type": obs_type,
                "period_date": pdate,
                "publication_date": pub_date,
                "monthly_rent_inr": monthly_rent,
                "rent_per_sqft_inr": _safe_float(_pick(lm, "rent_per_sqft_inr", "rent_psf", "rent_per_sqft")),
                "sample_count": int(_safe_float(_pick(lm, "sample_count")) or 1),
                "raw_payload": dict(row),
                **prov,
            }
        )
    return parsed
