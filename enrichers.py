#!/usr/bin/env python3

import re
import requests
from bs4 import BeautifulSoup
from typing import List, Dict, Any, Optional
from utils import safe_get, parse_table_rows, to_float, to_float_unit, normalize_name


def chittorgarh_financials(S: requests.Session, url: str) -> Dict[str, Any]:
    """Extract financial data from Chittorgarh IPO detail page"""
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
    """Find Chittorgarh detail URL for a company"""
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
    """Extract GMP (Grey Market Premium) from IPO Watch detail page"""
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


def enrich_one(
    S: requests.Session, ipo: Dict[str, Any], include_gmp: bool, include_pe: bool
) -> Dict[str, Any]:
    """Enrich IPO data with financials and GMP"""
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


def cagr(a: Optional[float], b: Optional[float], years: int) -> Optional[float]:
    """Calculate Compound Annual Growth Rate"""
    try:
        if a is None or b is None or a <= 0 or years <= 0:
            return None
        return (b / a) ** (1.0 / years) - 1.0
    except Exception:
        return None


def sdiv(a: Optional[float], b: Optional[float]) -> Optional[float]:
    """Safe division"""
    try:
        if a is None or b is None or b == 0:
            return None
        return a / b
    except Exception:
        return None


def pct(x: Optional[float]) -> Optional[float]:
    """Convert to percentage"""
    return None if x is None else x * 100.0


def latest(xs: List[Optional[float]]) -> Optional[float]:
    """Get latest non-null value"""
    for v in reversed(xs):
        if v is not None:
            return v
    return None


def score(fin: Dict[str, Any], meta: Dict[str, Any]) -> Dict[str, Any]:
    """Calculate IPO rating score"""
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
