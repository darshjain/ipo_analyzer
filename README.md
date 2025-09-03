# Indian Stock Broker IPO Analysis

A comprehensive IPO analysis tool that scrapes data from multiple sources, enriches it with financial metrics, and generates detailed reports and visualizations.

## Features

- **Multi-source data scraping**: Chittorgarh, IPO Watch, Investor Gain
- **GMP (Grey Market Premium) extraction**: Real-time GMP data from IPO detail pages
- **Financial analysis**: Revenue, PAT, leverage, ROE calculations
- **IPO scoring system**: Automated rating based on financial metrics
- **Comprehensive visualizations**: Calendar, charts, and analysis reports
- **Robust error handling**: Retry logic, validation, and sanitization

## Installation

```bash
pip install -r requirements.txt
```

## Usage

### Basic IPO Data Collection

```bash
# Collect IPO data with GMP
python main.py --include_gmp

# Collect with PE ratios
python main.py --include_pe

# Verbose output
python main.py --include_gmp --verbose
```

### Generate Charts and Analysis

```bash
# Generate all charts and reports
python calendar_charts.py --input ipo_profiles_2025_09.json --all

# Generate specific charts
python calendar_charts.py --input ipo_profiles_2025_09.json --calendar --ratings --gmp

# Custom output directory
python calendar_charts.py --input ipo_profiles_2025_09.json --output charts --all
```

## Project Structure

```
├── main.py                 # Main IPO data collection script
├── calendar_charts.py      # Chart and visualization generator
├── scrapers.py            # Web scraping modules
├── enrichers.py           # Data enrichment and scoring
├── utils.py               # Utility functions
├── requirements.txt       # Python dependencies
└── output/               # Generated files
    ├── *.json            # IPO data files
    ├── *.csv             # CSV exports
    └── *.png             # Generated charts
```

## Data Sources

1. **Chittorgarh**: IPO calendar and financial data
2. **IPO Watch**: Upcoming IPOs with GMP data
3. **Investor Gain**: Additional IPO information

## Output Files

- **JSON**: Complete IPO data with ratings and financials
- **CSV**: Structured data for analysis
- **Charts**: Visual analysis including:
  - IPO Calendar
  - Rating Distribution
  - Score Histogram
  - Price Band Analysis
  - GMP Analysis
  - Source Comparison

## Rating System

IPOs are scored based on:
- Revenue CAGR (22% weight)
- PAT CAGR (22% weight)
- Profit Margin (18% weight)
- Leverage (12% weight)
- ROE (16% weight)
- PE Ratio (6% weight)
- GMP (4% weight)

**Rating Categories:**
- Strong Apply: 80+ score
- Apply: 65-79 score
- Neutral: 50-64 score
- Avoid: <50 score

## Recent Improvements

1. **Fixed GMP extraction**: Now successfully extracts GMP data from IPO Watch
2. **Modular architecture**: Separated concerns into focused modules
3. **Enhanced robustness**: Added retry logic, validation, and error handling
4. **Comprehensive visualizations**: Multiple chart types and analysis reports
5. **Better data quality**: Validation and sanitization of scraped data

## Example Output

The tool generates detailed analysis including:
- 41 IPO profiles with GMP data
- Average score: 44.68
- Average GMP: ₹15.45
- Rating distribution across all categories
- Visual calendar and trend analysis
