import os
import urllib.parse
from dotenv import load_dotenv
from tavily import TavilyClient

# Load environment variables from .env file
load_dotenv()

def search_ai_news(query: str) -> list[dict]:
    """
    Searches for the latest AI news using the Tavily API.
    
    Args:
        query (str): The search query string.
        
    Returns:
        list[dict]: A list of search result dictionaries containing:
                    - 'title': Title of the news page
                    - 'url': Link to the original source
                    - 'content': A snippet/summary of the page content
                    - 'published_date': Date published (if available, else empty string)
                    - 'source': Source domain name derived from the URL
    """
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key or api_key == "your_key_here":
        print("[WARN] Warning: TAVILY_API_KEY is not configured in .env file!")
        return []

    try:
        # Initialize the TavilyClient with the API key
        client = TavilyClient(api_key=api_key)
        
        # Execute search with 'advanced' depth and filter to the last 24 hours ('day')
        response = client.search(
            query=query,
            search_depth="advanced",
            time_range="day"
        )
        
        # Format the results to match the required keys
        formatted_results = []
        raw_results = response.get("results", [])
        
        for result in raw_results:
            url = result.get("url", "")
            
            # Extract source domain name from the URL as a clean fallback for source
            source = ""
            if url:
                try:
                    parsed_url = urllib.parse.urlparse(url)
                    source = parsed_url.netloc
                except Exception:
                    source = url
            
            formatted_results.append({
                "title": result.get("title", ""),
                "url": url,
                "content": result.get("content", ""),
                "published_date": result.get("published_date", ""),
                "source": source
            })
            
        return formatted_results

    except Exception as e:
        print(f"[ERROR] Error during Tavily search for '{query}': {e}")
        return []
