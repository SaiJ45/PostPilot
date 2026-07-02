import os  # Used for reading environment variables and checking file paths
import aiohttp  # Async HTTP client for sending webhook requests to Discord
from datetime import datetime, timezone  # Used to attach UTC timestamps to embeds


async def send_review_notification(
    post_text: str,
    image_local_path: str,
    dashboard_url: str,
    topic_title: str,
    score: int,
    post_id: str = None
) -> bool:
    try:
        from tools.discord_bot import send_review_message

        # CRITICAL: post_id must be the real database ID not None or "unknown"
        if not post_id or post_id == "unknown":
            print(f"[ERROR] send_review_notification called with invalid post_id: {post_id}")
            print("[ERROR] The real database post ID must be passed here")
            return False

        print(f"[DEBUG] Sending review notification with post_id: {post_id}")

        await send_review_message(
            post_id=post_id,
            post_text=post_text,
            topic_title=topic_title,
            score=score,
            image_path=image_local_path
        )
        print(f"[INFO] Discord review message sent with post_id: {post_id}")
        return True

    except Exception as e:
        print(f"[ERROR] Discord review notification failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def send_status_notification(message: str, status: str) -> bool:
    """
    Sends a color-coded status embed to Discord.
    Status types: 'success' (green), 'error' (red), 'info' (blue), 'warning' (yellow).

    Returns True on success, False on failure.
    """
    # Load the Discord webhook URL from environment variables
    webhook_url = os.getenv("DISCORD_WEBHOOK_URL")

    # Guard clause: skip if webhook is not configured
    if not webhook_url:
        # Safely encode for console output on Windows
        safe_msg = message.encode("ascii", errors="replace").decode("ascii")
        print(f"[WARN] Discord Notifier: DISCORD_WEBHOOK_URL not set. Skipping status notification: {safe_msg}")
        return False  # Indicate that the notification was not sent

    # Map status strings to Discord embed color codes
    color_map = {
        "success": 3066993,   # Green color for success messages
        "error": 15158332,    # Red color for error messages
        "info": 3447003,      # Blue color for informational messages
        "warning": 16776960   # Yellow color for warning messages
    }

    # Look up the color for the given status, default to blue if unknown
    color = color_map.get(status, 3447003)

    try:
        # Build the Discord embed object with status information
        embed = {
            "description": message,  # The status message text displayed in the embed body
            "color": color,  # The color bar on the left side of the embed
            "footer": {
                "text": "PostPilot AI Agent"  # Footer text branding
            },
            "timestamp": datetime.now(timezone.utc).isoformat()  # Current UTC time in ISO format
        }

        # Wrap the embed in the webhook JSON payload
        payload = {
            "embeds": [embed]  # Discord accepts a list of embeds per message
        }

        # Send the status embed to Discord via HTTP POST
        async with aiohttp.ClientSession() as session:  # Create an async HTTP session
            async with session.post(webhook_url, json=payload, timeout=10) as response:  # POST the JSON payload
                if response.status not in (200, 204):  # Discord returns 204 on success for webhooks
                    response_text = await response.text()  # Read the error body for debugging
                    print(f"[ERROR] Discord Notifier: Status notification failed with status {response.status}: {response_text}")
                    return False  # Indicate failure
                else:
                    print(f"[INFO] Discord Notifier: Status notification sent successfully ({status}).")  # Log success
                    return True  # Indicate success

    except Exception as e:
        # Catch any unexpected errors (network timeouts, DNS failures, etc.)
        print(f"[ERROR] Discord Notifier: Exception in send_status_notification: {e}")
        return False  # Indicate failure


async def send_pipeline_start() -> bool:
    """
    Sends a pipeline-start notification to Discord.
    Called when the scheduler kicks off the daily PostPilot run.

    Returns True on success, False on failure.
    """
    # Delegate to send_status_notification with an info-level message
    return await send_status_notification(
        message="🤖 PostPilot started — finding today's top AI news...",  # Startup announcement text
        status="info"  # Blue color for informational messages
    )


async def send_pipeline_complete(post_id: str, linkedin_url: str) -> bool:
    """
    Sends a pipeline-complete notification to Discord after successful LinkedIn posting.

    Args:
        post_id: The LinkedIn post ID returned after publishing.
        linkedin_url: The URL to the published LinkedIn post.

    Returns True on success, False on failure.
    """
    # Delegate to send_status_notification with a success-level message
    return await send_status_notification(
        message=f"✅ Posted to LinkedIn successfully!\nPost ID: {post_id}",  # Success announcement with post ID
        status="success"  # Green color for success messages
    )


async def send_pipeline_error(error_message: str) -> bool:
    """
    Sends a pipeline-error notification to Discord when the pipeline fails.

    Args:
        error_message: Description of the error that occurred.

    Returns True on success, False on failure.
    """
    # Delegate to send_status_notification with an error-level message
    return await send_status_notification(
        message=f"❌ Pipeline failed: {error_message}\nWill retry in 1 hour.",  # Error description with retry info
        status="error"  # Red color for error messages
    )


# Standalone test entrypoint — run this file directly to verify Discord integration
if __name__ == "__main__":
    import asyncio  # Import asyncio to run the async test function
    from dotenv import load_dotenv  # Import dotenv to load environment variables from .env file

    load_dotenv()  # Load DISCORD_WEBHOOK_URL and other vars from the .env file
    asyncio.run(send_pipeline_start())  # Execute the pipeline start notification
    print("Check your Discord channel")  # Prompt the user to verify the message arrived
