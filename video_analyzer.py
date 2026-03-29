"""
Video Analyzer using Google Gemini 2.5 for understanding restaurant TikTok videos.
Gemini can natively process video content and extract insights about food, vibe, etc.
"""

import google.generativeai as genai
import httpx
import asyncio
import tempfile
import os
from typing import Optional
from dataclasses import dataclass

from tiktok_scraper import TikTokVideo


@dataclass
class VideoAnalysis:
    """Analysis results from Gemini video understanding."""
    video_id: str
    video_url: str

    # Food analysis
    food_description: str
    food_appeal_score: int  # 1-10
    dishes_mentioned: list[str]

    # Vibe analysis
    ambiance_description: str
    vibe_keywords: list[str]  # e.g., ["romantic", "casual", "upscale"]
    noise_level: str  # "quiet", "moderate", "loud"

    # Crowd analysis
    crowd_description: str
    demographic_guess: str  # e.g., "young professionals", "families", "date night couples"

    # Reviewer sentiment
    reviewer_liked: list[str]
    reviewer_disliked: list[str]
    overall_sentiment: str  # "positive", "negative", "mixed"

    # Practical info
    price_impression: str  # "budget", "moderate", "expensive", "splurge"
    wait_time_mentioned: Optional[str]
    reservation_difficulty: Optional[str]

    # Summary
    one_liner: str  # Quick summary for ranking
    confidence_score: float  # How confident is the analysis (0-1)


