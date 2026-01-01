"""
Advanced Catalyst Detection Pipeline using Multiple LLM Providers
Supports Groq, Ollama, and OpenAI-compatible APIs with RAG
"""

import os
import sys
import json
from typing import List, Dict, Optional, Tuple, Any
from datetime import datetime
from enum import Enum

from loguru import logger
from groq import Groq
import requests
from tenacity import retry, stop_after_attempt, wait_exponential
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Import content compressor
try:
    from utils.content_compressor import ContentCompressor
    CONTENT_COMPRESSOR_AVAILABLE = True
except ImportError:
    CONTENT_COMPRESSOR_AVAILABLE = False
    ContentCompressor = None

# Import cache manager
try:
    from utils.cache import get_cache_manager
    CACHE_AVAILABLE = True
except ImportError:
    CACHE_AVAILABLE = False
    get_cache_manager = None

# Import rate limiter
try:
    from utils.rate_limiter import get_rate_limiter
    RATE_LIMITER_AVAILABLE = True
except ImportError:
    RATE_LIMITER_AVAILABLE = False
    get_rate_limiter = None

# Database and vector DB
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from database.models import db, Filing, PressRelease, EarningsCall, Catalyst

# Conditional import for vector DB (optional dependency)
try:
    from utils.weaviate_client import WeaviateVectorDB
    WEAVIATE_AVAILABLE = True
except ImportError:
    WEAVIATE_AVAILABLE = False
    WeaviateVectorDB = None


class LLMProvider(Enum):
    """Supported LLM providers"""
    GROQ = "groq"
    GEMINI = "gemini"
    CLAUDE_CODE = "claude_code"
    OLLAMA = "ollama"
    OPENAI = "openai"


