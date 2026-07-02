# PostPilot Project Context 🤖

Welcome to PostPilot, a state-of-the-art daily AI LinkedIn posting agent that researches the latest AI/ML news, filters topics by developer interest, drafts posts in your unique voice, generates media assets, and submits them to Discord for human approval before publishing.

This document serves as the single source of truth for the project's technical architecture, historical bugs/fixes, design decisions, roadmap, onboarding, and interview talking points.

---

## Technical Architecture

PostPilot is built as a stateful, multi-agent pipeline using **LangGraph**. The execution sequence is structured as a deterministic state machine:

```
┌─────────────┐     ┌──────────────────┐     ┌──────────────────┐
│  Scheduler   │────▶│  Research Agent   │────▶│  Filter Agent    │
│  (9 AM daily)│     │  (Tavily + arXiv) │     │  (Gemini scoring)│
└─────────────┘     └──────────────────┘     └────────┬─────────┘
                                                       │
                                                       ▼
┌─────────────┐     ┌──────────────────┐     ┌──────────────────┐
│  LinkedIn    │◀────│  Publisher Agent  │◀────│  Writer Agent    │
│  Published!  │     │  (linkedin-api)  │     │  (Gemini draft)  │
└─────────────┘     └────────┬─────────┘     └────────┬─────────┘
                             │                         │
                    ┌────────┴─────────┐     ┌────────┴─────────┐
                    │  Human Approval  │     │  Image Agent     │
                    │  (Lovable UI)    │     │  (Imagen 4)      │
                    └────────┬─────────┘     └────────┬─────────┘
                             │                         │
                    ┌────────┴─────────┐     ┌────────┴─────────┐
                    │  Review Node     │◀────│  Discord Notify  │
                    │  (LangGraph      │     │  (Webhook embed) │
                    │   interrupt)     │     │                  │
                    └──────────────────┘     └──────────────────┘
```

1. **Scheduler (`scheduler.py`)**: Runs daily at 9:00 AM using `APScheduler`. Launches the execution run and handles error retries.
2. **Research Agent (`agents/research_agent.py`)**: Gathers today's hottest AI news concurrently using Tavily Search API (web results) and the arXiv API (scientific papers).
3. **Filter Agent (`agents/filter_agent.py`)**: Evaluates findings with Gemini, scoring topics based on **Novelty (40%)**, **Relevance (30%)**, and **Developer Engagement (30%)**. Selects the highest-rated topic.
4. **Writer Agent (`agents/writer_agent.py`)**: Drafts a LinkedIn post matching the user's specific guidelines: developer-friendly tone, short spacing, punchy hooks, emojis, relevant hashtags, and a concluding question.
5. **Image Agent (`agents/image_agent.py`)**: Invokes Google Imagen 4 to generate a premium-quality abstract graphic matching the topic, falling back to a curated Unsplash placeholder if on a free-tier plan.
6. **Review Node (`pipeline/graph.py`)**: Saves the draft to Supabase via FastAPI endpoints, sends a rich Discord Embed card with the post draft and image attachment, and calls `interrupt()` to freeze the LangGraph pipeline state in-memory.
7. **Publisher Agent (`agents/publisher_agent.py`)**: When the user approves/edits the draft from the dashboard, the graph resumes, publishing the text and image to LinkedIn via the `linkedin-api` client.

---

## Implemented Fixes

During the system modernization, several legacy SDK issues and syntax bugs were resolved:

