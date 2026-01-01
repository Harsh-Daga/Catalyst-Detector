"""
Weaviate Vector Database Integration
Enables semantic search and similarity matching for documents
"""

import os
import sys
from typing import List, Dict, Optional, Tuple
from datetime import datetime
import hashlib

import weaviate
from weaviate.classes.init import Auth
from weaviate.classes.query import MetadataQuery
from sentence_transformers import SentenceTransformer
from loguru import logger
import numpy as np

# Database
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.models import db, Filing, PressRelease, EarningsCall, DocumentEmbedding


class WeaviateVectorDB:
    """
    Vector database client for semantic search and document similarity
    """

    # Schema definitions for Weaviate classes
    SCHEMAS = {
        'Filing': {
            'class': 'Filing',
            'description': 'SEC/BSE/NSE regulatory filings',
            'vectorizer': 'none',  # We provide our own vectors
            'properties': [
                {'name': 'filing_id', 'dataType': ['int'], 'description': 'Database filing ID'},
                {'name': 'company_ticker', 'dataType': ['string'], 'description': 'Company ticker'},
                {'name': 'filing_type', 'dataType': ['string'], 'description': 'Filing type'},
                {'name': 'filing_date', 'dataType': ['date'], 'description': 'Filing date'},
                {'name': 'content', 'dataType': ['text'], 'description': 'Filing content'},
                {'name': 'chunk_index', 'dataType': ['int'], 'description': 'Chunk number'},
                {'name': 'total_chunks', 'dataType': ['int'], 'description': 'Total chunks'},
            ]
        },
        'PressRelease': {
            'class': 'PressRelease',
            'description': 'Company press releases and announcements',
            'vectorizer': 'none',
            'properties': [
                {'name': 'release_id', 'dataType': ['int'], 'description': 'Database release ID'},
                {'name': 'company_ticker', 'dataType': ['string'], 'description': 'Company ticker'},
                {'name': 'published_date', 'dataType': ['date'], 'description': 'Publication date'},
                {'name': 'title', 'dataType': ['string'], 'description': 'Press release title'},
                {'name': 'content', 'dataType': ['text'], 'description': 'Release content'},
                {'name': 'source', 'dataType': ['string'], 'description': 'Source of release'},
            ]
        },
        'EarningsCall': {
            'class': 'EarningsCall',
            'description': 'Earnings call transcripts',
            'vectorizer': 'none',
            'properties': [
                {'name': 'call_id', 'dataType': ['int'], 'description': 'Database call ID'},
                {'name': 'company_ticker', 'dataType': ['string'], 'description': 'Company ticker'},
                {'name': 'call_date', 'dataType': ['date'], 'description': 'Call date'},
                {'name': 'quarter', 'dataType': ['string'], 'description': 'Fiscal quarter'},
                {'name': 'content', 'dataType': ['text'], 'description': 'Transcript content'},
                {'name': 'section', 'dataType': ['string'], 'description': 'Section type'},
                {'name': 'chunk_index', 'dataType': ['int'], 'description': 'Chunk number'},
            ]
        }
    }

    def __init__(
        self,
        host: str = "localhost",
        port: int = 8080,
        use_auth: bool = False,
        api_key: Optional[str] = None,
        model_name: str = "all-MiniLM-L6-v2"
    ):
        """
        Initialize Weaviate client

        Args:
            host: Weaviate host
            port: Weaviate port
            use_auth: Whether to use authentication
            api_key: API key for authentication
            model_name: Sentence transformer model for embeddings
        """
        # Connect to Weaviate
        if use_auth and api_key:
            auth_config = Auth.api_key(api_key)
            self.client = weaviate.connect_to_local(
                host=host,
                port=port,
                auth_credentials=auth_config
            )
        else:
            self.client = weaviate.connect_to_local(
                host=host,
                port=port
            )

        # Initialize embedding model
        logger.info(f"Loading embedding model: {model_name}")
        self.embedding_model = SentenceTransformer(model_name)
        self.embedding_dim = self.embedding_model.get_sentence_embedding_dimension()
        
        # Database session
        self.db_session = db.get_session()

        logger.info(f"Weaviate client initialized (embedding dim: {self.embedding_dim})")

    def initialize_schema(self, reset: bool = False):
        """
        Create Weaviate schema

        Args:
            reset: If True, delete existing schema first
        """
        if reset:
            logger.warning("Deleting existing Weaviate schema...")
            for schema_name in self.SCHEMAS.keys():
                try:
                    self.client.schema.delete_class(schema_name)
                    logger.info(f"Deleted class: {schema_name}")
                except Exception as e:
                    logger.debug(f"Class {schema_name} not found: {e}")

        # Create classes
        for schema_name, schema_def in self.SCHEMAS.items():
            try:
                existing = self.client.schema.get(schema_name)
                if existing:
                    logger.info(f"Class {schema_name} already exists")
                    continue
            except Exception:
                pass

            self.client.schema.create_class(schema_def)
            logger.info(f"✅ Created Weaviate class: {schema_name}")

    def _chunk_text(self, text: str, chunk_size: int = 500, overlap: int = 50) -> List[str]:
        """
        Split text into overlapping chunks

        Args:
            text: Text to chunk
            chunk_size: Number of words per chunk
            overlap: Number of overlapping words

        Returns:
            List of text chunks
        """
        words = text.split()
        chunks = []
        
        for i in range(0, len(words), chunk_size - overlap):
            chunk = ' '.join(words[i:i + chunk_size])
            if chunk:
                chunks.append(chunk)
                
        return chunks

    def index_filing(self, filing: Filing, chunk_size: int = 500) -> int:
        """
        Index a filing in vector database

        Args:
            filing: Filing object
            chunk_size: Size of text chunks

        Returns:
            Number of chunks indexed
        """
        if not filing.content:
            logger.warning(f"No content in filing {filing.id}")
            return 0

        # Check if already indexed
        existing = self.db_session.query(DocumentEmbedding).filter_by(
            document_type='filing',
            document_id=filing.id
        ).first()

        if existing:
            logger.debug(f"Filing {filing.id} already indexed")
            return 0

        # Chunk the content
        chunks = self._chunk_text(filing.content, chunk_size=chunk_size)
        logger.info(f"Indexing filing {filing.id} ({len(chunks)} chunks)")

        # Get Weaviate collection
        collection = self.client.collections.get("Filing")
        indexed_count = 0

        for idx, chunk in enumerate(chunks):
            try:
                # Generate embedding
                embedding = self.embedding_model.encode(chunk).tolist()

                # Create Weaviate object
                properties = {
                    'filing_id': filing.id,
                    'company_ticker': filing.company.ticker if filing.company else 'UNKNOWN',
                    'filing_type': filing.filing_type,
                    'filing_date': filing.filing_date.isoformat() if filing.filing_date else None,
                    'content': chunk,
                    'chunk_index': idx,
                    'total_chunks': len(chunks)
                }

                # Insert into Weaviate
                uuid = collection.data.insert(
                    properties=properties,
                    vector=embedding
                )

                indexed_count += 1

            except Exception as e:
                logger.error(f"Error indexing chunk {idx} of filing {filing.id}: {e}")
                continue

        # Store in DocumentEmbedding table
        doc_embedding = DocumentEmbedding(
            document_type='filing',
            document_id=filing.id,
            embedding_model=self.embedding_model.get_sentence_embedding_dimension(),
            chunk_count=indexed_count,
            vector_db='weaviate'
        )
        self.db_session.add(doc_embedding)
        self.db_session.commit()

        logger.info(f"✅ Indexed filing {filing.id}: {indexed_count} chunks")
        return indexed_count

    def index_press_release(self, release: PressRelease) -> int:
        """
        Index a press release in vector database

        Args:
            release: PressRelease object

        Returns:
            Number of items indexed
        """
        if not release.content:
            logger.warning(f"No content in press release {release.id}")
            return 0

        # Check if already indexed
        existing = self.db_session.query(DocumentEmbedding).filter_by(
            document_type='press_release',
            document_id=release.id
        ).first()

        if existing:
            return 0

        try:
            # Generate embedding (press releases are usually shorter, no chunking)
            text = f"{release.title}\n\n{release.content}"
            embedding = self.embedding_model.encode(text).tolist()

            # Insert into Weaviate
            collection = self.client.collections.get("PressRelease")
            properties = {
                'release_id': release.id,
                'company_ticker': release.company.ticker if release.company else 'UNKNOWN',
                'published_date': release.published_at.isoformat() if release.published_at else None,
                'title': release.title,
                'content': release.content[:5000],  # Limit size
                'source': release.source_name or 'unknown'
            }

            uuid = collection.data.insert(
                properties=properties,
                vector=embedding
            )

            # Store in DocumentEmbedding
            doc_embedding = DocumentEmbedding(
                document_type='press_release',
                document_id=release.id,
                embedding_model=str(self.embedding_dim),
                chunk_count=1,
                vector_db='weaviate'
            )
            self.db_session.add(doc_embedding)
            self.db_session.commit()

            logger.info(f"✅ Indexed press release {release.id}")
            return 1

        except Exception as e:
            logger.error(f"Error indexing press release {release.id}: {e}")
            return 0

    def index_earnings_call(self, call: EarningsCall, chunk_size: int = 500) -> int:
        """
        Index an earnings call transcript

        Args:
            call: EarningsCall object
            chunk_size: Size of text chunks

        Returns:
            Number of chunks indexed
        """
        if not call.transcript:
            logger.warning(f"No transcript in earnings call {call.id}")
            return 0

        # Check if already indexed
        existing = self.db_session.query(DocumentEmbedding).filter_by(
            document_type='earnings_call',
            document_id=call.id
        ).first()

        if existing:
            return 0

        # Chunk transcript
        chunks = self._chunk_text(call.transcript, chunk_size=chunk_size)
        collection = self.client.collections.get("EarningsCall")
        indexed_count = 0

        for idx, chunk in enumerate(chunks):
            try:
                embedding = self.embedding_model.encode(chunk).tolist()

                properties = {
                    'call_id': call.id,
                    'company_ticker': call.company.ticker if call.company else 'UNKNOWN',
                    'call_date': call.call_date.isoformat() if call.call_date else None,
                    'quarter': call.quarter or 'unknown',
                    'content': chunk,
                    'section': call.section or 'full',
                    'chunk_index': idx
                }

                collection.data.insert(
                    properties=properties,
                    vector=embedding
                )

                indexed_count += 1

            except Exception as e:
                logger.error(f"Error indexing chunk {idx} of call {call.id}: {e}")
                continue

        # Store in DocumentEmbedding
        doc_embedding = DocumentEmbedding(
            document_type='earnings_call',
            document_id=call.id,
            embedding_model=str(self.embedding_dim),
            chunk_count=indexed_count,
            vector_db='weaviate'
        )
        self.db_session.add(doc_embedding)
        self.db_session.commit()

        logger.info(f"✅ Indexed earnings call {call.id}: {indexed_count} chunks")
        return indexed_count

    def semantic_search(
        self,
        query: str,
        document_type: str = 'Filing',
        limit: int = 10,
        min_certainty: float = 0.7,
        filters: Optional[Dict] = None
    ) -> List[Dict]:
        """
        Perform semantic search

        Args:
            query: Search query
            document_type: Type of document (Filing, PressRelease, EarningsCall)
            limit: Maximum results
            min_certainty: Minimum similarity score (0-1)
            filters: Additional filters (e.g., {'company_ticker': 'AAPL'})

        Returns:
            List of search results with metadata
        """
        # Generate query embedding
        query_vector = self.embedding_model.encode(query).tolist()

        # Get collection
        collection = self.client.collections.get(document_type)

        # Build query
        search_query = collection.query.near_vector(
            near_vector=query_vector,
            limit=limit,
            certainty=min_certainty,
            return_metadata=MetadataQuery(certainty=True)
        )

        # Apply filters if provided
        if filters:
            # Weaviate filter syntax would go here
            pass

        # Execute search
        results = search_query.objects

        # Format results
        formatted_results = []
        for result in results:
            formatted_results.append({
                'content': result.properties.get('content', ''),
                'metadata': {
                    k: v for k, v in result.properties.items()
                    if k != 'content'
                },
                'certainty': result.metadata.certainty if result.metadata else 0.0
            })

        return formatted_results

    def find_similar_documents(
        self,
        document_id: int,
        document_type: str,
        limit: int = 5
    ) -> List[Dict]:
        """
        Find documents similar to a given document

        Args:
            document_id: ID of the document
            document_type: Type of document
            limit: Maximum number of similar documents

        Returns:
            List of similar documents
        """
        # Get the document
        if document_type == 'filing':
            doc = self.db_session.query(Filing).get(document_id)
            if not doc or not doc.content:
                return []
            text = doc.content[:1000]  # Use first 1000 chars as query
        elif document_type == 'press_release':
            doc = self.db_session.query(PressRelease).get(document_id)
            if not doc or not doc.content:
                return []
            text = f"{doc.title}\n{doc.content[:500]}"
        elif document_type == 'earnings_call':
            doc = self.db_session.query(EarningsCall).get(document_id)
            if not doc or not doc.transcript:
                return []
            text = doc.transcript[:1000]
        else:
            return []

        # Search for similar documents
        weaviate_type = document_type.replace('_', '').title()
        if weaviate_type == 'PressRelease':
            weaviate_type = 'PressRelease'
        elif weaviate_type == 'EarningsCall':
            weaviate_type = 'EarningsCall'
        else:
            weaviate_type = 'Filing'

        return self.semantic_search(
            query=text,
            document_type=weaviate_type,
            limit=limit + 1,  # +1 because result will include the query document
            min_certainty=0.6
        )

    def index_all_unindexed(self) -> Dict[str, int]:
        """
        Index all unindexed documents from database

        Returns:
            Statistics on indexed documents
        """
        stats = {
            'filings': 0,
            'press_releases': 0,
            'earnings_calls': 0
        }

        # Index filings
        logger.info("Indexing filings...")
        unindexed_filings = self.db_session.query(Filing).outerjoin(
            DocumentEmbedding,
            (DocumentEmbedding.document_type == 'filing') &
            (DocumentEmbedding.document_id == Filing.id)
        ).filter(
            DocumentEmbedding.id.is_(None),
            Filing.content.isnot(None)
        ).limit(100).all()  # Limit for memory

        for filing in unindexed_filings:
            count = self.index_filing(filing)
            if count > 0:
                stats['filings'] += 1

        # Index press releases
        logger.info("Indexing press releases...")
        unindexed_releases = self.db_session.query(PressRelease).outerjoin(
            DocumentEmbedding,
            (DocumentEmbedding.document_type == 'press_release') &
            (DocumentEmbedding.document_id == PressRelease.id)
        ).filter(
            DocumentEmbedding.id.is_(None),
            PressRelease.content.isnot(None)
        ).limit(100).all()

        for release in unindexed_releases:
            count = self.index_press_release(release)
            if count > 0:
                stats['press_releases'] += 1

        # Index earnings calls
        logger.info("Indexing earnings calls...")
        unindexed_calls = self.db_session.query(EarningsCall).outerjoin(
            DocumentEmbedding,
            (DocumentEmbedding.document_type == 'earnings_call') &
            (DocumentEmbedding.document_id == EarningsCall.id)
        ).filter(
            DocumentEmbedding.id.is_(None),
            EarningsCall.transcript.isnot(None)
        ).limit(100).all()

        for call in unindexed_calls:
            count = self.index_earnings_call(call)
            if count > 0:
                stats['earnings_calls'] += 1

        logger.info(f"✅ Indexing complete: {stats}")
        return stats

    def close(self):
        """Close connections"""
        self.client.close()
        self.db_session.close()


