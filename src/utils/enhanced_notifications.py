"""
Enhanced Notification System
Generates rich, detailed alerts with company research and analysis
"""

import os
import sys
from typing import Dict, Optional, List
from datetime import datetime
from loguru import logger

try:
    import yfinance as yf
except ImportError:
    logger.warning("yfinance not installed - limited data available")
    yf = None

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.models import Catalyst, Company, Filing, FinancialMetrics, db
from utils.claude_code_client import claude_client
from utils.data_enrichment import data_enrichment


class EnhancedNotificationGenerator:
    """Generate rich, detailed catalyst alerts"""

    def __init__(self):
        self.db_session = db.get_session()
        self.claude_enabled = os.getenv('CLAUDE_CODE_ENABLED', 'false').lower() == 'true'

    def generate_rich_alert(self, catalyst: Catalyst, score: float) -> Dict[str, str]:
        """
        Generate a comprehensive alert with all relevant details

        Returns:
            Dict with 'subject' and 'body' for the alert
        """
        # Store score for use in thesis generation
        self._last_score = score

        if not catalyst.company:
            return self._generate_basic_alert(catalyst, score)

        # Fetch company data
        company_data = self._get_company_data(catalyst.company)
        financial_data = self._get_financial_data(catalyst.company)

        # Enrich with additional free sources (Finviz, etc)
        ticker = catalyst.company.ticker if catalyst.company and catalyst.company.ticker else None
        enriched_data = data_enrichment.enrich_company_data(ticker) if ticker else {}

        # Generate sections
        subject = self._generate_subject(catalyst, company_data)
        body = self._generate_body(catalyst, score, company_data, financial_data, enriched_data)

        return {
            'subject': subject,
            'body': body
        }

    def _get_company_data(self, company: Company) -> Dict:
        """Fetch real-time company data from Yahoo Finance"""
        if not yf or not company.ticker:
            return {}

        try:
            ticker = yf.Ticker(company.ticker)
            info = ticker.info

            # Get current price
            history = ticker.history(period='1d')
            current_price = history['Close'].iloc[-1] if not history.empty else None

            return {
                'ticker': company.ticker,
                'name': info.get('longName', company.name),
                'price': current_price,
                'market_cap': info.get('marketCap'),
                'sector': info.get('sector', company.sector),
                'industry': info.get('industry'),
                'pe_ratio': info.get('forwardPE'),
                'revenue': info.get('totalRevenue'),
                'revenue_growth': info.get('revenueGrowth'),
                'profit_margin': info.get('profitMargins'),
                'website': info.get('website'),
                'description': info.get('longBusinessSummary', '')[:300]
            }
        except Exception as e:
            logger.debug(f"Could not fetch Yahoo Finance data for {company.ticker}: {e}")
            return {'ticker': company.ticker, 'name': company.name}

    def _get_financial_data(self, company: Company) -> Optional[Dict]:
        """Get latest financial metrics from database"""
        metrics = self.db_session.query(FinancialMetrics).filter(
            FinancialMetrics.company_id == company.id
        ).order_by(
            FinancialMetrics.period_end_date.desc()
        ).first()

        if not metrics:
            return None

        return {
            'revenue': metrics.revenue,
            'revenue_growth': metrics.revenue_growth_yoy,
            'gross_margin': metrics.gross_margin,
            'operating_margin': metrics.operating_margin,
            'net_margin': metrics.net_margin,
            'free_cash_flow': metrics.free_cash_flow,
            'pe_ratio': metrics.pe_ratio,
            'period': metrics.period_end_date
        }

    def _generate_subject(self, catalyst: Catalyst, company_data: Dict) -> str:
        """Generate alert subject line"""
        ticker = company_data.get('ticker', 'N/A')
        catalyst_type = catalyst.catalyst_type.replace('_', ' ').title()

        return f"🔔 {ticker} - {catalyst_type}: {catalyst.title[:60]}"

    def _generate_body(self, catalyst: Catalyst, score: float,
                      company_data: Dict, financial_data: Optional[Dict],
                      enriched_data: Optional[Dict] = None) -> str:
        """Generate comprehensive alert body"""
        sections = []

        # Header
        sections.append(f"*{catalyst.title}*\n")

        # Company Overview
        sections.append(self._format_company_section(company_data))

        # Catalyst Details
        sections.append(self._format_catalyst_section(catalyst, score))

        # Financial Metrics (if available)
        if financial_data:
            sections.append(self._format_financials_section(financial_data))

        # Enriched data from free sources (Finviz, etc)
        if enriched_data:
            enriched_section = data_enrichment.format_enrichment_for_alert(enriched_data)
            if enriched_section:
                sections.append(enriched_section)

        # Links & Resources
        sections.append(self._format_links_section(catalyst, company_data))

        # Investment Thesis (if Claude Code enabled)
        if self.claude_enabled:
            sections.append(self._generate_investment_thesis(catalyst, company_data))
        else:
            sections.append(self._generate_quick_analysis(catalyst, company_data, financial_data))

        return "\n".join(sections)

    def _format_company_section(self, data: Dict) -> str:
        """Format company overview section"""
        lines = ["📊 *Company Overview*"]

        ticker = data.get('ticker', 'N/A')
        name = data.get('name', 'N/A')
        lines.append(f"*{ticker}* - {name}")

        price = data.get('price')
        if price:
            lines.append(f"Price: ${price:.2f}")

        market_cap = data.get('market_cap')
        if market_cap:
            market_cap_str = self._format_number(market_cap)
            lines.append(f"Market Cap: {market_cap_str}")

        sector = data.get('sector')
        industry = data.get('industry')
        if sector:
            lines.append(f"Sector: {sector}")
        if industry:
            lines.append(f"Industry: {industry}")

        pe = data.get('pe_ratio')
        if pe:
            lines.append(f"P/E Ratio: {pe:.1f}")

        return "\n".join(lines) + "\n"

    def _format_catalyst_section(self, catalyst: Catalyst, score: float) -> str:
        """Format catalyst details section"""
        lines = ["🎯 *Catalyst Details*"]

        catalyst_type = catalyst.catalyst_type.replace('_', ' ').title()
        lines.append(f"Type: {catalyst_type}")
        lines.append(f"Impact Score: {score:.1f}/100")
        lines.append(f"Confidence: {(catalyst.confidence_score or 0.5) * 100:.0f}%")

        if catalyst.is_time_sensitive:
            lines.append("⏰ *Time Sensitive*")

        if catalyst.detected_at:
            detected = catalyst.detected_at.strftime("%Y-%m-%d %H:%M UTC")
            lines.append(f"Detected: {detected}")

        if catalyst.description:
            lines.append(f"\n{catalyst.description[:400]}")

        return "\n".join(lines) + "\n"

    def _format_financials_section(self, data: Dict) -> str:
        """Format financial metrics section"""
        lines = ["📈 *Key Financials*"]

        revenue = data.get('revenue')
        if revenue:
            revenue_str = self._format_number(revenue)
            lines.append(f"Revenue: {revenue_str}")

        growth = data.get('revenue_growth')
        if growth is not None:
            lines.append(f"Revenue Growth: {growth:.1f}%")

        gross_margin = data.get('gross_margin')
        if gross_margin:
            lines.append(f"Gross Margin: {gross_margin:.1f}%")

        fcf = data.get('free_cash_flow')
        if fcf:
            fcf_str = self._format_number(fcf)
            lines.append(f"Free Cash Flow: {fcf_str}")

        return "\n".join(lines) + "\n"

    def _format_links_section(self, catalyst: Catalyst, company_data: Dict) -> str:
        """Format links and resources section"""
        lines = ["🔗 *Resources*"]

        ticker = company_data.get('ticker', '')

        # SEC Filing link
        if catalyst.filing and catalyst.filing.edgar_url:
            lines.append(f"[SEC Filing]({catalyst.filing.edgar_url})")

        # Chart links
        if ticker:
            lines.append(f"[TradingView Chart](https://www.tradingview.com/chart/?symbol={ticker})")
            lines.append(f"[Yahoo Finance](https://finance.yahoo.com/quote/{ticker})")
            lines.append(f"[Finviz](https://finviz.com/quote.ashx?t={ticker})")

        # Company website
        website = company_data.get('website')
        if website:
            lines.append(f"[Company Website]({website})")

        return "\n".join(lines) + "\n"

    def _generate_quick_analysis(self, catalyst: Catalyst, company_data: Dict,
                                 financial_data: Optional[Dict]) -> str:
        """Generate enhanced investment analysis with scoring breakdown"""
        sections = []

        # Section 1: Catalyst Analysis
        lines = ["💡 *Investment Analysis*\n"]

        # Catalyst-specific insights
        catalyst_type = catalyst.catalyst_type
        score = self._last_score if hasattr(self, '_last_score') else 0

        if catalyst_type == 'M&A_ACQUISITION':
            lines.append("*Catalyst Type:* M&A / Acquisition")
            lines.append("*Significance:* M&A activity indicates strategic growth, market consolidation, or synergy opportunities")
            lines.append("\n*Key Considerations:*")
            lines.append("• Deal valuation and premium paid")
            lines.append("• Integration risks and timeline")
            lines.append("• Expected cost synergies (typically 10-30%)")
            lines.append("• Revenue synergies and cross-selling potential")

        elif catalyst_type == 'EARNINGS_BEAT':
            lines.append("*Catalyst Type:* Earnings Beat")
            lines.append("*Significance:* Strong execution, pricing power, or margin expansion")
            lines.append("\n*Key Considerations:*")
            lines.append("• Quality of beat (revenue vs. cost-cutting)")
            lines.append("• Forward guidance and management tone")
            lines.append("• Margin trends and operating leverage")

        elif catalyst_type == 'BUYBACK':
            lines.append("*Catalyst Type:* Share Buyback Program")
            lines.append("*Significance:* Capital allocation signal, potential undervaluation")
            lines.append("\n*Key Considerations:*")
            lines.append("• Buyback size relative to market cap")
            lines.append("• FCF coverage (>100% sustainable)")
            lines.append("• Valuation vs. historical multiples")

        elif catalyst_type == 'NEW_PRODUCT':
            lines.append("*Catalyst Type:* New Product Launch")
            lines.append("*Significance:* Revenue diversification, market expansion")
            lines.append("\n*Key Considerations:*")
            lines.append("• Total addressable market (TAM)")
            lines.append("• Competitive positioning")
            lines.append("• Time to revenue and profitability")

        elif catalyst_type == 'FDA_APPROVAL':
            lines.append("*Catalyst Type:* FDA/Regulatory Approval")
            lines.append("*Significance:* Major de-risking event, validates product")
            lines.append("\n*Key Considerations:*")
            lines.append("• Market exclusivity period")
            lines.append("• Peak sales estimates")
            lines.append("• Reimbursement and pricing")
            lines.append("• Competitive landscape")

        elif catalyst_type == 'PARTNERSHIP':
            lines.append("*Catalyst Type:* Strategic Partnership")
            lines.append("*Significance:* Capability expansion, market access")
            lines.append("\n*Key Considerations:*")
            lines.append("• Partner credibility and scale")
            lines.append("• Revenue sharing economics")
            lines.append("• Exclusivity terms")

        else:
            lines.append(f"*Catalyst Type:* {catalyst_type.replace('_', ' ').title()}")

        sections.append("\n".join(lines))

        # Section 2: Financial Health
        if financial_data or company_data:
            lines = ["\n📊 *Financial Health*"]

            if financial_data:
                growth = financial_data.get('revenue_growth')
                if growth is not None:
                    emoji = "🟢" if growth > 15 else "🟡" if growth > 5 else "🔴"
                    lines.append(f"{emoji} Revenue Growth: {growth:.1f}% YoY")

                margins = financial_data.get('gross_margin')
                if margins:
                    emoji = "🟢" if margins > 50 else "🟡" if margins > 30 else "🔴"
                    lines.append(f"{emoji} Gross Margin: {margins:.1f}%")

                fcf = financial_data.get('free_cash_flow')
                if fcf:
                    fcf_str = self._format_number(fcf) if hasattr(self, '_format_number') else f"${fcf:,.0f}"
                    emoji = "🟢" if fcf > 0 else "🔴"
                    lines.append(f"{emoji} Free Cash Flow: {fcf_str}")

            # Add valuation context
            pe = company_data.get('pe_ratio')
            if pe:
                emoji = "🟢" if pe < 20 else "🟡" if pe < 40 else "🔴"
                lines.append(f"{emoji} P/E Ratio: {pe:.1f}x")

            if len(lines) > 1:
                sections.append("\n".join(lines))

        # Section 3: Risk Factors
        lines = ["\n⚠️ *Risk Factors*"]
        lines.append("• Market volatility and macro conditions")
        lines.append("• Execution risk and timeline delays")

        if catalyst_type in ['M&A_ACQUISITION', 'PARTNERSHIP']:
            lines.append("• Integration/partnership failure risk")
        elif catalyst_type == 'FDA_APPROVAL':
            lines.append("• Regulatory/reimbursement uncertainty")
        elif catalyst_type == 'BUYBACK':
            lines.append("• Better uses of capital (R&D, M&A)")

        lines.append("• Competition and market share erosion")
        sections.append("\n".join(lines))

        # Section 4: Action Items
        lines = ["\n✅ *Next Steps*"]
        lines.append("1. Review full filing/press release for details")
        lines.append("2. Compare to peer companies and historical precedents")
        lines.append("3. Monitor insider trading and institutional flows")
        lines.append("4. Set price alerts at key technical levels")
        sections.append("\n".join(lines))

        # Disclaimer
        sections.append("\n⚠️ *This is not investment advice. Do your own research.*")

        return "\n".join(sections)

    def _generate_investment_thesis(self, catalyst: Catalyst, company_data: Dict) -> str:
        """Generate investment thesis using Claude Code (if enabled)"""
        ticker = company_data.get('ticker', '')

        if not ticker:
            return ""

        # Use Claude Code for deep research
        catalyst_info = {
            'type': catalyst.catalyst_type,
            'title': catalyst.title,
            'score': self._last_score if hasattr(self, '_last_score') else 0
        }

        thesis = claude_client.research_company(ticker, catalyst_info)

        if thesis:
            return thesis
        else:
            # Fallback if Claude Code unavailable
            return ""

    def _generate_basic_alert(self, catalyst: Catalyst, score: float) -> Dict[str, str]:
        """Generate basic alert for catalysts without company"""
        subject = f"🔔 Catalyst Alert: {catalyst.title[:70]}"

        body = f"*{catalyst.title}*\n\n"
        body += f"Type: {catalyst.catalyst_type.replace('_', ' ').title()}\n"
        body += f"Score: {score:.1f}/100\n\n"

        if catalyst.description:
            body += f"{catalyst.description[:500]}\n"

        return {'subject': subject, 'body': body}

    def _format_number(self, num: float) -> str:
        """Format large numbers with M/B suffixes"""
        if num >= 1_000_000_000:
            return f"${num / 1_000_000_000:.2f}B"
        elif num >= 1_000_000:
            return f"${num / 1_000_000:.2f}M"
        elif num >= 1_000:
            return f"${num / 1_000:.2f}K"
        else:
            return f"${num:.2f}"

    def close(self):
        """Close database session"""
        self.db_session.close()
