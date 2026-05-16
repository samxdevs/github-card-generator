import os
import uuid
from fastapi import FastAPI, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel
import uvicorn
from dotenv import load_dotenv
import httpx
import json
from collections import Counter
from pathlib import Path

from google.adk import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.memory import InMemoryMemoryService
from google.genai import types
from agent import github_card_agent

load_dotenv()

app = FastAPI(title="GitHub Dev Card Generator API")

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize ADK Services
session_service = InMemorySessionService()
memory_service = InMemoryMemoryService()

# Create the Runner
runner = Runner(
    app_name="github_dev_card_generator",
    agent=github_card_agent,
    session_service=session_service,
    memory_service=memory_service
)

# Static files for cards
static_path = os.path.join(os.path.dirname(__file__), "static")
cards_path = os.path.join(static_path, "cards")
if not os.path.exists(cards_path):
    os.makedirs(cards_path, exist_ok=True)

app.mount("/static", StaticFiles(directory=static_path), name="static")

class GenerateRequest(BaseModel):
    username: str

@app.get("/health")
async def health():
    return {"status": "healthy"}

async def fetch_github_data(username: str) -> dict:
    """Fetch GitHub profile data directly."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        headers = {}
        token = os.getenv("GITHUB_TOKEN")
        if token:
            headers["Authorization"] = f"token {token}"

        user_resp = await client.get(f"https://api.github.com/users/{username}", headers=headers)
        if user_resp.status_code != 200:
            raise HTTPException(status_code=404, detail=f"GitHub user '{username}' not found")

        user_data = user_resp.json()
        repos_resp = await client.get(
            f"https://api.github.com/users/{username}/repos?sort=updated&per_page=100",
            headers=headers,
        )
        repos = repos_resp.json() if repos_resp.status_code == 200 else []

        languages = [r.get("language") for r in repos if r.get("language")]
        lang_counts = Counter(languages).most_common(5)

        sorted_repos = sorted(repos, key=lambda x: x.get("stargazers_count", 0), reverse=True)
        top_repos = [
            {"name": r.get("name"), "stars": r.get("stargazers_count"), "language": r.get("language"), "description": r.get("description")}
            for r in sorted_repos[:6]
        ]

        return {
            "name": user_data.get("name") or username,
            "username": username,
            "bio": user_data.get("bio"),
            "location": user_data.get("location"),
            "public_repos": user_data.get("public_repos"),
            "followers": user_data.get("followers"),
            "avatar_url": user_data.get("avatar_url"),
            "top_repos": top_repos,
            "languages": [l[0] for l in lang_counts],
        }


def classify_developer(github_data: dict) -> dict:
    """Classify developer type based on repos, languages, and activity."""
    langs = [l.lower() for l in github_data.get("languages", [])]
    repos = github_data.get("top_repos", [])
    repo_names = " ".join([r.get("name", "").lower() for r in repos])
    repo_descs = " ".join([(r.get("description") or "").lower() for r in repos])
    all_text = repo_names + " " + repo_descs
    followers = github_data.get("followers", 0)
    num_repos = github_data.get("public_repos", 0)
    total_stars = sum(r.get("stars", 0) for r in repos)

    scores = {
        "hacker": 0,
        "builder": 0,
        "researcher": 0,
        "designer": 0,
        "open-source-hero": 0,
        "data-wizard": 0,
        "devops-ninja": 0,
        "mobile-crafter": 0,
    }

    # Language signals
    hacker_langs = {"c", "c++", "rust", "assembly", "go", "zig"}
    builder_langs = {"javascript", "typescript", "python", "java", "ruby", "php"}
    research_langs = {"jupyter notebook", "r", "julia", "matlab", "python"}
    design_langs = {"css", "html", "svelte", "vue", "scss"}
    data_langs = {"python", "r", "jupyter notebook", "scala", "sql"}
    devops_langs = {"shell", "dockerfile", "hcl", "nix", "powershell"}
    mobile_langs = {"swift", "kotlin", "dart", "objective-c", "java"}

    for lang in langs:
        if lang in hacker_langs: scores["hacker"] += 3
        if lang in builder_langs: scores["builder"] += 2
        if lang in research_langs: scores["researcher"] += 2
        if lang in design_langs: scores["designer"] += 3
        if lang in data_langs: scores["data-wizard"] += 2
        if lang in devops_langs: scores["devops-ninja"] += 3
        if lang in mobile_langs: scores["mobile-crafter"] += 3

    # Repo name/description signals
    hack_words = ["exploit", "hack", "security", "crypto", "reverse", "kernel", "os", "compiler", "ctf", "pwn"]
    build_words = ["app", "web", "api", "platform", "dashboard", "tool", "cli", "bot", "saas", "website"]
    research_words = ["ml", "ai", "model", "neural", "research", "paper", "dataset", "nlp", "deep", "learning"]
    design_words = ["ui", "ux", "design", "portfolio", "theme", "animation", "css", "landing", "figma"]
    data_words = ["data", "analytics", "pipeline", "etl", "spark", "pandas", "visualization", "scraper"]
    devops_words = ["docker", "kubernetes", "terraform", "ci", "cd", "deploy", "infra", "ansible", "k8s"]
    mobile_words = ["ios", "android", "flutter", "react-native", "mobile", "swiftui"]

    for word in hack_words:
        if word in all_text: scores["hacker"] += 2
    for word in build_words:
        if word in all_text: scores["builder"] += 2
    for word in research_words:
        if word in all_text: scores["researcher"] += 2
    for word in design_words:
        if word in all_text: scores["designer"] += 2
    for word in data_words:
        if word in all_text: scores["data-wizard"] += 2
    for word in devops_words:
        if word in all_text: scores["devops-ninja"] += 2
    for word in mobile_words:
        if word in all_text: scores["mobile-crafter"] += 2

    # Activity signals
    if total_stars > 100: scores["open-source-hero"] += 5
    if followers > 50: scores["open-source-hero"] += 3
    if num_repos > 30: scores["builder"] += 3
    if followers > 500: scores["open-source-hero"] += 5

    dev_type = max(scores, key=scores.get)
    if scores[dev_type] == 0:
        dev_type = "builder"

    themes = {
        "hacker": {
            "label": "HACKER",
            "emoji": "&#128375;",
            "tagline": "Breaking things to understand them.",
            "bg": "#000000",
            "accent": "#00ff41",
            "text": "#00ff41",
            "card_bg": "linear-gradient(135deg, #0a0a0a 0%, #1a1a2e 100%)",
        },
        "builder": {
            "label": "BUILDER",
            "emoji": "&#128736;",
            "tagline": "Shipping code, one commit at a time.",
            "bg": "#0f172a",
            "accent": "#3b82f6",
            "text": "#ffffff",
            "card_bg": "linear-gradient(135deg, #1e3a5f 0%, #0f172a 100%)",
        },
        "researcher": {
            "label": "RESEARCHER",
            "emoji": "&#129504;",
            "tagline": "Exploring the frontier of what's possible.",
            "bg": "#1a1a2e",
            "accent": "#a78bfa",
            "text": "#e2e8f0",
            "card_bg": "linear-gradient(135deg, #2d1b69 0%, #1a1a2e 100%)",
        },
        "designer": {
            "label": "DESIGNER",
            "emoji": "&#127912;",
            "tagline": "Making pixels dance with purpose.",
            "bg": "#1a0a1e",
            "accent": "#f472b6",
            "text": "#fce7f3",
            "card_bg": "linear-gradient(135deg, #4a1942 0%, #1a0a1e 100%)",
        },
        "open-source-hero": {
            "label": "OPEN SOURCE HERO",
            "emoji": "&#11088;",
            "tagline": "Building for everyone, owned by no one.",
            "bg": "#1c1917",
            "accent": "#f97316",
            "text": "#ffffff",
            "card_bg": "linear-gradient(135deg, #7c2d12 0%, #1c1917 100%)",
        },
        "data-wizard": {
            "label": "DATA WIZARD",
            "emoji": "&#129668;",
            "tagline": "Turning raw data into pure insight.",
            "bg": "#0c1222",
            "accent": "#06b6d4",
            "text": "#e0f2fe",
            "card_bg": "linear-gradient(135deg, #164e63 0%, #0c1222 100%)",
        },
        "devops-ninja": {
            "label": "DEVOPS NINJA",
            "emoji": "&#9881;",
            "tagline": "Automating all the things.",
            "bg": "#0f1419",
            "accent": "#10b981",
            "text": "#d1fae5",
            "card_bg": "linear-gradient(135deg, #064e3b 0%, #0f1419 100%)",
        },
        "mobile-crafter": {
            "label": "MOBILE CRAFTER",
            "emoji": "&#128241;",
            "tagline": "Crafting experiences in your pocket.",
            "bg": "#1a1025",
            "accent": "#e879f9",
            "text": "#f5d0fe",
            "card_bg": "linear-gradient(135deg, #581c87 0%, #1a1025 100%)",
        },
    }

    return {"type": dev_type, **themes[dev_type]}


def build_card_html(username: str, github_data: dict) -> str:
    """Build a themed card HTML based on developer classification."""
    langs = github_data.get("languages", [])
    bio = github_data.get("bio") or "A passionate developer."
    dev = classify_developer(github_data)

    accent = dev["accent"]
    skills_html = "".join(
        f'<span style="border-color:{accent};color:{accent}" class="px-3 py-1 rounded-full text-xs font-bold border mr-2 mb-2">{s}</span>'
        for s in langs[:5]
    )
    repos_html = "".join(
        f'<div style="border-color:{accent}33" class="mb-3 p-3 rounded-lg border" style="background:rgba(255,255,255,0.05)">'
        f'<div class="font-bold text-sm">{r["name"]} <span class="text-xs font-normal opacity-70">&#11088; {r["stars"]}</span></div>'
        f'<div class="text-xs opacity-60 mt-1">{r["language"] or "Misc"}</div>'
        f'</div>'
        for r in github_data.get("top_repos", [])[:3]
    )

    return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;800;900&display=swap" rel="stylesheet">
    <style>
        * {{ margin:0; padding:0; box-sizing:border-box; }}
        body {{ display:flex; justify-content:center; align-items:center; min-height:100vh; background:{dev['bg']}; font-family:'Inter',sans-serif; }}
        .card {{ width:450px; padding:32px; border-radius:24px; border:2px solid {accent}; background:{dev['card_bg']}; color:{dev['text']}; position:relative; overflow:hidden; }}
        .card::before {{ content:''; position:absolute; top:-50%; right:-50%; width:200%; height:200%; background:radial-gradient(circle at 70% 30%, {accent}15, transparent 50%); pointer-events:none; }}
        .badge {{ display:inline-flex; align-items:center; gap:6px; background:{accent}22; border:1px solid {accent}; color:{accent}; padding:4px 14px; border-radius:999px; font-size:11px; font-weight:800; letter-spacing:2px; text-transform:uppercase; }}
        .avatar {{ width:80px; height:80px; border-radius:50%; border:3px solid {accent}; object-fit:cover; }}
        .name {{ font-size:26px; font-weight:900; margin:2px 0; }}
        .handle {{ font-size:13px; opacity:0.7; }}
        .bio {{ font-size:15px; font-style:italic; opacity:0.85; line-height:1.5; margin:16px 0; padding:12px 16px; border-left:3px solid {accent}; background:{accent}08; border-radius:0 8px 8px 0; }}
        .tagline {{ font-size:11px; text-align:center; opacity:0.5; font-weight:600; text-transform:uppercase; letter-spacing:1.5px; margin-top:16px; }}
        .stats {{ display:grid; grid-template-columns:1fr 1fr; gap:12px; margin:16px 0; text-align:center; }}
        .stat {{ padding:12px; border-radius:12px; border:1px solid {accent}33; background:{accent}0a; }}
        .stat-num {{ font-size:22px; font-weight:900; color:{accent}; }}
        .stat-label {{ font-size:9px; text-transform:uppercase; letter-spacing:2px; opacity:0.6; margin-top:2px; }}
        .section-title {{ font-size:10px; text-transform:uppercase; letter-spacing:2px; font-weight:700; opacity:0.5; margin-bottom:10px; }}
        .skills {{ display:flex; flex-wrap:wrap; margin:12px 0; }}
        .repo {{ margin-bottom:8px; padding:10px 14px; border-radius:10px; border:1px solid {accent}22; background:{accent}08; }}
        .repo-name {{ font-weight:700; font-size:13px; }}
        .repo-lang {{ font-size:11px; opacity:0.5; margin-top:3px; }}
    </style>
</head>
<body>
    <div class="card">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:20px;">
            <div style="display:flex;align-items:center;gap:16px;">
                <img src="{github_data.get('avatar_url')}" class="avatar" />
                <div>
                    <div class="name">{github_data.get('name')}</div>
                    <div class="handle">@{username}</div>
                </div>
            </div>
        </div>

        <div style="text-align:center;margin-bottom:16px;">
            <span class="badge">{dev['emoji']} {dev['label']}</span>
        </div>

        <div class="bio">"{bio}"</div>

        <div class="section-title">Tech Stack</div>
        <div class="skills">{skills_html}</div>

        <div class="stats">
            <div class="stat">
                <div class="stat-num">{github_data.get('public_repos')}</div>
                <div class="stat-label">Repositories</div>
            </div>
            <div class="stat">
                <div class="stat-num">{github_data.get('followers')}</div>
                <div class="stat-label">Followers</div>
            </div>
        </div>

        <div class="section-title">Top Repositories</div>
        {repos_html}

        <div class="tagline">{dev['tagline']}</div>
    </div>
</body>
</html>"""


