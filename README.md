# 🤖 PostPilot — Autonomous AI LinkedIn Post Agent

> PostPilot is a fully automated multi-agent system that researches today's top AI news,
> writes a LinkedIn post in your voice, and publishes it after your one-tap Discord approval.
> Built with LangGraph, FastAPI, Groq, and LangSmith.

## 📸 Screenshots

### Review — Approve, Edit, or Skip Posts
![Review Tab](docs/screenshots/review-tab.png)

### Custom Topic Research
![Custom Topic](docs/screenshots/custom-topic.png)

### Pipeline Status & Manual Trigger
![Pipeline Tab](docs/screenshots/pipeline-tab.png)

### Settings — LLM Providers & LinkedIn Connection
![Settings Tab](docs/screenshots/settings-tab.png)

### History — Post Performance Tracking
![History Tab](docs/screenshots/history-tab.png)

### Metrics — IR & NLP Evaluation
![Metrics Tab](docs/screenshots/metrics-tab.png)

## ✨ What It Does

Every day at 9AM PostPilot:
1. **Researches** 50+ sources (ArXiv, Tavily, tech news) for the best AI story
2. **Filters** and ranks stories using IR metrics (Precision@K, NDCG, MRR)
3. **Writes** a 160-220 word LinkedIn post with quality scoring
4. **Downloads** a relevant photo from Pexels
5. **Sends** you a Discord notification with Approve / Edit / Skip buttons
6. **Posts** to LinkedIn via official REST API after your approval

## 🏗️ Architecture

```
                          Scheduler (9AM)
                                │
                                ▼
┌───────────────────────────────────────────────────────────┐
│                     LangGraph Pipeline                     │
│                                                             │
│   Research ──► Filter ──► Writer ──► Image ──► Review Node │
│    Agent        Agent      Agent      Agent                │
│   (Tavily +     (Groq +    (Groq +   (Pexels)               │
│    ArXiv)        IR eval)  NLP eval)                        │
└──────────────────────────────┬──────────────────────────────┘
                                │
                                ▼
                          Discord Bot
                    (Approve / Edit / Skip)
                                │
                                ▼
                       LinkedIn REST API
                          (/rest/posts)
```

## 🛠️ Tech Stack

| Component | Tool | Purpose |
|-----------|------|---------|
| Agent Orchestration | LangGraph | Multi-agent pipeline |
| LLM (Primary) | Groq LLaMA 3.3-70b | Fast, free tier |
| LLM (Fallback) | Gemini 2.0 Flash | When Groq hits limits |
| LLM (Backup) | OpenRouter | Final fallback |
| Research | Tavily API + ArXiv | Finding AI news |
| Images | Pexels API | Relevant photos |
| Backend API | FastAPI | REST endpoints |
| Database | Supabase (PostgreSQL) | Posts + metrics |
| Human Review | Discord Bot | Approve/Edit/Skip |
| LinkedIn Posting | LinkedIn REST API | Publishing posts |
| Observability | LangSmith | Distributed tracing |
| Evaluation | Custom IR Metrics | Precision@K, NDCG, MRR |
| Scheduling | APScheduler | Daily 9AM trigger |

## 📁 Project Structure

