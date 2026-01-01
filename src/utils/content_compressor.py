"""
Intelligent Content Compression for LLM Analysis
Extracts key sections, keywords, and compresses content while preserving important information
"""

import re
from typing import List, Dict, Tuple, Optional
from loguru import logger


class ContentCompressor:
    """Compress and extract key information from documents for LLM analysis"""
    
    # SEC filing section patterns
    SEC_SECTION_PATTERNS = {
        'item_1_01': re.compile(r'ITEM\s+1\.01\s+ENTRY\s+INTO\s+A\s+MATERIAL\s+DEFINITIVE\s+AGREEMENT.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_1_02': re.compile(r'ITEM\s+1\.02\s+TERMINATION\s+OF\s+A\s+MATERIAL\s+DEFINITIVE\s+AGREEMENT.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_2_01': re.compile(r'ITEM\s+2\.01\s+COMPLETION\s+OF\s+ACQUISITION.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_2_02': re.compile(r'ITEM\s+2\.02\s+RESULTS\s+OF\s+OPERATIONS\s+AND\s+FINANCIAL\s+CONDITION.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_2_03': re.compile(r'ITEM\s+2\.03\s+CREATION\s+OF\s+A\s+DIRECT\s+FINANCIAL\s+OBLIGATION.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_2_04': re.compile(r'ITEM\s+2\.04\s+TRIGGERING\s+EVENTS.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_2_05': re.compile(r'ITEM\s+2\.05\s+COSTS\s+ASSOCIATED\s+WITH\s+EXIT\s+OR\s+DISPOSAL\s+ACTIVITIES.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_2_06': re.compile(r'ITEM\s+2\.06\s+MATERIAL\s+IMPAIRMENTS.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_3_01': re.compile(r'ITEM\s+3\.01\s+NOTICE\s+OF\s+DELISTING.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_3_02': re.compile(r'ITEM\s+3\.02\s+UNREGISTERED\s+SALES\s+OF\s+EQUITY\s+SECURITIES.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_3_03': re.compile(r'ITEM\s+3\.03\s+MATERIAL\s+MODIFICATION.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_4_01': re.compile(r'ITEM\s+4\.01\s+CHANGES\s+IN\s+REGISTRANT\'S\s+CERTIFYING\s+ACCOUNTANT.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_4_02': re.compile(r'ITEM\s+4\.02\s+NON-RELIANCE.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_5_01': re.compile(r'ITEM\s+5\.01\s+CHANGES\s+IN\s+CONTROL.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_5_02': re.compile(r'ITEM\s+5\.02\s+DEPARTURE\s+OF\s+DIRECTORS.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_5_03': re.compile(r'ITEM\s+5\.03\s+AMENDMENTS\s+TO\s+ARTICLES.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_5_07': re.compile(r'ITEM\s+5\.07\s+SUBMISSION\s+OF\s+MATTERS.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_7_01': re.compile(r'ITEM\s+7\.01\s+REGULATION\s+FD\s+DISCLOSURE.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_8_01': re.compile(r'ITEM\s+8\.01\s+OTHER\s+EVENTS.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'item_9_01': re.compile(r'ITEM\s+9\.01\s+FINANCIAL\s+STATEMENTS.*?(?=ITEM\s+\d+\.|$)', re.IGNORECASE | re.DOTALL),
        'mdna': re.compile(r'MANAGEMENT\'S\s+DISCUSSION\s+AND\s+ANALYSIS.*?(?=(?:ITEM|PART)\s+\d+|$)', re.IGNORECASE | re.DOTALL),
        'risk_factors': re.compile(r'RISK\s+FACTORS.*?(?=(?:ITEM|PART)\s+\d+|$)', re.IGNORECASE | re.DOTALL),
        'forward_looking': re.compile(r'FORWARD[-\s]?LOOKING\s+STATEMENTS.*?(?=(?:ITEM|PART)\s+\d+|$)', re.IGNORECASE | re.DOTALL),
    }
    
    # Important keywords for catalyst detection
    CATALYST_KEYWORDS = [
        # M&A
        'acquisition', 'merger', 'acquired', 'merged', 'takeover', 'buyout',
        # Financial
        'revenue', 'earnings', 'profit', 'loss', 'guidance', 'forecast', 'outlook',
        # Products/Approvals
        'approval', 'FDA', 'launch', 'product', 'drug', 'trial', 'phase',
        # Partnerships
        'partnership', 'agreement', 'contract', 'deal', 'collaboration',
        # Management
        'CEO', 'CFO', 'resign', 'appoint', 'hire', 'departure',
        # Regulatory
        'SEC', 'investigation', 'settlement', 'litigation', 'lawsuit',
        # Strategic
        'restructuring', 'spin-off', 'divestiture', 'bankruptcy', 'liquidation',
        # Financial events
        'dividend', 'buyback', 'split', 'offering', 'debt', 'equity',
    ]
    
    # Boilerplate patterns to remove
    BOILERPLATE_PATTERNS = [
        re.compile(r'This\s+document\s+contains\s+forward[-\s]?looking\s+statements.*?actual\s+results.*?may\s+differ', re.IGNORECASE | re.DOTALL),
        re.compile(r'Pursuant\s+to\s+the\s+requirements\s+of\s+the\s+Securities\s+Exchange\s+Act.*?', re.IGNORECASE | re.DOTALL),
        re.compile(r'Table\s+of\s+Contents.*?(?=\n\n)', re.IGNORECASE | re.DOTALL),
    ]
    
    def compress_filing(self, content: str, filing_type: str) -> Dict[str, any]:
        """
        Compress SEC filing content by extracting key sections and keywords
        
        Args:
            content: Full filing content
            filing_type: Type of filing (8-K, 10-K, 10-Q, etc.)
            
        Returns:
            Dict with compressed content, key sections, and keywords
        """
        if not content or len(content) < 100:
            return {
                'compressed': content,
                'sections': {},
                'keywords': [],
                'summary': ''
            }
        
        # Extract key sections based on filing type
        sections = self._extract_sections(content, filing_type)
        
        # Extract keywords
        keywords = self._extract_keywords(content)
        
        # Build compressed content
        compressed_parts = []
        
        # For 8-K filings, prioritize items
        if filing_type == '8-K':
            for item_key in ['item_1_01', 'item_1_02', 'item_2_01', 'item_2_02', 
                           'item_2_03', 'item_2_04', 'item_5_01', 'item_5_02', 
                           'item_8_01', 'item_9_01']:
                if item_key in sections and sections[item_key] and len(sections[item_key]) > 50:
                    compressed_parts.append(f"[{item_key.upper().replace('_', ' ')}]\n{sections[item_key][:2000]}")
        
        # For 10-K/10-Q, prioritize MD&A and Risk Factors
        elif filing_type in ['10-K', '10-Q']:
            for section_key in ['mdna', 'risk_factors', 'forward_looking']:
                if section_key in sections and sections[section_key] and len(sections[section_key]) > 100:
                    compressed_parts.append(f"[{section_key.upper().replace('_', ' ')}]\n{sections[section_key][:3000]}")
            
            # Also include important 8-K items if present
            for item_key in ['item_2_02', 'item_2_06']:
                if item_key in sections and sections[item_key] and len(sections[item_key]) > 50:
                    compressed_parts.append(f"[{item_key.upper().replace('_', ' ')}]\n{sections[item_key][:2000]}")
        
        # If no sections found or sections are too small, use keyword-based extraction
        if not compressed_parts or sum(len(p) for p in compressed_parts) < 500:
            keyword_content = self._extract_by_keywords(content, keywords)
            if keyword_content and len(keyword_content) > 200:
                compressed_parts.append(keyword_content)
        
        # Fallback: if still too small, use first portion of content
        if not compressed_parts or sum(len(p) for p in compressed_parts) < 500:
            logger.warning(f"Compression too aggressive, using first 4000 chars as fallback")
            # Extract first portion with some intelligence
            first_portion = content[:4000]
            # Try to find a good break point (end of paragraph)
            break_point = first_portion.rfind('\n\n')
            if break_point > 2000:
                first_portion = first_portion[:break_point]
            compressed_parts.append(f"[EXCERPT]\n{first_portion}")
        
        # Combine and clean
        compressed = '\n\n'.join(compressed_parts)
        compressed = self._remove_boilerplate(compressed)
        compressed = self._clean_text(compressed)
        
        # Limit total size
        max_size = 6000  # Reduced from 8000 for better token efficiency
        if len(compressed) > max_size:
            compressed = compressed[:max_size] + "\n... [compressed]"
        
        return {
            'compressed': compressed,
            'sections': {k: v[:500] for k, v in sections.items() if v},  # Store previews
            'keywords': keywords[:20],  # Top 20 keywords
            'summary': self._create_summary(compressed, keywords)
        }
    
    def compress_press_release(self, content: str) -> Dict[str, any]:
        """Compress press release content"""
        if not content or len(content) < 100:
            return {'compressed': content, 'keywords': []}
        
        # Extract first paragraph (usually the summary)
        first_para = content.split('\n\n')[0] if '\n\n' in content else content[:500]
        
        # Extract sentences with keywords
        sentences = self._extract_key_sentences(content)
        
        # Combine
        compressed = first_para + '\n\n' + '\n'.join(sentences[:10])
        compressed = self._clean_text(compressed)
        
        # Limit size
        if len(compressed) > 4000:
            compressed = compressed[:4000] + "\n... [compressed]"
        
        keywords = self._extract_keywords(content)
        
        return {
            'compressed': compressed,
            'keywords': keywords[:15]
        }
    
    def compress_earnings_call(self, content: str) -> Dict[str, any]:
        """Compress earnings call transcript"""
        if not content or len(content) < 100:
            return {'compressed': content, 'keywords': []}
        
        # Extract key sections: prepared remarks and Q&A highlights
        parts = content.split('\n\n')
        
        # Find Q&A section
        qa_start = -1
        for i, part in enumerate(parts):
            if 'question' in part.lower() or 'q&a' in part.lower() or 'question and answer' in part.lower():
                qa_start = i
                break
        
        compressed_parts = []
        
        # Include first few paragraphs (usually prepared remarks summary)
        compressed_parts.extend(parts[:3])
        
        # Include Q&A if found
        if qa_start > 0:
            compressed_parts.extend(parts[qa_start:qa_start+10])
        
        compressed = '\n\n'.join(compressed_parts)
        compressed = self._clean_text(compressed)
        
        if len(compressed) > 5000:
            compressed = compressed[:5000] + "\n... [compressed]"
        
        keywords = self._extract_keywords(content)
        
        return {
            'compressed': compressed,
            'keywords': keywords[:20]
        }
    
    def _extract_sections(self, content: str, filing_type: str) -> Dict[str, str]:
        """Extract key sections from SEC filing"""
        sections = {}
        
        for section_name, pattern in self.SEC_SECTION_PATTERNS.items():
            match = pattern.search(content)
            if match:
                section_text = match.group(0)
                # Clean and limit section size
                section_text = self._clean_text(section_text)
                
                # Only include if section has meaningful content (at least 50 chars)
                if len(section_text) < 50:
                    continue  # Skip very short sections (likely false matches)
                
                if len(section_text) > 3000:
                    section_text = section_text[:3000] + "... [truncated]"
                sections[section_name] = section_text
        
        return sections
    
    def _extract_keywords(self, content: str) -> List[str]:
        """Extract important keywords from content"""
        # Find sentences containing catalyst keywords
        sentences = re.split(r'[.!?]+\s+', content)
        keyword_sentences = []
        
        content_lower = content.lower()
        found_keywords = []
        
        for keyword in self.CATALYST_KEYWORDS:
            if keyword.lower() in content_lower:
                found_keywords.append(keyword)
                # Find sentences with this keyword
                pattern = re.compile(rf'[^.!?]*{re.escape(keyword)}[^.!?]*[.!?]', re.IGNORECASE)
                matches = pattern.findall(content)
                keyword_sentences.extend(matches[:2])  # Max 2 sentences per keyword
        
        # Also extract numbers and dates (important for financial data)
        numbers = re.findall(r'\$?\d+[.,]?\d*[BMK]?', content)
        dates = re.findall(r'\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4}\b', content)
        
        # Combine and deduplicate
        all_keywords = found_keywords + numbers[:5] + dates[:3]
        
        return list(set(all_keywords))
    
    def _extract_key_sentences(self, content: str, max_sentences: int = 15) -> List[str]:
        """Extract most important sentences based on keyword density"""
        sentences = re.split(r'[.!?]+\s+', content)
        
        # Score sentences by keyword presence
        scored_sentences = []
        for sentence in sentences:
            if len(sentence) < 20:  # Skip very short sentences
                continue
            
            score = 0
            sentence_lower = sentence.lower()
            
            # Count keyword matches
            for keyword in self.CATALYST_KEYWORDS:
                if keyword.lower() in sentence_lower:
                    score += 1
            
            # Bonus for numbers/dates
            if re.search(r'\$?\d+[.,]?\d*[BMK]?', sentence):
                score += 2
            
            if score > 0:
                scored_sentences.append((score, sentence))
        
        # Sort by score and return top sentences
        scored_sentences.sort(reverse=True, key=lambda x: x[0])
        return [s[1] for s in scored_sentences[:max_sentences]]
    
    def _extract_by_keywords(self, content: str, keywords: List[str]) -> str:
        """Extract content around keywords"""
        if not keywords:
            # Fallback: return first 4000 chars with intelligent break
            break_point = content[:4000].rfind('\n\n')
            if break_point > 2000:
                return content[:break_point]
            return content[:4000]
        
        # Find sentences/paragraphs containing keywords
        sentences = self._extract_key_sentences(content, max_sentences=30)  # Increased from 20
        extracted = '\n'.join(sentences)
        
        # Ensure minimum size
        if len(extracted) < 1500:
            # Add more context from beginning
            additional = content[:2000]
            extracted = extracted + "\n\n[ADDITIONAL CONTEXT]\n" + additional
        
        return extracted
    
    def _remove_boilerplate(self, text: str) -> str:
        """Remove common boilerplate text"""
        for pattern in self.BOILERPLATE_PATTERNS:
            text = pattern.sub('', text)
        return text
    
    def _clean_text(self, text: str) -> str:
        """Clean and normalize text"""
        # Remove excessive whitespace
        text = re.sub(r'\s+', ' ', text)
        text = re.sub(r'\n\s*\n\s*\n+', '\n\n', text)
        
        # Remove page numbers and headers
        text = re.sub(r'Page\s+\d+\s+of\s+\d+', '', text, flags=re.IGNORECASE)
        text = re.sub(r'^\d+\s+$', '', text, flags=re.MULTILINE)
        
        return text.strip()
    
    def _create_summary(self, compressed: str, keywords: List[str]) -> str:
        """Create a brief summary of the compressed content"""
        # Take first 200 chars and add keywords
        summary = compressed[:200]
        if keywords:
            summary += f"\n\nKey terms: {', '.join(keywords[:10])}"
        return summary

