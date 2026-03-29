"""
TikTok Scraper using Apify's TikTok Scraper actor.
Searches for restaurant-related videos and returns metadata + video URLs.
"""

import httpx
import asyncio
from typing import Optional
from dataclasses import dataclass
import os


@dataclass
class TikTokVideo:
    """Represents a TikTok video with relevant metadata."""
    id: str
    url: str
    description: str
    author: str
    likes: int
    comments: int
    shares: int
    views: int
    video_url: str  # Direct video URL for downloading
    thumbnail_url: str
    duration: int  # seconds
    create_time: str


class TikTokScraper:
    """
    Scrapes TikTok for restaurant-related videos using Apify.

    Apify's TikTok Scraper actor: https://apify.com/clockworks/tiktok-scraper
    """

    APIFY_BASE_URL = "https://api.apify.com/v2"
    ACTOR_ID = "clockworks~tiktok-scraper"

    def __init__(self, api_token: Optional[str] = None):
        self.api_token = api_token or os.getenv("APIFY_API_TOKEN")
        if not self.api_token:
            raise ValueError("APIFY_API_TOKEN is required. Get one at https://console.apify.com/account/integrations")

        self.client = httpx.AsyncClient(timeout=120.0)

    async def search_restaurant_videos(
        self,
        restaurant_name: str,
        city: str = "NYC",
        max_videos: int = 10,
        additional_keywords: Optional[list[str]] = None
    ) -> list[TikTokVideo]:
        """
        Search TikTok for videos about a specific restaurant.

        Args:
            restaurant_name: Name of the restaurant to search for
            city: City to include in search (helps narrow results)
            max_videos: Maximum number of videos to return
            additional_keywords: Extra keywords like "food", "review", etc.

        Returns:
            List of TikTokVideo objects with video metadata
        """
        # Build search queries - we'll try multiple variations
        keywords = additional_keywords or ["food", "restaurant", "review"]
        search_queries = [
            f"{restaurant_name} {city}",
            f"{restaurant_name} food review",
            f"{restaurant_name} restaurant",
        ]

        # Apify actor input configuration
        actor_input = {
            "searchQueries": search_queries[:2],  # Use top 2 queries
            "resultsPerPage": max_videos,
            "shouldDownloadVideos": False,  # We'll get URLs, not download
            "shouldDownloadCovers": False,
            "proxyConfiguration": {
                "useApifyProxy": True
            }
        }

        # Run the actor
        run_url = f"{self.APIFY_BASE_URL}/acts/{self.ACTOR_ID}/runs"

        try:
            # Start the actor run
            response = await self.client.post(
                run_url,
                params={"token": self.api_token},
                json=actor_input
            )
            response.raise_for_status()
            run_data = response.json()
            run_id = run_data["data"]["id"]

            # Wait for completion
            videos = await self._wait_for_results(run_id, max_videos)
            return videos

        except httpx.HTTPError as e:
            print(f"HTTP error during TikTok search: {e}")
            return []

    async def search_cuisine_videos(
        self,
        cuisine_type: str,
        neighborhood: str,
        city: str = "NYC",
        max_videos: int = 15
    ) -> list[TikTokVideo]:
        """
        Search for videos about a cuisine type in a specific area.

        Args:
            cuisine_type: Type of cuisine (e.g., "Italian", "Japanese", "Mexican")
            neighborhood: Neighborhood name (e.g., "West Village", "Williamsburg")
            city: City name
            max_videos: Maximum videos to return

        Returns:
            List of TikTokVideo objects
        """
        search_queries = [
            f"best {cuisine_type} {neighborhood} {city}",
            f"{cuisine_type} food {neighborhood}",
            f"{neighborhood} {cuisine_type} restaurant review",
        ]

        actor_input = {
            "searchQueries": search_queries,
            "resultsPerPage": max_videos,
            "shouldDownloadVideos": False,
            "shouldDownloadCovers": False,
            "proxyConfiguration": {
                "useApifyProxy": True
            }
        }

        run_url = f"{self.APIFY_BASE_URL}/acts/{self.ACTOR_ID}/runs"

        try:
            response = await self.client.post(
                run_url,
                params={"token": self.api_token},
                json=actor_input
            )
            response.raise_for_status()
            run_data = response.json()
            run_id = run_data["data"]["id"]

            videos = await self._wait_for_results(run_id, max_videos)
            return videos

        except httpx.HTTPError as e:
            print(f"HTTP error during cuisine search: {e}")
            return []

    async def _wait_for_results(self, run_id: str, max_videos: int) -> list[TikTokVideo]:
        """Wait for actor run to complete and fetch results."""
        status_url = f"{self.APIFY_BASE_URL}/actor-runs/{run_id}"
        dataset_url = f"{self.APIFY_BASE_URL}/actor-runs/{run_id}/dataset/items"

        # Poll for completion (max 2 minutes)
        for _ in range(24):  # 24 * 5 seconds = 2 minutes
            await asyncio.sleep(5)

            status_response = await self.client.get(
                status_url,
                params={"token": self.api_token}
            )
            status_data = status_response.json()
            status = status_data["data"]["status"]

            if status == "SUCCEEDED":
                # Fetch results
                results_response = await self.client.get(
                    dataset_url,
                    params={"token": self.api_token}
                )
                results = results_response.json()

                videos = []
                for item in results[:max_videos]:
                    try:
                        video = self._parse_video(item)
                        if video:
                            videos.append(video)
                    except Exception as e:
                        print(f"Error parsing video: {e}")
                        continue

                return videos

            elif status in ["FAILED", "ABORTED", "TIMED-OUT"]:
                print(f"Actor run failed with status: {status}")
                return []

        print("Timeout waiting for actor results")
        return []

    def _parse_video(self, item: dict) -> Optional[TikTokVideo]:
        """Parse Apify result item into TikTokVideo object."""
        try:
            return TikTokVideo(
                id=item.get("id", ""),
                url=item.get("webVideoUrl", "") or f"https://www.tiktok.com/@{item.get('authorMeta', {}).get('name', '')}/video/{item.get('id', '')}",
                description=item.get("text", ""),
                author=item.get("authorMeta", {}).get("name", ""),
                likes=item.get("diggCount", 0) or item.get("stats", {}).get("diggCount", 0),
                comments=item.get("commentCount", 0) or item.get("stats", {}).get("commentCount", 0),
                shares=item.get("shareCount", 0) or item.get("stats", {}).get("shareCount", 0),
                views=item.get("playCount", 0) or item.get("stats", {}).get("playCount", 0),
                video_url=item.get("videoUrl", "") or item.get("video", {}).get("downloadAddr", ""),
                thumbnail_url=item.get("covers", {}).get("default", "") or item.get("video", {}).get("cover", ""),
                duration=item.get("videoMeta", {}).get("duration", 0) or item.get("video", {}).get("duration", 0),
                create_time=item.get("createTimeISO", "") or item.get("createTime", "")
            )
        except Exception:
            return None

    async def close(self):
        """Close the HTTP client."""
        await self.client.aclose()


# Convenience function for quick searches
async def search_tiktok_for_restaurant(
    restaurant_name: str,
    city: str = "NYC",
    max_videos: int = 10
) -> list[TikTokVideo]:
    """
    Quick helper to search TikTok for restaurant videos.

    Usage:
        videos = await search_tiktok_for_restaurant("Carbone", "NYC")
        for v in videos:
            print(f"{v.author}: {v.description[:50]}... ({v.views} views)")
    """
    scraper = TikTokScraper()
    try:
        return await scraper.search_restaurant_videos(restaurant_name, city, max_videos)
    finally:
        await scraper.close()