```
postpilot/
├── agents/
│   ├── research_agent.py      # Searches 50+ AI sources
│   ├── filter_agent.py        # Ranks stories with IR metrics
│   ├── writer_agent.py        # Writes posts with quality checks
│   ├── image_agent.py         # Downloads Pexels photos
│   └── publisher_agent.py     # Posts to LinkedIn
├── tools/
│   ├── gemini_client.py       # Multi-LLM client (Groq/Gemini/OpenRouter)
│   ├── linkedin_client.py     # LinkedIn REST API client
│   ├── discord_bot.py         # Discord bot with buttons
│   ├── discord_notifier.py    # Discord webhook notifications
│   ├── tavily_search.py       # Tavily search wrapper
│   ├── arxiv_search.py        # ArXiv RSS parser
│   ├── imagen_client.py       # Pexels image downloader
│   ├── observability.py       # Pipeline tracking + metrics
│   └── evaluation.py          # IR + NLP evaluation metrics
├── pipeline/
│   ├── graph.py                # LangGraph StateGraph
│   └── state.py                 # PostState TypedDict (shared state schema)
├── api/
│   ├── main.py                 # FastAPI application
│   ├── models.py                # Pydantic models
│   └── database.py              # Supabase connection
├── frontend/
│   ├── dashboard.html          # Self-contained review dashboard
│   └── serve.py                  # Local dev server
├── scheduler.py                 # Daily scheduler + entry point
├── requirements.txt
├── Procfile                      # Railway deployment
├── runtime.txt                   # Python version
└── .env                          # Your secrets (never commit)
```

## 🚀 Quick Start

### Prerequisites

- Python 3.11+
- A LinkedIn account with Developer App
- Discord server (for review notifications)

### 1. Clone and Install

```bash
git clone https://github.com/yourusername/postpilot.git
cd postpilot
python -m venv venv

# Windows
venv\Scripts\activate

# Mac/Linux
source venv/bin/activate

pip install -r requirements.txt
```

### 2. Get Your API Keys

| Service | Where to Get | Free Tier |
|---------|--------------|-----------|
| Groq | console.groq.com | 100K tokens/day |
| Tavily | tavily.com | 1,000 searches/month |
| Pexels | pexels.com/api | 200 requests/hour |
| Supabase | supabase.com | 500MB database |
| Discord Bot | discord.com/developers | Free |
| LinkedIn App | linkedin.com/developers | Free |
| LangSmith | smith.langchain.com | Free tier |

Optional LLM providers (fallbacks):

| Service | Where to Get | Notes |
|---------|--------------|-------|
| Gemini | aistudio.google.com | Free tier resets daily |
| OpenRouter | openrouter.ai | Access to many free models |
| OpenAI | platform.openai.com | Paid — GPT-4o |
| Anthropic | console.anthropic.com | Paid — Claude |

### 3. Configure Environment

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

```bash
# ── LLM Providers ──────────────────────────────────
# Primary — Groq (recommended, free, fast)
GROQ_API_KEY=gsk_your_key_here

# Fallback 1 — Gemini (free tier, resets daily)
GEMINI_API_KEY=AIza_your_key_here

# Fallback 2 — OpenRouter (access to many free models)
OPENROUTER_API_KEY=sk-or-your_key_here

# ── Research ────────────────────────────────────────
TAVILY_API_KEY=tvly-your_key_here

# ── Images ──────────────────────────────────────────
PEXELS_API_KEY=your_key_here

# ── Database ────────────────────────────────────────
SUPABASE_URL=https://xxxx.supabase.co
SUPABASE_KEY=eyJhbG...your_key_here

# ── Discord ─────────────────────────────────────────
DISCORD_BOT_TOKEN=your_bot_token_here
DISCORD_CHANNEL_ID=your_channel_id_here
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...

# ── LinkedIn ────────────────────────────────────────
LINKEDIN_ACCESS_TOKEN=AQX...your_token_here
LINKEDIN_PERSON_URN=urn:li:person:your_id_here
LINKEDIN_CLIENT_ID=your_client_id
LINKEDIN_CLIENT_SECRET=your_client_secret

# ── Observability ───────────────────────────────────
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=lsv2_pt_your_key_here
LANGCHAIN_PROJECT=PostPilot-Production
LANGCHAIN_ENDPOINT=https://api.smith.langchain.com

# ── App ─────────────────────────────────────────────
FASTAPI_URL=http://localhost:8000
DASHBOARD_URL=http://localhost:3000/dashboard.html
```

### 4. Set Up Supabase

Run this SQL in your Supabase SQL Editor:

