#!/usr/bin/env python3

import sys
import os
import json
import argparse
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import pandas as pd
import seaborn as sns
from collections import defaultdict, Counter
import numpy as np

# Add current directory to path for imports
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
LOG = logging.getLogger("ipo_calendar")


def load_ipo_data(json_file: str) -> List[Dict[str, Any]]:
    """Load IPO data from JSON file"""
    try:
        with open(json_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if isinstance(data, dict) and 'profiles' in data:
            return data['profiles']
        elif isinstance(data, list):
            return data
        else:
            LOG.error("Invalid JSON format")
            return []
    except Exception as e:
        LOG.error(f"Failed to load IPO data: {e}")
        return []


def create_ipo_calendar(ipos: List[Dict[str, Any]], output_dir: str = "output"):
    """Create IPO calendar visualization"""
    os.makedirs(output_dir, exist_ok=True)
    
    # Filter IPOs with valid dates
    valid_ipos = []
    for ipo in ipos:
        open_date = ipo.get('open_date_parsed')
        close_date = ipo.get('close_date_parsed')
        if open_date or close_date:
            valid_ipos.append(ipo)
    
    if not valid_ipos:
        LOG.warning("No IPOs with valid dates found")
        return
    
    # Create calendar data
    calendar_data = []
    for ipo in valid_ipos:
        name = ipo.get('name', 'Unknown')
        open_date = ipo.get('open_date_parsed')
        close_date = ipo.get('close_date_parsed')
        price_band = ipo.get('price_band', 'N/A')
        rating = ipo.get('rating', {}).get('rating', 'Unknown')
        score = ipo.get('rating', {}).get('score', 0)
        
        if open_date:
            try:
                date = datetime.strptime(open_date, '%Y-%m-%d')
                calendar_data.append({
                    'date': date,
                    'name': name,
                    'type': 'Open',
                    'price_band': price_band,
                    'rating': rating,
                    'score': score
                })
            except:
                pass
        
        if close_date and close_date != open_date:
            try:
                date = datetime.strptime(close_date, '%Y-%m-%d')
                calendar_data.append({
                    'date': date,
                    'name': name,
                    'type': 'Close',
                    'price_band': price_band,
                    'rating': rating,
                    'score': score
                })
            except:
                pass
    
    if not calendar_data:
        LOG.warning("No valid calendar data found")
        return
    
    # Create calendar plot
    df = pd.DataFrame(calendar_data)
    
    plt.figure(figsize=(15, 10))
    
    # Color mapping for ratings
    rating_colors = {
        'Strong Apply': 'green',
        'Apply': 'lightgreen',
        'Neutral': 'yellow',
        'Avoid': 'red'
    }
    
    colors = [rating_colors.get(rating, 'gray') for rating in df['rating']]
    
    # Create scatter plot
    scatter = plt.scatter(df['date'], df['type'], c=colors, alpha=0.7, s=100)
    
    # Add company names as annotations
    for i, row in df.iterrows():
        plt.annotate(
            f"{row['name'][:20]}...\n{row['price_band']}",
            (row['date'], row['type']),
            xytext=(5, 5),
            textcoords='offset points',
            fontsize=8,
            bbox=dict(boxstyle='round,pad=0.3', facecolor='white', alpha=0.7)
        )
    
    plt.title('IPO Calendar - Opening and Closing Dates', fontsize=16, fontweight='bold')
    plt.xlabel('Date', fontsize=12)
    plt.ylabel('IPO Event Type', fontsize=12)
    
    # Format x-axis
    plt.gca().xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m-%d'))
    plt.gca().xaxis.set_major_locator(mdates.WeekdayLocator())
    plt.xticks(rotation=45)
    
    # Add legend
    legend_elements = [plt.Line2D([0], [0], marker='o', color='w', 
                                 markerfacecolor=color, markersize=10, label=rating)
                      for rating, color in rating_colors.items()]
    plt.legend(handles=legend_elements, title='Rating', loc='upper right')
    
    plt.tight_layout()
    plt.savefig(f"{output_dir}/ipo_calendar.png", dpi=300, bbox_inches='tight')
    plt.close()
    
    LOG.info(f"IPO calendar saved to {output_dir}/ipo_calendar.png")


def create_rating_distribution(ipos: List[Dict[str, Any]], output_dir: str = "output"):
    """Create rating distribution chart"""
    os.makedirs(output_dir, exist_ok=True)
    
    ratings = [ipo.get('rating', {}).get('rating', 'Unknown') for ipo in ipos]
    rating_counts = Counter(ratings)
    
    plt.figure(figsize=(10, 6))
    bars = plt.bar(rating_counts.keys(), rating_counts.values(), 
                   color=['green', 'lightgreen', 'yellow', 'red'][:len(rating_counts)])
    
    # Add value labels on bars
    for bar in bars:
        height = bar.get_height()
        plt.text(bar.get_x() + bar.get_width()/2., height + 0.1,
                f'{int(height)}', ha='center', va='bottom')
    
    plt.title('IPO Rating Distribution', fontsize=16, fontweight='bold')
    plt.xlabel('Rating', fontsize=12)
    plt.ylabel('Number of IPOs', fontsize=12)
    plt.xticks(rotation=45)
    
    plt.tight_layout()
    plt.savefig(f"{output_dir}/rating_distribution.png", dpi=300, bbox_inches='tight')
    plt.close()
    
    LOG.info(f"Rating distribution chart saved to {output_dir}/rating_distribution.png")


def create_score_histogram(ipos: List[Dict[str, Any]], output_dir: str = "output"):
    """Create score distribution histogram"""
    os.makedirs(output_dir, exist_ok=True)
    
    scores = [ipo.get('rating', {}).get('score', 0) for ipo in ipos if ipo.get('rating', {}).get('score') is not None]
    
    if not scores:
        LOG.warning("No scores found for histogram")
        return
    
    plt.figure(figsize=(10, 6))
    plt.hist(scores, bins=20, alpha=0.7, color='skyblue', edgecolor='black')
    
    plt.title('IPO Score Distribution', fontsize=16, fontweight='bold')
    plt.xlabel('Score', fontsize=12)
    plt.ylabel('Number of IPOs', fontsize=12)
    
    # Add vertical lines for rating thresholds
    plt.axvline(x=80, color='green', linestyle='--', alpha=0.7, label='Strong Apply (80+)')
    plt.axvline(x=65, color='lightgreen', linestyle='--', alpha=0.7, label='Apply (65+)')
    plt.axvline(x=50, color='yellow', linestyle='--', alpha=0.7, label='Neutral (50+)')
    
    plt.legend()
    plt.tight_layout()
    plt.savefig(f"{output_dir}/score_histogram.png", dpi=300, bbox_inches='tight')
    plt.close()
    
    LOG.info(f"Score histogram saved to {output_dir}/score_histogram.png")


def create_price_band_analysis(ipos: List[Dict[str, Any]], output_dir: str = "output"):
    """Create price band analysis chart"""
    os.makedirs(output_dir, exist_ok=True)
    
    price_data = []
    for ipo in ipos:
        price_band_numeric = ipo.get('price_band_numeric', [])
        if price_band_numeric:
            if len(price_band_numeric) == 1:
                price_data.append({'min_price': price_band_numeric[0], 'max_price': price_band_numeric[0]})
            elif len(price_band_numeric) >= 2:
                price_data.append({'min_price': min(price_band_numeric), 'max_price': max(price_band_numeric)})
    
    if not price_data:
        LOG.warning("No price band data found")
        return
    
    df = pd.DataFrame(price_data)
    
    plt.figure(figsize=(12, 8))
    
    # Create box plot
    plt.subplot(2, 2, 1)
    plt.boxplot([df['min_price'], df['max_price']], labels=['Min Price', 'Max Price'])
    plt.title('Price Band Distribution')
    plt.ylabel('Price (₹)')
    
    # Create scatter plot
    plt.subplot(2, 2, 2)
    plt.scatter(df['min_price'], df['max_price'], alpha=0.6)
    plt.plot([df['min_price'].min(), df['max_price'].max()], 
             [df['min_price'].min(), df['max_price'].max()], 'r--', alpha=0.5)
    plt.xlabel('Min Price (₹)')
    plt.ylabel('Max Price (₹)')
    plt.title('Min vs Max Price')
    
    # Create histogram of price ranges
    plt.subplot(2, 2, 3)
    price_ranges = df['max_price'] - df['min_price']
    plt.hist(price_ranges, bins=15, alpha=0.7, color='orange')
    plt.xlabel('Price Range (₹)')
    plt.ylabel('Number of IPOs')
    plt.title('Price Range Distribution')
    
    # Create average price analysis
    plt.subplot(2, 2, 4)
    avg_prices = (df['min_price'] + df['max_price']) / 2
    plt.hist(avg_prices, bins=15, alpha=0.7, color='purple')
    plt.xlabel('Average Price (₹)')
    plt.ylabel('Number of IPOs')
    plt.title('Average Price Distribution')
    
    plt.tight_layout()
    plt.savefig(f"{output_dir}/price_band_analysis.png", dpi=300, bbox_inches='tight')
    plt.close()
    
    LOG.info(f"Price band analysis saved to {output_dir}/price_band_analysis.png")


def create_source_comparison(ipos: List[Dict[str, Any]], output_dir: str = "output"):
    """Create source comparison chart"""
    os.makedirs(output_dir, exist_ok=True)
    
    sources = [ipo.get('source', 'Unknown') for ipo in ipos]
    source_counts = Counter(sources)
    
    plt.figure(figsize=(10, 6))
    bars = plt.bar(source_counts.keys(), source_counts.values(), 
                   color=['lightblue', 'lightgreen', 'lightcoral'][:len(source_counts)])
    
    # Add value labels on bars
    for bar in bars:
        height = bar.get_height()
        plt.text(bar.get_x() + bar.get_width()/2., height + 0.1,
                f'{int(height)}', ha='center', va='bottom')
    
    plt.title('IPO Data Sources Comparison', fontsize=16, fontweight='bold')
    plt.xlabel('Data Source', fontsize=12)
    plt.ylabel('Number of IPOs', fontsize=12)
    
    plt.tight_layout()
    plt.savefig(f"{output_dir}/source_comparison.png", dpi=300, bbox_inches='tight')
    plt.close()
    
    LOG.info(f"Source comparison chart saved to {output_dir}/source_comparison.png")


def create_gmp_analysis(ipos: List[Dict[str, Any]], output_dir: str = "output"):
    """Create GMP analysis chart"""
    os.makedirs(output_dir, exist_ok=True)
    
    gmp_data = []
    for ipo in ipos:
        gmp = ipo.get('gmp')
        if gmp is not None:
            gmp_data.append({
                'name': ipo.get('name', 'Unknown'),
                'gmp': gmp,
                'rating': ipo.get('rating', {}).get('rating', 'Unknown'),
                'score': ipo.get('rating', {}).get('score', 0)
            })
    
    if not gmp_data:
        LOG.warning("No GMP data found")
        return
    
    df = pd.DataFrame(gmp_data)
    
    plt.figure(figsize=(12, 8))
    
    # GMP distribution
    plt.subplot(2, 2, 1)
    plt.hist(df['gmp'], bins=15, alpha=0.7, color='gold')
    plt.xlabel('GMP (₹)')
    plt.ylabel('Number of IPOs')
    plt.title('GMP Distribution')
    
    # GMP vs Score scatter
    plt.subplot(2, 2, 2)
    colors = {'Strong Apply': 'green', 'Apply': 'lightgreen', 'Neutral': 'yellow', 'Avoid': 'red'}
    for rating in df['rating'].unique():
        data = df[df['rating'] == rating]
        plt.scatter(data['gmp'], data['score'], 
                   c=colors.get(rating, 'gray'), label=rating, alpha=0.7)
    plt.xlabel('GMP (₹)')
    plt.ylabel('Score')
    plt.title('GMP vs Score')
    plt.legend()
    
    # Top GMP IPOs
    plt.subplot(2, 2, 3)
    top_gmp = df.nlargest(10, 'gmp')
    plt.barh(range(len(top_gmp)), top_gmp['gmp'])
    plt.yticks(range(len(top_gmp)), [name[:15] + '...' if len(name) > 15 else name 
                                    for name in top_gmp['name']])
    plt.xlabel('GMP (₹)')
    plt.title('Top 10 IPOs by GMP')
    
    # GMP by rating
    plt.subplot(2, 2, 4)
    gmp_by_rating = df.groupby('rating')['gmp'].mean()
    plt.bar(gmp_by_rating.index, gmp_by_rating.values, 
            color=[colors.get(rating, 'gray') for rating in gmp_by_rating.index])
    plt.xlabel('Rating')
    plt.ylabel('Average GMP (₹)')
    plt.title('Average GMP by Rating')
    plt.xticks(rotation=45)
    
    plt.tight_layout()
    plt.savefig(f"{output_dir}/gmp_analysis.png", dpi=300, bbox_inches='tight')
    plt.close()
    
    LOG.info(f"GMP analysis saved to {output_dir}/gmp_analysis.png")


def create_summary_report(ipos: List[Dict[str, Any]], output_dir: str = "output"):
    """Create summary report"""
    os.makedirs(output_dir, exist_ok=True)
    
    total_ipos = len(ipos)
    ratings = [ipo.get('rating', {}).get('rating', 'Unknown') for ipo in ipos]
    sources = [ipo.get('source', 'Unknown') for ipo in ipos]
    
    # Calculate statistics
    scores = [ipo.get('rating', {}).get('score', 0) for ipo in ipos if ipo.get('rating', {}).get('score') is not None]
    avg_score = np.mean(scores) if scores else 0
    
    gmp_values = [ipo.get('gmp') for ipo in ipos if ipo.get('gmp') is not None]
    avg_gmp = np.mean(gmp_values) if gmp_values else 0
    
    # Create summary
    summary = f"""
IPO Analysis Summary Report
Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

Total IPOs Analyzed: {total_ipos}

Rating Distribution:
{'-' * 30}
"""
    
    for rating, count in Counter(ratings).items():
        percentage = (count / total_ipos) * 100
        summary += f"{rating}: {count} ({percentage:.1f}%)\n"
    
    summary += f"""
Source Distribution:
{'-' * 30}
"""
    
    for source, count in Counter(sources).items():
        percentage = (count / total_ipos) * 100
        summary += f"{source}: {count} ({percentage:.1f}%)\n"
    
    summary += f"""
Key Statistics:
{'-' * 30}
Average Score: {avg_score:.2f}
Average GMP: ₹{avg_gmp:.2f}
IPOs with GMP data: {len(gmp_values)}/{total_ipos}
"""
    
    # Save summary
    with open(f"{output_dir}/summary_report.txt", 'w', encoding='utf-8') as f:
        f.write(summary)
    
    LOG.info(f"Summary report saved to {output_dir}/summary_report.txt")
    print(summary)


def main():
    """Main function"""
    parser = argparse.ArgumentParser(description='Generate IPO calendar and charts')
    parser.add_argument('--input', '-i', required=True, help='Input JSON file with IPO data')
    parser.add_argument('--output', '-o', default='output', help='Output directory for charts')
    parser.add_argument('--all', action='store_true', help='Generate all charts')
    parser.add_argument('--calendar', action='store_true', help='Generate calendar')
    parser.add_argument('--ratings', action='store_true', help='Generate rating distribution')
    parser.add_argument('--scores', action='store_true', help='Generate score histogram')
    parser.add_argument('--prices', action='store_true', help='Generate price analysis')
    parser.add_argument('--sources', action='store_true', help='Generate source comparison')
    parser.add_argument('--gmp', action='store_true', help='Generate GMP analysis')
    parser.add_argument('--summary', action='store_true', help='Generate summary report')
    
    args = parser.parse_args()
    
    # Load IPO data
    ipos = load_ipo_data(args.input)
    if not ipos:
        LOG.error("No IPO data loaded")
        return
    
    LOG.info(f"Loaded {len(ipos)} IPO records")
    
    # Generate charts based on arguments
    if args.all or args.calendar:
        create_ipo_calendar(ipos, args.output)
    
    if args.all or args.ratings:
        create_rating_distribution(ipos, args.output)
    
    if args.all or args.scores:
        create_score_histogram(ipos, args.output)
    
    if args.all or args.prices:
        create_price_band_analysis(ipos, args.output)
    
    if args.all or args.sources:
        create_source_comparison(ipos, args.output)
    
    if args.all or args.gmp:
        create_gmp_analysis(ipos, args.output)
    
    if args.all or args.summary:
        create_summary_report(ipos, args.output)
    
    # If no specific charts requested, generate all
    if not any([args.calendar, args.ratings, args.scores, args.prices, args.sources, args.gmp, args.summary]):
        create_ipo_calendar(ipos, args.output)
        create_rating_distribution(ipos, args.output)
        create_score_histogram(ipos, args.output)
        create_price_band_analysis(ipos, args.output)
        create_source_comparison(ipos, args.output)
        create_gmp_analysis(ipos, args.output)
        create_summary_report(ipos, args.output)
    
    LOG.info("Chart generation completed!")


if __name__ == "__main__":
    main()