### 1. Supabase Query Syntax Fix
* **Issue**: The `supabase-py` SDK updated its query methods, deprecating the keyword argument `ascending=` in `.order()`. Queries like `.order('created_at', ascending=True)` threw `TypeError`.
* **Fix**: Replaced all instances of `ascending=True` with `desc=False` and `ascending=False` with `desc=True`.
* **Location**: [api/main.py](file:///c:/Users/Dell/Desktop/postpilot/api/main.py#L187-L193).

### 2. Telegram to Discord Webhooks Migration
* **Issue**: The notification system relied on a legacy, stateful Telegram bot setup (`python-telegram-bot` and `telegram_client.py`) which was difficult to configure, lacked clean rich-text layout capabilities, and required polling.
* **Fix**: Deleted `tools/telegram_client.py`. Implemented a modular [tools/discord_notifier.py](file:///c:/Users/Dell/Desktop/postpilot/tools/discord_notifier.py) leveraging Discord webhooks. The new system supports:
  - Color-coded embeds (blue for reviews/info, green for success, red for errors, yellow for warnings).
  - Multi-part form uploads (`aiohttp.FormData`) to send locally generated images as inline file attachments.
  - Integration with the LangGraph state machine and FastAPI dashboard.

### 3. Unified Google GenAI SDK Modernization
* **Issue**: Multiple agents contained deprecated imports (`import google.generativeai as genai`) and setup methods (`genai.configure()`), throwing exceptions.
* **Fix**: Ported all agents to the modern unified `google-genai` SDK. Initialized the client via `client = genai.Client()` and updated all code blocks to use modern methods (`client.models.generate_content`).

### 4. Imagen Model ID Correction
* **Issue**: The image generation node was targeting `models/imagen-3.0-generate-002`, which caused `404 NOT_FOUND` errors on the new API version.
* **Fix**: Updated the model identifier to `'imagen-3.0-generate-002'` / `'imagen-4.0-generate-001'` depending on subscription features, and updated the request signature to follow modern parameters.

### 5. AsyncIOScheduler Event Loop Fix
* **Issue**: The scheduler script threw a `RuntimeError: no running event loop` because `scheduler.start()` was called outside of an active asyncio event loop.
* **Fix**: Rewrote `scheduler.py` to wrap the scheduler orchestration inside an `async def main()` function called via `asyncio.run(main())`, ensuring the scheduler attaches to a running asyncio event loop.

---

## Decisions Made

### 🧠 Orchestration: LangGraph vs. Vanilla Python Scripts
* **Decision**: LangGraph was selected for agent orchestration.
* **Rationale**: Vanilla python scripts struggle with state persistence, branching logic, and human-in-the-loop checkpoints. LangGraph provides a native persistence layer (`MemorySaver`), explicit node/edge definitions, and clean `interrupt()` mechanisms that cleanly halt execution while awaiting human review.

### 🤖 LLM Choice: Gemini vs. OpenAI
* **Decision**: Gemini (2.5 Flash) was selected as the core intelligence engine.
* **Rationale**: Gemini offers a industry-leading context window, high speed, and cost-effectiveness. In addition, using the Google GenAI SDK provides native access to Imagen 4, keeping the technology stack cohesive.

### 💬 Notifications: Discord vs. Telegram
* **Decision**: Migrated to Discord Webhooks.
* **Rationale**: Discord embeds are visually superior, support inline markdown links, and can render image files uploaded as attachments directly without needing to host them on public CDNs. Discord webhooks are stateless, making them highly robust for cloud hosting (e.g. Railway) compared to polling bot threads.

### 🗄️ Database: Supabase vs. Local SQLite
* **Decision**: Supabase PostgreSQL.
* **Rationale**: SQLite is a local file-based database, which is incompatible with ephemeral cloud hosting like Railway (data is lost on redeployment). Supabase provides a hosted PostgreSQL instance, real-time database listeners, and an auto-generated REST API that makes connecting the Lovable frontend trivial.

### 🎨 Frontend: Lovable UI vs. Custom React
* **Decision**: Lovable (Low-code dashboard).
* **Rationale**: Building a custom React/Next.js UI, deploying it, and syncing state with Supabase requires substantial engineering overhead. Lovable allowed generating a mobile-first dashboard (with stats, review cards, and history tabs) in minutes, connected directly to the Supabase client.

### 💼 LinkedIn Posting: linkedin-api vs. Official API
* **Decision**: Unofficial `linkedin-api` package.
* **Rationale**: The official LinkedIn Developer Portal has a complex verification process, strict rate limits, and requires OAuth consent screens. The `linkedin-api` library simulates browser login using email/password, enabling automated posting to personal feeds immediately.

---

## Future Improvements

### 1. Engagement Tracker Agent
* **Objective**: Measure the performance of published posts.
* **Technical Approach**: Create a background task in `scheduler.py` running daily at midnight. It will fetch all records from the `posts` table with status `"posted"` and a `posted_at` date within the last 14 days. It will use the LinkedIn client to retrieve current like and comment counts, updating `engagement_likes` and `engagement_comments` columns in Supabase.

### 2. Engagement-Based Topic Optimization
* **Objective**: Learn what content performs best and auto-optimize topic filtering.
* **Technical Approach**: Query the top 10 highest-performing posts from Supabase (sorted by engagement metrics). Inject these posts (topic title, score, and content) into the system prompt of the Filter Agent as dynamic few-shot examples, prompting the LLM to favor similar trending angles.

### 3. Multi-Platform Adapters
* **Objective**: Publish posts to Twitter/X and Hashnode alongside LinkedIn.
* **Technical Approach**: Implement an abstract `BasePublisher` class. Create `LinkedInPublisher`, `TwitterPublisher`, and `HashnodePublisher` subclasses. Modify the `publisher_node` to iterate through active publishers and handle failures gracefully per platform.

### 4. Analytics Dashboard
* **Objective**: Visualize engagement trends over time.
* **Technical Approach**: Build an analytics screen in the Lovable frontend using Recharts. Provide charts showing aggregate impressions/likes, engagement rate by posting time, and a tag cloud of high-performing keywords.

### 5. BYO API Key Support
* **Objective**: Allow multi-tenancy where users can input their own keys.
* **Technical Approach**: Add an `api_keys` table to Supabase. Modify the agents to fetch keys from the database based on the active user session rather than reading from system environment variables.

---

## How to Onboard a New Developer

Welcome aboard! Follow this checklist to get PostPilot running locally:

### 1. Setup Environment
1. Clone this repository to your local machine.
2. Create a virtual environment: `python -m venv venv`.
3. Activate it: `venv\Scripts\activate` (Windows) or `source venv/bin/activate` (Mac/Linux).
4. Install all dependencies: `pip install -r requirements.txt`.

### 2. Configure Credentials
1. Copy the `.env` placeholder variables into a local `.env` file.
2. Fill in your `GEMINI_API_KEY`, `TAVILY_API_KEY`, and Discord/Supabase secrets.

### 3. Initialize Database Schema
Run this query in your Supabase SQL editor:
```sql
create table posts (
  id uuid default gen_random_uuid() primary key,
  topic_title text,
  topic_summary text,
  post_text text,
  hashtags text,
  image_url text,
  status text default 'pending',
  linkedin_post_id text,
  engagement_likes integer default 0,
  engagement_comments integer default 0,
  created_at timestamp default now(),
  posted_at timestamp,
  error_message text
);
```

### 4. Run Verification Tests
Verify each service connection individually:
```bash
# Set console encoding to UTF-8 for emojis (Windows only)
$env:PYTHONIOENCODING='utf-8'

---

## Interview Talking Points

If you are explaining this project in an interview, focus on these engineering aspects:

* **State Machine Orchestration with LangGraph**: Explain how the pipeline is modeled as a state machine where state is passed from node to node, allowing for simple branching and cleaner code structures compared to massive procedural scripts.
* **Human-in-the-Loop Checkpoints (Stateful Interrupts)**: Highlight how `interrupt()` pauses graph execution, serializing state to a DB, and how FastAPI endpoints resume the thread dynamically by injecting user-approved edits.
* **Graceful Fallbacks**: Describe the resilience built into the image generation agent — falling back to beautiful stock photos from Unsplash if Gemini credits run out, preventing full-pipeline crashes.
* **Real-world Deployment Constraints**: Discuss the transition from ephemeral hosting limitations (handling CORS, deploying on Railway, implementing TCP health checks) to centralized cloud databases (Supabase).