class AdvancedCatalystDetector:
    """
    Advanced catalyst detection using multiple LLM providers and RAG
    """

    # Extended catalyst type definitions
    CATALYST_TYPES = {
        # Growth Catalysts
        'M&A_ACQUISITION': {
            'category': 'Growth',
            'description': 'Company acquiring another company',
            'keywords': ['acquire', 'acquisition', 'purchase', 'buy', 'takeover']
        },
        'M&A_MERGER': {
            'category': 'Growth',
            'description': 'Merger with another company',
            'keywords': ['merge', 'merger', 'combination', 'join forces']
        },
        'M&A_DIVESTITURE': {
            'category': 'Strategic',
            'description': 'Selling off business unit or subsidiary',
            'keywords': ['divest', 'sell', 'spin off', 'dispose']
        },
        'NEW_PRODUCT': {
            'category': 'Growth',
            'description': 'Launch of major new product or service',
            'keywords': ['launch', 'introduce', 'new product', 'release']
        },
        'NEW_MARKET': {
            'category': 'Growth',
            'description': 'Expansion into new geographic or customer markets',
            'keywords': ['expand', 'enter', 'new market', 'international']
        },
        'PARTNERSHIP': {
            'category': 'Growth',
            'description': 'Strategic partnership or alliance',
            'keywords': ['partner', 'alliance', 'collaborate', 'joint venture']
        },

        # Financial Catalysts
        'CAPEX': {
            'category': 'Financial',
            'description': 'Major capital expenditure announcement',
            'keywords': ['capex', 'capital expenditure', 'investment', 'facility']
        },
        'MARGIN_EXPANSION': {
            'category': 'Financial',
            'description': 'Improvement in profit margins',
            'keywords': ['margin', 'profitability', 'efficiency', 'cost reduction']
        },
        'REVENUE_BEAT': {
            'category': 'Financial',
            'description': 'Revenue exceeding expectations',
            'keywords': ['revenue', 'sales', 'top line', 'exceed', 'beat']
        },
        'EARNINGS_BEAT': {
            'category': 'Financial',
            'description': 'Earnings exceeding expectations',
            'keywords': ['earnings', 'profit', 'bottom line', 'eps', 'beat']
        },
        'GUIDANCE_RAISE': {
            'category': 'Financial',
            'description': 'Company raising future guidance',
            'keywords': ['raise guidance', 'increase outlook', 'improve forecast']
        },
        'DIVIDEND': {
            'category': 'Financial',
            'description': 'Dividend announcement or increase',
            'keywords': ['dividend', 'payout', 'distribution', 'shareholder return']
        },
        'BUYBACK': {
            'category': 'Financial',
            'description': 'Share buyback program',
            'keywords': ['buyback', 'repurchase', 'share repurchase']
        },

        # Management & Strategy
        'MANAGEMENT_CHANGE': {
            'category': 'Management',
            'description': 'CEO, CFO, or key executive changes',
            'keywords': ['appoint', 'hire', 'resign', 'ceo', 'cfo', 'executive']
        },
        'RESTRUCTURING': {
            'category': 'Strategic',
            'description': 'Organizational restructuring',
            'keywords': ['restructure', 'reorganize', 'streamline', 'optimize']
        },
        'COST_CUTTING': {
            'category': 'Strategic',
            'description': 'Cost reduction initiatives',
            'keywords': ['cost cut', 'reduce expenses', 'layoff', 'efficiency']
        },

        # Regulatory & Legal
        'REGULATORY_APPROVAL': {
            'category': 'Regulatory',
            'description': 'FDA, patent, or other regulatory approval',
            'keywords': ['fda', 'approve', 'patent', 'license', 'clearance']
        },
        'CONTRACT_WIN': {
            'category': 'Growth',
            'description': 'Major contract or deal win',
            'keywords': ['contract', 'win', 'award', 'agreement', 'deal']
        },
        'LEGAL_SETTLEMENT': {
            'category': 'Regulatory',
            'description': 'Legal case settlement',
            'keywords': ['settle', 'lawsuit', 'litigation', 'legal']
        },

        # Innovation & Technology
        'R&D_BREAKTHROUGH': {
            'category': 'Innovation',
            'description': 'Research and development breakthrough',
            'keywords': ['breakthrough', 'innovation', 'research', 'develop']
        },
        'TECHNOLOGY_ADOPTION': {
            'category': 'Innovation',
            'description': 'Adoption of new technology (AI, cloud, etc.)',
            'keywords': ['ai', 'cloud', 'digital', 'technology', 'automation']
        }
    }

    # Analysis prompt templates (optimized for accuracy and speed)
    CATALYST_DETECTION_PROMPT = """You are an expert financial analyst. Analyze this corporate filing and identify catalysts that could materially impact stock price.

COMPANY: {company_name} ({ticker})
FILING TYPE: {filing_type}

TEXT:
{text}

STEP-BY-STEP ANALYSIS:
1. Scan for concrete announcements (not speculation or forward-looking statements)
2. Identify material events: M&A, product launches, regulatory approvals, financial changes, partnerships, management changes, major contracts
3. Extract exact evidence quotes that support the catalyst
4. Assess confidence (0.6-1.0): How explicit and definitive is the announcement?
5. Assess materiality (50-100): What is the potential stock price impact?

CONFIDENCE SCORING GUIDELINES:
- 0.9-1.0: Explicit announcement with specific details (e.g., "Company X acquired Company Y for $500M")
- 0.8-0.89: Clear announcement with some details (e.g., "Entered into agreement to acquire...")
- 0.7-0.79: Implied but not fully explicit (e.g., "Strategic partnership discussions")
- 0.6-0.69: Possible catalyst, needs verification (e.g., "Exploring opportunities")

MATERIALITY SCORING GUIDELINES:
- 90-100: Major impact (large M&A, FDA approval, major product launch, CEO change)
- 75-89: Significant impact (mid-size acquisition, partnership, guidance change)
- 60-74: Moderate impact (small acquisition, product update, management change)
- 50-59: Minor impact (small partnership, minor product news)

POSITIVE EXAMPLES (DO FLAG):
1. M&A: "Company entered into definitive agreement to acquire Target Corp for $2.5 billion"
   → type: "M&A_ACQUISITION", confidence: 0.95, materiality: 95

2. Product Launch: "FDA approved our drug X for treatment of condition Y"
   → type: "REGULATORY_APPROVAL", confidence: 0.98, materiality: 98

3. Financial: "Company raised full-year revenue guidance from $1B to $1.2B"
   → type: "GUIDANCE_CHANGE", confidence: 0.92, materiality: 85

NEGATIVE EXAMPLES (DO NOT FLAG):
- Forward-looking statements: "We may explore opportunities in the future"
- Speculation: "Analysts believe the company might..."
- Routine operations: "Company hired new VP of Marketing"
- Historical data: "Revenue increased 10% last quarter" (unless it's new guidance)

Catalyst Types: {catalyst_types}

Return a JSON array. If you find catalysts, return them. If none found, return empty array [].
Example format:
[
  {{
    "type": "M&A_ACQUISITION",
    "title": "Brief title (max 100 chars)",
    "description": "2-3 sentences explaining impact",
    "evidence": "Exact quote from text",
    "confidence": 0.85,
    "materiality": 75,
    "time_sensitive": true
  }}
]

IMPORTANT: Return ONLY valid JSON array, no other text. Be thorough but accurate."""

    EVIDENCE_VERIFICATION_PROMPT = """You are verifying a detected catalyst. Review the original text and confirm:

Catalyst:
{catalyst}

Original Text:
{text}

Questions:
1. Is the evidence quote accurate and present in the text?
2. Is the catalyst type correctly classified?
3. Is the materiality score reasonable?
4. Are there any caveats or conditions mentioned that would reduce confidence?

Return JSON:
{{
  "verified": true/false,
  "adjusted_confidence": 0-1,
  "adjusted_materiality": 0-100,
  "notes": "Any important caveats or adjustments"
}}"""

    def __init__(
        self,
        primary_provider: LLMProvider = LLMProvider.GROQ,
        fallback_provider: Optional[LLMProvider] = LLMProvider.OLLAMA,
        groq_api_key: Optional[str] = None,
        ollama_url: str = "http://localhost:11434",
        use_rag: bool = True
    ):
        """
        Initialize advanced catalyst detector

        Args:
            primary_provider: Primary LLM provider
            fallback_provider: Fallback provider if primary fails
            groq_api_key: Groq API key
            ollama_url: Ollama base URL
            use_rag: Whether to use RAG with vector database
        """
        self.primary_provider = primary_provider
        self.fallback_provider = fallback_provider
        self.use_rag = use_rag
        
        # Initialize content compressor
        if CONTENT_COMPRESSOR_AVAILABLE:
            self.compressor = ContentCompressor()
            logger.info("Content compressor initialized")
        else:
            self.compressor = None
            logger.warning("Content compressor not available - using basic truncation")

        # Initialize Groq client
        self.groq_client = None
        self.groq_model = os.getenv("GROQ_MODEL", "llama-3.1-70b-versatile")
        groq_key = groq_api_key or os.getenv("GROQ_API_KEY")
        if groq_key:
            try:
                self.groq_client = Groq(api_key=groq_key)
                logger.info(f"Groq client initialized (model: {self.groq_model})")
            except Exception as e:
                logger.warning(f"Failed to initialize Groq: {e}")

        # Initialize Gemini client
        self.gemini_key = os.getenv("GEMINI_API_KEY")
        if self.gemini_key:
            logger.info("Gemini API key found")

        self.ollama_url = ollama_url

        # Initialize vector DB if using RAG
        if use_rag and WEAVIATE_AVAILABLE:
            try:
                self.vector_db = WeaviateVectorDB()
                logger.info("Vector database initialized for RAG")
            except Exception as e:
                logger.warning(f"Could not initialize vector DB: {e}. RAG disabled.")
                self.use_rag = False
                self.vector_db = None
        else:
            if use_rag and not WEAVIATE_AVAILABLE:
                logger.warning("Weaviate not available. RAG disabled.")
            self.use_rag = False
            self.vector_db = None

        # Database session
        self.db_session = db.get_session()
        
        # Cache manager
        self.cache = get_cache_manager() if CACHE_AVAILABLE else None
        
        # Rate limiter
        self.rate_limiter = get_rate_limiter() if RATE_LIMITER_AVAILABLE else None

        logger.info(f"Advanced Catalyst Detector initialized (primary: {primary_provider.value})")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10))
    def _call_groq(self, messages: List[Dict[str, str]], model: str = None) -> str:
        """Call Groq API with retry logic and rate limit handling"""
        if not self.groq_client:
            raise ValueError("Groq client not initialized")

        # Use configured model or fallback
        model = model or self.groq_model

        import time

        max_retries = 3
        for attempt in range(max_retries):
            try:
                response = self.groq_client.chat.completions.create(
                    model=model,
                    messages=messages,
                    temperature=0.1,
                    max_tokens=4000
                )
                return response.choices[0].message.content
            except Exception as e:
                error_msg = str(e)
                if hasattr(e, 'response') and hasattr(e.response, 'text'):
                    error_msg += f" - Response: {e.response.text[:200]}"

                # Check if rate limited
                if '429' in error_msg or 'rate_limit' in error_msg.lower():
                    if attempt < max_retries - 1:
                        # Exponential backoff: 2^attempt * 5 seconds
                        wait_time = (2 ** attempt) * 5
                        logger.warning(f"Groq rate limited, waiting {wait_time}s (attempt {attempt + 1}/{max_retries})")
                        time.sleep(wait_time)
                        continue
                    else:
                        logger.error(f"Groq rate limit exceeded after {max_retries} retries")
                        raise

                # Other errors - don't retry
                logger.error(f"Groq API error with model {model}: {error_msg}")
                raise

        raise Exception("Groq API failed after all retries")

    def _call_gemini(self, prompt: str) -> str:
        """Call Google Gemini API with rate limit handling"""
        if not self.gemini_key:
            raise ValueError("Gemini API key not available")

        import time

        # Try different API endpoints and model names (use latest available models)
        endpoints = [
            f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={self.gemini_key}",
            f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={self.gemini_key}",
            f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash-001:generateContent?key={self.gemini_key}",
            f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={self.gemini_key}",
            f"https://generativelanguage.googleapis.com/v1/models/gemini-1.5-flash:generateContent?key={self.gemini_key}",
        ]

        max_retries = 3
        last_error = None

        for attempt in range(max_retries):
            for url in endpoints:
                try:
                    response = requests.post(
                        url,
                        json={
                            "contents": [{
                                "parts": [{"text": prompt}]
                            }],
                            "generationConfig": {
                                "temperature": 0.1,
                                "maxOutputTokens": 4000
                            }
                        },
                        timeout=60
                    )
                    response.raise_for_status()
                    result = response.json()
                    return result["candidates"][0]["content"]["parts"][0]["text"]
                except requests.exceptions.HTTPError as e:
                    last_error = e
                    if e.response.status_code == 404:
                        continue  # Try next endpoint
                    elif e.response.status_code == 429:
                        # Rate limited - wait and retry
                        if attempt < max_retries - 1:
                            wait_time = (2 ** attempt) * 10  # 10s, 20s, 40s
                            logger.warning(f"Gemini rate limited, waiting {wait_time}s (attempt {attempt + 1}/{max_retries})")
                            time.sleep(wait_time)
                            break  # Retry all endpoints
                        else:
                            logger.error("Gemini rate limit exceeded after all retries")
                            raise
                    raise
                except Exception as e:
                    last_error = e
                if url == endpoints[-1]:  # Last endpoint, raise error
                    raise
                continue  # Try next endpoint
        
        raise Exception(f"All Gemini API endpoints failed. Last error: {last_error}")

    def _call_ollama(self, prompt: str, model: str = "llama3.1:8b") -> str:
        """Call Ollama API"""
        try:
            # Try to ensure model is loaded by calling /api/show first
            try:
                requests.post(f"{self.ollama_url}/api/show", json={"name": model}, timeout=5)
            except:
                pass  # Ignore errors, just try to wake up the model
            
            response = requests.post(
                f"{self.ollama_url}/api/generate",
                json={
                    "model": model,
                    "prompt": prompt,
                    "stream": False,
                    "temperature": 0.1
                },
                timeout=120
            )
            response.raise_for_status()
            result = response.json()
            return result.get("response", "")
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 500:
                error_detail = e.response.json().get('error', 'Unknown error')
                logger.warning(f"Ollama model {model} crashed: {error_detail}. Try: ollama pull {model}")
            raise

    def _call_claude_code(self, prompt: str) -> str:
        """Call Claude Code as LLM provider (local instance, requires Node 18)"""
        import subprocess

        claude_code_path = os.getenv('CLAUDE_CODE_PATH', 'claude')

        try:
            # Claude Code requires Node 18, so use nvm
            # Escape single quotes in prompt for shell safety
            escaped_prompt = prompt.replace("'", "'\"'\"'")
            command = f"source ~/.nvm/nvm.sh && nvm use 18 > /dev/null 2>&1 && echo '{escaped_prompt}' | {claude_code_path}"

            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=30,  # 30 second timeout for catalyst analysis
                executable='/bin/bash'
            )

            if result.returncode == 0 and result.stdout:
                return result.stdout.strip()
            else:
                raise Exception(f"Claude Code returned empty: {result.stderr}")

        except subprocess.TimeoutExpired:
            raise Exception("Claude Code timed out")
        except FileNotFoundError:
            raise Exception(f"Claude Code not found at: {claude_code_path}")

    def _call_llm(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        """
        Call LLM with fallback logic (Groq -> Gemini -> Claude Code -> Ollama)

        Args:
            prompt: User prompt
            system_prompt: System prompt

        Returns:
            LLM response
        """
        combined_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        # Try Groq first (fastest, best quality)
        if self.groq_client:
            try:
                logger.debug("Calling Groq...")
                return self._call_groq(messages)
            except Exception as e:
                logger.warning(f"Groq failed: {e}")

        # Try Gemini second (free, good quality)
        if self.gemini_key:
            try:
                logger.debug("Calling Gemini...")
                return self._call_gemini(combined_prompt)
            except Exception as e:
                logger.warning(f"Gemini failed: {e}")

        # Try Claude Code third (local, high quality)
        claude_enabled = os.getenv('CLAUDE_CODE_ENABLED', 'false').lower() == 'true'
        if claude_enabled:
            try:
                logger.debug("Calling Claude Code...")
                return self._call_claude_code(combined_prompt)
            except Exception as e:
                logger.warning(f"Claude Code failed: {e}")

        # Try Ollama last (local, always available)
        try:
            logger.debug("Calling Ollama...")
            return self._call_ollama(combined_prompt)
        except Exception as e:
            logger.error(f"All LLM providers failed. Last error (Ollama): {e}")
            raise Exception("All LLM providers failed")

    def _get_rag_context(self, text: str, document_type: str = 'Filing', limit: int = 3) -> str:
        """
        Get relevant context from vector database using RAG

        Args:
            text: Query text
            document_type: Type of documents to search
            limit: Number of results

        Returns:
            Context string
        """
        if not self.use_rag or not self.vector_db:
            return ""

        try:
            # Search for similar documents
            results = self.vector_db.semantic_search(
                query=text[:500],  # Use first 500 chars as query
                document_type=document_type,
                limit=limit,
                min_certainty=0.7
            )

            if not results:
                return ""

            # Format context
            context_parts = []
            for i, result in enumerate(results, 1):
                ticker = result['metadata'].get('company_ticker', 'Unknown')
                content = result['content'][:300]
                context_parts.append(f"[Similar Document {i} - {ticker}]\n{content}")

            return "\n\n".join(context_parts)

        except Exception as e:
            logger.error(f"RAG context retrieval failed: {e}")
            return ""

    def detect_catalysts(
        self,
        filing: Optional[Filing] = None,
        press_release: Optional[PressRelease] = None,
        earnings_call: Optional[EarningsCall] = None,
        text: Optional[str] = None,
        verify: bool = True
    ) -> List[Catalyst]:
        """
        Detect catalysts from document using advanced LLM pipeline

        Args:
            filing: Filing object (optional)
            press_release: PressRelease object (optional)
            earnings_call: EarningsCall object (optional)
            text: Raw text (if not using database objects)
            verify: Whether to run verification pass

        Returns:
            List of detected Catalyst objects
        """
        # Extract text and metadata
        if filing:
            content = filing.content
            company = filing.company
            doc_type = 'Filing'
            doc_id = filing.id
        elif press_release:
            content = f"{press_release.title}\n\n{press_release.content}"
            company = press_release.company
            doc_type = 'PressRelease'
            doc_id = press_release.id
        elif earnings_call:
            # Combine transcript_text, prepared_remarks, and qa_session
            content_parts = []
            if earnings_call.transcript_text:
                content_parts.append(earnings_call.transcript_text)
            if earnings_call.prepared_remarks:
                content_parts.append(earnings_call.prepared_remarks)
            if earnings_call.qa_session:
                content_parts.append(earnings_call.qa_session)
            content = "\n\n".join(content_parts) if content_parts else ""
            company = earnings_call.company
            doc_type = 'EarningsCall'
            doc_id = earnings_call.id
        elif text:
            content = text
            company = None
            doc_type = None
            doc_id = None
        else:
            raise ValueError("Must provide either a document object or text")

        if not content or len(content) < 100:
            logger.warning("Content too short for analysis")
            return []

        # Intelligently compress content if compressor is available
        filing_type = filing.filing_type if filing else (doc_type or "Document")
        keywords = []
        
        if self.compressor:
            if filing:
                # Compress SEC filing
                compressed_data = self.compressor.compress_filing(content, filing_type)
                text_snippet = compressed_data['compressed']
                keywords = compressed_data.get('keywords', [])
                logger.info(f"Compressed filing from {len(content)} to {len(text_snippet)} chars "
                          f"(sections: {len(compressed_data.get('sections', {}))}, keywords: {len(keywords)})")
            elif press_release:
                # Compress press release
                compressed_data = self.compressor.compress_press_release(content)
                text_snippet = compressed_data['compressed']
                keywords = compressed_data.get('keywords', [])
                logger.info(f"Compressed press release from {len(content)} to {len(text_snippet)} chars")
            elif earnings_call:
                # Compress earnings call
                compressed_data = self.compressor.compress_earnings_call(content)
                text_snippet = compressed_data['compressed']
                keywords = compressed_data.get('keywords', [])
                logger.info(f"Compressed earnings call from {len(content)} to {len(text_snippet)} chars")
            else:
                # Fallback for text input
                text_snippet = content[:6000] if len(content) > 6000 else content
        else:
            # Fallback: simple truncation
            max_length = 6000
            if len(content) > max_length:
                logger.info(f"Truncating content from {len(content)} to {max_length} chars")
                text_snippet = content[:max_length] + "\n... [truncated]"
            else:
                text_snippet = content

        # Get RAG context if enabled
        rag_context = self._get_rag_context(content, doc_type) if self.use_rag else ""

        # Build prompt with company context
        catalyst_types_list = ', '.join(self.CATALYST_TYPES.keys())

        # Get company info
        company_name = company.name if company else "Unknown Company"
        ticker = company.ticker if company else "N/A"
        
        # Add keywords to prompt if available
        keywords_str = f"\n\nKey terms: {', '.join(keywords[:15])}" if keywords else ""
        
        prompt = self.CATALYST_DETECTION_PROMPT.format(
            company_name=company_name,
            ticker=ticker,
            filing_type=filing_type,
            text=text_snippet + keywords_str,
            catalyst_types=catalyst_types_list
        )

        # Call LLM
        logger.info(f"Analyzing document with {self.primary_provider.value}...")
        try:
            response = self._call_llm(prompt)
            logger.debug(f"LLM response received ({len(response)} chars)")
        except Exception as e:
            logger.error(f"LLM call failed: {e}")
            return []

        # Parse JSON response
        try:
            # Extract JSON from response (handle markdown code blocks)
            json_str = response.strip()
            if json_str.startswith("```json"):
                json_str = json_str[7:]
            if json_str.startswith("```"):
                json_str = json_str[3:]
            if json_str.endswith("```"):
                json_str = json_str[:-3]
            json_str = json_str.strip()

            catalysts_data = json.loads(json_str)
            if not isinstance(catalysts_data, list):
                logger.warning(f"LLM returned non-list data: {type(catalysts_data)}. Converting to list.")
                catalysts_data = [catalysts_data] if catalysts_data else []
            logger.info(f"Parsed {len(catalysts_data)} potential catalysts from LLM response")
            
            # Debug: Log the actual response if empty
            if len(catalysts_data) == 0:
                logger.warning(f"LLM returned empty catalyst list. Raw response (first 500 chars): {response[:500]}")
                logger.warning(f"Parsed JSON: {json_str[:500]}")
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM response as JSON: {e}")
            logger.error(f"Response preview (first 500 chars): {response[:500]}")
            logger.error(f"Response preview (last 200 chars): {response[-200:]}")
            return []

        # Create Catalyst objects
        catalysts = []
        if not catalysts_data:
            logger.info("No catalysts detected by LLM (empty response)")
            return []
        
        logger.debug(f"Processing {len(catalysts_data)} potential catalysts from LLM")
        for cat_data in catalysts_data:
            try:
                # Get scores (verification disabled for speed)
                confidence = cat_data.get('confidence', 0.5)
                materiality = cat_data.get('materiality', 50)

                # Skip low confidence catalysts early
                if confidence < 0.6:
                    logger.debug(f"Skipping low confidence catalyst: {cat_data.get('title', 'Unknown')} (confidence: {confidence:.2f})")
                    continue

                # Create catalyst object
                catalyst = Catalyst(
                    company_id=company.id if company else None,
                    filing_id=filing.id if filing else None,
                    catalyst_type=cat_data.get('type', 'UNKNOWN'),
                    catalyst_subtype=self._get_catalyst_category(cat_data.get('type')),
                    title=cat_data.get('title', 'Untitled'),
                    description=cat_data.get('description', ''),
                    evidence=cat_data.get('evidence', ''),
                    sentiment_score=cat_data.get('sentiment', 0.0),
                    confidence_score=confidence,
                    materiality_score=materiality,
                    is_time_sensitive=cat_data.get('time_sensitive', False),
                    detected_at=datetime.utcnow()
                )

                catalysts.append(catalyst)
                logger.info(f"Detected catalyst: {catalyst.title} (confidence: {confidence:.2f})")

            except Exception as e:
                logger.error(f"Error creating catalyst object: {e}")
                continue

        # Save to database if we have document context
        if catalysts:
            if doc_id:
                for catalyst in catalysts:
                    self.db_session.add(catalyst)
                self.db_session.commit()
                logger.info(f"✅ Saved {len(catalysts)} catalysts to database")
            else:
                logger.warning(f"Found {len(catalysts)} catalysts but no doc_id to save them")
        else:
            logger.info("No catalysts created (all filtered out or empty response)")

        return catalysts

    def _verify_catalyst(self, catalyst_data: Dict, original_text: str) -> Dict:
        """
        Verification pass for detected catalyst

        Args:
            catalyst_data: Detected catalyst data
            original_text: Original document text

        Returns:
            Verification results
        """
        prompt = self.EVIDENCE_VERIFICATION_PROMPT.format(
            catalyst=json.dumps(catalyst_data, indent=2),
            text=original_text[:5000]  # Limit text size
        )

        try:
            response = self._call_llm(prompt)
            
            # Parse JSON
            json_str = response.strip()
            if json_str.startswith("```json"):
                json_str = json_str[7:]
            if json_str.startswith("```"):
                json_str = json_str[3:]
            if json_str.endswith("```"):
                json_str = json_str[:-3]
            
            verification = json.loads(json_str.strip())
            return verification

        except Exception as e:
            logger.error(f"Verification failed: {e}")
            return {
                'verified': True,  # Default to accepting if verification fails
                'adjusted_confidence': catalyst_data.get('confidence', 0.5),
                'adjusted_materiality': catalyst_data.get('materiality', 50),
                'notes': 'Verification failed'
            }

    def _get_catalyst_category(self, catalyst_type: str) -> str:
        """Get category for catalyst type"""
        if catalyst_type in self.CATALYST_TYPES:
            return self.CATALYST_TYPES[catalyst_type]['category']
        return 'Unknown'

    def batch_analyze(
        self,
        limit: int = 10,
        document_types: List[str] = ['filing', 'press_release', 'earnings_call']
    ) -> Dict[str, int]:
        """
        Batch analyze unprocessed documents

        Args:
            limit: Maximum documents to process
            document_types: Types of documents to analyze

        Returns:
            Statistics
        """
        stats = {
            'filings_processed': 0,
            'press_releases_processed': 0,
            'earnings_calls_processed': 0,
            'catalysts_detected': 0
        }

        # Process filings
        if 'filing' in document_types:
            filings = self.db_session.query(Filing).filter_by(processed=False).limit(limit).all()
            logger.info(f"Processing {len(filings)} filings...")
            
            for filing in filings:
                catalysts = self.detect_catalysts(filing=filing)
                stats['catalysts_detected'] += len(catalysts)
                filing.processed = True
                self.db_session.commit()
                stats['filings_processed'] += 1

        # Process press releases
        if 'press_release' in document_types:
            releases = self.db_session.query(PressRelease).filter_by(processed=False).limit(limit).all()
            logger.info(f"Processing {len(releases)} press releases...")
            
            for release in releases:
                catalysts = self.detect_catalysts(press_release=release)
                stats['catalysts_detected'] += len(catalysts)
                release.processed = True
                self.db_session.commit()
                stats['press_releases_processed'] += 1

        # Process earnings calls
        if 'earnings_call' in document_types:
            calls = self.db_session.query(EarningsCall).filter_by(processed=False).limit(limit).all()
            logger.info(f"Processing {len(calls)} earnings calls...")
            
            for call in calls:
                catalysts = self.detect_catalysts(earnings_call=call)
                stats['catalysts_detected'] += len(catalysts)
                call.processed = True
                self.db_session.commit()
                stats['earnings_calls_processed'] += 1

        logger.info(f"✅ Batch analysis complete: {stats}")
        return stats

    def close(self):
        """Close connections"""
        if self.vector_db:
            self.vector_db.close()
        self.db_session.close()


# CLI interface
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Advanced Catalyst Detection")
    parser.add_argument("--provider", type=str, default="groq", choices=['groq', 'ollama'],
                        help="Primary LLM provider")
    parser.add_argument("--batch", action="store_true", help="Run batch analysis")
    parser.add_argument("--limit", type=int, default=10, help="Batch limit")
    parser.add_argument("--no-rag", action="store_true", help="Disable RAG")
    parser.add_argument("--no-verify", action="store_true", help="Disable verification")

    args = parser.parse_args()

    # Setup logging
    logger.add("data/logs/catalyst_detector.log", rotation="10 MB")

    # Initialize detector
    provider = LLMProvider.GROQ if args.provider == 'groq' else LLMProvider.OLLAMA
    detector = AdvancedCatalystDetector(
        primary_provider=provider,
        use_rag=not args.no_rag
    )

    try:
        if args.batch:
            stats = detector.batch_analyze(limit=args.limit)
            print(f"\n✅ Batch Analysis Complete:")
            print(f"  Filings processed: {stats['filings_processed']}")
            print(f"  Press releases processed: {stats['press_releases_processed']}")
            print(f"  Earnings calls processed: {stats['earnings_calls_processed']}")
            print(f"  Total catalysts detected: {stats['catalysts_detected']}")
        else:
            print("Use --batch to run batch analysis")

    finally:
        detector.close()
