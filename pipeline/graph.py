import os
import datetime
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import interrupt

# Import all agent nodes
from agents.research_agent import research_node
from agents.filter_agent import filter_node
from agents.writer_agent import writer_node
from agents.image_agent import image_node
from agents.publisher_agent import publisher_node

from pipeline.state import PostState
from tools.discord_notifier import send_review_notification

async def review_node(state: PostState) -> PostState:
    """
    Node that coordinates human-in-the-loop review.
    Sends post draft details to FastAPI backend (/api/posts/draft) to update 
    the user dashboard. Then halts execution using LangGraph's interrupt() function.
    Once resumed, evaluates the human approval decision and updates state variables.
    
    Args:
        state (PostState): Current pipeline state.
        
    Returns:
        PostState: Updated state after human review.
    """
    print("[INFO] Review Node: Sending post draft to FastAPI backend...")

    # 1. Save draft post directly to the database (avoiding self-referential HTTP call)
    from api.database import get_db
    import uuid

    post_id = str(uuid.uuid4())
    data = {
        "id": post_id,
        "topic_title": state.get("selected_topic", {}).get("topic_title", ""),
        "topic_summary": state.get("selected_topic", {}).get("topic_summary", ""),
        "post_text": state.get("post_draft", ""),
        "hashtags": " ".join(state.get("post_hashtags", [])),
        "image_local_path": state.get("image_local_path"),
        "image_url": state.get("image_url", ""),
        "status": "pending",
        "created_at": datetime.datetime.utcnow().isoformat()
    }

    try:
        db = get_db()
        print(f"[DEBUG] Saving draft with image_local_path: {data['image_local_path']}")
        result = db.table('posts').insert(data).execute()
        real_post_id = result.data[0]['id'] if result.data else post_id
        state["db_post_id"] = real_post_id
        state["post_id"] = real_post_id
        print(f"[INFO] Draft saved with ID: {real_post_id}")
    except Exception as e:
        print(f"[ERROR] Review Node: Direct DB insert failed: {e}")
        state["error"] = f"Review Node: Failed to save draft to database: {e}"
        return state

    # 1.5 Save the pipeline run evaluations to the database (or SQLite fallback)
    try:
        from tools.evaluation import save_run
        
        post_quality_score = state.get("post_quality_score", 0.0)
        if not post_quality_score and state.get("writer_evaluation"):
            post_quality_score = state["writer_evaluation"].get("final_score", 0.0)
            
        topic_score = state.get("selected_topic", {}).get("score", 0.0)
        
        metadata = {
            "research_evaluation": state.get("research_evaluation"),
            "filter_evaluation": state.get("filter_evaluation"),
            "writer_evaluation": state.get("writer_evaluation")
        }
        
        run_id = state.get("db_post_id") or state.get("post_id") or str(uuid.uuid4())
        now_str = datetime.datetime.utcnow().isoformat()
        
        save_run(
            run_id=run_id,
            started_at=now_str,
            completed_at=now_str,
            status="completed",
            post_quality_score=float(post_quality_score),
            topic_score=float(topic_score),
            metadata=metadata
        )
        print(f"[INFO] Review Node: Saved evaluation metrics for run {run_id}")
    except Exception as eval_err:
        print(f"[WARN] Review Node: Failed to save pipeline run metrics: {eval_err}")

    # 2. Send Discord notification with review details and image
    print("[INFO] Review Node: Sending Discord review notification...")
    
    # The post_id should come from state after saving to database
    post_id = state.get('db_post_id') or state.get('post_id')

    if not post_id:
        print("[ERROR] No post_id in state — cannot send Discord notification")
        return state

    await send_review_notification(
        post_text=state['post_draft'],
        image_local_path=state.get('image_local_path'),
        dashboard_url="",
        topic_title=state['selected_topic'].get('topic_title', ''),
        score=state['selected_topic'].get('score', 70),
        post_id=post_id
    )

    # 3. Halt execution using LangGraph interrupt
    print("[INFO] Review Node: Halting pipeline execution. Waiting for human response...")
    
    # Execution pauses here. Once resumed using Command(resume=payload),
    # human_response holds the payload (dictionary with approval information).
    human_response = interrupt("Pending human approval via dashboard")
    
    print(f"[INFO] Review Node: Resumed! Received response: {human_response}")

    # 3. Check and apply human feedback URN parameters
    if isinstance(human_response, dict):
        state["human_approved"] = human_response.get("human_approved", False)
        state["human_edits"] = human_response.get("human_edits", "")
    else:
        state["human_approved"] = bool(human_response)
        state["human_edits"] = ""

    # 4. If edits were supplied, apply them to the draft post copy
    if state.get("human_approved") and state.get("human_edits"):
        print("[INFO] Review Node: Applying human edits to post_draft.")
        state["post_draft"] = state["human_edits"]

    return state

