"""
Claude Code Integration Client
Uses local Claude Code instance for deep investment research
"""

import os
import subprocess
import json
from typing import Dict, Optional
from loguru import logger


class ClaudeCodeClient:
    """Client for integrating with local Claude Code instance"""

    def __init__(self):
        self.enabled = os.getenv('CLAUDE_CODE_ENABLED', 'false').lower() == 'true'
        self.claude_code_path = os.getenv('CLAUDE_CODE_PATH', 'claude-code')

    def research_company(self, ticker: str, catalyst_info: Dict) -> Optional[str]:
        """
        Use Claude Code to research a company deeply

        Args:
            ticker: Stock ticker symbol
            catalyst_info: Information about the catalyst

        Returns:
            Investment thesis and analysis, or None if failed
        """
        if not self.enabled:
            return None

        try:
            # Create research prompt
            prompt = self._create_research_prompt(ticker, catalyst_info)

            logger.info(f"🤖 Researching {ticker} with Claude Code...")

            # Call Claude Code with nvm (requires Node 18)
            # Use shell=True to support nvm command
            command = f"source ~/.nvm/nvm.sh && nvm use 18 > /dev/null 2>&1 && echo '{prompt}' | {self.claude_code_path}"

            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=60,  # 60 second timeout for research
                executable='/bin/bash'
            )

            if result.returncode == 0 and result.stdout:
                logger.info(f"✅ Claude Code research complete for {ticker}")
                return f"\n🤖 *Claude Code Deep Research*\n\n{result.stdout.strip()}"
            else:
                logger.warning(f"Claude Code returned empty or failed: {result.stderr}")
                return None

        except subprocess.TimeoutExpired:
            logger.warning(f"Claude Code research timed out for {ticker}")
            return None
        except FileNotFoundError:
            logger.warning(f"Claude Code CLI not found at: {self.claude_code_path}")
            logger.info("Tip: Install Claude Code and ensure nvm is installed")
            return None
        except Exception as e:
            logger.error(f"Claude Code research failed: {e}")
            return None

    def _create_research_prompt(self, ticker: str, catalyst_info: Dict) -> str:
        """Create detailed research prompt for Claude Code"""
        catalyst_type = catalyst_info.get('type', 'Unknown')
        catalyst_title = catalyst_info.get('title', '')
        score = catalyst_info.get('score', 0)

        prompt = f"""
Research the investment opportunity for {ticker}:

CATALYST DETECTED:
- Type: {catalyst_type}
- Event: {catalyst_title}
- Impact Score: {score}/100

RESEARCH OBJECTIVES:
1. Company Overview
   - Business model and competitive moat
   - Market position and addressable market
   - Recent financial performance

2. Catalyst Analysis
   - Why this catalyst matters
   - Historical precedents (similar events in this sector)
   - Expected market reaction

3. Financial Deep Dive
   - Key metrics and ratios
   - Cash flow analysis
   - Balance sheet strength
   - Insider ownership and recent transactions

4. Valuation
   - Current valuation vs peers
   - DCF analysis if data available
   - Price targets from analysts

5. Risks & Considerations
   - Downside scenarios
   - Red flags
   - Macro headwinds

6. Investment Thesis
   - Bull case (3-5 key points)
   - Bear case (3-5 key points)
   - Risk/reward assessment
   - Recommended action (buy/hold/pass)

Please provide actionable insights in a concise format (max 500 words).
Format the response in Telegram Markdown with:
- *Bold* for key points
- Bullet points for lists
- Clear sections

Focus on: Investment thesis, key risks, and recommended action.
"""
        return prompt


# Global instance
claude_client = ClaudeCodeClient()
