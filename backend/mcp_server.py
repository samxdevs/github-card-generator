from fastmcp import FastMCP
import httpx
import os
import json
import google.generativeai as genai
from dotenv import load_dotenv
from pathlib import Path
from collections import Counter

load_dotenv()

# Initialize Gemini
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel("gemini-2.5-flash-lite") # Note: adjust model name if needed based on availability

mcp = FastMCP("GitHub Dev Card Tools")

@mcp.tool()
async def scrape_github(username: str) -> dict:
    """Fetch comprehensive profile and repository information for a GitHub user."""
    async with httpx.AsyncClient() as client:
        # Fetch user profile
        headers = {}
        token = os.getenv("GITHUB_TOKEN")
        if token:
            headers["Authorization"] = f"token {token}"
        
        user_resp = await client.get(f"https://api.github.com/users/{username}", headers=headers)
        if user_resp.status_code != 200:
            return {"error": f"User {username} not found"}
        
        user_data = user_resp.json()
        
        # Fetch repos
        repos_resp = await client.get(f"https://api.github.com/users/{username}/repos?sort=updated&per_page=100", headers=headers)
        repos = repos_resp.json() if repos_resp.status_code == 200 else []
        
        # Aggregate languages and find top repos
        languages = []
        top_repos = []
        
        sorted_repos = sorted(repos, key=lambda x: x.get("stargazers_count", 0), reverse=True)
        for repo in sorted_repos[:6]:
            top_repos.append({
                "name": repo.get("name"),
                "stars": repo.get("stargazers_count"),
                "language": repo.get("language"),
                "description": repo.get("description")
            })
            
        for repo in repos:
            if repo.get("language"):
                languages.append(repo.get("language"))
        
        lang_counts = Counter(languages).most_common(5)
        
        return {
            "name": user_data.get("name") or username,
            "username": username,
            "bio": user_data.get("bio"),
            "location": user_data.get("location"),
            "public_repos": user_data.get("public_repos"),
            "followers": user_data.get("followers"),
            "avatar_url": user_data.get("avatar_url"),
            "top_repos": top_repos,
            "languages": [l[0] for l in lang_counts]
        }

@mcp.tool()
async def analyze_profile(github_data: dict) -> dict:
    """Analyze GitHub profile data using Gemini to determine dev vibe, skills, and theme."""
    prompt = f"""
    Analyze this GitHub developer profile and return a JSON object.
    
    Data:
    {json.dumps(github_data, indent=2)}
    
    Return exactly this JSON structure:
    {{
        "developer_vibe": "one sentence personality description",
        "top_skills": ["skill1", "skill2", "skill3"],
        "fun_fact": "something clever inferred from their repos or profile",
        "card_theme": "hacker" | "builder" | "researcher" | "designer" | "open-source-hero"
    }}
    """
    
    response = model.generate_content(prompt)
    try:
        # Extract JSON from response text (handling potential markdown formatting)
        text = response.text
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0]
        elif "```" in text:
            text = text.split("```")[1].split("```")[0]
        return json.loads(text.strip())
    except Exception as e:
        return {
            "developer_vibe": "A dedicated builder of digital worlds.",
            "top_skills": github_data.get("languages", ["Coding"])[:3],
            "fun_fact": "Has a secret talent for finding the best libraries.",
            "card_theme": "builder"
        }

@mcp.tool()
async def generate_card_html(username: str, github_data: dict, analysis: dict) -> str:
    """Generate a self-contained HTML string for a beautiful dev card."""
    theme_colors = {
        "hacker": {"bg": "bg-black", "text": "text-green-400", "accent": "border-green-500"},
        "builder": {"bg": "bg-blue-900", "text": "text-white", "accent": "border-blue-400"},
        "researcher": {"bg": "bg-slate-100", "text": "text-slate-900", "accent": "border-indigo-600"},
        "designer": {"bg": "bg-pink-50", "text": "text-pink-900", "accent": "border-pink-500"},
        "open-source-hero": {"bg": "bg-orange-600", "text": "text-white", "accent": "border-white"}
    }
    
    theme = theme_colors.get(analysis.get("card_theme"), theme_colors["builder"])
    
    skills_html = "".join([f'<span class="px-2 py-1 rounded-full text-xs font-bold border {theme["accent"]} mr-2 mb-2">{s}</span>' for s in analysis.get("top_skills", [])])
    
    repos_html = "".join([
        f'<div class="mb-3 p-2 rounded bg-opacity-20 bg-white border {theme["accent"]}">'
        f'<div class="font-bold">{r["name"]} <span class="text-xs font-normal">⭐ {r["stars"]}</span></div>'
        f'<div class="text-xs opacity-80">{r["language"] or "Misc"}</div>'
        f'</div>' for r in github_data.get("top_repos", [])[:3]
    ])

    html = f"""
    <div class="w-[450px] {theme["bg"]} {theme["text"]} p-8 rounded-3xl shadow-2xl font-sans border-4 {theme["accent"]}">
        <div class="flex items-center gap-6 mb-6">
            <img src="{github_data.get('avatar_url')}" class="w-24 h-24 rounded-full border-4 {theme['accent']}" />
            <div>
                <h1 class="text-3xl font-black mb-1">{github_data.get('name')}</h1>
                <p class="text-sm opacity-90">@{username}</p>
            </div>
        </div>
        
        <p class="text-lg italic mb-6 leading-tight">"{analysis.get('developer_vibe')}"</p>
        
        <div class="flex flex-wrap mb-6">
            {skills_html}
        </div>
        
        <div class="grid grid-cols-2 gap-4 mb-6 text-center">
            <div class="p-3 rounded-2xl bg-opacity-10 bg-white border {theme['accent']}">
                <div class="text-2xl font-bold">{github_data.get('public_repos')}</div>
                <div class="text-[10px] uppercase tracking-widest opacity-70">Repositories</div>
            </div>
            <div class="p-3 rounded-2xl bg-opacity-10 bg-white border {theme['accent']}">
                <div class="text-2xl font-bold">{github_data.get('followers')}</div>
                <div class="text-[10px] uppercase tracking-widest opacity-70">Followers</div>
            </div>
        </div>
        
        <div class="mb-6">
            <h2 class="text-xs uppercase tracking-widest font-bold mb-3 opacity-70">Top Repositories</h2>
            {repos_html}
        </div>
        
        <div class="text-[10px] text-center opacity-50 font-bold uppercase tracking-tighter">
            {analysis.get('fun_fact')}
        </div>
    </div>
    """
    return html

@mcp.tool()
async def save_card(username: str, html: str) -> str:
    """Save the generated HTML to a file and return the relative path."""
    static_dir = Path(__file__).parent / "static" / "cards"
    static_dir.mkdir(parents=True, exist_ok=True)
    
    # Wrap in full HTML boilerplate for standalone viewing
    full_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <script src="https://cdn.tailwindcss.com"></script>
        <style>
            body {{ display: flex; justify-content: center; align-items: center; min-height: 100vh; background: #0f172a; }}
        </style>
    </head>
    <body>
        {html}
    </body>
    </html>
    """
    
    file_path = static_dir / f"{username}.html"
    file_path.write_text(full_html)
    
    return f"/static/cards/{username}.html"

if __name__ == "__main__":
    mcp.run()
