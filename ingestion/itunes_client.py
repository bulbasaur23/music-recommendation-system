"""iTunes Search API client.

Queries https://itunes.apple.com/search to find tracks by term,
parses metadata, and downloads/caches 30-second preview audio files.
"""

import hashlib
import logging
from pathlib import Path
from typing import List, Optional, Dict, Any
from urllib.parse import urlencode

import httpx
import aiofiles

from core.config import settings

logger = logging.getLogger(__name__)

ITUNES_SEARCH_URL = "https://itunes.apple.com/search"
PREVIEW_CACHE_DIR = Path("./previews")


class ItunesTrack:
    """Parsed iTunes track result."""

    def __init__(
        self,
        track_id: int,
        track_name: str,
        artist_name: str,
        collection_name: Optional[str],
        genre: Optional[str],
        artwork_url: Optional[str],
        preview_url: Optional[str],
        track_price: Optional[float],
        currency: Optional[str],
        release_date: Optional[str],
        primary_key: str = "itunes",
    ):
        self.track_id = track_id
        self.track_name = track_name
        self.artist_name = artist_name
        self.collection_name = collection_name
        self.genre = genre
        self.artwork_url = artwork_url
        self.preview_url = preview_url
        self.track_price = track_price
        self.currency = currency
        self.release_date = release_date
        self.primary_key = primary_key

    @property
    def source_id(self) -> str:
        """Unique source identifier for catalog storage."""
        return f"itunes_{self.track_id}"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "track_id": self.track_id,
            "track_name": self.track_name,
            "artist_name": self.artist_name,
            "collection_name": self.collection_name,
            "genre": self.genre,
            "artwork_url": self.artwork_url,
            "preview_url": self.preview_url,
            "track_price": self.track_price,
            "currency": self.currency,
            "release_date": self.release_date,
            "source_id": self.source_id,
        }


class ItunesClient:
    """Async client for the iTunes Search API."""

    def __init__(
        self,
        base_url: str = ITUNES_SEARCH_URL,
        cache_dir: Path = PREVIEW_CACHE_DIR,
        timeout: float = 30.0,
    ):
        """Initialize the iTunes client.

        Args:
            base_url: iTunes Search API endpoint
            cache_dir: Directory to cache preview audio files
            timeout: HTTP request timeout in seconds
        """
        self.base_url = base_url
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout

    def _preview_cache_path(self, preview_url: str) -> Path:
        """Generate a cache file path for a preview URL."""
        url_hash = hashlib.sha256(preview_url.encode()).hexdigest()[:16]
        return self.cache_dir / f"{url_hash}.m4a"

    async def search(
        self,
        term: str,
        limit: int = 20,
        entity: str = "song",
        attribute: Optional[str] = None,
        country: str = "US",
    ) -> List[ItunesTrack]:
        """Search iTunes for tracks matching the term.

        Args:
            term: Search query (song title, artist, etc.)
            limit: Maximum number of results (max 200)
            entity: Result type ("song", "album", "movie", etc.)
            attribute: Search attribute filter (e.g., "songTerm", "artistTerm")
            country: Two-letter country code for storefront

        Returns:
            List of parsed ItunesTrack objects
        """
        params: Dict[str, str] = {
            "term": term,
            "limit": str(min(limit, 200)),
            "entity": entity,
            "country": country,
        }

        if attribute:
            params["attribute"] = attribute

        url = f"{self.base_url}?{urlencode(params)}"

        logger.info(f"Searching iTunes: term='{term}', limit={limit}")

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.get(url)
                response.raise_for_status()
                data = response.json()
            except httpx.HTTPStatusError as e:
                logger.error(f"iTunes API error: {e.response.status_code} {e.response.text}")
                raise
            except Exception as e:
                logger.error(f"iTunes API request failed: {e}")
                raise

        results = data.get("results", [])
        tracks: List[ItunesTrack] = []

        for item in results:
            try:
                track = ItunesTrack(
                    track_id=item.get("trackId", 0),
                    track_name=item.get("trackName", ""),
                    artist_name=item.get("artistName", ""),
                    collection_name=item.get("collectionName"),
                    genre=item.get("primaryGenreName"),
                    artwork_url=item.get("artworkUrl100"),
                    preview_url=item.get("previewUrl"),
                    track_price=item.get("trackPrice"),
                    currency=item.get("currency"),
                    release_date=item.get("releaseDate"),
                )
                tracks.append(track)
            except Exception as e:
                logger.warning(f"Skipping malformed iTunes result: {e}")
                continue

        logger.info(f"iTunes search returned {len(tracks)} tracks")
        return tracks

    async def download_preview(self, preview_url: str) -> Optional[Path]:
        """Download and cache a 30-second preview audio file.

        Args:
            preview_url: iTunes preview URL (https://...preview.m4a)

        Returns:
            Path to cached file, or None if download failed or no preview URL
        """
        if not preview_url:
            return None

        cache_path = self._preview_cache_path(preview_url)

        # Return cached file if it already exists
        if cache_path.exists():
            logger.debug(f"Preview cache hit: {cache_path}")
            return cache_path

        logger.info(f"Downloading preview: {preview_url}")

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.get(preview_url)
                response.raise_for_status()

                async with aiofiles.open(cache_path, "wb") as f:
                    await f.write(response.content)

                logger.info(f"Preview cached: {cache_path}")
                return cache_path
            except Exception as e:
                logger.error(f"Failed to download preview {preview_url}: {e}")
                return None

    async def search_and_download_previews(
        self,
        term: str,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """Search iTunes and download previews for all results.

        Args:
            term: Search query
            limit: Maximum number of results

        Returns:
            List of dicts with track metadata + local preview path
        """
        tracks = await self.search(term=term, limit=limit)
        results: List[Dict[str, Any]] = []

        for track in tracks:
            local_path = None
            if track.preview_url:
                local_path = await self.download_preview(track.preview_url)

            result = track.to_dict()
            result["local_preview_path"] = str(local_path) if local_path else None
            results.append(result)

        return results


# Singleton instance
_itunes_client: Optional[ItunesClient] = None


def get_itunes_client() -> ItunesClient:
    """Get or create a singleton ItunesClient instance."""
    global _itunes_client
    if _itunes_client is None:
        _itunes_client = ItunesClient()
    return _itunes_client