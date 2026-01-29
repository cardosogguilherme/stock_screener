# Docker image for Stock Screener

This Docker image runs a Python stock screening application that analyzes stocks using the Magic Formula investing approach.

## Files

- `stock_screener.py` - Main Python script
- `requirements.txt` - Python dependencies
- `Dockerfile` - Docker image definition
- `.dockerignore` - Files to exclude from Docker build
- `tickers.txt` - Sample ticker list file

## Building the Docker Image

```powershell
docker build -t stock-screener .
```

## Running the Container

### Option 1: Mount a local tickers file

```powershell
docker run --rm -v ${PWD}/tickers.txt:/app/tickers.txt stock-screener /app/tickers.txt
```

### Option 2: Mount with custom market cap filter

```powershell
docker run --rm -v ${PWD}/tickers.txt:/app/tickers.txt stock-screener /app/tickers.txt --min-market-cap 500
```

### Option 3: Mount from a different location

```powershell
docker run --rm -v C:/path/to/your/tickers.txt:/app/tickers.txt stock-screener /app/tickers.txt
```

## Tickers File Format

Create a text file with one ticker symbol per line:

```
# Comments start with #
CBA.AX
BHP.AX
WBC.AX

# NZX stocks
FBU.NZ
AIR.NZ
```

- One ticker per line
- Lines starting with `#` are treated as comments
- Empty lines are ignored
- Use appropriate suffixes (`.AX` for ASX, `.NZ` for NZX, etc.)

## Command Line Options

- `ticker_file` (required) - Path to the tickers file
- `--min-market-cap` (optional) - Minimum market cap in millions (default: 1000)

## Examples

### Using default market cap filter ($1B)
```powershell
docker run --rm -v ${PWD}/my-stocks.txt:/app/tickers.txt stock-screener /app/tickers.txt
```

### Using lower market cap filter ($500M)
```powershell
docker run --rm -v ${PWD}/my-stocks.txt:/app/tickers.txt stock-screener /app/tickers.txt --min-market-cap 500
```

## Requirements

- Docker installed on your system
- Internet connection (script fetches data from Yahoo Finance)

## Notes

- The script includes a 1-second delay between API calls to be respectful to Yahoo Finance
- Default minimum market cap filter is $1,000M (1 billion)
- The script skips tickers with missing or incomplete financial data