```sql
create table if not exists posts (
  id text primary key,
  topic_title text,
  topic_summary text,
  post_text text,
  hashtags text,
  image_url text,
  image_local_path text,
  status text default 'pending',
  linkedin_post_id text,
  engagement_likes integer default 0,
  engagement_comments integer default 0,
  created_at text,
  posted_at text,
  error_message text
);

create table if not exists pipeline_runs (
  id uuid default gen_random_uuid() primary key,
  run_id text unique,
  trigger_type text,
  status text,
  started_at text,
  completed_at text,
  duration_seconds float,
  topic_selected text,
  topic_score numeric,
  post_quality_score numeric,
  llm_provider_used text,
  llm_fallback_count integer default 0,
  total_tokens_used integer default 0,
  research_sources_found integer default 0,
  image_downloaded boolean default false,
  error_message text,
  error_stage text,
  metadata jsonb
);

create table if not exists agent_metrics (
  id uuid default gen_random_uuid() primary key,
  run_id text,
  agent_name text,
  started_at text,
  completed_at text,
  duration_seconds float,
  status text,
  llm_provider text,
  llm_model text,
  tokens_used integer,
  retry_count integer default 0,
  output_quality_score integer,
  error_message text,
  metadata jsonb
);

create table if not exists llm_metrics (
  id uuid default gen_random_uuid() primary key,
  timestamp text,
  provider text,
  model text,
  success boolean,
  latency_ms integer,
  tokens_used integer,
  error_code text,
  error_message text,
  run_id text
);
```

> 💡 For a public/self-hosted deployment, also consider enabling Row Level Security (RLS) on these tables — see Supabase's Security Advisor recommendations after setup.

### 5. Set Up Discord Bot

1. Go to discord.com/developers/applications
2. New Application → "PostPilot Bot"
3. Bot tab → Reset Token → copy token
4. Enable "Message Content Intent"
5. OAuth2 → URL Generator:
   - Scopes: `bot` + `applications.commands`
   - Permissions: Send Messages, Attach Files, Embed Links
6. Copy URL → invite bot to your server
7. Right click your `#post-reviews` channel → Copy Channel ID

### 6. Set Up LinkedIn

1. Go to linkedin.com/developers → New App
2. Products tab → Request "Share on LinkedIn"
3. Auth tab → Add redirect URL: `http://localhost:8000/callback`
4. Start FastAPI: `uvicorn api.main:app --reload --port 8000`
5. Open: `http://localhost:8000/linkedin/login`
6. Authorize → copy token to `.env`

### 7. Run PostPilot

PostPilot needs **two terminals** to run. The Discord bot starts automatically inside the FastAPI backend.

```bash
# Terminal 1 — FastAPI backend + Discord bot (starts automatically)
uvicorn api.main:app --reload --port 8000

# Terminal 2 — Dashboard frontend
python frontend/serve.py
```

Open **http://localhost:3000/dashboard.html** in your browser.

From the dashboard you can:
- **Pipeline tab** — click "Run Pipeline Now" to trigger a run
- **Custom tab** — write a post with your own topic/content
- **Review tab** — approve, edit, or skip pending posts
- **History tab** — view all past posts and their status
- **Metrics tab** — monitor pipeline performance, agent evaluation scores (IR metrics, NLP metrics), and LLM usage
- **Settings tab** — configure posting preferences

#### Optional: Scheduled Daily Posts

If you want PostPilot to run automatically every day at 9:00 AM, open a third terminal:

```bash
python scheduler.py
```

Or run the pipeline once from the command line for testing:

```bash
python scheduler.py --test
```

## 🔄 Switching LLM Providers

PostPilot uses a multi-provider fallback system. Providers are tried in order:

```
Groq (primary) → Gemini (fallback 1) → OpenRouter (fallback 2)
```

### Using Only Groq (Default)

```bash
GROQ_API_KEY=gsk_your_key_here
# Leave GEMINI_API_KEY and OPENROUTER_API_KEY empty
```

### Using Only Gemini

