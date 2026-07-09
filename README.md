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

Optional LLM Providers (fallbacks):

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

### 5. Set Up Discord Bot

1. Go to discord.com/developers/applications
2. New Application → "PostPilot Bot"
3. Bot tab → Reset Token → copy token
4. Enable "Message Content Intent"
5. OAuth2 → URL Generator:
   Scopes: bot + applications.commands
   Permissions: Send Messages, Attach Files, Embed Links
6. Copy URL → invite bot to your server
7. Right click your #post-reviews channel → Copy Channel ID

### 6. Set Up LinkedIn

1. Go to linkedin.com/developers → New App
2. Products tab → Request "Share on LinkedIn"
3. Auth tab → Add redirect URL: http://localhost:8000/callback
4. Start FastAPI: uvicorn api.main:app --reload --port 8000
5. Open: http://localhost:8000/linkedin/login
6. Authorize → copy token to .env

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
- **Metrics tab** — monitor pipeline performance and LLM usage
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
Groq (primary) → Gemini (fallback 1) → OpenRouter (fallback 2)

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

And add `_openai_generate` method:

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

And add `_anthropic_generate` method:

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
"meta-llama/llama-3.3-70b-instruct:free"  # Default
"google/gemini-2.0-flash-exp:free"         # Gemini via OpenRouter
"microsoft/phi-4-reasoning:free"            # Microsoft Phi-4
"qwen/qwen3-235b-a22b:free"               # Qwen 235B
"deepseek/deepseek-r1:free"               # DeepSeek R1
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

### AWS + Docker (How This Was Actually Deployed)

PostPilot was deployed to a single AWS EC2 instance running Docker Compose. Below is the actual architecture used, the reasoning behind it, and the two Dockerfile changes required to get a clean build.

#### Architecture

```
Internet
   │
   ▼
Internet Gateway
   │
   ▼
Public Subnet (10.0.0.0/24) ── single AZ
   │
   ▼
EC2 instance (t3.small, Elastic IP attached)
   │
   ├── Docker container: api        (FastAPI, port 8000)
   ├── Docker container: scheduler  (APScheduler daily job)
   └── Docker container: dashboard  (static frontend, port 3000)
   │
   ▼
Supabase (managed Postgres, external to AWS)
```

#### Why a single public subnet, and no private subnet for a database

Normally a production VPC separates a **public subnet** (internet-facing app servers) from a **private subnet** (database, with no direct internet route), so the database is never exposed publicly. That pattern needs a NAT Gateway so the private subnet can still reach the internet for updates/API calls, which adds real cost (~$32/month) and complexity.

PostPilot doesn't need that here because **the database isn't self-hosted on AWS at all** — it uses **Supabase**, a managed Postgres service reached over the internet via its REST API, secured with a key rather than network isolation. There's no RDS instance, no private subnet, and therefore no NAT Gateway to pay for. A single public subnet is enough to host the one EC2 instance running all three containers.

If this were re-architected to self-host Postgres on AWS (e.g. via RDS) instead of Supabase, the private-subnet + NAT Gateway pattern would become necessary, since the database should never be directly internet-facing.

#### Why no load balancer

A load balancer (AWS ALB/ELB) distributes traffic across **multiple** instances/containers and handles health-based failover. This deployment intentionally runs a **single EC2 instance** with a **single copy** of each container — there's nothing to balance traffic across, so an ALB would add cost and complexity with no benefit at this scale. The Elastic IP alone gives it a stable, permanent address.

**How to add a load balancer later, if this needs to scale:**
1. Launch 2+ EC2 instances (or move to ECS/Fargate so Docker containers run without managing EC2 directly) across **multiple Availability Zones** — this requires adding a second subnet in a different AZ, since ALBs require at least two AZs.
2. Create a **Target Group** pointing at the `api` container's port 8000 on each instance, with a health check on `/api/health`.
3. Create an **Application Load Balancer**, spanning both public subnets, forwarding traffic to the target group.
4. Point your domain's DNS at the ALB instead of the Elastic IP directly.
5. Optionally add an **Auto Scaling Group** so instance count scales with load automatically instead of being fixed.
6. The `dashboard` container's hardcoded `CONFIG.API_URL` would need to point at the ALB's DNS name (or a domain), not a single instance's IP, since requests may land on any instance behind the balancer.

#### Dockerfile changes made during deployment

The original `Dockerfile` caused two build failures on EC2 that required fixes:

**1. Added `curl`, required by the Compose healthcheck**

`docker-compose.yml` runs `curl -f http://localhost:8000/api/health` as the `api` service's healthcheck, but the base `Dockerfile` never installed `curl` — so the healthcheck always failed, which blocked `scheduler` from starting (it depends on `api` being marked healthy).

