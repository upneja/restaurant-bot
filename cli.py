#!/usr/bin/env python3
"""
Restaurant Discovery Bot - CLI Interface

A command-line tool to find restaurant recommendations by analyzing TikTok videos.
Uses Apify for TikTok scraping and Gemini for video understanding.

Usage:
    python cli.py search "romantic Italian dinner West Village"
    python cli.py restaurant "Carbone"
    python cli.py cuisine "Japanese" --neighborhood "East Village"
"""

import asyncio
import os
import sys
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.markdown import Markdown
from dotenv import load_dotenv

from tiktok_scraper import TikTokScraper, TikTokVideo
from video_analyzer import VideoAnalyzer, VideoAnalysis

# Load environment variables
load_dotenv()

# Initialize Rich console for pretty output
console = Console()

# Create Typer app
app = typer.Typer(
    name="restaurant-bot",
    help="🍽️ Discover restaurants through TikTok video analysis",
    add_completion=False,
)


def check_api_keys():
    """Verify required API keys are set."""
    missing = []
    if not os.getenv("APIFY_API_TOKEN"):
        missing.append("APIFY_API_TOKEN")
    if not os.getenv("GEMINI_API_KEY"):
        missing.append("GEMINI_API_KEY")

    if missing:
        console.print(f"\n[red]❌ Missing API keys: {', '.join(missing)}[/red]")
        console.print("\nTo set up:")
        console.print("1. Copy .env.example to .env")
        console.print("2. Add your API keys:")
        console.print("   - Apify: https://console.apify.com/account/integrations")
        console.print("   - Gemini: https://aistudio.google.com/app/apikey")
        raise typer.Exit(1)


def display_video_results(videos: list[TikTokVideo]):
    """Display TikTok search results in a nice table."""
    if not videos:
        console.print("[yellow]No videos found.[/yellow]")
        return

    table = Table(title="🎬 TikTok Videos Found", show_header=True)
    table.add_column("#", style="dim", width=3)
    table.add_column("Author", style="cyan", width=15)
    table.add_column("Description", width=40)
    table.add_column("Views", justify="right", style="green")
    table.add_column("Likes", justify="right", style="red")

    for i, video in enumerate(videos, 1):
        desc = video.description[:37] + "..." if len(video.description) > 40 else video.description
        views = f"{video.views:,}" if video.views else "N/A"
        likes = f"{video.likes:,}" if video.likes else "N/A"
        table.add_row(str(i), f"@{video.author}", desc, views, likes)

    console.print(table)


def display_analysis(analysis: VideoAnalysis, video: TikTokVideo, index: int):
    """Display a single video analysis in a rich panel."""
    # Build the content
    content = f"""
**Food** ({analysis.food_appeal_score}/10): {analysis.food_description}

**Dishes**: {', '.join(analysis.dishes_mentioned) if analysis.dishes_mentioned else 'Not specified'}

**Vibe**: {', '.join(analysis.vibe_keywords)} | Noise: {analysis.noise_level}
{analysis.ambiance_description}

**Crowd**: {analysis.demographic_guess}

**Price**: {analysis.price_impression.title()}
{f"**Wait**: {analysis.wait_time_mentioned}" if analysis.wait_time_mentioned else ""}
{f"**Reservations**: {analysis.reservation_difficulty}" if analysis.reservation_difficulty else ""}

✅ **Liked**: {', '.join(analysis.reviewer_liked[:3]) if analysis.reviewer_liked else 'N/A'}
❌ **Disliked**: {', '.join(analysis.reviewer_disliked[:3]) if analysis.reviewer_disliked else 'Nothing mentioned'}

📺 [Watch Video]({video.url})
"""

    # Determine panel color based on sentiment
    border_color = {
        "positive": "green",
        "negative": "red",
        "mixed": "yellow"
    }.get(analysis.overall_sentiment, "white")

    panel = Panel(
        Markdown(content),
        title=f"#{index} | {analysis.one_liner}",
        subtitle=f"@{video.author} • {video.views:,} views • Confidence: {analysis.confidence_score:.0%}",
        border_style=border_color,
    )
    console.print(panel)


