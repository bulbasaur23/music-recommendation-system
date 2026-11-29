"""Track catalog service.

Orchestrates the full ingestion pipeline:
1. iTunes search + preview download (T5)
2. Audio fingerprint deduplication (T4)
3. CLAP embedding generation (T2)
4. librosa characteristics analysis (T3)
5. Store in PostgreSQL (T1)
"""

import logging
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session

from db.database import SessionLocal, get_db
from db.models import Track, TrackEmbedding, AudioFingerprint
from ingestion.itunes_client import ItunesTrack, ItunesClient, get_itunes_client
from ingestion.fingerprint import AudioFingerprinter, get_fingerprinter
from embedding.clap_service import CLAPEmbeddingService, get_clap_service
from features.characteristics import CharacteristicsAnalyzer, get_analyzer

logger = logging.getLogger(__name__)


class CatalogService:
    """Service for ingesting tracks into the catalog."""

    def __init__(
        self,
        db: Session,
        itunes_client: Optional[ItunesClient] = None,
        fingerprinter: Optional[AudioFingerprinter] = None,
        clap_service: Optional[CLAPEmbeddingService] = None,
        analyzer: Optional[CharacteristicsAnalyzer] = None,
    ):
        """Initialize the catalog service.

        Args:
            db: SQLAlchemy database session
            itunes_client: iTunes API client (singleton if not provided)
            fingerprinter: Audio fingerprint service (singleton if not provided)
            clap_service: CLAP embedding service (singleton if not provided)
            analyzer: librosa characteristics analyzer (singleton if not provided)
        """
        self.db = db
        self.itunes_client = itunes_client or get_itunes_client()
        self.fingerprinter = fingerprinter or get_fingerprinter()
        self.clap_service = clap_service or get_clap_service()
        self.analyzer = analyzer or get_analyzer()

    def _track_exists_by_source_id(self, source_id: str) -> bool:
        """Check if a track already exists in the catalog by source_id."""
        return self.db.query(Track).filter(Track.source_id == source_id).first() is not None

    def _fingerprint_exists(self, fingerprint_hash: str) -> bool:
        """Check if a fingerprint already exists in the catalog."""
        return (
            self.db.query(AudioFingerprint)
            .filter(AudioFingerprint.fingerprint_hash == fingerprint_hash)
            .first()
            is not None
        )

    def ingest_itunes_track(self, track: ItunesTrack, local_preview_path: Optional[str] = None) -> Dict[str, Any]:
        """Ingest a single iTunes track into the catalog.

        Pipeline:
        1. Check if track already exists by source_id
        2. If preview available, check fingerprint for duplicates
        3. Generate CLAP embedding from preview audio
        4. Extract librosa characteristics
        5. Store track, embedding, and fingerprint in PostgreSQL

        Args:
            track: Parsed iTunes track result
            local_preview_path: Local path to downloaded preview audio

        Returns:
            Dict with status and track info:
            - {"status": "skipped", "reason": "already_exists"}
            - {"status": "skipped", "reason": "duplicate_fingerprint"}
            - {"status": "ingested", "track_id": str, "title": str, "artist": str}
        """
        # Step 1: Check if track already exists
        if self._track_exists_by_source_id(track.source_id):
            logger.info(f"Track already exists: {track.source_id}")
            return {"status": "skipped", "reason": "already_exists", "source_id": track.source_id}

        # Step 2: Fingerprint deduplication (if preview available)
        fingerprint_hash = None
        if local_preview_path:
            try:
                fingerprint_hash = self.fingerprinter.generate_fingerprint(local_preview_path)
                if self._fingerprint_exists(fingerprint_hash):
                    logger.info(f"Duplicate fingerprint detected: {fingerprint_hash[:16]}...")
                    return {"status": "skipped", "reason": "duplicate_fingerprint", "fingerprint_hash": fingerprint_hash}
            except Exception as e:
                logger.warning(f"Fingerprinting failed for {track.track_name}: {e}")
                fingerprint_hash = None

        # Step 3: CLAP embedding (if preview available)
        embedding = None
        if local_preview_path:
            try:
                embedding = self.clap_service.embed_audio(local_preview_path)
            except Exception as e:
                logger.warning(f"CLAP embedding failed for {track.track_name}: {e}")

        # Step 4: librosa characteristics (if preview available)
        characteristics = None
        if local_preview_path:
            try:
                characteristics = self.analyzer.analyze(local_preview_path)
            except Exception as e:
                logger.warning(f"Characteristics analysis failed for {track.track_name}: {e}")

        # Step 5: Store in PostgreSQL
        try:
            db_track = Track(
                title=track.track_name,
                artist=track.artist_name,
                genre=track.genre,
                artwork_url=track.artwork_url,
                preview_url=track.preview_url,
                source=track.primary_key,
                source_id=track.source_id,
                duration_seconds=None,
            )
            self.db.add(db_track)
            self.db.flush()

            if embedding is not None:
                db_embedding = TrackEmbedding(
                    track_id=db_track.id,
                    embedding=embedding.tolist(),
                    characteristic_json=characteristics,
                )
                self.db.add(db_embedding)

            if fingerprint_hash:
                db_fingerprint = AudioFingerprint(
                    track_id=db_track.id,
                    fingerprint_hash=fingerprint_hash,
                )
                self.db.add(db_fingerprint)

            self.db.commit()
            self.db.refresh(db_track)

            logger.info(f"Ingested track: {track.track_name} by {track.artist_name} (id={db_track.id})")
            return {
                "status": "ingested",
                "track_id": str(db_track.id),
                "title": track.track_name,
                "artist": track.artist_name,
                "genre": track.genre,
            }

        except Exception as e:
            self.db.rollback()
            logger.error(f"Failed to ingest track {track.track_name}: {e}")
            raise

    async def ingest_itunes_search_results(
        self,
        term: str,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """Search iTunes and ingest all results into the catalog.

        Args:
            term: Search query
            limit: Maximum number of results to ingest

        Returns:
            List of ingestion result dicts
        """
        # Search iTunes and download previews
        results = await self.itunes_client.search_and_download_previews(term=term, limit=limit)

        # Ingest each result
        ingestion_results = []
        for result in results:
            track = ItunesTrack(
                track_id=result["track_id"],
                track_name=result["track_name"],
                artist_name=result["artist_name"],
                collection_name=result.get("collection_name"),
                genre=result.get("genre"),
                artwork_url=result.get("artwork_url"),
                preview_url=result.get("preview_url"),
                track_price=result.get("track_price"),
                currency=result.get("currency"),
                release_date=result.get("release_date"),
            )

            local_preview_path = result.get("local_preview_path")

            ingest_result = self.ingest_itunes_track(track, local_preview_path)
            ingest_result["itunes_data"] = result
            ingestion_results.append(ingest_result)

        return ingestion_results

    def get_all_tracks(self, limit: int = 100, offset: int = 0) -> List[Track]:
        """Get all tracks from the catalog."""
        return self.db.query(Track).offset(offset).limit(limit).all()

    def get_track_by_id(self, track_id: str) -> Optional[Track]:
        """Get a track by its UUID."""
        return self.db.query(Track).filter(Track.id == track_id).first()

    def get_tracks_with_embeddings(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get tracks with their embeddings and characteristics."""
        results = (
            self.db.query(Track, TrackEmbedding)
            .join(TrackEmbedding, Track.id == TrackEmbedding.track_id)
            .limit(limit)
            .all()
        )

        return [
            {
                "track_id": str(track.id),
                "title": track.title,
                "artist": track.artist,
                "genre": track.genre,
                "artwork_url": track.artwork_url,
                "preview_url": track.preview_url,
                "embedding": track_embedding.embedding,
                "characteristics": track_embedding.characteristic_json,
            }
            for track, track_embedding in results
        ]


def get_catalog_service(db: Session = None) -> CatalogService:
    """Get a CatalogService instance (for FastAPI dependency injection)."""
    if db is None:
        db = SessionLocal()
    return CatalogService(db=db)