class VideoAnalyzer:
    """
    Analyzes restaurant TikTok videos using Gemini 2.5's native video understanding.

    Gemini can directly process video files and understand:
    - Visual content (food presentation, restaurant decor, crowd)
    - Audio content (what the reviewer is saying)
    - Overall vibe and sentiment
    """

    ANALYSIS_PROMPT = """You are analyzing a TikTok video review of a restaurant. Watch the entire video carefully, paying attention to both visual and audio content.

Analyze and provide the following in JSON format:

{
    "food_description": "Describe the food shown - presentation, portions, how appetizing it looks",
    "food_appeal_score": <1-10 rating of how good the food looks>,
    "dishes_mentioned": ["list", "of", "specific", "dishes"],

    "ambiance_description": "Describe the restaurant's atmosphere, decor, lighting",
    "vibe_keywords": ["3-5", "keywords", "describing", "vibe"],
    "noise_level": "<quiet|moderate|loud>",

    "crowd_description": "Describe the type of people/crowd visible",
    "demographic_guess": "Brief description of typical customer demographic",

    "reviewer_liked": ["things", "the", "reviewer", "praised"],
    "reviewer_disliked": ["things", "the", "reviewer", "criticized"],
    "overall_sentiment": "<positive|negative|mixed>",

    "price_impression": "<budget|moderate|expensive|splurge>",
    "wait_time_mentioned": "Any mention of wait times, or null",
    "reservation_difficulty": "Any mention of booking difficulty, or null",

    "one_liner": "A single compelling sentence summarizing this restaurant based on the video",
    "confidence_score": <0.0-1.0 how confident you are in this analysis>
}

Be specific and descriptive. If something isn't shown or mentioned in the video, make your best inference or note it as unclear.
Respond ONLY with valid JSON, no other text."""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is required. Get one at https://aistudio.google.com/app/apikey")

        genai.configure(api_key=self.api_key)

        # Use Gemini 2.0 Flash for cost-effective video analysis
        # (Gemini 2.5 Pro is better but more expensive - can upgrade later)
        self.model = genai.GenerativeModel('gemini-2.0-flash-exp')
        self.http_client = httpx.AsyncClient(timeout=60.0)

    async def analyze_video(self, video: TikTokVideo) -> Optional[VideoAnalysis]:
        """
        Analyze a single TikTok video using Gemini.

        Args:
            video: TikTokVideo object with video_url

        Returns:
            VideoAnalysis object with extracted insights
        """
        try:
            # Download the video to a temp file
            video_path = await self._download_video(video.video_url)
            if not video_path:
                print(f"Could not download video {video.id}")
                return None

            try:
                # Upload to Gemini
                video_file = genai.upload_file(path=video_path)

                # Wait for processing
                while video_file.state.name == "PROCESSING":
                    await asyncio.sleep(2)
                    video_file = genai.get_file(video_file.name)

                if video_file.state.name != "ACTIVE":
                    print(f"Video processing failed: {video_file.state.name}")
                    return None

                # Generate analysis
                response = self.model.generate_content(
                    [video_file, self.ANALYSIS_PROMPT],
                    generation_config=genai.GenerationConfig(
                        temperature=0.3,  # Lower temp for more consistent JSON
                        max_output_tokens=1500,
                    )
                )

                # Parse the JSON response
                analysis = self._parse_response(response.text, video)

                # Clean up the uploaded file
                genai.delete_file(video_file.name)

                return analysis

            finally:
                # Clean up temp file
                if os.path.exists(video_path):
                    os.remove(video_path)

        except Exception as e:
            print(f"Error analyzing video {video.id}: {e}")
            return None

    async def analyze_videos(
        self,
        videos: list[TikTokVideo],
        max_concurrent: int = 3
    ) -> list[VideoAnalysis]:
        """
        Analyze multiple videos concurrently.

        Args:
            videos: List of TikTokVideo objects
            max_concurrent: Max concurrent analyses (be nice to the API)

        Returns:
            List of VideoAnalysis objects (may be shorter than input if some fail)
        """
        semaphore = asyncio.Semaphore(max_concurrent)

        async def analyze_with_semaphore(video):
            async with semaphore:
                return await self.analyze_video(video)

        tasks = [analyze_with_semaphore(v) for v in videos]
        results = await asyncio.gather(*tasks)

        # Filter out None results
        return [r for r in results if r is not None]

    async def _download_video(self, url: str) -> Optional[str]:
        """Download video to temp file and return path."""
        if not url:
            return None

        try:
            response = await self.http_client.get(url, follow_redirects=True)
            response.raise_for_status()

            # Create temp file with .mp4 extension
            fd, path = tempfile.mkstemp(suffix=".mp4")
            with os.fdopen(fd, 'wb') as f:
                f.write(response.content)

            return path

        except Exception as e:
            print(f"Error downloading video: {e}")
            return None

    def _parse_response(self, response_text: str, video: TikTokVideo) -> Optional[VideoAnalysis]:
        """Parse Gemini's JSON response into VideoAnalysis object."""
        import json

        try:
            # Clean up the response - sometimes Gemini adds markdown code blocks
            text = response_text.strip()
            if text.startswith("```json"):
                text = text[7:]
            if text.startswith("```"):
                text = text[3:]
            if text.endswith("```"):
                text = text[:-3]
            text = text.strip()

            data = json.loads(text)

            return VideoAnalysis(
                video_id=video.id,
                video_url=video.url,
                food_description=data.get("food_description", ""),
                food_appeal_score=int(data.get("food_appeal_score", 5)),
                dishes_mentioned=data.get("dishes_mentioned", []),
                ambiance_description=data.get("ambiance_description", ""),
                vibe_keywords=data.get("vibe_keywords", []),
                noise_level=data.get("noise_level", "moderate"),
                crowd_description=data.get("crowd_description", ""),
                demographic_guess=data.get("demographic_guess", ""),
                reviewer_liked=data.get("reviewer_liked", []),
                reviewer_disliked=data.get("reviewer_disliked", []),
                overall_sentiment=data.get("overall_sentiment", "mixed"),
                price_impression=data.get("price_impression", "moderate"),
                wait_time_mentioned=data.get("wait_time_mentioned"),
                reservation_difficulty=data.get("reservation_difficulty"),
                one_liner=data.get("one_liner", ""),
                confidence_score=float(data.get("confidence_score", 0.5))
            )

        except json.JSONDecodeError as e:
            print(f"Failed to parse Gemini response: {e}")
            print(f"Response was: {response_text[:500]}")
            return None

    async def close(self):
        """Close the HTTP client."""
        await self.http_client.aclose()


# Quick analysis function
async def analyze_restaurant_video(video: TikTokVideo) -> Optional[VideoAnalysis]:
    """
    Convenience function to analyze a single video.

    Usage:
        analysis = await analyze_restaurant_video(video)
        print(f"Food score: {analysis.food_appeal_score}/10")
        print(f"Vibe: {', '.join(analysis.vibe_keywords)}")
    """
    analyzer = VideoAnalyzer()
    try:
        return await analyzer.analyze_video(video)
    finally:
        await analyzer.close()
