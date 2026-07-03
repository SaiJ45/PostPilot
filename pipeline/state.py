from typing import TypedDict

class PostState(TypedDict):
    """
    Defines the shared state schema for the PostPilot LangGraph pipeline.
    This TypedDict holds all key information shared across the different
    agents and nodes in the graph.
    """
    raw_findings: list
    selected_topic: dict
    post_draft: str
    post_hashtags: list
    image_prompt: str
    image_url: str
    image_local_path: str
    human_approved: bool
    human_edits: str
    linkedin_post_id: str
    posted_at: str
    error: str
    db_post_id: str
    post_id: str
    contrarian_angle: str
    predicted_hook: str
    post_quality_score: int
    post_quality_issues: list
    why_will_perform: str
    post_tone: str
    research_evaluation: dict
    filter_evaluation: dict
    writer_evaluation: dict

