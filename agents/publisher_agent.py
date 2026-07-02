import datetime
from pipeline.state import PostState
from tools.linkedin_client import LinkedInClient
from tools.discord_notifier import send_pipeline_complete

async def publisher_node(state: PostState) -> PostState:
    """
    A LangGraph node function that publishes the approved LinkedIn post.
    It verifies human approval, calls the LinkedIn client to publish the post (with image if available),
    updates the graph state with publication URN, and triggers a Discord notification.
    
    Args:
        state (PostState): The current shared state of the pipeline.
        
    Returns:
        PostState: The updated state containing publication details or errors.
    """
    print("[INFO] Publisher Agent: Verifying human approval...")

    # 1. Ensure the post is approved by the human before publishing
    if not state.get("human_approved"):
        err_msg = "Publisher Agent: Cannot publish. human_approved is not True."
        print(f"[ERROR] {err_msg}")
        state["error"] = err_msg
        return state

    post_draft = state.get("post_draft", "").strip()
    image_path = state.get("image_local_path")

    try:
        # 2. Initialize LinkedInClient
        client = LinkedInClient()

        # 3. Post to LinkedIn (with image if local file path exists)
        result = client.post_with_image(text=post_draft, image_path=image_path)

        # 4. Handle results
        if result.get("success"):
            # Update state with post metadata
            post_id = result.get("post_id")
            state["linkedin_post_id"] = post_id
            state["posted_at"] = datetime.datetime.now().isoformat()
            
            # Print success log to the terminal console (ASCII only)
            print(f"[OK] Posted to LinkedIn! Post ID: {post_id}")
            
            # Send notification to Discord
            await send_pipeline_complete(post_id, "")
        else:
            error_msg = result.get("error", "Unknown posting error.")
            state["error"] = error_msg
            print(f"[ERROR] LinkedIn post failed: {error_msg}")
            
    except Exception as e:
        state["error"] = f"Publisher Agent node exception: {str(e)}"
        print(f"[ERROR] Publisher Agent failed: {e}")

    return state
