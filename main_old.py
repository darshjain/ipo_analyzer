import sys, os, re, json, math, time, logging, traceback, argparse, concurrent.futures, random
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple

try:
    import requests
    from requests.adapters import HTTPAdapter, Retry
    from bs4 import BeautifulSoup
except Exception as e:
    raise SystemExit("Install: requests beautifulsoup4") from e

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
LOG = logging.getLogger("ipo_profiler")


def args_parse():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--months_lookback", type=int, default=2)
    p.add_argument("--months_forward", type=int, default=1)
    p.add_argument("--timeout", type=int, default=25)
    p.add_argument(
        "--ua",
        type=str,
        default="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    )
    p.add_argument("--max_workers", type=int, default=10)
    p.add_argument("--base", type=str, default=None)
    p.add_argument("--include_gmp", action="store_true")
    p.add_argument("--include_pe", action="store_true")
    p.add_argument("--json_only", action="store_true")
    p.add_argument("--proxies", type=str, default="")
    p.add_argument("--verbose", action="store_true")
    return p.parse_args()


def mk_session(timeout: int, ua: str, proxies: Optional[dict]) -> requests.Session:
    s = requests.Session()
    r = Retry(
        total=5,
        connect=5,
        read=5,
        backoff_factor=0.6,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "HEAD"],
    )
    a = HTTPAdapter(max_retries=r, pool_connections=64, pool_maxsize=64)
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


def month_window(
    now: datetime, lookback: int, forward: int
) -> Tuple[datetime, datetime]:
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


def safe_get(S: requests.Session, url: str, params: dict = None) -> Optional[str]:
    try:
        time.sleep(random.uniform(0.15, 0.35))
        r = S.get(
            url, params=params, timeout=S.timeout if hasattr(S, "timeout") else 20
        )
        if r.status_code == 200 and (r.text or "").strip():
            return r.text
        return None
    except Exception:
        return None


def parse_date(text: str) -> Optional[datetime]:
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


def normalize_name(name: str) -> str:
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


def parse_table_rows(table) -> List[List[str]]:
    rows = []
    for tr in table.find_all("tr"):
        cells = [
            c.get_text(strip=True, separator=" ") for c in tr.find_all(["td", "th"])
        ]
        if cells and any(cells):
            rows.append(cells)
    return rows


def detect_upcoming_rows(rows: List[List[str]]) -> Optional[Dict[str, int]]:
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


def find_anchor_like(tbl, name: str) -> Optional[str]:
    if not name:
        return None
    q = normalize_name(name)
    for a in tbl.find_all("a"):
        t = normalize_name(a.get_text(" ", strip=True))
        if t == q:
            href = a.get("href") or ""
            if href:
                return (
                    href
                    if href.startswith("http")
                    else f"https://www.chittorgarh.com{href}"
                )
    return None


def src_chittorgarh(S: requests.Session) -> List[Dict[str, Any]]:
    urls = [
        "https://www.chittorgarh.com/calendar/ipo-calendar/1/",
        "https://www.chittorgarh.com/report/latest-ipos-in-india-mainboard/81/",
        "https://www.chittorgarh.com/report/sme-ipo-calendar/245/",
    ]
    out = []
    for url in urls:
        html = safe_get(S, url)
        if not html:
            continue
        soup = BeautifulSoup(html, "html.parser")
        for tbl in soup.find_all("table"):
            rows = parse_table_rows(tbl)
            if len(rows) <= 1:
                continue
            idx = detect_upcoming_rows(rows)
            if not idx:
                continue
            for r in rows[1:]:
                try:
                    name = (
                        r[idx["name"]]
                        if idx["name"] is not None and idx["name"] < len(r)
                        else ""
                    )
                    data = {"source": "chittorgarh", "name": name}
                    data["open_date"] = (
                        r[idx["open"]]
                        if idx["open"] is not None and idx["open"] < len(r)
                        else ""
                    )
                    data["close_date"] = (
                        r[idx["close"]]
                        if idx["close"] is not None and idx["close"] < len(r)
                        else ""
                    )
                    data["price_band"] = (
                        r[idx["price"]]
                        if idx["price"] is not None and idx["price"] < len(r)
                        else ""
                    )
                    data["lot_size"] = (
                        r[idx["lot"]]
                        if idx["lot"] is not None and idx["lot"] < len(r)
                        else ""
                    )
                    data["issue_size"] = (
                        r[idx["issue"]]
                        if idx["issue"] is not None and idx["issue"] < len(r)
                        else ""
                    )
                    link = find_anchor_like(tbl, name)
                    if link:
                        data["detail_url"] = link
                    out.append(data)
                except Exception:
                    continue
    return out