# CLI interface
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Weaviate Vector Database Management")
    parser.add_argument("--init", action="store_true", help="Initialize schema")
    parser.add_argument("--reset", action="store_true", help="Reset schema (delete and recreate)")
    parser.add_argument("--index", action="store_true", help="Index all unindexed documents")
    parser.add_argument("--search", type=str, help="Semantic search query")
    parser.add_argument("--type", type=str, default="Filing", 
                        choices=['Filing', 'PressRelease', 'EarningsCall'],
                        help="Document type for search")
    parser.add_argument("--limit", type=int, default=5, help="Search result limit")

    args = parser.parse_args()

    # Setup logging
    logger.add("data/logs/vector_db.log", rotation="10 MB")

    # Initialize client
    vector_db = WeaviateVectorDB()

    try:
        if args.init:
            vector_db.initialize_schema(reset=args.reset)
            print("✅ Weaviate schema initialized")

        if args.index:
            stats = vector_db.index_all_unindexed()
            print(f"\n✅ Indexing complete:")
            print(f"  Filings: {stats['filings']}")
            print(f"  Press releases: {stats['press_releases']}")
            print(f"  Earnings calls: {stats['earnings_calls']}")

        if args.search:
            results = vector_db.semantic_search(
                query=args.search,
                document_type=args.type,
                limit=args.limit
            )
            print(f"\n🔍 Search results for: '{args.search}'\n")
            for i, result in enumerate(results, 1):
                print(f"{i}. [{result['certainty']:.2f}] {result['metadata'].get('company_ticker', 'N/A')}")
                print(f"   {result['content'][:200]}...")
                print()

    finally:
        vector_db.close()