```bash
GEMINI_API_KEY=AIza_your_key_here
# Leave GROQ_API_KEY empty
# In tools/gemini_client.py, Gemini becomes primary automatically
# when GROQ_API_KEY is not set
```

### Using Only OpenAI (GPT-4o)

Add to `.env`:

```bash
OPENAI_API_KEY=sk-your_key_here
```

Then add to `tools/gemini_client.py` in `__init__`:

```python
# After existing provider setup, add:
if os.getenv("OPENAI_API_KEY") and not self.provider:
    from openai import OpenAI
    self.openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    self.provider = "openai"
    print("[INFO] LLMClient: Using OpenAI GPT-4o")
```

And add an `_openai_generate` method:

```python
async def _openai_generate(self, system_prompt: str, user_prompt: str) -> str:
    loop = asyncio.get_event_loop()
    def sync_call():
        response = self.openai_client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.7,
            max_tokens=4096
        )
        return response.choices[0].message.content
    return await loop.run_in_executor(None, sync_call)
```

### Using Only Anthropic (Claude)

Add to `.env`:

```bash
ANTHROPIC_API_KEY=sk-ant-your_key_here
```

Then add to `tools/gemini_client.py`:

```python
if os.getenv("ANTHROPIC_API_KEY") and not self.provider:
    import anthropic
    self.anthropic_client = anthropic.Anthropic(
        api_key=os.getenv("ANTHROPIC_API_KEY")
    )
    self.provider = "anthropic"
    print("[INFO] LLMClient: Using Anthropic Claude")
```

And add an `_anthropic_generate` method:

```python
async def _anthropic_generate(self, system_prompt: str, user_prompt: str) -> str:
    loop = asyncio.get_event_loop()
    def sync_call():
        response = self.anthropic_client.messages.create(
            model="claude-3-5-sonnet-20241022",
            max_tokens=4096,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}]
        )
        return response.content[0].text
    return await loop.run_in_executor(None, sync_call)
```

### Using OpenRouter (Access to 50+ Free Models)

```bash
OPENROUTER_API_KEY=sk-or-your_key_here
```

Change the model in `_openrouter_generate`:

```python
# Free models you can use:
"meta-llama/llama-3.3-70b-instruct:free"    # Default
"google/gemini-2.0-flash-exp:free"          # Gemini via OpenRouter
"microsoft/phi-4-reasoning:free"            # Microsoft Phi-4
"qwen/qwen3-235b-a22b:free"                 # Qwen 235B
"deepseek/deepseek-r1:free"                 # DeepSeek R1
```

## 📊 Evaluation Metrics

PostPilot includes a custom evaluation framework:

### Filter Agent — Information Retrieval Metrics

| Metric | What it measures | Target |
|--------|------------------|--------|
| Precision@K | Fraction of top-K results that are relevant | > 0.80 |
| NDCG@K | Quality of ranking — better stories ranked higher | > 0.85 |
| MRR | How early the best story appears in ranking | > 0.90 |
| Recall@K | Coverage of all relevant stories in top-K | > 0.70 |

### Writer Agent — NLP Metrics

| Metric | What it measures | Target |
|--------|------------------|--------|
| Flesch-Kincaid | Reading ease (60-70 ideal for LinkedIn) | 55-75 |
| Lexical Diversity | Vocabulary richness (TTR) | > 0.65 |
| Factual Density | Specific numbers and tech terms | > 60/100 |
| Structure Score | Has hook, arrows, question, hashtags | > 85/100 |

## 🚢 Deployment

### Railway (Recommended — Free)

```bash
# 1. Push to GitHub
git add .
git commit -m "PostPilot v1"
git push origin main

# 2. Go to railway.app
# → New Project → Deploy from GitHub
# → Add all environment variables from .env
# → Deploy
```

### AWS + Docker

```bash
# Build Docker image
docker build -t postpilot .

# Run locally
docker-compose up

# Deploy to EC2
# See docs/aws-deployment.md for full guide
```

