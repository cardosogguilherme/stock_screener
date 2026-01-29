import yfinance as yf
import pandas as pd
import time
import argparse
import sys
import threading
from concurrent.futures import ProcessPoolExecutor, as_completed
import signal

# --- Global variables for graceful shutdown ---
shutdown_requested = False

def signal_handler(signum, frame):
    """Handle Ctrl+C gracefully"""
    global shutdown_requested
    print("\n\nShutdown requested. Finishing current batch and exiting...")
    shutdown_requested = True

def monitor_keyboard_input():
    """Monitor for 'q' key press in a separate thread"""
    global shutdown_requested
    try:
        while not shutdown_requested:
            user_input = input()
            if user_input.lower() == 'q':
                print("\n'q' pressed. Requesting shutdown...")
                shutdown_requested = True
                break
    except:
        pass  # Handle any input errors silently

# --- Financial Metric Calculation ---

def get_field_value(df, field_names, date):
    """
    Try to get a field value from a dataframe using multiple possible field names.
    Returns None if field not found.
    """
    for field in field_names:
        try:
            if field in df.index:
                value = df.loc[field, date]
                if pd.notna(value):
                    return value
        except (KeyError, IndexError):
            continue
    return None


def process_single_batch(batch_data):
    """
    Process a single batch of tickers. Used for parallel processing.
    """
    batch, batch_num = batch_data
    batch_str = ' '.join(batch)
    batch_results = []
    
    try:
        # Download data for all tickers in the batch at once
        tickers_data = yf.Tickers(batch_str)
        
        # Process each ticker in the batch
        for ticker_symbol in batch:
            try:
                ticker = tickers_data.tickers[ticker_symbol]
                metrics = calculate_single_ticker_metrics(ticker, ticker_symbol)
                if metrics:
                    batch_results.append(metrics)
            except Exception as e:
                print(f"Error processing {ticker_symbol}: {e}")
                continue
                
    except Exception as e:
        print(f"Error processing batch {batch_num}: {e}")
    
    return batch_results, batch_num


def calculate_magic_metrics_batch(tickers_list, batch_size=10):
    """
    Fetches data for multiple tickers at once and calculates Magic Formula metrics.
    Processes tickers in batches sequentially (for compatibility).
    """
    global shutdown_requested
    all_results = []
    
    # Process tickers in batches
    for i in range(0, len(tickers_list), batch_size):
        if shutdown_requested:
            print("Shutdown requested. Stopping batch processing...")
            break
            
        batch = tickers_list[i:i+batch_size]
        batch_str = ' '.join(batch)
        
        print(f"\n--- Processing batch {i//batch_size + 1} ({len(batch)} tickers): {', '.join(batch)} ---")
        
        try:
            # Download data for all tickers in the batch at once
            tickers_data = yf.Tickers(batch_str)
            
            # Process each ticker in the batch
            for ticker_symbol in batch:
                if shutdown_requested:
                    break
                    
                print(f"Processing: {ticker_symbol}...")
                
                try:
                    ticker = tickers_data.tickers[ticker_symbol]
                    metrics = calculate_single_ticker_metrics(ticker, ticker_symbol)
                    if metrics:
                        all_results.append(metrics)
                        
                except Exception as e:
                    print(f"Error processing {ticker_symbol}: {e}")
                    continue
            
            # Small delay between batches to be respectful to the API
            if i + batch_size < len(tickers_list) and not shutdown_requested:
                print(f"Waiting 1 second before next batch...")
                time.sleep(1)
                
        except Exception as e:
            print(f"Error processing batch {batch}: {e}")
            continue
    
    return all_results


