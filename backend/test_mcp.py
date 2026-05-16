import asyncio
import os
import json
from mcp_server import scrape_github, analyze_profile, generate_card_html, save_card
from dotenv import load_dotenv

load_dotenv()

async def test_end_to_end():
    username = "torvalds"
    print(f"--- Testing End-to-End for user: {username} ---")
    
    try:
        # 1. Scrape
        print("\nStep 1: Scraping GitHub...")
        github_data = await scrape_github(username)
        if "error" in github_data:
            print(f"FAILED: {github_data['error']}")
            return
        print("Success: Scraped data for", github_data.get('name'))

        # 2. Analyze
        print("\nStep 2: Analyzing profile with Gemini...")
        analysis = await analyze_profile(github_data)
        if not analysis or "developer_vibe" not in analysis:
            print(f"FAILED: Analysis returned invalid data: {analysis}")
            return
        print("Success: Analysis complete.")

        # 3. Generate HTML
        print("\nStep 3: Generating HTML card...")
        html = await generate_card_html(username, github_data, analysis)
        if not html:
            print("FAILED: HTML generation returned empty string.")
            return
        print("Success: HTML generated.")

        # 4. Results
        print("\n--- TEST RESULTS ---")
        print(f"Card Theme: {analysis.get('card_theme')}")
        print(f"Developer Vibe: {analysis.get('developer_vibe')}")
        
    except Exception as e:
        print(f"\nCRITICAL FAILURE: {str(e)}")

if __name__ == "__main__":
    asyncio.run(test_end_to_end())