# Routing functions for error handling and conditional branching
def route_after_research(state: PostState) -> str:
    if state.get("error"):
        return END
    return "filter_node"

def route_after_filter(state: PostState) -> str:
    if state.get("error"):
        return END
    return "writer_node"

def route_after_writer(state: PostState) -> str:
    if state.get("error"):
        return END
    return "image_node"

def route_after_image(state: PostState) -> str:
    if state.get("error"):
        return END
    return "review_node"

def route_after_review(state: PostState) -> str:
    # Error checking
    if state.get("error"):
        return END
    # Branching based on human approval
    if state.get("human_approved") is True:
        return "publisher_node"
    return END

# Build Graph
builder = StateGraph(PostState)

# Add Node definitions to the StateGraph
builder.add_node("research_node", research_node)
builder.add_node("filter_node", filter_node)
builder.add_node("writer_node", writer_node)
builder.add_node("image_node", image_node)
builder.add_node("review_node", review_node)
builder.add_node("publisher_node", publisher_node)

# Set starting point
builder.add_edge(START, "research_node")

# Setup routing conditional edges from node outputs
builder.add_conditional_edges("research_node", route_after_research, {"filter_node": "filter_node", END: END})
builder.add_conditional_edges("filter_node", route_after_filter, {"writer_node": "writer_node", END: END})
builder.add_conditional_edges("writer_node", route_after_writer, {"image_node": "image_node", END: END})
builder.add_conditional_edges("image_node", route_after_image, {"review_node": "review_node", END: END})
builder.add_conditional_edges("review_node", route_after_review, {"publisher_node": "publisher_node", END: END})

# publisher_node goes straight to END on completion
builder.add_edge("publisher_node", END)

# Configure MemorySaver persistence layer so state survives restarts
checkpointer = MemorySaver()

# Compile the final graph
graph = builder.compile(checkpointer=checkpointer)

async def run_pipeline(tracker=None, user_settings=None):
    """Run full PostPilot pipeline with LangSmith tracing"""

    import os
    if os.getenv("LANGCHAIN_TRACING_V2") == "true":
        try:
            from langsmith import traceable

            @traceable(
                name="postpilot_full_pipeline",
                run_type="chain",
                metadata={
                    "version": "1.0",
                    "trigger": "scheduled"
                }
            )
            async def traced_pipeline():
                return await _run_pipeline_internal(tracker=tracker, user_settings=user_settings)

            return await traced_pipeline()
        except ImportError:
            pass

    return await _run_pipeline_internal(tracker=tracker, user_settings=user_settings)

async def _run_pipeline_internal(tracker=None, user_settings=None) -> dict:
    """
    Creates a thread_id from today's date and runs the full graph execution.
    Handles graph persistence threads and interrupts.
    
    Returns:
        dict: The final state of the pipeline after running (or pausing).
    """
    # Create thread_id from today's date (e.g. postpilot_2026-06-20)
    thread_id = f"postpilot_{datetime.date.today().isoformat()}"
    config = {"configurable": {"thread_id": thread_id}}

    # Retrieve current state snapshot from memory persistence
    state_snapshot = await graph.aget_state(config)
    initial_state = state_snapshot.values if state_snapshot and state_snapshot.values else {
        "raw_findings": [],
        "selected_topic": {},
        "post_draft": "",
        "post_hashtags": [],
        "image_prompt": "",
        "image_url": "",
        "image_local_path": "",
        "human_approved": False,
        "human_edits": "",
        "linkedin_post_id": "",
        "posted_at": "",
        "error": "",
        "db_post_id": "",
        "post_id": "",
        "contrarian_angle": "",
        "predicted_hook": "",
        "post_quality_score": 0,
        "post_quality_issues": [],
        "why_will_perform": "",
        "post_tone": ""

    }

    from langgraph.errors import GraphInterrupt
    try:
        # Run graph asynchronously
        final_state = await graph.ainvoke(initial_state, config)
        return final_state
        
    except GraphInterrupt:
        # Expected: graph paused for human review via interrupt()
        snapshot = await graph.aget_state(config)
        return snapshot.values
    except Exception as e:
        # Unexpected: a real bug/crash occurred inside a node
        import traceback
        print(f"[ERROR] Pipeline crashed unexpectedly: {e}")
        traceback.print_exc()
        snapshot = await graph.aget_state(config)
        result = dict(snapshot.values) if snapshot and snapshot.values else {}
        if not result.get("error"):
            result["error"] = f"Pipeline crashed: {str(e)}"
        return result