@app.post("/generate")
async def generate_card(request: GenerateRequest):
    username = request.username.strip()
    if not username:
        raise HTTPException(status_code=400, detail="Username is required")

    try:
        # Step 1: Fetch GitHub data directly (reliable)
        github_data = await fetch_github_data(username)

        # Step 2: Try agent-based generation first
        card_html = None
        try:
            user_id = f"user_{username}"
            session_id = f"session_{username}_{uuid.uuid4().hex[:8]}"

            session = await session_service.create_session(
                app_name="github_dev_card_generator",
                user_id=user_id,
                session_id=session_id,
            )

            new_message = types.Content(
                role="user",
                parts=[types.Part(text=f"Generate a dev card for {username}")]
            )

            final_response = ""
            async for event in runner.run_async(
                user_id=user_id,
                session_id=session.id,
                new_message=new_message,
            ):
                if event.content and event.content.parts:
                    for part in event.content.parts:
                        if part.text:
                            final_response = part.text

            # Check if card was actually saved
            card_file = Path(cards_path) / f"{username}.html"
            if card_file.exists():
                card_html = card_file.read_text()
        except Exception as agent_err:
            print(f"Agent failed, using fallback: {agent_err}")

        # Step 3: Fallback - build card directly if agent didn't produce one
        if not card_html:
            card_html = build_card_html(username, github_data)
            card_file = Path(cards_path) / f"{username}.html"
            card_file.write_text(card_html)

        card_url = f"/static/cards/{username}.html"

        return {
            "username": username,
            "message": "Card generated successfully!",
            "card_url": card_url,
        }
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error generating card: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/card/{username}")
async def get_card(username: str):
    file_path = os.path.join(cards_path, f"{username}.html")
    if os.path.exists(file_path):
        return FileResponse(file_path)
    raise HTTPException(status_code=404, detail="Card not found")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8080)
