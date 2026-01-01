"""
Data Validation and Sanitization
Validates and sanitizes data before database insertion
"""

import re
from typing import Optional, Dict, Any
from datetime import datetime
from loguru import logger


class DataValidator:
    """Validate and sanitize data before database operations"""
    
    # Ticker format: 1-5 uppercase letters/numbers
    TICKER_PATTERN = re.compile(r'^[A-Z0-9]{1,5}$')
    
    # Accession number format: 10 digits, dash, 10 digits, dash, 2 digits
    ACCESSION_PATTERN = re.compile(r'^\d{10}-\d{10}-\d{2}$')
    
    # URL pattern
    URL_PATTERN = re.compile(r'^https?://[^\s/$.?#].[^\s]*$', re.IGNORECASE)
    
    def __init__(self):
        """Initialize validator"""
        logger.info("Data Validator initialized")
    
    def validate_ticker(self, ticker: str) -> bool:
        """Validate ticker format"""
        if not ticker:
            return False
        return bool(self.TICKER_PATTERN.match(ticker.upper()))
    
    def validate_accession_number(self, accession: str) -> bool:
        """Validate SEC accession number format"""
        if not accession:
            return False
        return bool(self.ACCESSION_PATTERN.match(accession))
    
    def validate_url(self, url: str) -> bool:
        """Validate URL format"""
        if not url:
            return False
        return bool(self.URL_PATTERN.match(url))
    
    def validate_market_cap(self, market_cap: Optional[float]) -> bool:
        """Validate market cap is in reasonable range"""
        if market_cap is None:
            return True  # Optional field
        # Market cap should be positive and less than $10 trillion
        return 0 < market_cap < 10_000_000_000_000
    
    def validate_financial_metric(self, value: Optional[float], metric_name: str) -> bool:
        """Validate financial metric values"""
        if value is None:
            return True  # Optional field
        
        # Define reasonable ranges for common metrics
        ranges = {
            'revenue': (-1_000_000_000_000, 1_000_000_000_000),  # -1T to 1T
            'net_income': (-500_000_000_000, 500_000_000_000),  # -500B to 500B
            'eps': (-1000, 1000),  # -$1000 to $1000 per share
            'assets': (0, 10_000_000_000_000),  # 0 to 10T
            'liabilities': (0, 10_000_000_000_000),  # 0 to 10T
        }
        
        min_val, max_val = ranges.get(metric_name, (-float('inf'), float('inf')))
        return min_val <= value <= max_val
    
    def validate_score(self, score: Optional[float], min_val: float = 0.0, max_val: float = 100.0) -> bool:
        """Validate score is in range"""
        if score is None:
            return True
        return min_val <= score <= max_val
    
    def sanitize_text(self, text: Optional[str], max_length: Optional[int] = None) -> Optional[str]:
        """
        Sanitize text content
        
        Args:
            text: Text to sanitize
            max_length: Maximum length (None = no limit)
            
        Returns:
            Sanitized text or None
        """
        if not text:
            return None
        
        # Remove null bytes
        text = text.replace('\x00', '')
        
        # Normalize whitespace (replace multiple spaces/newlines with single)
        text = re.sub(r'\s+', ' ', text)
        text = re.sub(r'\n\s*\n', '\n\n', text)
        
        # Trim
        text = text.strip()
        
        # Apply length limit
        if max_length and len(text) > max_length:
            text = text[:max_length] + "... [truncated]"
        
        return text
    
    def validate_company(self, company_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate company data
        
        Returns:
            Dictionary with 'valid' (bool) and 'errors' (list) keys
        """
        errors = []
        
        if 'ticker' in company_data:
            if not self.validate_ticker(company_data['ticker']):
                errors.append(f"Invalid ticker format: {company_data['ticker']}")
        
        if 'market_cap' in company_data:
            if not self.validate_market_cap(company_data.get('market_cap')):
                errors.append(f"Invalid market cap: {company_data.get('market_cap')}")
        
        return {
            'valid': len(errors) == 0,
            'errors': errors
        }
    
    def validate_filing(self, filing_data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate filing data"""
        errors = []
        
        if 'accession_number' in filing_data:
            if not self.validate_accession_number(filing_data['accession_number']):
                errors.append(f"Invalid accession number format: {filing_data['accession_number']}")
        
        if 'url' in filing_data and filing_data['url']:
            if not self.validate_url(filing_data['url']):
                errors.append(f"Invalid URL: {filing_data['url']}")
        
        if 'filing_date' in filing_data:
            filing_date = filing_data['filing_date']
            if isinstance(filing_date, datetime):
                # Check date is not in future and not too old (before 1990)
                if filing_date > datetime.now():
                    errors.append("Filing date cannot be in the future")
                elif filing_date.year < 1990:
                    errors.append("Filing date too old (before 1990)")
        
        return {
            'valid': len(errors) == 0,
            'errors': errors
        }
    
    def validate_catalyst(self, catalyst_data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate catalyst data"""
        errors = []
        
        if 'confidence_score' in catalyst_data:
            if not self.validate_score(catalyst_data['confidence_score'], 0.0, 1.0):
                errors.append(f"Invalid confidence score: {catalyst_data['confidence_score']}")
        
        if 'materiality_score' in catalyst_data:
            if not self.validate_score(catalyst_data['materiality_score'], 0.0, 100.0):
                errors.append(f"Invalid materiality score: {catalyst_data['materiality_score']}")
        
        if 'sentiment_score' in catalyst_data:
            if not self.validate_score(catalyst_data['sentiment_score'], -1.0, 1.0):
                errors.append(f"Invalid sentiment score: {catalyst_data['sentiment_score']}")
        
        return {
            'valid': len(errors) == 0,
            'errors': errors
        }
    
    def validate_financial_metrics(self, metrics_data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate financial metrics"""
        errors = []
        
        for metric_name, value in metrics_data.items():
            if value is not None and isinstance(value, (int, float)):
                if not self.validate_financial_metric(value, metric_name):
                    errors.append(f"Invalid {metric_name}: {value}")
        
        return {
            'valid': len(errors) == 0,
            'errors': errors
        }


# Global validator instance
_validator: Optional[DataValidator] = None


def get_validator() -> DataValidator:
    """Get or create global validator instance"""
    global _validator
    if _validator is None:
        _validator = DataValidator()
    return _validator