def src_ipowatch(S: requests.Session) -> List[Dict[str, Any]]:
    urls = ["https://ipowatch.in/upcoming-ipo-calendar/"]
    out = []
    for url in urls:
        html = safe_get(S, url)
        if not html:
            continue
        soup = BeautifulSoup(html, "html.parser")
        for tbl in soup.find_all("table"):
            rows = parse_table_rows(tbl)
            if len(rows) <= 1:
                continue
            idx = detect_upcoming_rows(rows)
            if not idx:
                continue
            for r in rows[1:]:
                try:
                    name = (
                        r[idx["name"]]
                        if idx["name"] is not None and idx["name"] < len(r)
                        else ""
                    )
                    data = {"source": "ipowatch", "name": name}
                    data["open_date"] = (
                        r[idx["open"]]
                        if idx["open"] is not None and idx["open"] < len(r)
                        else ""
                    )
                    data["close_date"] = (
                        r[idx["close"]]
                        if idx["close"] is not None and idx["close"] < len(r)
                        else ""
                    )
                    data["price_band"] = (
                        r[idx["price"]]
                        if idx["price"] is not None and idx["price"] < len(r)
                        else ""
                    )
                    data["lot_size"] = (
                        r[idx["lot"]]
                        if idx["lot"] is not None and idx["lot"] < len(r)
                        else ""
                    )
                    data["issue_size"] = (
                        r[idx["issue"]]
                        if idx["issue"] is not None and idx["issue"] < len(r)
                        else ""
                    )
                    # Find detail URL in the name cell
                    if idx["name"] is not None and idx["name"] < len(r):
                        # Find the corresponding row in the table (skip header)
                        tr_elements = tbl.find_all("tr")
                        row_index = rows.index(r)  # Get index of current row in parsed rows
                        if row_index < len(tr_elements) - 1:  # -1 because we skip header
                            tr = tr_elements[row_index + 1]  # +1 to skip header
                            cells = tr.find_all(["td", "th"])
                            if idx["name"] < len(cells):
                                name_cell = cells[idx["name"]]
                                a = name_cell.find("a")
                                if a and a.get("href"):
                                    href = a.get("href")
                                    if not href.startswith("http"):
                                        href = f"https://ipowatch.in{href}" if href.startswith("/") else f"https://ipowatch.in/{href}"
                                    data["detail_url"] = href
                    out.append(data)
                except Exception:
                    continue
    return out


def src_investorgain(S: requests.Session) -> List[Dict[str, Any]]:
    url = "https://www.investorgain.com/ipo/ipo-calendar/"
    html = safe_get(S, url)
    out = []
    if not html:
        return out
    soup = BeautifulSoup(html, "html.parser")
    for tbl in soup.find_all("table"):
        rows = parse_table_rows(tbl)
        if len(rows) <= 1:
            continue
        idx = detect_upcoming_rows(rows)
        if not idx:
            continue
        for r in rows[1:]:
            try:
                name = (
                    r[idx["name"]]
                    if idx["name"] is not None and idx["name"] < len(r)
                    else ""
                )
                data = {"source": "investorgain", "name": name}
                data["open_date"] = (
                    r[idx["open"]]
                    if idx["open"] is not None and idx["open"] < len(r)
                    else ""
                )
                data["close_date"] = (
                    r[idx["close"]]
                    if idx["close"] is not None and idx["close"] < len(r)
                    else ""
                )
                data["price_band"] = (
                    r[idx["price"]]
                    if idx["price"] is not None and idx["price"] < len(r)
                    else ""
                )
                data["lot_size"] = (
                    r[idx["lot"]]
                    if idx["lot"] is not None and idx["lot"] < len(r)
                    else ""
                )
                data["issue_size"] = (
                    r[idx["issue"]]
                    if idx["issue"] is not None and idx["issue"] < len(r)
                    else ""
                )
                out.append(data)
            except Exception:
                continue
    return out


