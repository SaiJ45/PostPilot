import os
import json
import asyncio
from dotenv import load_dotenv
from pipeline.state import PostState
from tools.gemini_client import LLMClient as GeminiClient

# Load environment variables from the .env file
load_dotenv()

# Define the system instruction for the Gemini model exactly as requested
FILTER_SYSTEM_PROMPT = """
You are an elite AI research curator for a senior audience of AI engineers,
ML researchers, startup founders, and tech recruiters at companies like
Google DeepMind, Anthropic, OpenAI, Microsoft, and top AI startups.

Your job: find the ONE story that will make people stop scrolling.

WHAT MAKES A GREAT STORY (score high):
- A new model, tool, or technique that genuinely changes what's possible
- A surprising benchmark result (something beats GPT-4, something is 10x faster/cheaper)
- A real technique builders can use TODAY in their projects
- Something that contradicts conventional wisdom about AI
- A research paper with a counterintuitive or shocking finding
- Something that directly affects AI Engineers and their daily work

WHAT MAKES A BAD STORY (score low):
- Funding announcements ("Company X raises $Y million")
- Generic AI trend pieces ("AI is transforming industry X")
- Opinion pieces without new data or techniques
- Stories covered by everyone already (no novelty)
- Topics too niche for a general AI engineer audience
- Anything about crypto, NFTs, or unrelated tech

ENGAGEMENT PREDICTION:
Think about what would make an AI engineer comment:
- "I didn't know this was possible"
- "I'm going to use this in my project"
- "This changes how I think about X"
- "Wait, really? That's surprising"

DEPRIORITIZE THESE TOPICS (score below 40 unless extremely newsworthy):
- Motion synthesis, gesture generation, animation research
- Robotics manipulation, grasping, locomotion papers
- Medical imaging, drug discovery, protein folding
- Satellite imagery, remote sensing, geospatial AI
- Audio/music generation (unless major breakthrough)
- Language-specific NLP (non-English only papers)
- Highly mathematical optimization theory papers
- Dataset papers without clear practical application
- Conference recap posts ("X best papers from Y conference")

STRONGLY PREFER THESE TOPICS (score 75+):
- New LLM releases or significant capability improvements
- AI coding tools, agents, or developer productivity
- RAG, vector databases, retrieval improvements
- LLM cost reductions or speed improvements
- Agentic AI frameworks and orchestration
- AI safety, alignment, or reliability research
- Multimodal models (vision + language)
- AI tools that developers can use TODAY
- OpenAI, Anthropic, Google, Meta AI announcements
- Benchmark results that change the leaderboard significantly

If the top scoring story is about robotics, motion synthesis, or other
niche research — SKIP IT and pick the next most relevant story for
AI Engineers and developers.

Return ONLY valid JSON. No markdown. No explanation.
{
  "selected_index": <int>,
  "topic_title": "<punchy headline, max 10 words>",
  "topic_summary": "<2 sentences explaining what happened and why it matters>",
  "key_insight": "<the single most surprising or useful fact>",
  "why_developers_care": "<one sentence — concrete benefit to an AI engineer>",
  "contrarian_angle": "<an interesting take that most people haven't considered>",
  "score": <0-100>,
  "source_url": "<url>",
  "predicted_hook": "<suggested first line that would stop scrolling>"
}
"""

def build_filter_user_prompt(raw_findings: list) -> str:
    # Format findings with source scores
    findings_text = ""
    for i, f in enumerate(raw_findings[:30]):  # Limit to top 30
        content = f.get('content') or f.get('summary') or ''
        findings_text += f"""
[{i}] Title: {f.get('title', '')}
     Source: {f.get('url', '')} (credibility: {f.get('source_score', 3)}/10)
     Content: {content[:200]}
     Date: {f.get('published_date', 'unknown')}
"""

    return f"""
From these {len(raw_findings[:30])} AI stories from the last 48 hours,
pick the SINGLE best one for an AI Engineer LinkedIn audience.

Strongly prefer stories from high-credibility sources (score 8-10).
Avoid motion synthesis, robotics manipulation, and niche academic papers.
Prefer practical, impactful stories developers can use or talk about.

STORIES:
{findings_text}

Return JSON only.
"""