def calculate_magic_metrics_parallel(tickers_list, batch_size=10, max_workers=4):
    """
    Fetches data for multiple tickers using parallel batch processing.
    """
    global shutdown_requested
    
    # Split into batches
    batches = [tickers_list[i:i+batch_size] for i in range(0, len(tickers_list), batch_size)]
    batch_data = [(batch, i+1) for i, batch in enumerate(batches)]
    
    all_results = []
    completed_batches = 0
    total_batches = len(batches)
    
    print(f"Processing {total_batches} batches with {max_workers} parallel workers...")
    print("Press 'q' + Enter to stop processing gracefully...")
    
    try:
        with ProcessPoolExecutor(max_workers=max_workers) as executor:
            # Submit all batches for processing
            futures = [executor.submit(process_single_batch, data) for data in batch_data]
            
            # Process results as they complete
            for future in as_completed(futures):
                if shutdown_requested:
                    print("Shutdown requested. Canceling remaining batches...")
                    # Cancel remaining futures
                    for f in futures:
                        f.cancel()
                    break
                
                try:
                    batch_results, batch_num = future.result()
                    all_results.extend(batch_results)
                    completed_batches += 1
                    
                    # Progress reporting
                    progress = (completed_batches / total_batches) * 100
                    print(f"✓ Batch {batch_num} completed. Progress: {completed_batches}/{total_batches} ({progress:.1f}%) - {len(batch_results)} valid results")
                    
                except Exception as e:
                    print(f"Batch failed: {e}")
                    completed_batches += 1
    
    except KeyboardInterrupt:
        print("\nKeyboard interrupt received. Stopping...")
        shutdown_requested = True
    
    return all_results


def calculate_single_ticker_metrics(ticker, ticker_symbol):
    """
    Calculate metrics for a single ticker object.
    """
    try:
        # Fetch Financial Statements (Annual)
        income_stmt = ticker.income_stmt
        balance_sheet = ticker.balance_sheet
        info = ticker.info

        # Check for empty dataframes or missing info
        if income_stmt.empty or balance_sheet.empty or not info:
            print(f"  Skipping {ticker_symbol}: Missing core financial statements.")
            return None

        # Ensure we have the latest annual data (first column)
        latest_date = income_stmt.columns[0]
        
        # --- 1. Earnings Yield (EY) Calculation: EBIT / Enterprise Value ---
        
        # Try multiple field names for EBIT/Operating Income
        ebit = get_field_value(income_stmt, [
            'Operating Income',
            'OperatingIncome',
            'EBIT',
            'Operating Revenue',
            'OperatingRevenue'
        ], latest_date)
        
        # If EBIT not found, try calculating from other fields
        if ebit is None:
            # Try: Revenue - Operating Expenses
            revenue = get_field_value(income_stmt, [
                'Total Revenue',
                'TotalRevenue',
                'Revenue'
            ], latest_date)
            
            operating_expense = get_field_value(income_stmt, [
                'Operating Expense',
                'OperatingExpense',
                'Cost Of Revenue',
                'CostOfRevenue'
            ], latest_date)
            
            if revenue and operating_expense:
                ebit = revenue - operating_expense
        
        # Enterprise Value (EV) from info
        ev = info.get('enterpriseValue', None)
        
        if ebit and ev and ev != 0:
            earnings_yield = ebit / ev
        else:
            earnings_yield = None
        
        # --- 2. Return on Capital (ROC) Calculation: EBIT / (Working Capital + Net Fixed Assets) ---
        
        # Working Capital = Current Assets - Current Liabilities
        current_assets = get_field_value(balance_sheet, [
            'Current Assets',
            'CurrentAssets',
            'Total Current Assets',
            'TotalCurrentAssets'
        ], latest_date)
        
        current_liabilities = get_field_value(balance_sheet, [
            'Current Liabilities',
            'CurrentLiabilities',
            'Total Current Liabilities',
            'TotalCurrentLiabilities'
        ], latest_date)
        
        working_capital = 0
        if current_assets and current_liabilities:
            working_capital = current_assets - current_liabilities
        
        # Net Fixed Assets (Property, Plant, Equipment)
        fixed_assets = get_field_value(balance_sheet, [
            'Net PPE',
            'NetPPE',
            'Property Plant Equipment Net',
            'PropertyPlantEquipmentNet',
            'Property Plant And Equipment Net',
            'PropertyPlantAndEquipmentNet',
            'Tangible Assets'
        ], latest_date)
        
        if fixed_assets is None:
            fixed_assets = 0
        
        capital_employed = working_capital + fixed_assets
        
        if ebit and capital_employed and capital_employed > 0:
            return_on_capital = ebit / capital_employed
        else:
            return_on_capital = None
        
        # --- Compile Result ---
        
        result = {
            'Ticker': ticker_symbol,
            'Name': info.get('longName', info.get('shortName', 'N/A')),
            'Earnings Yield': earnings_yield * 100 if earnings_yield is not None else None,
            'Return on Capital': return_on_capital * 100 if return_on_capital is not None else None,
            'MarketCap (M)': info.get('marketCap', 0) / 1_000_000 if info.get('marketCap') else 0
        }
        
        print(f"  ✓ {ticker_symbol}: EY={earnings_yield*100:.2f}% ROC={return_on_capital*100:.2f}%" if earnings_yield and return_on_capital else f"  ✗ {ticker_symbol}: Insufficient data")
        
        return result

    except KeyError as e:
        print(f"  KeyError processing {ticker_symbol}. Missing financial data tag: {e}")
        return None
    except Exception as e:
        print(f"  Error processing {ticker_symbol}: {e}")
        return None

