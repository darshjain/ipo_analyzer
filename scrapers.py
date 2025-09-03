#!/usr/bin/env python3

import re
import time
import random
import requests
from bs4 import BeautifulSoup
from typing import List, Dict, Any, Optional
from utils import safe_get, parse_table_rows, detect_upcoming_rows, to_float, to_float_unit, validate_ipo_data, sanitize_ipo_data


def src_chittorgarh(S: requests.Session) -> List[Dict[str, Any]]:
    """Scrape IPO data from Chittorgarh"""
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
                    
                    # Validate and sanitize data
                    data = sanitize_ipo_data(data)
                    if validate_ipo_data(data):
                        out.append(data)
                except Exception:
                    continue
    return out


def src_ipowatch(S: requests.Session) -> List[Dict[str, Any]]:
    """Scrape IPO data from IPO Watch"""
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
                    
                    # Validate and sanitize data
                    data = sanitize_ipo_data(data)
                    if validate_ipo_data(data):
                        out.append(data)
                except Exception:
                    continue
    return out


def src_investorgain(S: requests.Session) -> List[Dict[str, Any]]:
    """Scrape IPO data from Investor Gain"""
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
                
                # Validate and sanitize data
                data = sanitize_ipo_data(data)
                if validate_ipo_data(data):
                    out.append(data)
            except Exception:
                continue
    return out


def find_anchor_like(tbl, name: str) -> Optional[str]:
    """Find anchor link for a company name in table"""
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