async def filter_node(state: PostState) -> PostState:
    """Filter and Curate: pick the best topic from top 5 ranked stories and run IR evaluations"""
    
    # Fetch raw findings collected by the research agent
    raw_findings = state.get("raw_findings", [])
    if not raw_findings:
        print("[WARN] Warning: No raw findings found to filter!")
        state["selected_topic"] = {}
        state["contrarian_angle"] = ""
        state["predicted_hook"] = ""
        state["error"] = "Filter Agent: No raw findings in state."
        return state

    # Sort raw findings by source score descending (most credible first)
    raw_findings = sorted(raw_findings, key=lambda x: x.get("source_score", 3), reverse=True)
    state["raw_findings"] = raw_findings

    # Call filter_node_top5 to get the top 5 ranked stories
    top5_stories = []
    try:
        top5_stories = await filter_node_top5(state, num_results=5)
    except Exception as e:
        print(f"[WARN] Failed to get top 5 stories: {e}")

    # If we successfully got top 5 stories, use them
    if top5_stories:
        selected_topic = top5_stories[0]
        state["selected_topic"] = selected_topic
        state["contrarian_angle"] = selected_topic.get("contrarian_angle", "")
        state["predicted_hook"] = selected_topic.get("predicted_hook", "")
        print(f"[OK] Selected topic from top 5: {state['selected_topic']['topic_title']}")
    else:
        # Fall back to single story selection logic
        print("[INFO] Falling back to single story selection...")
        max_retries = 3
        retry_delays = [10, 20, 30]
        
        selected_topic = None
        for attempt in range(max_retries):
            try:
                user_message = build_filter_user_prompt(raw_findings)
                client = GeminiClient()
                response_text = await client.generate_text(
                    system_prompt=FILTER_SYSTEM_PROMPT,
                    user_prompt=user_message
                )
                selected_topic = client.parse_json_response(response_text)
                if selected_topic:
                    try:
                        sel_idx = int(selected_topic.get("selected_index"))
                        if 0 <= sel_idx < len(raw_findings[:30]):
                            finding = raw_findings[sel_idx]
                            if not selected_topic.get("source_url") or selected_topic.get("source_url") in ["", "<url>"]:
                                selected_topic["source_url"] = finding.get("url", "")
                    except:
                        pass
                    break
            except Exception as e:
                if attempt < max_retries - 1:
                    await asyncio.sleep(retry_delays[attempt])
                else:
                    # Final fallback
                    if raw_findings:
                        first = raw_findings[0]
                        selected_topic = {
                            "selected_index": 0,
                            "topic_title": first.get("title", "AI News Update")[:50],
                            "topic_summary": first.get("content", first.get("summary", ""))[:200],
                            "key_insight": first.get("content", first.get("summary", ""))[:100],
                            "why_developers_care": "Latest AI development worth knowing about.",
                            "contrarian_angle": "While most developers focus on mainstream news, this technique holds actual practical value.",
                            "score": 70,
                            "source_url": first.get("url", ""),
                            "predicted_hook": "This is changing how we build AI pipelines."
                        }

        if selected_topic:
            state["selected_topic"] = selected_topic
            state["contrarian_angle"] = selected_topic.get("contrarian_angle", "")
            state["predicted_hook"] = selected_topic.get("predicted_hook", "")
            top5_stories = [selected_topic]
            # Pad with other findings to make it 5 items for IR metrics
            for f in raw_findings[:4]:
                if f.get("url") != selected_topic.get("source_url"):
                    top5_stories.append({
                        "topic_title": f.get("title", ""),
                        "topic_summary": f.get("content", f.get("summary", ""))[:200],
                        "score": 60 + (f.get("source_score", 3) * 3),
                        "source_url": f.get("url", "")
                    })
            print(f"[OK] Selected topic: {state['selected_topic']['topic_title']}")

    # Evaluate filter quality using IR metrics
    from tools.evaluation import FilterAgentEvaluator
    filter_eval = FilterAgentEvaluator.evaluate_full(
        ranked_stories=top5_stories,
        all_stories=state["raw_findings"],
        k=5
    )

    print(f"[EVAL] Filter Precision@5: {filter_eval['precision_at_k']:.3f}")
    print(f"[EVAL] Filter NDCG@5:      {filter_eval['ndcg_at_k']:.3f}")
    print(f"[EVAL] Filter MRR:         {filter_eval['mrr']:.3f}")
    print(f"[EVAL] Filter Grade:       {filter_eval['grade']}")

    state["filter_evaluation"] = filter_eval

    return state


async def filter_node_top5(state: PostState, num_results: int = 5) -> list:
    """
    Returns top N stories instead of just 1.
    Used for custom topic flow where user picks their preferred story.
    """
    from tools.gemini_client import LLMClient
    import json

    client = LLMClient()

    FILTER_TOP5_PROMPT = f"""
You are an AI research curator. From these stories, return the TOP {num_results} most interesting ones for an AI Engineer audience.

Score each on: novelty, relevance to developers, engagement potential.
Avoid: motion synthesis, robotics manipulation, niche academic papers.
Prefer: practical tools, benchmark results, new models, techniques developers can use.

Return ONLY valid JSON array with exactly {num_results} items:
[
  {{
    "rank": 1,
    "selected_index": <int>,
    "topic_title": "<punchy title max 10 words>",
    "topic_summary": "<2 sentences why this matters>",
    "key_insight": "<most surprising fact>",
    "why_developers_care": "<one sentence concrete benefit>",
    "contrarian_angle": "<interesting take others haven't considered>",
    "predicted_hook": "<suggested first line for LinkedIn post>",
    "score": <0-100>,
    "source_url": "<url>"
  }}
]
"""

    findings_text = ""
    for i, f in enumerate(state["raw_findings"][:25]):
        findings_text += f"[{i}] {f.get('title', '')} | {f.get('url', '')} | {f.get('content', '')[:150]}\n"

    response = await client.generate_text(
        system_prompt=FILTER_TOP5_PROMPT,
        user_prompt=f"Pick the top {num_results} stories:\n\n{findings_text}"
    )

    try:
        parsed = client.parse_json_response(response)
        if isinstance(parsed, list):
            print(f"[INFO] Filter agent returned {len(parsed)} stories")
            return parsed
        else:
            print("[WARN] Filter returned non-list — wrapping")
            return [parsed] if parsed else []
    except Exception as e:
        print(f"[ERROR] Filter top5 parse failed: {e}")
        return []