# --- Main Screening Logic ---

def screen_stocks(tickers, min_market_cap=1000, batch_size=10, parallel=False, max_workers=4):
    """
    Iterates through the list of tickers, calculates metrics, and ranks them.
    Uses batch processing for faster API calls.
    """
    global shutdown_requested
    
    if parallel:
        print(f"Starting PARALLEL batch analysis for {len(tickers)} tickers (batch size: {batch_size}, workers: {max_workers})...")
        # Get results using parallel batch processing
        results = calculate_magic_metrics_parallel(tickers, batch_size, max_workers)
    else:
        print(f"Starting sequential batch analysis for {len(tickers)} tickers (batch size: {batch_size})...")
        print("Press 'q' + Enter to stop processing gracefully...")
        # Get results using sequential batch processing
        results = calculate_magic_metrics_batch(tickers, batch_size)

    # Convert results to a DataFrame
    df = pd.DataFrame(results)
    
    if df.empty:
        print("No valid data retrieved from any tickers.")
        return pd.DataFrame()
    
    # 1. Clean the data (Drop rows where core metrics could not be calculated)
    df_clean = df.dropna(subset=['Earnings Yield', 'Return on Capital']).copy()
    
    # 2. Apply Market Cap Filter (minimum market cap in millions)
    df_filtered = df_clean[df_clean['MarketCap (M)'] >= min_market_cap]
    
    print(f"\n--- Filtering Results ---")
    print(f"Total Tickers Analyzed: {len(tickers)}")
    print(f"Tickers with valid data: {len(df)}")
    print(f"Tickers passing data check: {len(df_clean)}")
    print(f"Tickers passing Market Cap filter (> ${min_market_cap:,}M): {len(df_filtered)}")
    
    if df_filtered.empty:
        print("No stocks passed the filters and screening criteria.")
        return pd.DataFrame()

    # 3. Apply Magic Formula Ranking
    
    # Rank 1: Earnings Yield (Higher is better, rank=0 is best)
    df_filtered['EY Rank'] = df_filtered['Earnings Yield'].rank(ascending=False, method='min').astype(int)
    
    # Rank 2: Return on Capital (Higher is better, rank=0 is best)
    df_filtered['ROC Rank'] = df_filtered['Return on Capital'].rank(ascending=False, method='min').astype(int)
    
    # Total Rank (Lower is better)
    df_filtered['Total Rank'] = df_filtered['EY Rank'] + df_filtered['ROC Rank']
    
    # Final Sorting
    final_df = df_filtered.sort_values(by='Total Rank', ascending=True)
    
    # Select and rename final columns for readability
    final_df = final_df[['Ticker', 'Name', 'MarketCap (M)', 
                         'Earnings Yield', 'Return on Capital', 
                         'EY Rank', 'ROC Rank', 'Total Rank']]
    
    # Format percentages and Market Cap
    final_df['Earnings Yield'] = final_df['Earnings Yield'].map('{:.2f}%'.format)
    final_df['Return on Capital'] = final_df['Return on Capital'].map('{:.2f}%'.format)
    final_df['MarketCap (M)'] = final_df['MarketCap (M)'].map('{:,.0f}'.format)

    return final_df


def read_tickers_from_file(file_path):
    """
    Reads ticker symbols from a file, one per line.
    Ignores empty lines and lines starting with #.
    """
    tickers = []
    try:
        with open(file_path, 'r') as f:
            for line in f:
                line = line.strip()
                # Skip empty lines and comments
                if line and not line.startswith('#'):
                    tickers.append(line)
        return tickers
    except FileNotFoundError:
        print(f"Error: File '{file_path}' not found.")
        sys.exit(1)
    except Exception as e:
        print(f"Error reading file '{file_path}': {e}")
        sys.exit(1)


