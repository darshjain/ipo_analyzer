#!/usr/bin/env python3

import re
import time
import random
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple


def mk_session(timeout: int, ua: str, proxies: Optional[dict]) -> requests.Session:
    """Create a robust HTTP session with retry logic"""
    s = requests.Session()
    r = requests.adapters.Retry(
        total=5,
        connect=5,
        read=5,
        backoff_factor=0.6,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "HEAD"],
    )
    a = requests.adapters.HTTPAdapter(max_retries=r, pool_connections=64, pool_maxsize=64)
    s.mount("https://", a)
    s.mount("http://", a)
    s.headers.update(
        {
            "User-Agent": ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
            "Connection": "keep-alive",
            "Referer": "https://www.google.com/",
        }
    )
    s.timeout = timeout
    if proxies:
        s.proxies.update(proxies)
    return s


def safe_get(S: requests.Session, url: str, params: dict = None, max_retries: int = 3) -> Optional[str]:
    """Safely get URL content with error handling and retries"""
    for attempt in range(max_retries):
        try:
            time.sleep(random.uniform(0.15, 0.35))
            r = S.get(
                url, params=params, timeout=S.timeout if hasattr(S, "timeout") else 20
            )
            if r.status_code == 200 and (r.text or "").strip():
                return r.text
            elif r.status_code == 429:  # Rate limited
                time.sleep(random.uniform(1, 3))
                continue
            elif r.status_code >= 500:  # Server error
                time.sleep(random.uniform(0.5, 2))
                continue
        except requests.exceptions.Timeout:
            time.sleep(random.uniform(1, 2))
            continue
        except requests.exceptions.ConnectionError:
            time.sleep(random.uniform(2, 5))
            continue
        except Exception as e:
            if attempt == max_retries - 1:
                print(f"Failed to fetch {url} after {max_retries} attempts: {e}")
            continue
    return None


def month_window(
    now: datetime, lookback: int, forward: int
) -> Tuple[datetime, datetime]:
    """Calculate date window for IPO filtering"""
    st = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    for _ in range(max(0, lookback)):
        st = (st - timedelta(days=1)).replace(day=1)
    en = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    for _ in range(max(0, forward)):
        y, m = en.year, en.month
        m = 1 if m == 12 else m + 1
        y = y + 1 if m == 1 else y
        en = en.replace(year=y, month=m)
    en = en - timedelta(seconds=1)
    return st, en


def parse_date(text: str) -> Optional[datetime]:
    """Parse various date formats"""
    if not text:
        return None
    t = re.sub(r"[^A-Za-z0-9 ,/\-\|]", " ", str(text)).strip()
    fmts = [
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%d %b %Y",
        "%d %B %Y",
        "%Y-%m-%d",
        "%d-%b-%Y",
        "%d-%B-%Y",
        "%b %d, %Y",
        "%B %d, %Y",
    ]
    for f in fmts:
        try:
            return datetime.strptime(t, f)
        except Exception:
            pass
    m = re.search(r"(\d{1,2})\s*(?:-|/|\s)\s*([A-Za-z]{3,9})\s*(?:-|/|\s)\s*(\d{4})", t)
    if m:
        for f in ("%d %B %Y", "%d %b %Y"):
            try:
                return datetime.strptime(f"{m.group(1)} {m.group(2)} {m.group(3)}", f)
            except Exception:
                pass
    m2 = re.search(r"(\d{4})\D(\d{1,2})\D(\d{1,2})", t)
    if m2:
        try:
            return datetime(int(m2.group(1)), int(m2.group(2)), int(m2.group(3)))
        except Exception:
            return None
    return None


def to_float(x: Any) -> Optional[float]:
    """Convert string to float with currency symbol handling"""
    if x is None:
        return None
    s = str(x)
    s = (
        s.replace("₹", "")
        .replace("Rs", "")
        .replace("INR", "")
        .replace(",", "")
        .replace("—", "")
        .replace("--", "")
        .strip()
    )
    s = re.sub(r"[^\d\.\-\+eE ]", "", s)
    s = re.sub(r"\s+", "", s)
    if not s:
        return None
    try:
        return float(s)
    except Exception:
        try:
            return float(s.split()[0])
        except Exception:
            return None