def unify(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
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


def within_window(open_s: str, close_s: str, start: datetime, end: datetime) -> bool:
    od = parse_date(open_s) if open_s else None
    cd = parse_date(close_s) if close_s else None
    if od and start <= od <= end:
        return True
    if cd and start <= cd <= end:
        return True
    return False


def chittorgarh_financials(S: requests.Session, url: str) -> Dict[str, Any]:
    if not url:
        return {}
    if url.startswith("/"):
        url = "https://www.chittorgarh.com" + url
    html = safe_get(S, url)
    if not html:
        return {}
    soup = BeautifulSoup(html, "html.parser")
    out = {}
    target = None
    for tbl in soup.find_all("table"):
        rows = parse_table_rows(tbl)
        if not rows:
            continue
        hdr = [h.lower() for h in rows[0]]
        if any("total revenue" in h for h in hdr) and (
            any("profit after tax" in h for h in hdr)
            or any(("profit" in h and "tax" in h) for h in hdr)
        ):
            target = tbl
            break
    if target:
        rows = parse_table_rows(target)
        hdr = [h.lower() for h in rows[0]]
        yrs = []
        for r in rows[1:]:
            cols = {hdr[i]: r[i] if i < len(r) else "" for i in range(len(hdr))}
            period = cols.get(
                next((k for k in hdr if "period" in k or "year" in k), ""), ""
            )
            y = {"period": period}
            y["total_assets"] = to_float_unit(
                cols.get(next((k for k in hdr if "total assets" in k), ""), "")
            )
            y["total_revenue"] = to_float_unit(
                cols.get(
                    next(
                        (k for k in hdr if "total revenue" in k or "revenue" in k), ""
                    ),
                    "",
                )
            )
            y["pat"] = to_float_unit(
                cols.get(
                    next(
                        (
                            k
                            for k in hdr
                            if ("profit" in k and "tax" in k) or "pat" in k
                        ),
                        "",
                    ),
                    "",
                )
            )
            y["net_worth"] = to_float_unit(
                cols.get(next((k for k in hdr if "net worth" in k), ""), "")
            )
            y["borrowings"] = to_float_unit(
                cols.get(next((k for k in hdr if "borrowing" in k), ""), "")
            )
            yrs.append(y)
        if yrs:
            out["financial_years"] = yrs
    txt = soup.get_text(" ", strip=True)
    m = re.search(r"(P\/E|PE)\s*[:\-]?\s*([0-9]+(?:\.[0-9]+)?)", txt, flags=re.I)
    if m:
        out["pe_ratio"] = to_float(m.group(2))
    return out


def find_chittorgarh_detail(S: requests.Session, name: str) -> Optional[str]:
    if not name:
        return None
    q = normalize_name(name)
    url = "https://www.chittorgarh.com/report/ipo-in-india-list-mainboard-sme/82/"
    html = safe_get(S, url)
    if not html:
        return None
    soup = BeautifulSoup(html, "html.parser")
    for a in soup.find_all("a"):
        t = a.get_text(" ", strip=True)
        if normalize_name(t) == q and "/ipo/" in (a.get("href") or ""):
            href = a.get("href") or ""
            return (
                href
                if href.startswith("http")
                else f"https://www.chittorgarh.com{href}"
            )
    return None


def ipowatch_gmp(S: requests.Session, url: str) -> Optional[float]:
    if not url:
        return None
    html = safe_get(S, url)
    if not html:
        return None
    soup = BeautifulSoup(html, "html.parser")
    txt = soup.get_text(" ", strip=True)
    
    # Multiple GMP patterns to try
    gmp_patterns = [
        r"GMP[^0-9\-]*([\-]?[0-9]+(?:\.[0-9]+)?)",
        r"Grey Market Premium[^0-9\-]*([\-]?[0-9]+(?:\.[0-9]+)?)",
        r"Grey Market[^0-9\-]*([\-]?[0-9]+(?:\.[0-9]+)?)",
        r"Premium[^0-9\-]*([\-]?[0-9]+(?:\.[0-9]+)?)",
        r"Grey[^0-9\-]*([\-]?[0-9]+(?:\.[0-9]+)?)",
        r"Market Premium[^0-9\-]*([\-]?[0-9]+(?:\.[0-9]+)?)"
    ]
    
    for pattern in gmp_patterns:
        gmp_vals = [to_float(x) for x in re.findall(pattern, txt, flags=re.I)]
        if gmp_vals:
            return gmp_vals[0]
    
    # Check tables for GMP data
    for tbl in soup.find_all("table"):
        rows = parse_table_rows(tbl)
        if not rows:
            continue
        hdr = [h.lower() for h in rows[0]]
        if any("gmp" in h or "grey" in h or "premium" in h for h in hdr):
            for r in rows[1:]:
                for c in r:
                    v = to_float(c)
                    if v is not None and v != 0:
                        return v
    
    # Look for GMP in specific divs or spans
    for elem in soup.find_all(["div", "span", "p"]):
        text = elem.get_text(strip=True)
        if "gmp" in text.lower() or "grey market" in text.lower():
            for pattern in gmp_patterns:
                matches = re.findall(pattern, text, flags=re.I)
                if matches:
                    val = to_float(matches[0])
                    if val is not None:
                        return val
    
    return None


def cagr(a: Optional[float], b: Optional[float], years: int) -> Optional[float]:
    try:
        if a is None or b is None or a <= 0 or years <= 0:
            return None
        return (b / a) ** (1.0 / years) - 1.0
    except Exception:
        return None


def sdiv(a: Optional[float], b: Optional[float]) -> Optional[float]:
    try:
        if a is None or b is None or b == 0:
            return None
        return a / b
    except Exception:
        return None


def pct(x: Optional[float]) -> Optional[float]:
    return None if x is None else x * 100.0


def latest(xs: List[Optional[float]]) -> Optional[float]:
    for v in reversed(xs):
        if v is not None:
            return v
    return None


def score(fin: Dict[str, Any], meta: Dict[str, Any]) -> Dict[str, Any]:
    yrs = fin.get("financial_years") or []
    rev = [y.get("total_revenue") for y in yrs if isinstance(y, dict)]
    pat = [y.get("pat") for y in yrs if isinstance(y, dict)]
    nw = [y.get("net_worth") for y in yrs if isinstance(y, dict)]
    br = [y.get("borrowings") for y in yrs if isinstance(y, dict)]
    n = len(rev)
    r_cagr = cagr(rev[0], rev[-1], n - 1) if n >= 2 else None
    p_cagr = cagr(pat[0], pat[-1], n - 1) if n >= 2 else None
    last_rev, last_pat, last_nw, last_br = (
        latest(rev),
        latest(pat),
        latest(nw),
        latest(br),
    )
    margin = sdiv(last_pat, last_rev)
    lev = sdiv(last_br, last_nw)
    roe = sdiv(last_pat, last_nw)
    pe = fin.get("pe_ratio")
    gmp = meta.get("gmp")
    s, w = 0.0, 0.0

    def add(m, good, bad, wt, up=True):
        nonlocal s, w
        if m is None:
            return
        if up:
            sc = 0.0 if m <= bad else (1.0 if m >= good else (m - bad) / (good - bad))
        else:
            sc = 0.0 if m >= bad else (1.0 if m <= good else (bad - m) / (bad - good))
        s += sc * wt
        w += wt

    add(r_cagr, 0.20, 0.00, 0.22, True)
    add(p_cagr, 0.20, -0.05, 0.22, True)
    add(margin, 0.15, 0.03, 0.18, True)
    add(lev, 0.20, 1.50, 0.12, False)
    add(roe, 0.18, 0.05, 0.16, True)
    if pe is not None:
        add(1.0 / pe if pe > 0 else None, 1 / 20.0, 1 / 60.0, 0.06, True)
    if gmp is not None:
        add(gmp, 40.0, -10.0, 0.04, True)
    neg = 0.08 if any((x or 0.0) < 0 for x in pat) else 0.0
    final = 0.0 if w == 0 else max(0.0, min(1.0, s / w - neg))
    score100 = round(final * 100.0, 2)
    label = (
        "Strong Apply"
        if score100 >= 80
        else ("Apply" if score100 >= 65 else ("Neutral" if score100 >= 50 else "Avoid"))
    )
    return {
        "rev_cagr": None if r_cagr is None else round(pct(r_cagr), 2),
        "pat_cagr": None if p_cagr is None else round(pct(p_cagr), 2),
        "pat_margin_last": None if margin is None else round(pct(margin), 2),
        "leverage_last": None if lev is None else round(lev, 2),
        "roe_last": None if roe is None else round(pct(roe), 2),
        "pe_ratio": None if pe is None else round(pe, 2),
        "gmp": None if gmp is None else round(gmp, 2),
        "score": score100,
        "rating": label,
    }


def enrich_one(
    S: requests.Session, ipo: Dict[str, Any], include_gmp: bool, include_pe: bool
) -> Dict[str, Any]:
    res = dict(ipo)
    fin = {}
    gmp = None
    try:
        if ipo.get("detail_url") and "chittorgarh" in (ipo.get("detail_url") or ""):
            fin = chittorgarh_financials(S, ipo.get("detail_url"))
    except Exception:
        fin = {}
    try:
        if not fin:
            alt = find_chittorgarh_detail(S, ipo.get("name", ""))
            if alt:
                res["detail_url_alt"] = alt
                fin = chittorgarh_financials(S, alt)
    except Exception:
        pass
    try:
        if include_gmp and ipo.get("source") == "ipowatch" and ipo.get("detail_url"):
            gmp = ipowatch_gmp(S, ipo.get("detail_url"))
    except Exception:
        gmp = None
    if include_pe and "pe_ratio" not in fin and res.get("detail_url_alt"):
        try:
            more = chittorgarh_financials(S, res["detail_url_alt"])
            if more.get("financial_years") and not fin.get("financial_years"):
                fin["financial_years"] = more["financial_years"]
            if more.get("pe_ratio") is not None:
                fin["pe_ratio"] = more["pe_ratio"]
        except Exception:
            pass
    res["financials"] = fin if fin else {}
    res["gmp"] = gmp
    res["rating"] = score(fin, {"gmp": gmp})
    return res


def build_profiles(
    S: requests.Session,
    lookback: int,
    forward: int,
    max_workers: int,
    include_gmp: bool,
    include_pe: bool,
) -> List[Dict[str, Any]]:
    now = datetime.now()
    start, end = month_window(now, lookback, forward)
    up = []
    try:
        up += src_chittorgarh(S)
    except Exception:
        pass
    try:
        up += src_ipowatch(S)
    except Exception:
        pass
    try:
        up += src_investorgain(S)
    except Exception:
        pass
    merged = unify(up)
    filtered = [
        x
        for x in merged
        if within_window(x.get("open_date", ""), x.get("close_date", ""), start, end)
    ]
    if not filtered:
        filtered = merged
    out = []
    if not filtered:
        return out
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        futs = [
            ex.submit(enrich_one, S, it, include_gmp, include_pe) for it in filtered
        ]
        for f in concurrent.futures.as_completed(futs):
            try:
                out.append(f.result())
            except Exception as e:
                LOG.error(str(e))
    for it in out:
        try:
            od = parse_date(it.get("open_date", ""))
            cd = parse_date(it.get("close_date", ""))
            it["open_date_parsed"] = od.strftime("%Y-%m-%d") if od else None
            it["close_date_parsed"] = cd.strftime("%Y-%m-%d") if cd else None
            it["price_band_numeric"] = [
                to_float_unit(x)
                for x in re.findall(r"([0-9,\.]+)", str(it.get("price_band", "")))
            ] or []
            it["issue_size_crore"] = to_float_unit(it.get("issue_size", ""))
            it["lot_size_units"] = to_float(it.get("lot_size", ""))
        except Exception:
            continue
    out.sort(key=lambda x: (x.get("rating", {}).get("score") or 0), reverse=True)
    for i, it in enumerate(out, 1):
        it["rank"] = i
    return out


def save_outputs(profiles: List[Dict[str, Any]], base: Optional[str]) -> Dict[str, str]:
    ts = datetime.now().strftime("%Y_%m")
    fname_base = base or f"ipo_profiles_{ts}"
    paths = {}
    try:
        jpath = f"{fname_base}.json"
        with open(jpath, "w", encoding="utf-8") as f:
            json.dump(profiles, f, ensure_ascii=False, indent=2)
        paths["json"] = jpath
    except Exception:
        pass
    try:
        import csv

        cpath = f"{fname_base}.csv"
        fields = [
            "rank",
            "name",
            "open_date",
            "close_date",
            "open_date_parsed",
            "close_date_parsed",
            "price_band",
            "issue_size",
            "issue_size_crore",
            "lot_size",
            "lot_size_units",
            "detail_url",
            "detail_url_alt",
            "rating.score",
            "rating.rating",
            "rating.rev_cagr",
            "rating.pat_cagr",
            "rating.pat_margin_last",
            "rating.leverage_last",
            "rating.roe_last",
            "rating.pe_ratio",
            "rating.gmp",
        ]
        with open(cpath, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(fields)
            for it in profiles:
                r = it.get("rating", {})
                w.writerow(
                    [
                        it.get("rank"),
                        it.get("name"),
                        it.get("open_date"),
                        it.get("close_date"),
                        it.get("open_date_parsed"),
                        it.get("close_date_parsed"),
                        it.get("price_band"),
                        it.get("issue_size"),
                        it.get("issue_size_crore"),
                        it.get("lot_size"),
                        it.get("lot_size_units"),
                        it.get("detail_url"),
                        it.get("detail_url_alt"),
                        r.get("score"),
                        r.get("rating"),
                        r.get("rev_cagr"),
                        r.get("pat_cagr"),
                        r.get("pat_margin_last"),
                        r.get("leverage_last"),
                        r.get("roe_last"),
                        r.get("pe_ratio"),
                        r.get("gmp"),
                    ]
                )
        paths["csv"] = cpath
    except Exception:
        pass
    return paths


def main():
    a = args_parse()
    if a.verbose:
        LOG.setLevel(logging.DEBUG)
    proxies = None
    if a.proxies:
        try:
            proxies = json.loads(a.proxies)
        except Exception:
            proxies = None
    S = mk_session(a.timeout, a.ua, proxies)
    try:
        profiles = build_profiles(
            S,
            a.months_lookback,
            a.months_forward,
            a.max_workers,
            a.include_gmp,
            a.include_pe,
        )
        out = {"count": len(profiles), "profiles": profiles}
        if not a.json_only:
            paths = save_outputs(profiles, a.base)
            out["files"] = paths
        print(json.dumps(out, ensure_ascii=False, indent=2))
    except Exception as e:
        print(
            json.dumps(
                {"error": str(e), "trace": traceback.format_exc()}, ensure_ascii=False
            )
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
