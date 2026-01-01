"""
Financial Metrics Analyzer
Extracts financial metrics from 10-K and 10-Q filings using XBRL data
"""

import os
import sys
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from loguru import logger

# edgar for XBRL parsing
from edgar import Filing as EdgarFiling

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.models import db, Company, Filing, FinancialMetrics
from utils.cache import get_cache_manager


class FinancialAnalyzer:
    """Extract and analyze financial metrics from SEC filings"""

    def __init__(self):
        """Initialize financial analyzer"""
        self.session = db.get_session()
        self.cache = get_cache_manager()
        logger.info("Financial Analyzer initialized")

    def extract_metrics_from_filing(self, filing: Filing) -> Optional[FinancialMetrics]:
        """
        Extract financial metrics from a 10-K or 10-Q filing

        Args:
            filing: Filing database object

        Returns:
            FinancialMetrics object or None if extraction failed
        """
        if filing.filing_type not in ['10-K', '10-Q']:
            logger.debug(f"Skipping {filing.filing_type} (not 10-K or 10-Q)")
            return None

        # Check if we already have metrics for this filing
        existing = self.session.query(FinancialMetrics).filter_by(
            filing_id=filing.id
        ).first()

        if existing:
            logger.debug(f"Metrics already extracted for filing {filing.id}")
            return existing

        logger.info(f"Extracting metrics from {filing.filing_type} for {filing.company.ticker}")

        try:
            # Try XBRL extraction first (most reliable)
            metrics = self._extract_from_xbrl(filing)

            if metrics:
                return metrics

            # Fallback to text-based extraction
            logger.warning(f"XBRL extraction failed for {filing.id}, trying text extraction")
            metrics = self._extract_from_text(filing)

            return metrics

        except Exception as e:
            logger.error(f"Failed to extract metrics from filing {filing.id}: {e}")
            return None

    def _extract_from_xbrl(self, filing: Filing) -> Optional[FinancialMetrics]:
        """
        Extract metrics from XBRL data (most accurate method)

        Args:
            filing: Filing database object

        Returns:
            FinancialMetrics object or None
        """
        try:
            # Use edgar library to get XBRL data
            from edgar import get_filings
            from datetime import datetime

            # Get the filing from Edgar using accession number
            edgar_filing = None
            try:
                # Get filing year from filing_date
                filing_year = filing.filing_date.year if filing.filing_date else datetime.now().year
                
                # Get filings for the year and form, then find by accession number
                year_filings = get_filings(
                    year=filing_year,
                    form=filing.filing_type
                )
                
                # Find matching filing by accession number
                for f in year_filings:
                    if f.accession_no == filing.accession_number:
                        edgar_filing = f
                        break
                
                # If not found in current year, try previous year (filings can be delayed)
                if not edgar_filing and filing_year > 2020:
                    try:
                        prev_year_filings = get_filings(
                            year=filing_year - 1,
                            form=filing.filing_type
                        )
                        for f in prev_year_filings:
                            if f.accession_no == filing.accession_number:
                                edgar_filing = f
                                break
                    except:
                        pass

            except Exception as e:
                logger.warning(f"Could not fetch filing from Edgar: {e}")
                return None

            if not edgar_filing:
                logger.warning(f"Filing not found in Edgar: {filing.accession_number}. XBRL extraction skipped.")
                return None

            # Get XBRL data
            if not hasattr(edgar_filing, 'xbrl') or not callable(edgar_filing.xbrl):
                logger.warning(f"No XBRL data available for {filing.accession_number}")
                return None

            xbrl_data = edgar_filing.xbrl()
            if not xbrl_data:
                logger.warning(f"Empty XBRL data for {filing.accession_number}")
                return None

            # Extract financial facts from XBRL
            facts = {}

            # Common XBRL tags mapping to our fields
            xbrl_mapping = {
                # Income Statement
                'Revenues': ['Revenues', 'RevenueFromContractWithCustomerExcludingAssessedTax', 'SalesRevenueNet'],
                'CostOfRevenue': ['CostOfRevenue', 'CostOfGoodsAndServicesSold'],
                'GrossProfit': ['GrossProfit'],
                'OperatingExpenses': ['OperatingExpenses', 'OperatingExpensesTotal'],
                'OperatingIncome': ['OperatingIncomeLoss'],
                'NetIncome': ['NetIncomeLoss', 'ProfitLoss'],
                'EarningsPerShareBasic': ['EarningsPerShareBasic'],
                'EarningsPerShareDiluted': ['EarningsPerShareDiluted'],

                # Balance Sheet
                'Assets': ['Assets'],
                'AssetsCurrent': ['AssetsCurrent'],
                'Cash': ['CashAndCashEquivalentsAtCarryingValue', 'Cash'],
                'Liabilities': ['Liabilities'],
                'LiabilitiesCurrent': ['LiabilitiesCurrent'],
                'DebtTotal': ['LongTermDebt', 'DebtCurrent'],
                'StockholdersEquity': ['StockholdersEquity'],

                # Cash Flow Statement
                'OperatingCashFlow': ['NetCashProvidedByUsedInOperatingActivities'],
                'InvestingCashFlow': ['NetCashProvidedByUsedInInvestingActivities'],
                'FinancingCashFlow': ['NetCashProvidedByUsedInFinancingActivities'],
                'CapEx': ['PaymentsToAcquirePropertyPlantAndEquipment'],

                # Other
                'SharesOutstanding': ['CommonStockSharesOutstanding', 'WeightedAverageNumberOfSharesOutstandingBasic'],
                'SharesOutstandingDiluted': ['WeightedAverageNumberOfDilutedSharesOutstanding'],
                'ResearchDevelopment': ['ResearchAndDevelopmentExpense'],
                'SellingGeneralAdmin': ['SellingGeneralAndAdministrativeExpense'],
            }

            # Try to extract each metric
            for metric_key, xbrl_tags in xbrl_mapping.items():
                for tag in xbrl_tags:
                    try:
                        # Get the most recent value for this tag
                        if hasattr(xbrl_data, tag):
                            value = getattr(xbrl_data, tag)
                            if value is not None:
                                facts[metric_key] = float(value) if not isinstance(value, (int, float)) else value
                                break
                    except:
                        continue

            # Extract period information
            period_end_date = filing.filing_date
            fiscal_year = filing.filing_date.year
            fiscal_quarter = None
            period_type = 'annual' if filing.filing_type == '10-K' else 'quarterly'

            # Try to get fiscal period from XBRL
            if hasattr(xbrl_data, 'document_period_end_date'):
                period_end_date = xbrl_data.document_period_end_date

            if filing.filing_type == '10-Q' and hasattr(xbrl_data, 'document_fiscal_period_focus'):
                quarter_map = {'Q1': 1, 'Q2': 2, 'Q3': 3, 'Q4': 4}
                fiscal_quarter = quarter_map.get(xbrl_data.document_fiscal_period_focus)

            # Calculate derived metrics
            revenue = facts.get('Revenues', 0)
            gross_profit = facts.get('GrossProfit', 0)
            operating_income = facts.get('OperatingIncome', 0)
            net_income = facts.get('NetIncome', 0)

            gross_margin = (gross_profit / revenue * 100) if revenue else None
            operating_margin = (operating_income / revenue * 100) if revenue else None
            net_margin = (net_income / revenue * 100) if revenue else None

            # Calculate free cash flow
            operating_cf = facts.get('OperatingCashFlow')
            capex = facts.get('CapEx')
            free_cash_flow = (operating_cf - abs(capex)) if (operating_cf and capex) else None

            # Create FinancialMetrics object
            metrics = FinancialMetrics(
                company_id=filing.company_id,
                filing_id=filing.id,
                period_end_date=period_end_date,
                fiscal_year=fiscal_year,
                fiscal_quarter=fiscal_quarter,
                period_type=period_type,

                # Income Statement
                revenue=facts.get('Revenues'),
                cost_of_revenue=facts.get('CostOfRevenue'),
                gross_profit=gross_profit if gross_profit else None,
                operating_expenses=facts.get('OperatingExpenses'),
                operating_income=operating_income if operating_income else None,
                net_income=net_income if net_income else None,
                eps_basic=facts.get('EarningsPerShareBasic'),
                eps_diluted=facts.get('EarningsPerShareDiluted'),

                # Margins
                gross_margin=gross_margin,
                operating_margin=operating_margin,
                net_margin=net_margin,

                # Balance Sheet
                total_assets=facts.get('Assets'),
                current_assets=facts.get('AssetsCurrent'),
                cash_and_equivalents=facts.get('Cash'),
                total_liabilities=facts.get('Liabilities'),
                current_liabilities=facts.get('LiabilitiesCurrent'),
                total_debt=facts.get('DebtTotal'),
                shareholders_equity=facts.get('StockholdersEquity'),

                # Cash Flow
                operating_cash_flow=operating_cf,
                investing_cash_flow=facts.get('InvestingCashFlow'),
                financing_cash_flow=facts.get('FinancingCashFlow'),
                free_cash_flow=free_cash_flow,
                capex=capex,

                # Shares
                shares_outstanding=facts.get('SharesOutstanding'),
                shares_outstanding_diluted=facts.get('SharesOutstandingDiluted'),

                # R&D and SG&A
                research_development=facts.get('ResearchDevelopment'),
                selling_general_admin=facts.get('SellingGeneralAdmin'),

                # Metadata
                currency='USD',
                source_document=filing.filing_type,
                extraction_method='xbrl',
                confidence_score=0.95  # XBRL is highly reliable
            )

            # Calculate growth rates if we have historical data
            self._calculate_growth_rates(metrics)

            # Save to database
            self.session.add(metrics)
            self.session.commit()

            logger.info(f"✅ Extracted metrics from XBRL for {filing.company.ticker} ({filing.filing_type})")
            return metrics

        except Exception as e:
            logger.error(f"XBRL extraction failed: {e}")
            return None

    def _extract_from_text(self, filing: Filing) -> Optional[FinancialMetrics]:
        """
        Fallback: Extract metrics from text using pattern matching and LLM

        Args:
            filing: Filing database object

        Returns:
            FinancialMetrics object or None
        """
        if not filing.content or len(filing.content) < 500:
            logger.warning("Filing content too short for text extraction")
            return None
        
        try:
            import re
            from datetime import datetime
            
            content = filing.content[:50000]  # Limit for processing
            metrics_data = {}
            
            # Extract revenue patterns
            revenue_patterns = [
                r'(?:total|net)\s+revenue[:\s]+[\$]?([\d,]+\.?\d*)\s*(?:million|billion|M|B|K)?',
                r'revenue[:\s]+[\$]?([\d,]+\.?\d*)\s*(?:million|billion|M|B|K)?',
                r'net\s+sales[:\s]+[\$]?([\d,]+\.?\d*)\s*(?:million|billion|M|B|K)?',
            ]
            
            for pattern in revenue_patterns:
                match = re.search(pattern, content, re.IGNORECASE)
                if match:
                    value_str = match.group(1).replace(',', '')
                    value = float(value_str)
                    # Check for scale indicators
                    if 'billion' in match.group(0).lower() or 'B' in match.group(0).upper():
                        value *= 1_000_000_000
                    elif 'million' in match.group(0).lower() or 'M' in match.group(0).upper():
                        value *= 1_000_000
                    elif 'thousand' in match.group(0).lower() or 'K' in match.group(0).upper():
                        value *= 1_000
                    metrics_data['revenue'] = value
                    break
            
            # Extract net income
            income_patterns = [
                r'net\s+income[:\s]+[\$]?([\d,]+\.?\d*)\s*(?:million|billion|M|B|K)?',
                r'net\s+earnings[:\s]+[\$]?([\d,]+\.?\d*)\s*(?:million|billion|M|B|K)?',
            ]
            
            for pattern in income_patterns:
                match = re.search(pattern, content, re.IGNORECASE)
                if match:
                    value_str = match.group(1).replace(',', '')
                    value = float(value_str)
                    if 'billion' in match.group(0).lower() or 'B' in match.group(0).upper():
                        value *= 1_000_000_000
                    elif 'million' in match.group(0).lower() or 'M' in match.group(0).upper():
                        value *= 1_000_000
                    metrics_data['net_income'] = value
                    break
            
            # Extract EPS
            eps_match = re.search(r'earnings\s+per\s+share[:\s]+[\$]?([\d,]+\.?\d*)', content, re.IGNORECASE)
            if eps_match:
                metrics_data['eps'] = float(eps_match.group(1).replace(',', ''))
            
            # If we found at least revenue, create metrics object
            if 'revenue' in metrics_data:
                period_end = filing.filing_date
                if filing.filing_type == '10-K':
                    period_type = 'annual'
                elif filing.filing_type == '10-Q':
                    period_type = 'quarterly'
                else:
                    period_type = 'quarterly'  # Default
                
                metrics = FinancialMetrics(
                    company_id=filing.company_id,
                    filing_id=filing.id,
                    period_end_date=period_end,
                    period_type=period_type,
                    revenue=metrics_data.get('revenue'),
                    net_income=metrics_data.get('net_income'),
                    eps=metrics_data.get('eps'),
                    source_document=filing.filing_type,
                    extraction_method='text_pattern'
                )
                
                self.session.add(metrics)
                self.session.commit()
                
                logger.info(f"✅ Extracted metrics from text for {filing.company.ticker if filing.company else 'Unknown'} ({filing.filing_type})")
                return metrics
            else:
                logger.warning("Could not extract sufficient metrics from text")
                return None
                
        except Exception as e:
            logger.error(f"Text extraction failed: {e}")
            return None

    def _calculate_growth_rates(self, metrics: FinancialMetrics):
        """
        Calculate growth rates by comparing to previous periods

        Args:
            metrics: FinancialMetrics object to update
        """
        try:
            # Get previous period metrics
            if metrics.period_type == 'quarterly' and metrics.fiscal_quarter:
                # Compare to same quarter last year (YoY)
                prev_year = self.session.query(FinancialMetrics).filter(
                    FinancialMetrics.company_id == metrics.company_id,
                    FinancialMetrics.fiscal_year == metrics.fiscal_year - 1,
                    FinancialMetrics.fiscal_quarter == metrics.fiscal_quarter,
                    FinancialMetrics.period_type == 'quarterly'
                ).first()

                # Compare to previous quarter (QoQ)
                if metrics.fiscal_quarter == 1:
                    prev_quarter_year = metrics.fiscal_year - 1
                    prev_quarter = 4
                else:
                    prev_quarter_year = metrics.fiscal_year
                    prev_quarter = metrics.fiscal_quarter - 1

                prev_qtr = self.session.query(FinancialMetrics).filter(
                    FinancialMetrics.company_id == metrics.company_id,
                    FinancialMetrics.fiscal_year == prev_quarter_year,
                    FinancialMetrics.fiscal_quarter == prev_quarter,
                    FinancialMetrics.period_type == 'quarterly'
                ).first()

                # Calculate YoY growth
                if prev_year and prev_year.revenue and metrics.revenue:
                    metrics.revenue_growth_yoy = ((metrics.revenue - prev_year.revenue) / prev_year.revenue) * 100
                if prev_year and prev_year.net_income and metrics.net_income:
                    metrics.earnings_growth_yoy = ((metrics.net_income - prev_year.net_income) / prev_year.net_income) * 100

                # Calculate QoQ growth
                if prev_qtr and prev_qtr.revenue and metrics.revenue:
                    metrics.revenue_growth_qoq = ((metrics.revenue - prev_qtr.revenue) / prev_qtr.revenue) * 100
                if prev_qtr and prev_qtr.net_income and metrics.net_income:
                    metrics.earnings_growth_qoq = ((metrics.net_income - prev_qtr.net_income) / prev_qtr.net_income) * 100

            elif metrics.period_type == 'annual':
                # Compare to previous year
                prev_year = self.session.query(FinancialMetrics).filter(
                    FinancialMetrics.company_id == metrics.company_id,
                    FinancialMetrics.fiscal_year == metrics.fiscal_year - 1,
                    FinancialMetrics.period_type == 'annual'
                ).first()

                if prev_year:
                    if prev_year.revenue and metrics.revenue:
                        metrics.revenue_growth_yoy = ((metrics.revenue - prev_year.revenue) / prev_year.revenue) * 100
                    if prev_year.net_income and metrics.net_income:
                        metrics.earnings_growth_yoy = ((metrics.net_income - prev_year.net_income) / prev_year.net_income) * 100

        except Exception as e:
            logger.warning(f"Could not calculate growth rates: {e}")

    def analyze_trends(self, company_id: int, periods: int = 8) -> Dict:
        """
        Analyze financial trends for a company

        Args:
            company_id: Company ID
            periods: Number of periods to analyze

        Returns:
            Dictionary with trend analysis
        """
        # Get recent metrics
        metrics = self.session.query(FinancialMetrics).filter(
            FinancialMetrics.company_id == company_id
        ).order_by(
            FinancialMetrics.period_end_date.desc()
        ).limit(periods).all()

        if not metrics:
            return {}

        # Analyze trends
        trends = {
            'revenue_trend': self._calculate_trend([m.revenue for m in reversed(metrics) if m.revenue]),
            'margin_trend': self._calculate_trend([m.gross_margin for m in reversed(metrics) if m.gross_margin]),
            'profitability_trend': self._calculate_trend([m.net_income for m in reversed(metrics) if m.net_income]),
            'latest_metrics': {
                'revenue': metrics[0].revenue,
                'revenue_growth_yoy': metrics[0].revenue_growth_yoy,
                'gross_margin': metrics[0].gross_margin,
                'net_margin': metrics[0].net_margin,
                'eps_diluted': metrics[0].eps_diluted,
            }
        }

        return trends

    def _calculate_trend(self, values: List[float]) -> str:
        """
        Determine if a metric is trending up, down, or flat

        Args:
            values: List of metric values over time

        Returns:
            'accelerating', 'growing', 'flat', 'declining', or 'unknown'
        """
        if len(values) < 2:
            return 'unknown'

        # Calculate linear regression slope
        n = len(values)
        x = list(range(n))
        x_mean = sum(x) / n
        y_mean = sum(values) / n

        numerator = sum((x[i] - x_mean) * (values[i] - y_mean) for i in range(n))
        denominator = sum((x[i] - x_mean) ** 2 for i in range(n))

        if denominator == 0:
            return 'flat'

        slope = numerator / denominator
        avg_value = sum(values) / len(values)

        # Classify trend
        if abs(slope) < 0.01 * avg_value:
            return 'flat'
        elif slope > 0.05 * avg_value:
            return 'accelerating'
        elif slope > 0:
            return 'growing'
        elif slope < -0.05 * avg_value:
            return 'declining'
        else:
            return 'flat'

    def get_latest_metrics(self, company_id: int) -> Optional[FinancialMetrics]:
        """
        Get the most recent financial metrics for a company

        Args:
            company_id: Company ID

        Returns:
            FinancialMetrics object or None
        """
        return self.session.query(FinancialMetrics).filter(
            FinancialMetrics.company_id == company_id
        ).order_by(
            FinancialMetrics.period_end_date.desc()
        ).first()

    def close(self):
        """Close database session"""
        self.session.close()


if __name__ == "__main__":
    # Test the analyzer
    logger.add("data/logs/financial_analyzer.log", rotation="10 MB")

    db.create_tables()
    analyzer = FinancialAnalyzer()

    try:
        # Get a sample 10-K or 10-Q filing
        session = db.get_session()
        filing = session.query(Filing).filter(
            Filing.filing_type.in_(['10-K', '10-Q']),
            Filing.processed == False
        ).first()

        if filing:
            print(f"Extracting metrics from {filing.filing_type} for {filing.company.ticker}...")
            metrics = analyzer.extract_metrics_from_filing(filing)

            if metrics:
                print(f"✅ Success! Revenue: ${metrics.revenue:,.0f}" if metrics.revenue else "✅ Extracted (no revenue)")
            else:
                print("❌ Failed to extract metrics")
        else:
            print("No 10-K or 10-Q filings found")

    finally:
        analyzer.close()