> ⚠️ **Before deploying publicly:** PostPilot ships with no authentication and permissive CORS by default (`allow_origins=["*"]` in `api/main.py`). This is fine for local/personal use, but if you deploy it to a public URL, anyone who finds that URL can trigger pipeline runs, read/write your Settings (including API keys), and approve/skip posts. Add an API key check or IP allowlist before deploying somewhere public-facing.

## 🔍 Observability

- **LangSmith**: Full distributed tracing at smith.langchain.com
- **Supabase**: Pipeline runs, agent metrics, LLM call history
- **Dashboard**: http://localhost:3000/dashboard.html

## 🔧 Customizing PostPilot

PostPilot is designed to be forked and adapted. Here's how to modify each part of the system.

### Changing the LLM Provider or Model

Edit `tools/gemini_client.py`. The multi-provider fallback chain is defined in `__init__`:

```python
# Change the primary model:
self.groq_model = "llama-3.3-70b-versatile"  # ← change this

# Change fallback order by reordering the provider checks
# Or add OpenAI/Anthropic — see "Switching LLM Providers" section above
```

### Changing the Post Style or Tone

Edit `agents/writer_agent.py`. The system prompt that defines how posts are written is in the `generate()` method — look for the `system_prompt` variable and modify the tone, format, word count, emoji usage, hashtag rules, etc.

### Changing Research Sources

Edit `agents/research_agent.py` to add or remove news sources. The Tavily search query and ArXiv categories are configured there.

### Changing the Posting Schedule

Edit `scheduler.py` — the APScheduler cron trigger is near the top:

```python
# Default: 9:00 AM daily
scheduler.add_job(run_pipeline, CronTrigger(hour=9, minute=0))

# Example: twice daily at 9AM and 6PM
scheduler.add_job(run_pipeline, CronTrigger(hour='9,18', minute=0))
```

### Changing the Dashboard UI

The entire frontend is a single self-contained file: `frontend/dashboard.html`. It uses vanilla HTML, CSS, and JavaScript with no build step. Edit it directly — changes appear on browser refresh.

### Changing the Database Schema

The Supabase tables are defined in the README's "Set Up Supabase" section. To add columns:
1. Run the `ALTER TABLE` SQL in your Supabase SQL Editor
2. Update `api/database.py` to read/write the new columns
3. Update `api/models.py` if the column is exposed via the API

### Changing the Discord Bot Behavior

Edit `tools/discord_bot.py` for button behavior (approve/edit/skip logic) and `tools/discord_notifier.py` for notification formatting and webhook messages.

### Adding a New Agent to the Pipeline

1. Create a new file in `agents/` (e.g., `agents/my_agent.py`)
2. Add any new state keys your agent reads or writes to the `PostState` TypedDict in `pipeline/state.py` — **keys not declared here will be silently dropped by LangGraph between nodes**
3. Add a new node function in `pipeline/graph.py`
4. Wire it into the `StateGraph` by adding an edge from the preceding node to your new node

### Disabling Features

- **No LinkedIn posting**: Leave `LINKEDIN_ACCESS_TOKEN` empty — posts will be generated and reviewed but not published
- **No Discord notifications**: Leave `DISCORD_BOT_TOKEN` empty — use the dashboard Review tab instead
- **No LangSmith tracing**: Set `LANGCHAIN_TRACING_V2=false` or remove the key
- **No images**: Leave `PEXELS_API_KEY` empty — posts will be text-only

## 🤝 Contributing

Pull requests welcome. For major changes, open an issue first.

## 📄 License

MIT License — see [LICENSE](LICENSE) file

## 👤 Built By

**Sai Jawalkar** — AI Engineer building LangGraph agents and multi-agent systems

- LinkedIn: [linkedin.com/in/sai-jawalkar-974901321](https://linkedin.com/in/sai-jawalkar-974901321)
- GitHub: github.com/SaiJ45


