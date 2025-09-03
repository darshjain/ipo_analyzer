#!/usr/bin/env python3

import sys
import os
import json
import logging
import traceback
import argparse
import concurrent.futures
import re
from datetime import datetime
from typing import List, Dict, Any, Optional

# Add current directory to path for imports
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from utils import mk_session, month_window, parse_date, to_float_unit, within_window, unify
from scrapers import src_chittorgarh, src_ipowatch, src_investorgain
from enrichers import enrich_one

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
LOG = logging.getLogger("ipo_profiler")


def args_parse():
    """Parse command line arguments"""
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


def build_profiles(
    S,
    lookback: int,
    forward: int,
    max_workers: int,
    include_gmp: bool,
    include_pe: bool,
) -> List[Dict[str, Any]]:
    """Build IPO profiles with enrichment"""
    now = datetime.now()
    start, end = month_window(now, lookback, forward)
    up = []
    
    # Scrape from all sources with error handling
    sources = [
        ("Chittorgarh", src_chittorgarh),
        ("IPO Watch", src_ipowatch),
        ("Investor Gain", src_investorgain)
    ]
    
    for source_name, scraper_func in sources:
        try:
            data = scraper_func(S)
            up.extend(data)
            LOG.info(f"Scraped {len(data)} IPOs from {source_name}")
        except Exception as e:
            LOG.error(f"Failed to scrape {source_name}: {e}")
    
    # Unify and filter data
    merged = unify(up)
    filtered = [
        x
        for x in merged
        if within_window(x.get("open_date", ""), x.get("close_date", ""), start, end)
    ]
    if not filtered:
        filtered = merged
    
    if not filtered:
        return []
    
    # Enrich data with financials and GMP
    out = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        futs = [
            ex.submit(enrich_one, S, it, include_gmp, include_pe) for it in filtered
        ]
        for f in concurrent.futures.as_completed(futs):
            try:
                out.append(f.result())
            except Exception as e:
                LOG.error(f"Failed to enrich IPO data: {e}")
    
    # Post-process data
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
            it["lot_size_units"] = to_float_unit(it.get("lot_size", ""))
        except Exception as e:
            LOG.error(f"Failed to post-process IPO data: {e}")
            continue
    
    # Sort by rating score
    out.sort(key=lambda x: (x.get("rating", {}).get("score") or 0), reverse=True)
    for i, it in enumerate(out, 1):
        it["rank"] = i
    
    return out


def save_outputs(profiles: List[Dict[str, Any]], base: Optional[str]) -> Dict[str, str]:
    """Save IPO profiles to JSON and CSV files"""
    ts = datetime.now().strftime("%Y_%m")
    fname_base = base or f"ipo_profiles_{ts}"
    paths = {}
    
    # Save JSON
    try:
        jpath = f"{fname_base}.json"
        with open(jpath, "w", encoding="utf-8") as f:
            json.dump(profiles, f, ensure_ascii=False, indent=2)
        paths["json"] = jpath
        LOG.info(f"Saved JSON to {jpath}")
    except Exception as e:
        LOG.error(f"Failed to save JSON: {e}")
    
    # Save CSV
    try:
        import csv
        cpath = f"{fname_base}.csv"
        fields = [
            "rank", "name", "open_date", "close_date", "open_date_parsed", "close_date_parsed",
            "price_band", "issue_size", "issue_size_crore", "lot_size", "lot_size_units",
            "detail_url", "detail_url_alt", "rating.score", "rating.rating", "rating.rev_cagr",
            "rating.pat_cagr", "rating.pat_margin_last", "rating.leverage_last", "rating.roe_last",
            "rating.pe_ratio", "rating.gmp"
        ]
        with open(cpath, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(fields)
            for it in profiles:
                r = it.get("rating", {})
                w.writerow([
                    it.get("rank"), it.get("name"), it.get("open_date"), it.get("close_date"),
                    it.get("open_date_parsed"), it.get("close_date_parsed"), it.get("price_band"),
                    it.get("issue_size"), it.get("issue_size_crore"), it.get("lot_size"),
                    it.get("lot_size_units"), it.get("detail_url"), it.get("detail_url_alt"),
                    r.get("score"), r.get("rating"), r.get("rev_cagr"), r.get("pat_cagr"),
                    r.get("pat_margin_last"), r.get("leverage_last"), r.get("roe_last"),
                    r.get("pe_ratio"), r.get("gmp")
                ])
        paths["csv"] = cpath
        LOG.info(f"Saved CSV to {cpath}")
    except Exception as e:
        LOG.error(f"Failed to save CSV: {e}")
    
    return paths


def main():
    """Main function"""
    a = args_parse()
    if a.verbose:
        LOG.setLevel(logging.DEBUG)
    
    # Setup proxies
    proxies = None
    if a.proxies:
        try:
            proxies = json.loads(a.proxies)
        except Exception as e:
            LOG.error(f"Failed to parse proxies: {e}")
            proxies = None
    
    # Create session
    S = mk_session(a.timeout, a.ua, proxies)
    
    try:
        LOG.info("Starting IPO profile building...")
        profiles = build_profiles(
            S, a.months_lookback, a.months_forward, a.max_workers, a.include_gmp, a.include_pe
        )
        
        out = {"count": len(profiles), "profiles": profiles}
        
        if not a.json_only:
            paths = save_outputs(profiles, a.base)
            out["files"] = paths
        
        print(json.dumps(out, ensure_ascii=False, indent=2))
        LOG.info(f"Successfully processed {len(profiles)} IPO profiles")
        
    except Exception as e:
        error_msg = {"error": str(e), "trace": traceback.format_exc()}
        print(json.dumps(error_msg, ensure_ascii=False))
        LOG.error(f"Failed to build profiles: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