```dockerfile
# Before
RUN apt-get update && apt-get install -y gcc && rm -rf /var/lib/apt/lists/*

# After
RUN apt-get update && apt-get install -y gcc curl && rm -rf /var/lib/apt/lists/*
```

**2. Forced CPU-only PyTorch, to avoid running out of disk space**

`bert-score` (used for NLP evaluation metrics) pulls in PyTorch as a dependency. By default, pip installs the full CUDA/cuDNN-enabled build of PyTorch (~5GB), even though this EC2 instance has no GPU and never uses CUDA. Building all three services (`api`, `scheduler`, `dashboard`) from the same image multiplied that cost and exhausted the EBS volume mid-build (`no space left on device`).

```dockerfile
# Added, immediately before installing requirements.txt
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir -r requirements.txt
```

Installing the CPU-only wheel first means pip sees `torch` already satisfied when `bert-score` requests it later, so it skips the CUDA build entirely — dropping the per-image size from several GB down to a few hundred MB.

#### EC2 setup summary

- **VPC**: custom VPC, one public subnet, one Internet Gateway, no NAT Gateway
- **Security Group**: inbound 22 (SSH, restricted to admin IP), 8000 (API), 3000 (dashboard), 80/443 (reserved for future HTTPS)
- **Instance**: `t3.micro`, Ubuntu 24.04 LTS, EBS volume resized up from the default 20GB after the disk-space build failure documented below
- **Elastic IP**: attached so the public address survives instance reboots
- **Deployment**: `docker compose up -d --build`, all three services managed by Compose with `restart: unless-stopped`

#### 📸 Deployment Proof

| | |
|---|---|
| ![EC2 instance running](docs/screenshots/deployment/ec2-instance-summary.png) | **EC2 instance running** — `postpilot-server` in `Running` state, Elastic IP `100.60.111.36` attached, showing its VPC and public subnet ID. |
| ![VPC resource map](docs/screenshots/deployment/vpc-resource-map.png) | **VPC resource map** — `postpilot-vpc` with one public subnet, two route tables, and an attached Internet Gateway. |
| ![Route table internet route](docs/screenshots/deployment/route-table-routes.png) | **Route table** — the public subnet's route table with an active `0.0.0.0/0 → igw` route, confirming internet access. |
| ![Docker Compose build](docs/screenshots/deployment/docker-compose-build.png) | **Docker Compose build** — all three services (`api`, `scheduler`, `dashboard`) building and exporting successfully on the EC2 instance. |
| ![API health check](docs/screenshots/deployment/api-health-check.png) | **API health check** — `GET /api/health` returning `{"status": "ok", "version": "1.0.0"}` from the public IP over port 8000. |
| ![Dashboard with generated post](docs/screenshots/deployment/dashboard-generated-post.png) | **Dashboard, end-to-end** — the pipeline's actual output: a research-backed LinkedIn post drafted, scored, and ready for Approve/Edit/Skip, served from the public dashboard on port 3000. |

#### Making code changes and redeploying

Once deployed, updating the running app after a code change follows this loop:

**On your local machine** — commit and push the change:
```bash
git add .
git commit -m "Describe what changed"
git push origin main
```

**On the EC2 instance** — pull the change and rebuild:
```bash
ssh -i "path/to/your-key.pem" ubuntu@<ELASTIC_IP>
cd ~/PostPilot
git pull origin main
docker compose up -d --build
```

`docker compose up -d --build` rebuilds only the images whose underlying files changed (Docker layer caching skips unchanged steps), then recreates and restarts just those containers — the others keep running unaffected.

If you only changed `frontend/dashboard.html` (no Python dependency changes), you can rebuild just that one service faster:
```bash
docker compose up -d --build dashboard
```

If a change doesn't seem to take effect after rebuilding, it's usually the browser serving a cached copy of `dashboard.html` — hard refresh (`Ctrl+Shift+R`) or open in a private/incognito window to confirm.

## 🔍 Observability

* **LangSmith**: Full distributed tracing at smith.langchain.com
* **Supabase**: Pipeline runs, agent metrics, LLM call history
* **Dashboard**: http://localhost:3000/dashboard.html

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

Edit `agents/writer_agent.py`. The system prompt that defines how posts are written is in the `generate()` method:

```python
# Look for the system_prompt variable — modify the tone, format,
# word count, emoji usage, hashtag rules, etc.
```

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
2. Add a new node function in `pipeline/graph.py`
3. Wire it into the `StateGraph` by adding an edge from the preceding node to your new node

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

Sai Jawalkar — AI Engineer building LangGraph agents and multi-agent systems

* LinkedIn: [linkedin.com/in/sai-jawalkar-974901321](https://linkedin.com/in/sai-jawalkar-974901321)
* GitHub: github.com/yourusername

---

PostPilot posts daily about AI. This README was written by a human.
