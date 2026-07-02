import asyncio
import datetime
from email.utils import parsedate_to_datetime
from pipeline.state import PostState
from tools.tavily_search import search_ai_news

SEARCH_QUERIES = [
    # Cutting edge models and releases
    "new AI model released today 2026",
    "LLM benchmark breakthrough this week",
    "AI agent framework new release 2026",

    # Practical builder content
    "LangGraph LangChain new feature 2026",
    "RAG pipeline improvement technique 2026",
    "AI engineering best practice 2026",

    # Hot topics that get engagement
    "OpenAI Anthropic Google AI announcement today",
    "AI replaces job automates workflow 2026",
    "multimodal AI vision language model 2026",

    # Research that developers care about
    "AI coding agent autonomous programming 2026",
    "LLM reasoning inference speed improvement",
    "AI safety alignment new research 2026"
]

TRUSTED_SOURCES = {
    "arxiv.org": 10,
    "openai.com": 10,
    "anthropic.com": 10,
    "huggingface.co": 9,
    "github.com": 8,
    "deepmind.google": 10,
    "techcrunch.com": 7,
    "venturebeat.com": 7,
    "towardsdatascience.com": 6,
    "theverge.com": 6
}

def get_source_score(url: str) -> int:
    for domain, score in TRUSTED_SOURCES.items():
        if domain in url:
            return score
    return 3  # unknown source gets low score

def is_recent(published_date_str: str) -> bool:
    """Check if the publication date is within the last 48 hours."""
    if not published_date_str:
        return True
    try:
        # Standard ISO format parsing
        dt_str = published_date_str.replace("Z", "+00:00")
        dt = datetime.datetime.fromisoformat(dt_str)
    except Exception:
        try:
            # Try parsedate_to_datetime for email format dates (RFC 2822)
            dt = parsedate_to_datetime(published_date_str)
        except Exception:
            try:
                # Try simple format: YYYY-MM-DD
                dt = datetime.datetime.strptime(published_date_str[:10], "%Y-%m-%d")
            except Exception:
                # If we cannot parse it, keep it (Tavily already filters by day)
                return True
                
    now = datetime.datetime.now(datetime.timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
        
    diff = now - dt
    # Keep if it is within 48 hours (allows timezone slack as well)
    return diff.total_seconds() <= 48 * 3600

async def research_node(state: PostState) -> PostState:
    """
    A LangGraph node function that gathers today's top AI news and papers.
    It calls the Tavily news search for multiple targeted queries in parallel,
    consolidates all findings, filters by age, assigns source credibility score,
    deduplicates by URL, and updates the state.
    """
    print("[INFO] Research Agent: Starting searches...")

    # Run ALL queries in parallel using asyncio.gather and asyncio.to_thread
    tasks = [asyncio.to_thread(search_ai_news, query) for query in SEARCH_QUERIES]
    
    # Gather all results concurrently
    results = await asyncio.gather(*tasks)

    # Consolidate results from all queries into a single list
    combined_findings = []
    for search_results in results:
        if search_results:
            combined_findings.extend(search_results)

    # Deduplicate findings by URL and filter out results older than 48 hours
    unique_findings = []
    seen_urls = set()
    
    for finding in combined_findings:
        url = finding.get("url")
        if url and url not in seen_urls:
            seen_urls.add(url)
            
            # Filter by age
            published_date = finding.get("published_date", "")
            if is_recent(published_date):
                # Calculate and add source credibility score
                finding["source_score"] = get_source_score(url)
                unique_findings.append(finding)

    # Store the unique findings back into the LangGraph state dict
    state["raw_findings"] = unique_findings

    print(f"[OK] Found {len(unique_findings)} unique, recent sources after filtering and scoring")

    # Evaluate research agent coverage & source quality
    from tools.evaluation import ResearchAgentEvaluator
    research_eval = ResearchAgentEvaluator.evaluate_full(state["raw_findings"])
    print(f"[EVAL] Research sources:   {research_eval['total_sources']}")
    print(f"[EVAL] Trusted sources:    {research_eval['trusted_sources']}")
    print(f"[EVAL] Source quality:     {research_eval['avg_source_quality']:.1f}/10")
    print(f"[EVAL] Coverage grade:     {research_eval['coverage_grade']}")

    state["research_evaluation"] = research_eval

    return state

async def research_node_custom(state: PostState, custom_topic: str) -> PostState:
    """
    Research agent for custom user-provided topic.
    Builds targeted search queries around the user's topic.
    """
    print(f"[INFO] Research Agent: Searching for '{custom_topic}'...")

    # Build targeted queries from the user's topic
    queries = [
        f"{custom_topic} AI research 2026",
        f"{custom_topic} new development breakthrough",
        f"{custom_topic} latest news today",
        f"{custom_topic} machine learning paper",
        f"best {custom_topic} technique 2026"
    ]

    from tools.tavily_search import search_ai_news
    import asyncio

    # Run all queries in parallel using to_thread since search_ai_news is synchronous
    tasks = [asyncio.to_thread(search_ai_news, query) for query in queries]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    # Combine and deduplicate
    seen_urls = set()
    all_findings = []

    for result in results:
        if isinstance(result, Exception) or not result:
            continue
        for item in result:
            url = item.get('url', '')
            if url and url not in seen_urls:
                seen_urls.add(url)
                # Calculate and add source credibility score
                item["source_score"] = get_source_score(url)
                all_findings.append(item)

    print(f"[INFO] Found {len(all_findings)} sources for topic: '{custom_topic}'")
    state["raw_findings"] = all_findings

    # Evaluate research agent coverage & source quality
    from tools.evaluation import ResearchAgentEvaluator
    research_eval = ResearchAgentEvaluator.evaluate_full(state["raw_findings"])
    state["research_evaluation"] = research_eval

    return state
