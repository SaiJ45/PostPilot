import datetime
import arxiv

def search_arxiv(topic: str) -> list[dict]:
    """
    Searches for academic papers on arXiv for a given topic/query.
    Filters the results to include only papers submitted in the last 7 days.
    
    Args:
        topic (str): The search topic/keyword (e.g. "large language models").
        
    Returns:
        list[dict]: A list of up to 5 dictionaries representing the latest papers, containing:
                    - 'title': The paper's title
                    - 'authors': A list of author name strings
                    - 'summary': The abstract summary of the paper
                    - 'url': The URL link to the paper
                    - 'published_date': The date/time the paper was published in ISO format
    """
    try:
        # Create the client object to execute the search
        client = arxiv.Client()
        
        # Query papers sorted by SubmittedDate in descending order (newest first)
        search = arxiv.Search(
            query=topic,
            max_results=50,  # Fetch up to 50 results so we can filter them by date locally
            sort_by=arxiv.SortCriterion.SubmittedDate,
            sort_order=arxiv.SortOrder.Descending
        )
        
        # Calculate the datetime threshold for the last 7 days
        # arXiv published dates are timezone-aware UTC datetimes
        now = datetime.datetime.now(datetime.timezone.utc)
        seven_days_ago = now - datetime.timedelta(days=7)
        
        formatted_results = []
        
        # Iterate through the search results generator
        for paper in client.results(search):
            # Verify if the paper was published/submitted in the last 7 days
            if paper.published >= seven_days_ago:
                formatted_results.append({
                    "title": paper.title.replace("\n", " ").strip(),
                    "authors": [author.name for author in paper.authors],
                    "summary": paper.summary.replace("\n", " ").strip(),
                    "url": paper.entry_id,
                    "published_date": paper.published.isoformat()
                })
                
                # We only need the top 5 results
                if len(formatted_results) >= 5:
                    break
            else:
                # Because results are sorted descending by date, as soon as we hit
                # a paper older than 7 days, we know all subsequent papers are also older.
                break
                
        return formatted_results

    except Exception as e:
        print(f"[ERROR] Error during arXiv search for '{topic}': {e}")
        return []