def to_float_unit(x: Any) -> Optional[float]:
    """Convert string to float with unit handling (crore, lakh, etc.)"""
    if x is None:
        return None
    s = str(x).strip()
    mult = 1.0
    if re.search(r"\bcrore?\b|\bcr\b", s, flags=re.I):
        mult = 1.0
    elif re.search(r"\blakh?\b|\blac\b", s, flags=re.I):
        mult = 0.01
    elif re.search(r"\bmn\b|\bmillion\b", s, flags=re.I):
        mult = 0.1
    elif re.search(r"\bbn\b|\bbillion\b", s, flags=re.I):
        mult = 100.0
    v = to_float(s)
    return None if v is None else v * mult


def parse_table_rows(table) -> List[List[str]]:
    """Parse HTML table rows into list of lists"""
    rows = []
    for tr in table.find_all("tr"):
        cells = [
            c.get_text(strip=True, separator=" ") for c in tr.find_all(["td", "th"])
        ]
        if cells and any(cells):
            rows.append(cells)
    return rows


def detect_upcoming_rows(rows: List[List[str]]) -> Optional[Dict[str, int]]:
    """Detect column indices for IPO data in table rows"""
    if not rows:
        return None
    hdr = [h.lower() for h in rows[0]]
    idx = {
        "name": None,
        "open": None,
        "close": None,
        "price": None,
        "lot": None,
        "issue": None,
    }
    for i, h in enumerate(hdr):
        if idx["name"] is None and re.search(r"\b(ipo|company|issuer|name)\b", h):
            idx["name"] = i
        if idx["open"] is None and re.search(
            r"\b(open|opening|bidding start|offer opens|opens|date)\b", h
        ):
            idx["open"] = i
        if idx["close"] is None and re.search(
            r"\b(close|closing|bidding end|offer closes|closes|last date|date)\b", h
        ):
            idx["close"] = i
        if idx["price"] is None and re.search(r"\b(price|price band|band)\b", h):
            idx["price"] = i
        if idx["lot"] is None and re.search(r"\b(lot|lot size|market lot|size)\b", h):
            idx["lot"] = i
        if idx["issue"] is None and re.search(
            r"\b(issue size|issue amount|fresh issue|issue)\b", h
        ):
            idx["issue"] = i
    
    # Special handling for IPO Watch format where "IPO Date" contains both open and close info
    if idx["name"] is not None and idx["open"] is not None and idx["close"] is None:
        idx["close"] = idx["open"]  # Use the same column for both open and close dates
    
    if idx["name"] is not None and (
        idx["open"] is not None or idx["close"] is not None
    ):
        return idx
    return None


def within_window(open_s: str, close_s: str, start: datetime, end: datetime) -> bool:
    """Check if IPO dates fall within the specified window"""
    od = parse_date(open_s) if open_s else None
    cd = parse_date(close_s) if close_s else None
    if od and start <= od <= end:
        return True
    if cd and start <= cd <= end:
        return True
    return False


def unify(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Unify IPO data from multiple sources"""
    by = {}
    for it in items:
        k = normalize_name(it.get("name", ""))
        if not k:
            continue
        by.setdefault(k, []).append(it)
    merged = []
    for xs in by.values():
        m = {}
        for r in xs:
            for k, v in r.items():
                if v in (None, "", "NA", "N/A", "-"):
                    continue
                if k not in m or (
                    isinstance(m[k], str) and len(str(v)) > len(str(m[k]))
                ):
                    m[k] = v
        merged.append(m)
    return merged


def normalize_name(name: str) -> str:
    """Normalize company name for matching"""
    if not name:
        return ""
    n = name.lower()
    n = re.sub(
        r"\b(ipo|limited|ltd|inc|private|pvt|sme|mainboard|issue|issues|company|india)\b",
        "",
        n,
    )
    n = re.sub(r"[^a-z0-9 ]", " ", n)
    n = re.sub(r"\s+", " ", n).strip()
    return n


def validate_ipo_data(ipo: Dict[str, Any]) -> bool:
    """Validate IPO data for completeness"""
    required_fields = ["name", "source"]
    if not all(field in ipo for field in required_fields):
        return False
    
    if not ipo.get("name") or not ipo.get("name").strip():
        return False
    
    # At least one date should be present
    if not ipo.get("open_date") and not ipo.get("close_date"):
        return False
    
    return True


def sanitize_ipo_data(ipo: Dict[str, Any]) -> Dict[str, Any]:
    """Sanitize IPO data by removing invalid entries"""
    sanitized = {}
    for key, value in ipo.items():
        if value is not None and value != "" and value != "N/A" and value != "NA":
            sanitized[key] = value
    return sanitized