def display_summary(analyses: list[tuple[VideoAnalysis, TikTokVideo]]):
    """Display a ranked summary of all analyzed videos."""
    if not analyses:
        return

    # Sort by food appeal score
    sorted_analyses = sorted(analyses, key=lambda x: x[0].food_appeal_score, reverse=True)

    console.print("\n")
    console.print(Panel("📊 [bold]RANKED RECOMMENDATIONS[/bold]", style="blue"))

    table = Table(show_header=True)
    table.add_column("Rank", style="bold", width=4)
    table.add_column("Score", justify="center", width=5)
    table.add_column("Summary", width=50)
    table.add_column("Vibe", width=20)
    table.add_column("Price", width=10)

    for i, (analysis, video) in enumerate(sorted_analyses[:5], 1):
        score_color = "green" if analysis.food_appeal_score >= 7 else "yellow" if analysis.food_appeal_score >= 5 else "red"
        table.add_row(
            f"#{i}",
            f"[{score_color}]{analysis.food_appeal_score}/10[/{score_color}]",
            analysis.one_liner[:47] + "..." if len(analysis.one_liner) > 50 else analysis.one_liner,
            ", ".join(analysis.vibe_keywords[:2]),
            analysis.price_impression.title()
        )

    console.print(table)

    # Print top video links
    console.print("\n[bold]🎬 Watch these videos to decide:[/bold]")
    for i, (analysis, video) in enumerate(sorted_analyses[:3], 1):
        console.print(f"  {i}. {video.url}")


@app.command()
def restaurant(
    name: str = typer.Argument(..., help="Restaurant name to search for"),
    city: str = typer.Option("NYC", "--city", "-c", help="City to search in"),
    max_videos: int = typer.Option(5, "--max", "-m", help="Max videos to analyze"),
    skip_analysis: bool = typer.Option(False, "--skip-analysis", "-s", help="Skip AI analysis, just show videos"),
):
    """
    Search for TikTok videos about a specific restaurant and analyze them.

    Example:
        python cli.py restaurant "Carbone" --city NYC --max 3
    """
    check_api_keys()

    console.print(f"\n🔍 Searching TikTok for [bold]{name}[/bold] in {city}...\n")

    async def run():
        scraper = TikTokScraper()
        analyzer = VideoAnalyzer() if not skip_analysis else None

        try:
            # Search for videos
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
            ) as progress:
                task = progress.add_task("Searching TikTok...", total=None)
                videos = await scraper.search_restaurant_videos(name, city, max_videos * 2)
                progress.update(task, description=f"Found {len(videos)} videos")

            if not videos:
                console.print("[yellow]No videos found. Try a different search.[/yellow]")
                return

            display_video_results(videos[:max_videos])

            if skip_analysis:
                console.print("\n[dim]Skipped AI analysis. Use without --skip-analysis to get insights.[/dim]")
                return

            # Analyze videos
            console.print(f"\n🤖 Analyzing {min(len(videos), max_videos)} videos with Gemini AI...\n")

            analyses = []
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
            ) as progress:
                for i, video in enumerate(videos[:max_videos]):
                    task = progress.add_task(f"Analyzing video {i+1}/{min(len(videos), max_videos)}...", total=None)
                    analysis = await analyzer.analyze_video(video)
                    if analysis:
                        analyses.append((analysis, video))
                    progress.remove_task(task)

            if not analyses:
                console.print("[yellow]Could not analyze any videos.[/yellow]")
                return

            # Display individual analyses
            console.print("\n")
            for i, (analysis, video) in enumerate(analyses, 1):
                display_analysis(analysis, video, i)
                console.print()

            # Display summary
            display_summary(analyses)

        finally:
            await scraper.close()
            if analyzer:
                await analyzer.close()

    asyncio.run(run())


@app.command()
def cuisine(
    cuisine_type: str = typer.Argument(..., help="Type of cuisine (e.g., Italian, Japanese)"),
    neighborhood: str = typer.Option(..., "--neighborhood", "-n", help="Neighborhood to search"),
    city: str = typer.Option("NYC", "--city", "-c", help="City to search in"),
    max_videos: int = typer.Option(8, "--max", "-m", help="Max videos to analyze"),
):
    """
    Discover restaurants by cuisine type in a specific neighborhood.

    Example:
        python cli.py cuisine "Italian" --neighborhood "West Village" --max 5
    """
    check_api_keys()

    console.print(f"\n🔍 Searching for [bold]{cuisine_type}[/bold] restaurants in {neighborhood}, {city}...\n")

    async def run():
        scraper = TikTokScraper()
        analyzer = VideoAnalyzer()

        try:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
            ) as progress:
                task = progress.add_task("Searching TikTok...", total=None)
                videos = await scraper.search_cuisine_videos(cuisine_type, neighborhood, city, max_videos * 2)
                progress.update(task, description=f"Found {len(videos)} videos")

            if not videos:
                console.print("[yellow]No videos found. Try different search terms.[/yellow]")
                return

            display_video_results(videos[:max_videos])

            console.print(f"\n🤖 Analyzing videos with Gemini AI...\n")

            analyses = []
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
            ) as progress:
                for i, video in enumerate(videos[:max_videos]):
                    task = progress.add_task(f"Analyzing video {i+1}/{min(len(videos), max_videos)}...", total=None)
                    analysis = await analyzer.analyze_video(video)
                    if analysis:
                        analyses.append((analysis, video))
                    progress.remove_task(task)

            if analyses:
                for i, (analysis, video) in enumerate(analyses, 1):
                    display_analysis(analysis, video, i)
                    console.print()

                display_summary(analyses)

        finally:
            await scraper.close()
            await analyzer.close()

    asyncio.run(run())


