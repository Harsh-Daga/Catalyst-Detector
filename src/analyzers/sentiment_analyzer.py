"""
Sentiment Analysis using FinBERT
Analyzes financial text sentiment (positive, negative, neutral)
"""

import os
import sys
from typing import Tuple, Dict
from loguru import logger
import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification
import numpy as np

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.models import db, Filing


class SentimentAnalyzer:
    """Financial sentiment analysis using FinBERT"""

    def __init__(self, model_name: str = "ProsusAI/finbert", device: str = None):
        """
        Initialize FinBERT model

        Args:
            model_name: HuggingFace model name
            device: 'cpu', 'cuda', or 'mps' (auto-detect if None)
        """
        self.model_name = model_name

        # Auto-detect device (M1/M2 Mac support)
        if device is None:
            if torch.cuda.is_available():
                device = 'cuda'
            elif hasattr(torch.backends, 'mps') and torch.backends.mps.is_available():
                device = 'mps'  # Apple Silicon GPU
                logger.info("M1/M2 Mac detected - using Metal Performance Shaders (MPS)")
            else:
                device = 'cpu'
        self.device = device

        logger.info(f"Loading FinBERT model on {device}...")

        # Load tokenizer and model
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModelForSequenceClassification.from_pretrained(model_name)
        self.model.to(self.device)
        self.model.eval()

        # Label mapping
        self.labels = ['positive', 'negative', 'neutral']

        logger.info("FinBERT model loaded successfully")

    def analyze_text(self, text: str, max_length: int = 512) -> Dict:
        """Analyze sentiment of financial text"""
        if not text or len(text.strip()) == 0:
            return {
                'sentiment_label': 'neutral',
                'sentiment_score': 0.0,
                'probabilities': {'positive': 0.33, 'negative': 0.33, 'neutral': 0.34}
            }

        # Tokenize
        inputs = self.tokenizer(
            text,
            padding=True,
            truncation=True,
            max_length=max_length,
            return_tensors='pt'
        )

        # Move to device
        inputs = {k: v.to(self.device) for k, v in inputs.items()}

        # Get predictions
        with torch.no_grad():
            outputs = self.model(**inputs)
            predictions = torch.nn.functional.softmax(outputs.logits, dim=-1)

        # Convert to probabilities
        probs = predictions[0].cpu().numpy()
        prob_dict = {
            'positive': float(probs[0]),
            'negative': float(probs[1]),
            'neutral': float(probs[2])
        }

        # Get dominant sentiment
        max_idx = np.argmax(probs)
        sentiment_label = self.labels[max_idx]
        confidence = float(probs[max_idx])

        # Calculate score (-1 to 1 scale)
        sentiment_score = float(probs[0] - probs[1])

        return {
            'sentiment_label': sentiment_label,
            'sentiment_score': sentiment_score,
            'confidence': confidence,
            'probabilities': prob_dict
        }

    def analyze_filing(self, filing: Filing) -> Filing:
        """Analyze a filing and update its sentiment"""
        logger.info(f"Analyzing filing: {filing.id} - {filing.filing_type}")

        # Extract relevant text
        text = filing.content[:3000] if filing.content else filing.title or ""

        # Analyze
        result = self.analyze_text(text)

        # Update filing
        filing.sentiment_score = result['sentiment_score']
        filing.sentiment_label = result['sentiment_label']

        return filing

    def analyze_batch(self, filings: list) -> int:
        """Analyze multiple filings"""
        from tqdm import tqdm

        analyzed_count = 0

        for filing in tqdm(filings, desc="Analyzing sentiment"):
            try:
                self.analyze_filing(filing)
                analyzed_count += 1
            except Exception as e:
                logger.error(f"Error analyzing filing {filing.id}: {e}")
                continue

        return analyzed_count
