"""
Data Enrichment from Free Sources
Aggregates data from multiple free APIs and web sources
"""

import os
import requests
from typing import Dict, Optional, List
from datetime import datetime, timedelta
from loguru import logger
from bs4 import BeautifulSoup
import json
import pandas as pd
import numpy as np


class DataEnrichment:
    """Pull data from free sources to enrich company analysis"""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
        })
        self.alpha_vantage_key = os.getenv('ALPHA_VANTAGE_KEY', '')  # Free tier: 25 calls/day
        self.fmp_api_key = os.getenv('FMP_API_KEY', '')  # Financial Modeling Prep (free tier: 250 calls/day)
        self.marketaux_api_key = os.getenv('MARKETAUX_API_KEY', '')  # Marketaux (free tier: 100 calls/day)

    def enrich_company_data(self, ticker: str) -> Dict:
        """
        Gather additional data from free sources

        Returns comprehensive dict with:
        - finviz_data: Technical indicators, institutional ownership
        - alpha_vantage: Fundamentals, earnings history
        - insider_trades: Recent insider transactions
        - earnings_calendar: Upcoming earnings date
        - analyst_ratings: Consensus ratings
        - social_sentiment: Social media indicators
        - reddit_sentiment: Reddit mentions and sentiment
        - google_trends: Search interest trends
        - short_interest: Short float and days to cover
        - technical_indicators: TA-Lib indicators (RSI, MACD, Bollinger Bands)
        - analyst_estimates: Price targets, upgrades, earnings estimates
        - unusual_volume: Volume analysis and accumulation signals
        """
        enriched = {}

        if not ticker:
            return enriched

        # Finviz data (screener info)
        try:
            enriched['finviz'] = self._get_finviz_data(ticker)
        except Exception as e:
            logger.debug(f"Finviz data failed for {ticker}: {e}")

        # Alpha Vantage data (if API key available)
        if self.alpha_vantage_key:
            try:
                enriched['alpha_vantage'] = self._get_alpha_vantage_data(ticker)
            except Exception as e:
                logger.debug(f"Alpha Vantage failed for {ticker}: {e}")

        # Earnings calendar
        try:
            enriched['earnings'] = self._get_earnings_calendar(ticker)
        except Exception as e:
            logger.debug(f"Earnings calendar failed for {ticker}: {e}")

        # Insider trades aggregation
        try:
            enriched['insider_summary'] = self._get_insider_summary(ticker)
        except Exception as e:
            logger.debug(f"Insider summary failed for {ticker}: {e}")

        # Reddit sentiment
        try:
            enriched['reddit_sentiment'] = self._get_reddit_sentiment(ticker)
        except Exception as e:
            logger.debug(f"Reddit sentiment failed for {ticker}: {e}")

        # Google Trends
        try:
            enriched['google_trends'] = self._get_google_trends(ticker)
        except Exception as e:
            logger.debug(f"Google Trends failed for {ticker}: {e}")

        # Short interest data
        try:
            enriched['short_interest'] = self._get_short_interest(ticker)
        except Exception as e:
            logger.debug(f"Short interest failed for {ticker}: {e}")

        # Technical indicators (TA-Lib)
        try:
            enriched['technical_indicators'] = self._get_technical_indicators(ticker)
        except Exception as e:
            logger.debug(f"Technical indicators failed for {ticker}: {e}")

        # Analyst estimates (Financial Modeling Prep)
        if self.fmp_api_key:
            try:
                enriched['analyst_estimates'] = self._get_analyst_estimates(ticker)
            except Exception as e:
                logger.debug(f"Analyst estimates failed for {ticker}: {e}")

        # Unusual volume detection
        try:
            enriched['unusual_volume'] = self._detect_unusual_volume(ticker)
        except Exception as e:
            logger.debug(f"Unusual volume detection failed for {ticker}: {e}")

        # StockTwits sentiment
        try:
            enriched['stocktwits_sentiment'] = self._get_stocktwits_sentiment(ticker)
        except Exception as e:
            logger.debug(f"StockTwits sentiment failed for {ticker}: {e}")

        # Multi-source news sentiment
        if self.marketaux_api_key:
            try:
                enriched['news_sentiment'] = self._get_news_sentiment(ticker)
            except Exception as e:
                logger.debug(f"News sentiment failed for {ticker}: {e}")

        # 13F institutional holdings
        try:
            enriched['institutional_holdings'] = self._get_institutional_holdings(ticker)
        except Exception as e:
            logger.debug(f"Institutional holdings failed for {ticker}: {e}")

        # Sector rotation analysis
        try:
            enriched['sector_rotation'] = self._analyze_sector_rotation(ticker)
        except Exception as e:
            logger.debug(f"Sector rotation analysis failed for {ticker}: {e}")

        return enriched

    def _get_finviz_data(self, ticker: str) -> Optional[Dict]:
        """Scrape Finviz for fundamental and technical data"""
        try:
            url = f"https://finviz.com/quote.ashx?t={ticker}"
            response = self.session.get(url, timeout=10)
            response.raise_for_status()

            soup = BeautifulSoup(response.content, 'html.parser')

            # Parse the fundamental table
            data = {}

            # Find all table rows
            tables = soup.find_all('table', class_='snapshot-table2')
            if not tables:
                return None

            for table in tables:
                rows = table.find_all('tr')
                for row in rows:
                    cols = row.find_all('td')
                    for i in range(0, len(cols), 2):
                        if i + 1 < len(cols):
                            key = cols[i].get_text(strip=True)
                            value = cols[i + 1].get_text(strip=True)
                            data[key] = value

            # Extract key metrics
            return {
                'market_cap': data.get('Market Cap'),
                'pe_ratio': data.get('P/E'),
                'forward_pe': data.get('Forward P/E'),
                'peg_ratio': data.get('PEG'),
                'price_to_sales': data.get('P/S'),
                'price_to_book': data.get('P/B'),
                'debt_to_equity': data.get('Debt/Eq'),
                'roa': data.get('ROA'),
                'roe': data.get('ROE'),
                'insider_ownership': data.get('Insider Own'),
                'insider_transactions': data.get('Insider Trans'),
                'institutional_ownership': data.get('Inst Own'),
                'institutional_transactions': data.get('Inst Trans'),
                'short_float': data.get('Short Float'),
                'analyst_recommendation': data.get('Recom'),
                'target_price': data.get('Target Price'),
                'rsi': data.get('RSI (14)'),
                'relative_volume': data.get('Rel Volume'),
                'avg_volume': data.get('Avg Volume'),
                'earnings_date': data.get('Earnings')
            }

        except Exception as e:
            logger.debug(f"Finviz scraping failed: {e}")
            return None

    def _get_alpha_vantage_data(self, ticker: str) -> Optional[Dict]:
        """Fetch company fundamentals from Alpha Vantage API (free tier: 25 calls/day)"""
        if not self.alpha_vantage_key:
            return None

        try:
            # Company Overview endpoint
            url = f"https://www.alphavantage.co/query?function=OVERVIEW&symbol={ticker}&apikey={self.alpha_vantage_key}"
            response = self.session.get(url, timeout=10)
            response.raise_for_status()

            data = response.json()

            # Check if we got valid data
            if not data or 'Symbol' not in data:
                logger.debug(f"No Alpha Vantage data for {ticker}")
                return None

            # Extract key metrics
            return {
                'market_cap': data.get('MarketCapitalization'),
                'pe_ratio': data.get('PERatio'),
                'peg_ratio': data.get('PEGRatio'),
                'book_value': data.get('BookValue'),
                'dividend_yield': data.get('DividendYield'),
                'eps': data.get('EPS'),
                'revenue_ttm': data.get('RevenueTTM'),
                'profit_margin': data.get('ProfitMargin'),
                'operating_margin': data.get('OperatingMarginTTM'),
                'roe': data.get('ReturnOnEquityTTM'),
                'roa': data.get('ReturnOnAssetsTTM'),
                'revenue_growth_yoy': data.get('QuarterlyRevenueGrowthYOY'),
                'earnings_growth_yoy': data.get('QuarterlyEarningsGrowthYOY'),
                'target_price': data.get('AnalystTargetPrice'),
                'shares_outstanding': data.get('SharesOutstanding'),
                'beta': data.get('Beta'),
                '52_week_high': data.get('52WeekHigh'),
                '52_week_low': data.get('52WeekLow'),
                'description': data.get('Description', '')[:300]
            }

        except Exception as e:
            logger.debug(f"Alpha Vantage API failed for {ticker}: {e}")
            return None

    def _get_earnings_calendar(self, ticker: str) -> Optional[Dict]:
        """Scrape earnings calendar from Yahoo Finance"""
        try:
            # Yahoo Finance provides earnings dates on the quote page
            url = f"https://finance.yahoo.com/quote/{ticker}"
            response = self.session.get(url, timeout=10)
            response.raise_for_status()

            soup = BeautifulSoup(response.content, 'html.parser')

            # Look for earnings date in the page
            earnings_info = {}

            # Find earnings date from the quote stats
            for span in soup.find_all('span'):
                text = span.get_text()
                if 'Earnings Date' in text:
                    parent = span.find_parent('td')
                    if parent:
                        next_td = parent.find_next_sibling('td')
                        if next_td:
                            earnings_info['next_earnings_date'] = next_td.get_text(strip=True)

            return earnings_info if earnings_info else None

        except Exception as e:
            logger.debug(f"Earnings calendar scraping failed for {ticker}: {e}")
            return None

    def _get_insider_summary(self, ticker: str) -> Optional[Dict]:
        """Scrape insider trading summary from OpenInsider"""
        try:
            # OpenInsider.com provides free insider trading data
            url = f"http://openinsider.com/screener?s={ticker}"
            response = self.session.get(url, timeout=10)
            response.raise_for_status()

            soup = BeautifulSoup(response.content, 'html.parser')

            # Parse the insider trades table
            trades = []
            table = soup.find('table', class_='tinytable')

            if table:
                rows = table.find_all('tr')[1:]  # Skip header

                for row in rows[:5]:  # Get last 5 trades
                    cols = row.find_all('td')
                    if len(cols) >= 8:
                        trade = {
                            'date': cols[1].get_text(strip=True),
                            'insider': cols[2].get_text(strip=True),
                            'title': cols[3].get_text(strip=True),
                            'trade_type': cols[4].get_text(strip=True),
                            'shares': cols[6].get_text(strip=True),
                            'value': cols[7].get_text(strip=True)
                        }
                        trades.append(trade)

            if trades:
                # Calculate summary stats
                buys = sum(1 for t in trades if 'Buy' in t.get('trade_type', ''))
                sells = sum(1 for t in trades if 'Sale' in t.get('trade_type', ''))

                return {
                    'recent_trades': trades,
                    'total_buys': buys,
                    'total_sells': sells,
                    'net_sentiment': 'Bullish' if buys > sells else 'Bearish' if sells > buys else 'Neutral'
                }

            return None

        except Exception as e:
            logger.debug(f"Insider summary scraping failed for {ticker}: {e}")
            return None

    def _get_reddit_sentiment(self, ticker: str) -> Optional[Dict]:
        """Scrape Reddit mentions from r/wallstreetbets and r/stocks"""
        try:
            # Use Reddit JSON API (no auth needed for public data)
            subreddits = ['wallstreetbets', 'stocks', 'investing']
            mentions = []
            total_upvotes = 0
            total_comments = 0

            for subreddit in subreddits:
                try:
                    url = f"https://www.reddit.com/r/{subreddit}/search.json?q=${ticker}&sort=new&limit=10&t=week"
                    headers = {'User-Agent': self.session.headers['User-Agent']}
                    response = requests.get(url, headers=headers, timeout=5)

                    if response.status_code == 200:
                        data = response.json()
                        posts = data.get('data', {}).get('children', [])

                        for post in posts:
                            post_data = post.get('data', {})
                            mentions.append({
                                'subreddit': subreddit,
                                'title': post_data.get('title', '')[:100],
                                'upvotes': post_data.get('ups', 0),
                                'comments': post_data.get('num_comments', 0),
                                'created': post_data.get('created_utc')
                            })
                            total_upvotes += post_data.get('ups', 0)
                            total_comments += post_data.get('num_comments', 0)
                except Exception as e:
                    logger.debug(f"Failed to fetch from r/{subreddit}: {e}")
                    continue

            if mentions:
                # Calculate sentiment from upvotes and engagement
                avg_upvotes = total_upvotes / len(mentions) if mentions else 0
                sentiment = 'Bullish' if avg_upvotes > 100 else 'Neutral' if avg_upvotes > 10 else 'Low Interest'

                return {
                    'mention_count': len(mentions),
                    'total_upvotes': total_upvotes,
                    'total_comments': total_comments,
                    'avg_upvotes': avg_upvotes,
                    'sentiment': sentiment,
                    'top_posts': mentions[:3]  # Top 3 mentions
                }

            return None
        except Exception as e:
            logger.debug(f"Reddit sentiment scraping failed: {e}")
            return None

    def _get_google_trends(self, ticker: str) -> Optional[Dict]:
        """Get Google Trends interest for ticker symbol"""
        try:
            # Use unofficial trends API or scraping
            # For now, use a simple approach - check if trend data is available
            url = f"https://trends.google.com/trends/api/widgetdata/multiline?req=%7B%22time%22%3A%22now%201-d%22%2C%22resolution%22%3A%22HOUR%22%2C%22locale%22%3A%22en-US%22%2C%22comparisonItem%22%3A%5B%7B%22geo%22%3A%7B%7D%2C%22complexKeywordsRestriction%22%3A%7B%22keyword%22%3A%5B%7B%22type%22%3A%22BROAD%22%2C%22value%22%3A%22{ticker}%22%7D%5D%7D%7D%5D%2C%22requestOptions%22%3A%7B%22property%22%3A%22%22%2C%22backend%22%3A%22IZG%22%2C%22category%22%3A0%7D%7D"

            response = self.session.get(url, timeout=5)

            # Basic check - if we get data, there's search interest
            if response.status_code == 200 and len(response.text) > 100:
                # Parse simple metrics
                interest_level = 'High' if 'data' in response.text else 'Low'
                return {
                    'interest_level': interest_level,
                    'searched_recently': True
                }

            return {'interest_level': 'Low', 'searched_recently': False}

        except Exception as e:
            logger.debug(f"Google Trends failed: {e}")
            return None

    def _get_short_interest(self, ticker: str) -> Optional[Dict]:
        """Get short interest data from free sources"""
        try:
            # Try to get from Finviz first (we already scrape this)
            # Or use Yahoo Finance
            import yfinance as yf
            stock = yf.Ticker(ticker)
            info = stock.info

            short_percent = info.get('shortPercentOfFloat')
            shares_short = info.get('sharesShort')
            short_ratio = info.get('shortRatio')  # Days to cover

            if short_percent or shares_short:
                # Determine if heavily shorted
                is_heavily_shorted = False
                if short_percent and short_percent > 0.15:  # 15%+
                    is_heavily_shorted = True

                return {
                    'short_percent_float': short_percent * 100 if short_percent else None,
                    'shares_short': shares_short,
                    'days_to_cover': short_ratio,
                    'is_heavily_shorted': is_heavily_shorted,
                    'squeeze_potential': 'High' if is_heavily_shorted and short_ratio and short_ratio > 5 else 'Low'
                }

            return None

        except Exception as e:
            logger.debug(f"Short interest data failed: {e}")
            return None

    def _get_technical_indicators(self, ticker: str) -> Optional[Dict]:
        """Calculate technical indicators using TA-Lib"""
        try:
            import yfinance as yf
            try:
                import talib
            except ImportError:
                logger.debug("TA-Lib not installed - skipping technical indicators")
                return None

            # Fetch historical data (60 days for indicators)
            stock = yf.Ticker(ticker)
            hist = stock.history(period='60d')

            if hist.empty or len(hist) < 20:
                return None

            close = hist['Close'].values
            high = hist['High'].values
            low = hist['Low'].values
            volume = hist['Volume'].values

            indicators = {}

            # RSI (Relative Strength Index)
            rsi = talib.RSI(close, timeperiod=14)
            current_rsi = rsi[-1]
            if not pd.isna(current_rsi):
                indicators['rsi'] = float(current_rsi)
                if current_rsi < 30:
                    indicators['rsi_signal'] = 'Oversold'
                elif current_rsi > 70:
                    indicators['rsi_signal'] = 'Overbought'
                else:
                    indicators['rsi_signal'] = 'Neutral'

            # MACD (Moving Average Convergence Divergence)
            macd, signal, hist_macd = talib.MACD(close, fastperiod=12, slowperiod=26, signalperiod=9)
            if not pd.isna(macd[-1]) and not pd.isna(signal[-1]):
                indicators['macd'] = float(macd[-1])
                indicators['macd_signal'] = float(signal[-1])
                indicators['macd_histogram'] = float(hist_macd[-1])

                # MACD crossover detection
                if macd[-1] > signal[-1] and macd[-2] <= signal[-2]:
                    indicators['macd_crossover'] = 'Bullish'
                elif macd[-1] < signal[-1] and macd[-2] >= signal[-2]:
                    indicators['macd_crossover'] = 'Bearish'
                else:
                    indicators['macd_crossover'] = 'None'

            # Bollinger Bands
            upper, middle, lower = talib.BBANDS(close, timeperiod=20, nbdevup=2, nbdevdn=2)
            current_price = close[-1]
            if not pd.isna(upper[-1]) and not pd.isna(lower[-1]):
                indicators['bb_upper'] = float(upper[-1])
                indicators['bb_middle'] = float(middle[-1])
                indicators['bb_lower'] = float(lower[-1])

                # Price position relative to bands
                bb_width = (upper[-1] - lower[-1]) / middle[-1] * 100
                indicators['bb_width_pct'] = float(bb_width)

                if current_price > upper[-1]:
                    indicators['bb_signal'] = 'Above Upper Band (Overbought)'
                elif current_price < lower[-1]:
                    indicators['bb_signal'] = 'Below Lower Band (Oversold)'
                elif current_price > middle[-1]:
                    indicators['bb_signal'] = 'Above Middle (Bullish)'
                else:
                    indicators['bb_signal'] = 'Below Middle (Bearish)'

            # Moving Averages
            sma_20 = talib.SMA(close, timeperiod=20)
            sma_50 = talib.SMA(close, timeperiod=50)
            if not pd.isna(sma_20[-1]):
                indicators['sma_20'] = float(sma_20[-1])
                indicators['price_vs_sma20'] = 'Above' if current_price > sma_20[-1] else 'Below'
            if not pd.isna(sma_50[-1]):
                indicators['sma_50'] = float(sma_50[-1])
                indicators['price_vs_sma50'] = 'Above' if current_price > sma_50[-1] else 'Below'

            # Support and Resistance (simple calculation using recent highs/lows)
            recent_high = float(high[-20:].max())
            recent_low = float(low[-20:].min())
            indicators['resistance_level'] = recent_high
            indicators['support_level'] = recent_low

            # Distance from support/resistance
            dist_to_resistance = (recent_high - current_price) / current_price * 100
            dist_to_support = (current_price - recent_low) / current_price * 100
            indicators['distance_to_resistance_pct'] = float(dist_to_resistance)
            indicators['distance_to_support_pct'] = float(dist_to_support)

            # Breakout detection
            if current_price >= recent_high * 0.99:  # Within 1% of resistance
                indicators['breakout_signal'] = 'Near Resistance Breakout'
            elif current_price <= recent_low * 1.01:  # Within 1% of support
                indicators['breakout_signal'] = 'Near Support Breakdown'
            else:
                indicators['breakout_signal'] = 'No Breakout Signal'

            return indicators if indicators else None

        except Exception as e:
            logger.debug(f"Technical indicators calculation failed: {e}")
            return None

    def _get_analyst_estimates(self, ticker: str) -> Optional[Dict]:
        """Get analyst estimates and price targets from Financial Modeling Prep API"""
        if not self.fmp_api_key:
            return None

        try:
            estimates = {}

            # Price Target endpoint (free tier)
            url = f"https://financialmodelingprep.com/api/v4/price-target?symbol={ticker}&apikey={self.fmp_api_key}"
            response = self.session.get(url, timeout=10)
            response.raise_for_status()

            price_targets = response.json()
            if price_targets and len(price_targets) > 0:
                # Get most recent target
                latest = price_targets[0]
                estimates['analyst_name'] = latest.get('analystName')
                estimates['price_target'] = latest.get('priceTarget')
                estimates['price_when_posted'] = latest.get('priceWhenPosted')
                estimates['published_date'] = latest.get('publishedDate')

                # Calculate upside
                if latest.get('priceTarget') and latest.get('priceWhenPosted'):
                    upside = (latest['priceTarget'] - latest['priceWhenPosted']) / latest['priceWhenPosted'] * 100
                    estimates['implied_upside_pct'] = float(upside)

            # Upgrades/Downgrades (free tier)
            url = f"https://financialmodelingprep.com/api/v4/upgrades-downgrades?symbol={ticker}&apikey={self.fmp_api_key}"
            response = self.session.get(url, timeout=10)
            response.raise_for_status()

            upgrades = response.json()
            if upgrades and len(upgrades) > 0:
                # Get recent upgrades/downgrades (last 5)
                recent_changes = []
                for change in upgrades[:5]:
                    recent_changes.append({
                        'firm': change.get('gradingCompany'),
                        'action': change.get('action'),
                        'from_grade': change.get('previousGrade'),
                        'to_grade': change.get('newGrade'),
                        'date': change.get('publishedDate')
                    })

                estimates['recent_rating_changes'] = recent_changes

                # Count recent upgrades vs downgrades (last 30 days)
                from datetime import datetime, timedelta
                thirty_days_ago = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')

                recent_upgrades = sum(1 for u in upgrades if u.get('action') == 'upgrade' and u.get('publishedDate', '') >= thirty_days_ago)
                recent_downgrades = sum(1 for u in upgrades if u.get('action') == 'downgrade' and u.get('publishedDate', '') >= thirty_days_ago)

                estimates['upgrades_last_30d'] = recent_upgrades
                estimates['downgrades_last_30d'] = recent_downgrades

                if recent_upgrades > recent_downgrades:
                    estimates['analyst_sentiment'] = 'Bullish'
                elif recent_downgrades > recent_upgrades:
                    estimates['analyst_sentiment'] = 'Bearish'
                else:
                    estimates['analyst_sentiment'] = 'Neutral'

            # Analyst Consensus (free tier)
            url = f"https://financialmodelingprep.com/api/v3/analyst-stock-recommendations/{ticker}?apikey={self.fmp_api_key}"
            response = self.session.get(url, timeout=10)
            response.raise_for_status()

            consensus = response.json()
            if consensus and len(consensus) > 0:
                latest_consensus = consensus[0]
                estimates['consensus_buy'] = latest_consensus.get('analystRatingsbuy')
                estimates['consensus_hold'] = latest_consensus.get('analystRatingsHold')
                estimates['consensus_sell'] = latest_consensus.get('analystRatingsSell')
                estimates['consensus_strong_buy'] = latest_consensus.get('analystRatingsStrongBuy')
                estimates['consensus_strong_sell'] = latest_consensus.get('analystRatingsStrongSell')

            return estimates if estimates else None

        except Exception as e:
            logger.debug(f"Analyst estimates failed for {ticker}: {e}")
            return None

    def _detect_unusual_volume(self, ticker: str) -> Optional[Dict]:
        """Detect unusual volume patterns that may indicate accumulation"""
        try:
            import yfinance as yf
            import numpy as np

            stock = yf.Ticker(ticker)
            hist = stock.history(period='60d')

            if hist.empty or len(hist) < 20:
                return None

            volumes = hist['Volume'].values
            current_volume = volumes[-1]

            # Calculate average volume (20-day)
            avg_volume_20d = np.mean(volumes[-20:])

            # Calculate volume z-score (standard deviations from mean)
            volume_std = np.std(volumes[-20:])
            if volume_std > 0:
                volume_zscore = (current_volume - avg_volume_20d) / volume_std
            else:
                volume_zscore = 0

            result = {
                'current_volume': int(current_volume),
                'avg_volume_20d': int(avg_volume_20d),
                'volume_ratio': float(current_volume / avg_volume_20d) if avg_volume_20d > 0 else 0,
                'volume_zscore': float(volume_zscore)
            }

            # Volume classification
            if volume_zscore > 2:
                result['volume_signal'] = 'Extremely High Volume'
                result['is_unusual'] = True
            elif volume_zscore > 1:
                result['volume_signal'] = 'High Volume'
                result['is_unusual'] = True
            elif volume_zscore < -1:
                result['volume_signal'] = 'Low Volume'
                result['is_unusual'] = False
            else:
                result['volume_signal'] = 'Normal Volume'
                result['is_unusual'] = False

            # Accumulation/Distribution detection (simple OBV-like)
            # Calculate if volume is increasing with price (accumulation)
            prices = hist['Close'].values
            price_changes = np.diff(prices[-5:])  # Last 5 days
            volume_changes = np.diff(volumes[-5:])

            # Check if volume increases on up days (accumulation)
            up_days = price_changes > 0
            if np.sum(up_days) > 0:
                avg_volume_up_days = np.mean(volumes[-5:][1:][up_days])
                avg_volume_down_days = np.mean(volumes[-5:][1:][~up_days]) if np.sum(~up_days) > 0 else avg_volume_up_days

                if avg_volume_up_days > avg_volume_down_days * 1.2:  # 20% higher on up days
                    result['accumulation_signal'] = 'Accumulation Detected'
                elif avg_volume_down_days > avg_volume_up_days * 1.2:
                    result['accumulation_signal'] = 'Distribution Detected'
                else:
                    result['accumulation_signal'] = 'Neutral'
            else:
                result['accumulation_signal'] = 'Neutral'

            return result

        except Exception as e:
            logger.debug(f"Unusual volume detection failed: {e}")
            return None

    def _get_stocktwits_sentiment(self, ticker: str) -> Optional[Dict]:
        """Scrape StockTwits for retail sentiment"""
        try:
            # StockTwits API v2 (no auth required for basic data)
            url = f"https://api.stocktwits.com/api/2/streams/symbol/{ticker}.json"
            response = self.session.get(url, timeout=10)

            if response.status_code != 200:
                return None

            data = response.json()
            messages = data.get('messages', [])

            if not messages:
                return None

            # Analyze sentiment from messages
            bullish_count = 0
            bearish_count = 0
            total_messages = len(messages)

            top_messages = []

            for msg in messages[:30]:  # Analyze top 30 messages
                entities = msg.get('entities', {})
                sentiment = entities.get('sentiment', {})

                if sentiment:
                    basic = sentiment.get('basic')
                    if basic == 'Bullish':
                        bullish_count += 1
                    elif basic == 'Bearish':
                        bearish_count += 1

                # Collect top messages
                if len(top_messages) < 3:
                    top_messages.append({
                        'body': msg.get('body', '')[:100],
                        'created_at': msg.get('created_at'),
                        'sentiment': sentiment.get('basic', 'Unknown'),
                        'likes': msg.get('likes', {}).get('total', 0)
                    })

            # Calculate sentiment score
            total_sentiment_msgs = bullish_count + bearish_count
            if total_sentiment_msgs > 0:
                bullish_pct = (bullish_count / total_sentiment_msgs) * 100
                bearish_pct = (bearish_count / total_sentiment_msgs) * 100
            else:
                bullish_pct = 0
                bearish_pct = 0

            # Determine overall sentiment
            if bullish_pct > 60:
                overall = 'Very Bullish'
            elif bullish_pct > 50:
                overall = 'Bullish'
            elif bearish_pct > 60:
                overall = 'Very Bearish'
            elif bearish_pct > 50:
                overall = 'Bearish'
            else:
                overall = 'Neutral'

            return {
                'total_messages': total_messages,
                'bullish_count': bullish_count,
                'bearish_count': bearish_count,
                'bullish_pct': bullish_pct,
                'bearish_pct': bearish_pct,
                'overall_sentiment': overall,
                'top_messages': top_messages
            }

        except Exception as e:
            logger.debug(f"StockTwits sentiment failed: {e}")
            return None

    def _get_news_sentiment(self, ticker: str) -> Optional[Dict]:
        """Aggregate news sentiment from multiple free sources"""
        if not self.marketaux_api_key:
            return None

        try:
            # Marketaux API (free tier: 100 calls/day)
            url = f"https://api.marketaux.com/v1/news/all?symbols={ticker}&filter_entities=true&language=en&api_token={self.marketaux_api_key}"
            response = self.session.get(url, timeout=10)
            response.raise_for_status()

            data = response.json()
            articles = data.get('data', [])

            if not articles:
                return None

            # Analyze sentiment from articles
            sentiment_scores = []
            positive_count = 0
            negative_count = 0
            neutral_count = 0

            top_headlines = []

            for article in articles[:10]:  # Analyze top 10 articles
                # Get sentiment from article entities
                entities = article.get('entities', [])
                for entity in entities:
                    if entity.get('symbol') == ticker:
                        sentiment_score = entity.get('sentiment_score', 0)
                        sentiment_scores.append(sentiment_score)

                        if sentiment_score > 0.2:
                            positive_count += 1
                        elif sentiment_score < -0.2:
                            negative_count += 1
                        else:
                            neutral_count += 1

                        break

                # Collect top headlines
                if len(top_headlines) < 3:
                    top_headlines.append({
                        'title': article.get('title', '')[:100],
                        'published_at': article.get('published_at'),
                        'source': article.get('source'),
                        'url': article.get('url')
                    })

            # Calculate average sentiment
            if sentiment_scores:
                avg_sentiment = sum(sentiment_scores) / len(sentiment_scores)
            else:
                avg_sentiment = 0

            # Determine overall sentiment
            if avg_sentiment > 0.3:
                overall = 'Very Positive'
            elif avg_sentiment > 0.1:
                overall = 'Positive'
            elif avg_sentiment < -0.3:
                overall = 'Very Negative'
            elif avg_sentiment < -0.1:
                overall = 'Negative'
            else:
                overall = 'Neutral'

            return {
                'total_articles': len(articles),
                'avg_sentiment_score': avg_sentiment,
                'positive_count': positive_count,
                'negative_count': negative_count,
                'neutral_count': neutral_count,
                'overall_sentiment': overall,
                'top_headlines': top_headlines
            }

        except Exception as e:
            logger.debug(f"News sentiment API failed: {e}")
            return None

    def _get_institutional_holdings(self, ticker: str) -> Optional[Dict]:
        """Get institutional holdings from 13F filings using edgartools"""
        try:
            # Use edgartools to fetch recent 13F data
            # This requires the edgartools package which is already installed
            from edgar import Company
            from edgar.financials import Financials

            # Get company by ticker
            try:
                company = Company.get_by_ticker(ticker)
            except:
                return None

            if not company:
                return None

            # Get recent 13F filings (institutional ownership reports)
            # Note: 13F filings are filed by institutions, not companies
            # So we need to look for filings that mention this ticker
            # This is a simplified approach - could be expanded with proper 13F parsing

            # For now, use yfinance to get institutional holders
            import yfinance as yf
            stock = yf.Ticker(ticker)
            institutional_holders = stock.institutional_holders

            if institutional_holders is None or institutional_holders.empty:
                return None

            # Parse institutional holders
            top_holders = []
            total_shares = 0
            total_value = 0

            for idx, row in institutional_holders.head(10).iterrows():
                holder = {
                    'holder': row.get('Holder', 'Unknown'),
                    'shares': row.get('Shares', 0),
                    'date_reported': str(row.get('Date Reported', '')),
                    'pct_out': row.get('% Out', 0),
                    'value': row.get('Value', 0)
                }
                top_holders.append(holder)
                total_shares += holder['shares']
                total_value += holder['value']

            # Calculate metrics
            pct_institutional = institutional_holders['% Out'].sum() if '% Out' in institutional_holders.columns else 0

            return {
                'top_10_holders': top_holders,
                'total_institutional_shares': int(total_shares),
                'total_institutional_value': int(total_value),
                'pct_institutional_ownership': float(pct_institutional),
                'num_institutions': len(institutional_holders)
            }

        except Exception as e:
            logger.debug(f"Institutional holdings failed for {ticker}: {e}")
            return None

    def _analyze_sector_rotation(self, ticker: str) -> Optional[Dict]:
        """Analyze sector rotation and momentum using sector ETFs"""
        try:
            import yfinance as yf

            # Get company's sector first
            stock = yf.Ticker(ticker)
            info = stock.info
            company_sector = info.get('sector', 'Unknown')

            if company_sector == 'Unknown':
                return None

            # Map sectors to sector ETFs (SPDR Select Sector ETFs)
            sector_etfs = {
                'Technology': 'XLK',
                'Healthcare': 'XLV',
                'Financials': 'XLF',
                'Consumer Cyclical': 'XLY',
                'Consumer Defensive': 'XLP',
                'Industrials': 'XLI',
                'Energy': 'XLE',
                'Utilities': 'XLU',
                'Real Estate': 'XLRE',
                'Basic Materials': 'XLB',
                'Communication Services': 'XLC'
            }

            # Get company's sector ETF
            company_etf = sector_etfs.get(company_sector)
            if not company_etf:
                return None

            # Download recent data for all sector ETFs (30 days)
            period = '30d'
            sector_performance = {}

            for sector, etf in sector_etfs.items():
                try:
                    etf_ticker = yf.Ticker(etf)
                    hist = etf_ticker.history(period=period)

                    if not hist.empty and len(hist) >= 2:
                        # Calculate performance
                        start_price = hist['Close'].iloc[0]
                        end_price = hist['Close'].iloc[-1]
                        performance = ((end_price - start_price) / start_price) * 100

                        # Calculate momentum (5-day vs 20-day avg)
                        if len(hist) >= 20:
                            recent_5d = hist['Close'].tail(5).mean()
                            recent_20d = hist['Close'].tail(20).mean()
                            momentum = ((recent_5d - recent_20d) / recent_20d) * 100
                        else:
                            momentum = 0

                        sector_performance[sector] = {
                            'etf': etf,
                            'performance_30d': performance,
                            'momentum': momentum,
                            'current_price': float(end_price)
                        }
                except Exception as e:
                    logger.debug(f"Failed to fetch {etf}: {e}")
                    continue

            if not sector_performance:
                return None

            # Sort sectors by performance
            sorted_sectors = sorted(
                sector_performance.items(),
                key=lambda x: x[1]['performance_30d'],
                reverse=True
            )

            # Find company's sector rank
            company_sector_rank = 0
            for idx, (sector, data) in enumerate(sorted_sectors):
                if sector == company_sector:
                    company_sector_rank = idx + 1
                    break

            # Identify top performing sectors (top 3)
            top_sectors = sorted_sectors[:3]
            bottom_sectors = sorted_sectors[-3:]

            # Determine if company's sector is hot or cold
            total_sectors = len(sorted_sectors)
            if company_sector_rank <= 3:
                sector_status = 'Hot Sector (Top 3)'
            elif company_sector_rank <= total_sectors // 3:
                sector_status = 'Strong Sector'
            elif company_sector_rank >= total_sectors - 2:
                sector_status = 'Cold Sector (Bottom 3)'
            elif company_sector_rank >= (total_sectors * 2) // 3:
                sector_status = 'Weak Sector'
            else:
                sector_status = 'Neutral Sector'

            company_sector_data = sector_performance.get(company_sector, {})

            return {
                'company_sector': company_sector,
                'sector_rank': company_sector_rank,
                'total_sectors': total_sectors,
                'sector_status': sector_status,
                'sector_performance_30d': company_sector_data.get('performance_30d', 0),
                'sector_momentum': company_sector_data.get('momentum', 0),
                'top_performing_sectors': [
                    {'sector': s, 'performance': d['performance_30d']}
                    for s, d in top_sectors
                ],
                'bottom_performing_sectors': [
                    {'sector': s, 'performance': d['performance_30d']}
                    for s, d in bottom_sectors
                ]
            }

        except Exception as e:
            logger.debug(f"Sector rotation analysis failed: {e}")
            return None

    def _get_recent_insider_trades(self, ticker: str) -> Optional[List[Dict]]:
        """Get recent insider trading activity"""
        # This would integrate with SEC Form 4 data we're already collecting
        # For now, return placeholder
        return []

    def _get_analyst_ratings(self, ticker: str) -> Optional[Dict]:
        """Get analyst ratings consensus"""
        # Could scrape from various free sources
        # For now, return what we have from Finviz
        return {}

    def format_enrichment_for_alert(self, enriched: Dict) -> str:
        """Format enriched data for Telegram alert"""
        if not enriched:
            return ""

        sections = []

        # Finviz data
        finviz = enriched.get('finviz', {})
        if finviz:
            lines = ["📊 *Additional Metrics (Finviz)*"]

            if finviz.get('pe_ratio') and finviz['pe_ratio'] != '-':
                lines.append(f"P/E: {finviz['pe_ratio']}")

            if finviz.get('peg_ratio') and finviz['peg_ratio'] != '-':
                lines.append(f"PEG: {finviz['peg_ratio']}")

            if finviz.get('debt_to_equity') and finviz['debt_to_equity'] != '-':
                lines.append(f"Debt/Equity: {finviz['debt_to_equity']}")

            insider_own = finviz.get('insider_ownership')
            if insider_own and insider_own != '-':
                lines.append(f"Insider Ownership: {insider_own}")

            inst_own = finviz.get('institutional_ownership')
            if inst_own and inst_own != '-':
                lines.append(f"Institutional: {inst_own}")

            short_float = finviz.get('short_float')
            if short_float and short_float != '-':
                lines.append(f"Short Float: {short_float}")

            analyst_rec = finviz.get('analyst_recommendation')
            if analyst_rec and analyst_rec != '-':
                lines.append(f"Analyst Rating: {analyst_rec}")

            target = finviz.get('target_price')
            if target and target != '-':
                lines.append(f"Target Price: {target}")

            if len(lines) > 1:  # Has data beyond header
                sections.append("\n".join(lines))

        # Alpha Vantage data
        alpha_vantage = enriched.get('alpha_vantage', {})
        if alpha_vantage:
            lines = ["📈 *Fundamentals (Alpha Vantage)*"]

            if alpha_vantage.get('revenue_growth_yoy'):
                lines.append(f"Revenue Growth YoY: {alpha_vantage['revenue_growth_yoy']}")

            if alpha_vantage.get('earnings_growth_yoy'):
                lines.append(f"Earnings Growth YoY: {alpha_vantage['earnings_growth_yoy']}")

            if alpha_vantage.get('profit_margin'):
                lines.append(f"Profit Margin: {alpha_vantage['profit_margin']}")

            if alpha_vantage.get('operating_margin'):
                lines.append(f"Operating Margin: {alpha_vantage['operating_margin']}")

            if alpha_vantage.get('roe'):
                lines.append(f"ROE: {alpha_vantage['roe']}")

            if alpha_vantage.get('beta'):
                lines.append(f"Beta: {alpha_vantage['beta']}")

            if alpha_vantage.get('dividend_yield'):
                lines.append(f"Dividend Yield: {alpha_vantage['dividend_yield']}")

            if len(lines) > 1:
                sections.append("\n".join(lines))

        # Earnings calendar
        earnings = enriched.get('earnings', {})
        if earnings and earnings.get('next_earnings_date'):
            lines = ["📅 *Earnings Calendar*"]
            lines.append(f"Next Earnings: {earnings['next_earnings_date']}")
            sections.append("\n".join(lines))

        # Insider trading summary
        insider_summary = enriched.get('insider_summary', {})
        if insider_summary:
            lines = ["👔 *Insider Trading Summary*"]

            sentiment = insider_summary.get('net_sentiment')
            if sentiment:
                emoji = "🟢" if sentiment == 'Bullish' else "🔴" if sentiment == 'Bearish' else "⚪"
                lines.append(f"Sentiment: {emoji} {sentiment}")

            buys = insider_summary.get('total_buys', 0)
            sells = insider_summary.get('total_sells', 0)
            if buys or sells:
                lines.append(f"Recent Activity: {buys} buys, {sells} sells")

            recent_trades = insider_summary.get('recent_trades', [])
            if recent_trades:
                lines.append("\nRecent Trades:")
                for trade in recent_trades[:3]:  # Show top 3
                    trade_type = trade.get('trade_type', 'Unknown')
                    insider = trade.get('insider', 'Unknown')[:20]  # Truncate long names
                    value = trade.get('value', 'N/A')
                    lines.append(f"• {trade_type} by {insider}: {value}")

            if len(lines) > 1:
                sections.append("\n".join(lines))

        # Reddit sentiment
        reddit_sentiment = enriched.get('reddit_sentiment', {})
        if reddit_sentiment:
            lines = ["💬 *Reddit Sentiment*"]

            mention_count = reddit_sentiment.get('mention_count', 0)
            sentiment = reddit_sentiment.get('sentiment', 'Neutral')
            avg_upvotes = reddit_sentiment.get('avg_upvotes', 0)

            if mention_count > 0:
                emoji = "🚀" if sentiment == 'Bullish' else "📊" if sentiment == 'Neutral' else "👀"
                lines.append(f"{emoji} {sentiment} ({mention_count} mentions)")
                lines.append(f"Avg Engagement: {avg_upvotes:.0f} upvotes")

                top_posts = reddit_sentiment.get('top_posts', [])
                if top_posts and len(top_posts) > 0:
                    lines.append(f"\nTop Post: {top_posts[0]['title'][:80]}...")

            if len(lines) > 1:
                sections.append("\n".join(lines))

        # Short interest
        short_interest = enriched.get('short_interest', {})
        if short_interest:
            short_percent = short_interest.get('short_percent_float')
            if short_percent:
                lines = ["🩳 *Short Interest*"]
                lines.append(f"Short Float: {short_percent:.1f}%")

                days_to_cover = short_interest.get('days_to_cover')
                if days_to_cover:
                    lines.append(f"Days to Cover: {days_to_cover:.1f}")

                squeeze_potential = short_interest.get('squeeze_potential', 'Low')
                if squeeze_potential == 'High':
                    lines.append(f"⚠️ *High Squeeze Potential*")

                if len(lines) > 1:
                    sections.append("\n".join(lines))

        # Google Trends
        google_trends = enriched.get('google_trends', {})
        if google_trends and google_trends.get('interest_level') == 'High':
            lines = ["📈 *Trending*"]
            lines.append("High search interest on Google")
            sections.append("\n".join(lines))

        # Technical Indicators
        technical = enriched.get('technical_indicators', {})
        if technical:
            lines = ["📊 *Technical Analysis*"]

            # RSI
            rsi = technical.get('rsi')
            rsi_signal = technical.get('rsi_signal')
            if rsi and rsi_signal:
                emoji = "🔴" if rsi_signal == 'Overbought' else "🟢" if rsi_signal == 'Oversold' else "⚪"
                lines.append(f"RSI: {rsi:.1f} {emoji} ({rsi_signal})")

            # MACD
            macd_crossover = technical.get('macd_crossover')
            if macd_crossover and macd_crossover != 'None':
                emoji = "🟢" if macd_crossover == 'Bullish' else "🔴"
                lines.append(f"MACD: {emoji} {macd_crossover} Crossover")

            # Bollinger Bands
            bb_signal = technical.get('bb_signal')
            if bb_signal:
                if 'Oversold' in bb_signal or 'Below Lower' in bb_signal:
                    emoji = "🟢"
                elif 'Overbought' in bb_signal or 'Above Upper' in bb_signal:
                    emoji = "🔴"
                else:
                    emoji = "⚪"
                lines.append(f"Bollinger Bands: {emoji} {bb_signal}")

            # Support/Resistance
            support = technical.get('support_level')
            resistance = technical.get('resistance_level')
            if support and resistance:
                lines.append(f"Support: ${support:.2f} | Resistance: ${resistance:.2f}")

            # Breakout signal
            breakout = technical.get('breakout_signal')
            if breakout and 'Near' in breakout:
                emoji = "⚠️"
                lines.append(f"{emoji} {breakout}")

            if len(lines) > 1:
                sections.append("\n".join(lines))

        # Analyst Estimates
        analyst_est = enriched.get('analyst_estimates', {})
        if analyst_est:
            lines = ["📋 *Analyst Coverage*"]

            # Price target
            price_target = analyst_est.get('price_target')
            upside = analyst_est.get('implied_upside_pct')
            if price_target and upside is not None:
                emoji = "🚀" if upside > 20 else "📈" if upside > 0 else "📉"
                lines.append(f"Price Target: ${price_target:.2f} {emoji} ({upside:+.1f}% upside)")

            # Analyst sentiment
            sentiment = analyst_est.get('analyst_sentiment')
            if sentiment:
                emoji = "🟢" if sentiment == 'Bullish' else "🔴" if sentiment == 'Bearish' else "⚪"
                lines.append(f"Analyst Sentiment: {emoji} {sentiment}")

            # Upgrades/Downgrades
            upgrades = analyst_est.get('upgrades_last_30d', 0)
            downgrades = analyst_est.get('downgrades_last_30d', 0)
            if upgrades or downgrades:
                lines.append(f"Last 30d: {upgrades} upgrades, {downgrades} downgrades")

            # Recent rating changes
            recent_changes = analyst_est.get('recent_rating_changes', [])
            if recent_changes and len(recent_changes) > 0:
                latest = recent_changes[0]
                firm = latest.get('firm', 'Unknown')[:20]
                action = latest.get('action', '').title()
                to_grade = latest.get('to_grade', '')
                if action and to_grade:
                    lines.append(f"Latest: {firm} - {action} to {to_grade}")

            # Consensus
            strong_buy = analyst_est.get('consensus_strong_buy', 0)
            buy = analyst_est.get('consensus_buy', 0)
            hold = analyst_est.get('consensus_hold', 0)
            sell = analyst_est.get('consensus_sell', 0)
            strong_sell = analyst_est.get('consensus_strong_sell', 0)
            if strong_buy or buy or hold or sell or strong_sell:
                lines.append(f"Consensus: {strong_buy} SB | {buy} B | {hold} H | {sell} S | {strong_sell} SS")

            if len(lines) > 1:
                sections.append("\n".join(lines))

        # Unusual Volume
        volume_data = enriched.get('unusual_volume', {})
        if volume_data:
            volume_signal = volume_data.get('volume_signal')
            is_unusual = volume_data.get('is_unusual', False)
            volume_ratio = volume_data.get('volume_ratio', 1.0)
            accumulation = volume_data.get('accumulation_signal')

            if is_unusual or (accumulation and accumulation != 'Neutral'):
                lines = ["📊 *Volume Analysis*"]

                if is_unusual:
                    emoji = "⚡" if volume_ratio > 2 else "📈"
                    lines.append(f"{emoji} {volume_signal} ({volume_ratio:.1f}x average)")

                if accumulation and accumulation != 'Neutral':
                    emoji = "🟢" if accumulation == 'Accumulation Detected' else "🔴"
                    lines.append(f"{emoji} {accumulation}")

                if len(lines) > 1:
                    sections.append("\n".join(lines))

        # StockTwits Sentiment
        stocktwits = enriched.get('stocktwits_sentiment', {})
        if stocktwits:
            lines = ["💬 *StockTwits Retail Sentiment*"]

            overall = stocktwits.get('overall_sentiment', 'Unknown')
            bullish_pct = stocktwits.get('bullish_pct', 0)
            bearish_pct = stocktwits.get('bearish_pct', 0)
            total_msgs = stocktwits.get('total_messages', 0)

            if 'Very Bullish' in overall or 'Bullish' in overall:
                emoji = "🚀"
            elif 'Very Bearish' in overall or 'Bearish' in overall:
                emoji = "📉"
            else:
                emoji = "⚪"

            lines.append(f"{emoji} {overall} ({total_msgs} messages)")
            lines.append(f"Bull: {bullish_pct:.0f}% | Bear: {bearish_pct:.0f}%")

            if len(lines) > 1:
                sections.append("\n".join(lines))

        # News Sentiment
        news_sent = enriched.get('news_sentiment', {})
        if news_sent:
            lines = ["📰 *News Sentiment*"]

            overall = news_sent.get('overall_sentiment', 'Unknown')
            total_articles = news_sent.get('total_articles', 0)
            avg_score = news_sent.get('avg_sentiment_score', 0)

            if 'Positive' in overall:
                emoji = "🟢"
            elif 'Negative' in overall:
                emoji = "🔴"
            else:
                emoji = "⚪"

            lines.append(f"{emoji} {overall} ({total_articles} articles)")
            lines.append(f"Avg Score: {avg_score:+.2f}")

            # Show top headline
            headlines = news_sent.get('top_headlines', [])
            if headlines and len(headlines) > 0:
                top = headlines[0]
                title = top.get('title', '')[:70]
                source = top.get('source', 'Unknown')
                lines.append(f"\nLatest: {title}... ({source})")

            if len(lines) > 1:
                sections.append("\n".join(lines))

        # Institutional Holdings
        inst_holdings = enriched.get('institutional_holdings', {})
        if inst_holdings:
            lines = ["🏦 *Institutional Ownership*"]

            pct_inst = inst_holdings.get('pct_institutional_ownership', 0)
            num_inst = inst_holdings.get('num_institutions', 0)

            if pct_inst > 0:
                emoji = "🟢" if pct_inst > 70 else "⚪"
                lines.append(f"{emoji} Institutional: {pct_inst:.1f}% ({num_inst} institutions)")

            # Top holders
            top_holders = inst_holdings.get('top_10_holders', [])
            if top_holders and len(top_holders) > 0:
                lines.append("\nTop Holders:")
                for holder in top_holders[:3]:
                    name = holder.get('holder', 'Unknown')[:25]
                    pct = holder.get('pct_out', 0)
                    lines.append(f"• {name}: {pct:.1f}%")

            if len(lines) > 1:
                sections.append("\n".join(lines))

        # Sector Rotation Analysis
        sector_rot = enriched.get('sector_rotation', {})
        if sector_rot:
            lines = ["🔄 *Sector Rotation*"]

            sector = sector_rot.get('company_sector', 'Unknown')
            status = sector_rot.get('sector_status', 'Unknown')
            sector_perf = sector_rot.get('sector_performance_30d', 0)
            sector_rank = sector_rot.get('sector_rank', 0)
            total_sectors = sector_rot.get('total_sectors', 0)

            # Status emoji
            if 'Hot' in status or status == 'Strong Sector':
                emoji = "🔥"
            elif 'Cold' in status or status == 'Weak Sector':
                emoji = "❄️"
            else:
                emoji = "⚪"

            lines.append(f"{emoji} {sector}: {status}")
            lines.append(f"30d Performance: {sector_perf:+.1f}% (Rank: {sector_rank}/{total_sectors})")

            # Show top performing sectors
            top_sectors = sector_rot.get('top_performing_sectors', [])
            if top_sectors and len(top_sectors) > 0:
                lines.append("\nHot Sectors:")
                for s in top_sectors[:2]:
                    sector_name = s.get('sector', 'Unknown')[:20]
                    perf = s.get('performance', 0)
                    lines.append(f"• {sector_name}: {perf:+.1f}%")

            if len(lines) > 1:
                sections.append("\n".join(lines))

        return "\n\n".join(sections) if sections else ""

    def close(self):
        """Close session"""
        self.session.close()


# Global instance
data_enrichment = DataEnrichment()