@app.command()
def search(
    query: str = typer.Argument(..., help="Natural language search query"),
    max_videos: int = typer.Option(5, "--max", "-m", help="Max videos to analyze"),
):
    """
    Natural language search for restaurant recommendations.

    Example:
        python cli.py search "romantic dinner spot in Brooklyn"
        python cli.py search "best tacos East Village"
    """
    check_api_keys()

    console.print(f"\n🔍 Searching: [bold]{query}[/bold]\n")

    async def run():
        scraper = TikTokScraper()
        analyzer = VideoAnalyzer()

        try:
            # Use the query directly as search terms
            actor_input = {
                "searchQueries": [query, f"{query} food review", f"{query} restaurant"],
                "resultsPerPage": max_videos * 2,
                "shouldDownloadVideos": False,
                "shouldDownloadCovers": False,
                "proxyConfiguration": {"useApifyProxy": True}
            }

            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
            ) as progress:
                task = progress.add_task("Searching TikTok...", total=None)

                # Direct API call for more flexibility
                import httpx
                async with httpx.AsyncClient(timeout=120.0) as client:
                    run_url = f"https://api.apify.com/v2/acts/clockworks~tiktok-scraper/runs"
                    response = await client.post(
                        run_url,
                        params={"token": os.getenv("APIFY_API_TOKEN")},
                        json=actor_input
                    )
                    run_data = response.json()
                    run_id = run_data["data"]["id"]

                    # Wait for results
                    videos = await scraper._wait_for_results(run_id, max_videos * 2)

                progress.update(task, description=f"Found {len(videos)} videos")

            if not videos:
                console.print("[yellow]No videos found. Try different search terms.[/yellow]")
                return

            display_video_results(videos[:max_videos])

            console.print(f"\n🤖 Analyzing videos with Gemini AI...\n")

            analyses = []
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
            ) as progress:
                for i, video in enumerate(videos[:max_videos]):
                    task = progress.add_task(f"Analyzing video {i+1}/{min(len(videos), max_videos)}...", total=None)
                    analysis = await analyzer.analyze_video(video)
                    if analysis:
                        analyses.append((analysis, video))
                    progress.remove_task(task)

            if analyses:
                for i, (analysis, video) in enumerate(analyses, 1):
                    display_analysis(analysis, video, i)
                    console.print()

                display_summary(analyses)

        finally:
            await scraper.close()
            await analyzer.close()

    asyncio.run(run())


@app.command()
def setup():
    """
    Interactive setup to configure API keys.
    """
    console.print(Panel(
        "[bold]🍽️ Restaurant Bot Setup[/bold]\n\n"
        "This tool needs two API keys:\n"
        "1. [cyan]Apify[/cyan] - for TikTok video search\n"
        "2. [cyan]Google Gemini[/cyan] - for AI video analysis",
        title="Welcome"
    ))

    console.print("\n[bold]Step 1: Apify API Token[/bold]")
    console.print("Get your free token at: https://console.apify.com/account/integrations")
    apify_token = typer.prompt("Paste your Apify API token")

    console.print("\n[bold]Step 2: Gemini API Key[/bold]")
    console.print("Get your free key at: https://aistudio.google.com/app/apikey")
    gemini_key = typer.prompt("Paste your Gemini API key")

    # Write to .env file
    env_content = f"""# Restaurant Bot Configuration
APIFY_API_TOKEN={apify_token}
GEMINI_API_KEY={gemini_key}
DEFAULT_CITY=NYC
"""

    with open(".env", "w") as f:
        f.write(env_content)

    console.print("\n[green]✅ Setup complete![/green]")
    console.print("\nTry it out:")
    console.print('  python cli.py restaurant "Carbone"')
    console.print('  python cli.py cuisine "Italian" --neighborhood "West Village"')
    console.print('  python cli.py search "best ramen in East Village"')


if __name__ == "__main__":
    app()
