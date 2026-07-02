import os
import httpx
from dotenv import load_dotenv
from pipeline.state import PostState

# Load environment variables from the .env file
load_dotenv()


def human_review_node(state: PostState) -> PostState:
    """
    A synchronous LangGraph node that sends a richly formatted Discord embed
    containing the generated post draft and image assets for human review.

    Behaviour:
        - If DISCORD_WEBHOOK_URL is not set, the node auto-approves and returns
          immediately so the pipeline can continue during local development.
        - Builds a Discord Rich Embed with topic title, post text preview,
          developer relevance note, and a dark-blue accent bar.
        - If a local image file exists on disk, it is uploaded as a binary
          attachment via multipart form-data and referenced inside the embed.
        - If no local file exists, the embed's image field falls back to the
          Unsplash placeholder URL stored in state['image_url'].
        - Sets state['human_approved'] = True before returning so the pipeline
          continues forward during testing phases.

    Args:
        state (PostState): The current shared pipeline state dictionary.

    Returns:
        PostState: The updated state with human_approved set to True.
    """
    print("[INFO] Human Review Node: Preparing Discord review card...")

    # Read the webhook URL from environment variables
    webhook_url = os.getenv("DISCORD_WEBHOOK_URL")

    # If no webhook is configured, auto-approve and return gracefully
    if not webhook_url:
        print("[WARN] Human Review Node: DISCORD_WEBHOOK_URL not set. Auto-approving for local testing.")
        state["human_approved"] = True
        return state

    # ---------------------------------------------------------------------------
    # Extract state fields needed for the embed card
    # ---------------------------------------------------------------------------
    post_draft = state.get("post_draft", "No draft available.")
    image_local_path = state.get("image_local_path", "")
    image_url = state.get("image_url", "")
    selected_topic = state.get("selected_topic", {})

    # Pull topic metadata with safe fallbacks
    topic_title = selected_topic.get("topic_title", "Untitled Topic")
    why_developers_care = selected_topic.get("why_developers_care", "")

    # Truncate the post draft to fit Discord's embed description limit (4096 chars)
    # We cap at 3900 to leave room for the header text we prepend
    preview_text = post_draft[:3900]
    if len(post_draft) > 3900:
        preview_text += "\n\n... (truncated)"

    # ---------------------------------------------------------------------------
    # Build the Discord Rich Embed JSON payload
    # ---------------------------------------------------------------------------
    embed = {
        "title": f"📋 PostPilot — Review Required",
        "description": f"**Topic:** {topic_title}\n\n"
                       f"**Why developers care:** {why_developers_care}\n\n"
                       f"---\n\n"
                       f"{preview_text}",
        "color": 3447003,  # Dark blue accent bar
        "footer": {
            "text": "PostPilot AI Agent • Auto-approved for testing"
        }
    }

    # ---------------------------------------------------------------------------
    # Image handling: local file upload vs. remote URL fallback
    # ---------------------------------------------------------------------------
    has_local_image = bool(image_local_path) and os.path.isfile(image_local_path)

    try:
        if has_local_image:
            # Upload the local image as a binary file attachment via multipart form
            print(f"[INFO] Human Review Node: Uploading local image: {image_local_path}")

            # When uploading an attachment, Discord requires referencing it as
            # "attachment://filename" inside the embed's image object
            filename = os.path.basename(image_local_path)
            embed["image"] = {"url": f"attachment://{filename}"}

            # Build the multipart payload: JSON embed as payload_json + binary file
            with open(image_local_path, "rb") as img_file:
                response = httpx.post(
                    webhook_url,
                    data={"payload_json": _embed_to_json(embed)},
                    files={"file": (filename, img_file, "image/jpeg")},
                    timeout=30
                )
        else:
            # No local file — use the remote URL (Unsplash placeholder) in the embed
            if image_url and image_url != "pending_upload":
                print(f"[INFO] Human Review Node: Using remote image URL fallback.")
                embed["image"] = {"url": image_url}
            else:
                print("[INFO] Human Review Node: No image available for embed.")

            # Send the embed as a standard JSON webhook payload
            response = httpx.post(
                webhook_url,
                json={"embeds": [embed]},
                timeout=15
            )

        # Check the response status
        if response.status_code in (200, 204):
            print("[OK] Human Review Node: Discord review card sent successfully.")
        else:
            print(f"[ERROR] Human Review Node: Discord returned status {response.status_code}: {response.text}")

    except Exception as e:
        print(f"[ERROR] Human Review Node: Failed to send Discord notification: {e}")

    # ---------------------------------------------------------------------------
    # Auto-approve for local testing so the pipeline continues forward
    # ---------------------------------------------------------------------------
    state["human_approved"] = True
    print("[INFO] Human Review Node: State auto-approved for testing. Pipeline will continue.")

    return state


def _embed_to_json(embed: dict) -> str:
    """
    Serializes a single embed dict into the JSON string format that Discord
    expects for the 'payload_json' field in multipart form uploads.

    Args:
        embed (dict): The embed dictionary to wrap and serialize.

    Returns:
        str: A JSON string containing {"embeds": [embed]}.
    """
    import json
    return json.dumps({"embeds": [embed]})