def read_exclusion_tickers(file_path):
    """
    Reads ticker symbols to exclude from a file, one per line.
    Returns a set for fast lookup. Returns empty set if file doesn't exist.
    """
    if not file_path:
        return set()
    
    exclusion_tickers = set()
    try:
        with open(file_path, 'r') as f:
            for line in f:
                line = line.strip()
                # Skip empty lines and comments
                if line and not line.startswith('#'):
                    exclusion_tickers.add(line)
        print(f"Loaded {len(exclusion_tickers)} tickers to exclude from {file_path}")
        return exclusion_tickers
    except FileNotFoundError:
        print(f"Warning: Exclusion file '{file_path}' not found. No tickers will be excluded.")
        return set()
    except Exception as e:
        print(f"Warning: Error reading exclusion file '{file_path}': {e}")
        return set()


def filter_tickers(tickers, exclusion_tickers):
    """
    Filters out excluded tickers from the main ticker list.
    """
    if not exclusion_tickers:
        return tickers
    
    filtered_tickers = [ticker for ticker in tickers if ticker not in exclusion_tickers]
    excluded_count = len(tickers) - len(filtered_tickers)
    
    if excluded_count > 0:
        print(f"Excluded {excluded_count} tickers from analysis")
    
    return filtered_tickers


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description='Screen stocks using the Magic Formula approach.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python stock_screener.py tickers.txt
  python stock_screener.py tickers.txt --min-market-cap 500
  python stock_screener.py tickers.txt --batch-size 20
  python stock_screener.py tickers.txt --exclude-file tickers_to_exclude.txt
  python stock_screener.py tickers.txt --parallel --max-workers 6
        """
    )
    
    parser.add_argument(
        'ticker_file',
        help='Path to file containing ticker symbols (one per line)'
    )
    
    parser.add_argument(
        '--min-market-cap',
        type=float,
        default=1000,
        help='Minimum market cap in millions (default: 1000)'
    )
    
    parser.add_argument(
        '--batch-size',
        type=int,
        default=10,
        help='Number of tickers to process in each batch (default: 10)'
    )
    
    parser.add_argument(
        '--exclude-file',
        type=str,
        help='Path to file containing ticker symbols to exclude (one per line)'
    )
    
    parser.add_argument(
        '--parallel',
        action='store_true',
        help='Use parallel processing for faster execution'
    )
    
    parser.add_argument(
        '--max-workers',
        type=int,
        default=4,
        help='Number of parallel workers (default: 4)'
    )
    
    args = parser.parse_args()
    
    # Read tickers from file
    tickers = read_tickers_from_file(args.ticker_file)
    
    if not tickers:
        print("Error: No valid tickers found in the file.")
        sys.exit(1)
    
    print(f"Loaded {len(tickers)} tickers from {args.ticker_file}")
    
    # Read exclusion tickers if provided
    exclusion_tickers = read_exclusion_tickers(args.exclude_file)
    
    # Filter out excluded tickers
    tickers = filter_tickers(tickers, exclusion_tickers)
    
    if not tickers:
        print("Error: No tickers remaining after exclusions.")
        sys.exit(1)
    
    print(f"Processing {len(tickers)} tickers after exclusions")
    
    # Set up signal handlers for graceful shutdown
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Start keyboard monitoring thread (only for non-parallel mode)
    if not args.parallel:
        keyboard_thread = threading.Thread(target=monitor_keyboard_input, daemon=True)
        keyboard_thread.start()
    
    # Run the screening
    ranked_stocks = screen_stocks(
        tickers, 
        min_market_cap=args.min_market_cap, 
        batch_size=args.batch_size,
        parallel=args.parallel,
        max_workers=args.max_workers
    )
    
    if shutdown_requested:
        print("\n\nProcessing was interrupted. Showing results for completed batches:")
    
    if not ranked_stocks.empty:
        print("\n\n--- Top Ranked Stocks (Based on Magic Formula Metrics) ---")
        print(ranked_stocks.to_markdown(index=False))
    else:
        print("\nNo results to display.")