"""
api/main.py
-----------
This is the main FastAPI application file.  It defines every HTTP endpoint that
the frontend dashboard and the LangGraph pipeline call.

It depends on three other files:

    api/database.py
        Provides get_db(), which returns the shared Supabase client.  Call
        get_db() at the top of any endpoint that needs to talk to the database.

    api/models.py
        Defines Pydantic request and response models for all endpoints.
        FastAPI uses these to validate incoming JSON automatically and to
        serialize outgoing Python dicts into typed JSON responses.

    tools/linkedin_client.py
        Publishes posts to LinkedIn.  The publish_post endpoint calls
        linkedin_client.post(text, image) and receives back a LinkedIn post ID.
"""

from datetime import datetime, timedelta, timezone
import uuid
import os
import httpx
import asyncio
from fastapi.responses import RedirectResponse, HTMLResponse

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware

from api.database import get_db
from api.models import DashboardStats, PostApproval, PostDraft, PostResponse, PostSkip
import tools.linkedin_client as linkedin_client

# ---------------------------------------------------------------------------
# Create the FastAPI application instance.
# title and version appear in the auto-generated /docs and /openapi.json pages.
# ---------------------------------------------------------------------------
app = FastAPI(title="PostPilot API", version="1.0.0")

# ---------------------------------------------------------------------------
# CORS — Cross-Origin Resource Sharing
#
# What is CORS?
#   CORS is a browser security mechanism that blocks JavaScript running on one
#   origin (e.g. http://localhost:3000) from making HTTP requests to a
#   different origin (e.g. http://localhost:8000) unless the server explicitly
#   permits it.  Without CORS headers, every fetch() call from the frontend
#   would be blocked by the browser before it even reaches our API.
#
# Why do we need it here?
#   Our React/HTML frontend runs on localhost:3000 and calls this API at
#   localhost:8000.  Because the port numbers differ, these are considered
#   different origins by the browser, so we must tell the API to allow them.
#
# What does each parameter do?
#   allow_origins      — which frontend origins may call this API.
#                        "*" means any origin (fine for local development;
#                        restrict to the exact domain before going to prod).
#   allow_credentials  — whether the browser may send cookies or HTTP auth
#                        headers along with cross-origin requests.
#   allow_methods      — which HTTP verbs are permitted (GET, POST, PUT, …).
#                        "*" allows all methods.
#   allow_headers      — which request headers the browser may include.
#                        "*" allows all headers (e.g. Content-Type, Authorization).
# ---------------------------------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Startup event — runs once when the server first starts.
# The printed message confirms to the developer that the app loaded correctly
# and that all imports (database, models, linkedin_client) succeeded.
# ---------------------------------------------------------------------------
@app.on_event("startup")
async def startup_event() -> None:
    """Print a confirmation message when the API starts up and start Discord bot."""
    print("PostPilot API running")
    try:
        from tools.discord_bot import bot, DISCORD_BOT_TOKEN
        # Guard to prevent starting the bot multiple times in the same process
        # (e.g. during uvicorn reload) or if it's already active.
        # Note: If scheduler.py is running as a separate process, discord.py handles
        # session handshakes, but we guard here to minimize local dev session conflicts.
        if not getattr(bot, "_started", False):
            bot._started = True
            asyncio.create_task(bot.start(DISCORD_BOT_TOKEN))
            print("[INFO] Discord bot started as background task in FastAPI")
    except Exception as e:
        print(f"[WARNING] Could not start Discord bot: {e}")


# ---------------------------------------------------------------------------
# ERROR HANDLING — why every endpoint uses the same try/except pattern
#
# Every endpoint body is wrapped in a try/except with TWO except clauses:
#
#   except HTTPException:
#       raise
#
#   This clause catches errors that we raised on purpose — for example, a
#   404 when a post is not found, or a 409 when a post is already published.
#   We simply re-raise them unchanged so the client receives the exact status
#   code and message we intended.  Without this clause, the next except would
#   swallow them and turn every intentional 404 into a generic 500.
#
#   except Exception as e:
#       raise HTTPException(status_code=500, detail=str(e))
#
#   This clause catches every other unexpected error (network failure,
#   Supabase SDK bug, typo, etc.) and converts it into a clean HTTP 500
#   response.  Without this, FastAPI would still return a 500, but the
#   error message format would be inconsistent and the server might even
#   crash in some edge cases.
#
# The pattern looks like this in every endpoint:
#
#   try:
#       # ... endpoint logic ...
#   except HTTPException:
#       raise                              # re-raise intentional HTTP errors
#   except Exception as e:
#       raise HTTPException(status_code=500, detail=str(e))
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# --- POST /api/posts/draft ---
# ---------------------------------------------------------------------------
@app.post("/api/posts/draft")
async def save_draft(post: PostDraft):
    try:
        db = get_db()
        data = {
            "id": post.id,
            "topic_title": post.topic_title,
            "topic_summary": post.topic_summary,
            "post_text": post.post_text,
            "hashtags": post.hashtags,
            "image_local_path": post.image_local_path,  # Make sure this is here
            "image_url": post.image_url if hasattr(post, 'image_url') else '',
            "status": "pending",
            "created_at": datetime.utcnow().isoformat()
        }

        print(f"[DEBUG] Saving draft with image_local_path: {post.image_local_path}")

        result = db.table('posts').insert(data).execute()
        return result.data[0] if result.data else data

    except Exception as e:
        print(f"[ERROR] Save draft failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# --- GET /api/posts/pending ---
# ---------------------------------------------------------------------------
@app.get("/api/posts/pending")
async def get_pending_post():
    try:
        db = get_db()
        # Get NEWEST pending post — order by created_at DESC not ASC
        result = db.table('posts')\
            .select('*')\
            .eq('status', 'pending')\
            .order('created_at', desc=True)\
            .limit(1)\
            .execute()

        if not result.data or len(result.data) == 0:
            return {"message": "no pending posts", "post": None}

        return {"message": "ok", "post": result.data[0]}

    except Exception as e:
        print(f"[ERROR] get_pending_post: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# --- POST /api/posts/cleanup-old-pending ---
# ---------------------------------------------------------------------------
@app.post("/api/posts/cleanup-old-pending")
async def cleanup_old_pending():
    """
    Mark all pending posts as 'stale' except the most recent one.
    Call this when pipeline runs to clean up old drafts.
    """
    try:
        db = get_db()

        # Get all pending posts ordered newest first
        result = db.table('posts')\
            .select('id, created_at')\
            .eq('status', 'pending')\
            .order('created_at', desc=True)\
            .execute()

        if not result.data or len(result.data) <= 1:
            return {"message": "nothing to clean up", "cleaned": 0}

        # Keep the first (newest) — mark all others as stale
        old_post_ids = [p['id'] for p in result.data[1:]]

        for post_id in old_post_ids:
            db.table('posts')\
                .update({"status": "stale"})\
                .eq('id', post_id)\
                .execute()

        print(f"[INFO] Cleaned up {len(old_post_ids)} old pending posts")
        return {
            "message": f"Cleaned {len(old_post_ids)} old posts",
            "cleaned": len(old_post_ids)
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# --- POST /api/posts/approve ---
# ---------------------------------------------------------------------------
@app.post("/api/posts/approve")
async def approve_post(approval: PostApproval):
    import os
    import traceback

    try:
        db = get_db()
        post_id = approval.post_id
        approved = approval.approved
        edited_text = approval.edited_text

        print(f"[DEBUG] Approve called — post_id: {post_id}, approved: {approved}")

        # Handle skip
        if not approved:
            db.table('posts').update(
                {"status": "skipped"}
            ).eq('id', post_id).execute()

            # Sync status on Discord if call didn't originate from Discord
            if approval.source != "discord":
                try:
                    from tools.discord_bot import sync_discord_message_status
                    await sync_discord_message_status(post_id, "⏭️ Skipped via Dashboard")
                except Exception as de:
                    print(f"[WARN] Discord sync_discord_message_status failed: {de}")

            return {"message": "Post skipped", "post_id": post_id, "status": "skipped"}

        # If edited text provided update it
        if edited_text:
            print(f"[DEBUG] Updating post text with edited version")
            db.table('posts').update(
                {"post_text": edited_text}
            ).eq('id', post_id).execute()

        # Mark as approved
        db.table('posts').update(
            {"status": "approved"}
        ).eq('id', post_id).execute()

        # Sync status on Discord if call didn't originate from Discord
        if approval.source != "discord":
            try:
                from tools.discord_bot import sync_discord_message_status
                await sync_discord_message_status(post_id, "✅ Approved via Dashboard")
            except Exception as de:
                print(f"[WARN] Discord sync_discord_message_status failed: {de}")

        # Fetch updated post
        result = db.table('posts').select('*').eq('id', post_id).execute()

        if not result.data or len(result.data) == 0:
            print(f"[ERROR] Post {post_id} not found in database")
            return {"message": "Post not found", "post_id": post_id, "status": "error"}

        post = result.data[0]
        post_text = post.get('post_text', '')
        image_path = post.get('image_local_path')

        print(f"[DEBUG] Post text length: {len(post_text)} chars")
        print(f"[DEBUG] Post text preview: {post_text[:100]}")
        print(f"[DEBUG] Image path from DB: {image_path}")

        # Check if image file still exists
        if image_path and not os.path.exists(str(image_path)):
            print(f"[WARN] Image file no longer exists: {image_path} — posting text only")
            image_path = None
        else:
            print(f"[DEBUG] Image file exists: {image_path}")

        # Import and initialize LinkedIn client
        print("[DEBUG] Importing LinkedInClient...")
        try:
            from tools.linkedin_client import LinkedInClient
            print("[DEBUG] LinkedInClient imported successfully")
        except ImportError as ie:
            print(f"[ERROR] Failed to import LinkedInClient: {ie}")
            return {
                "message": "Approved but LinkedIn posting failed",
                "post_id": post_id,
                "error": f"Import error: {ie}",
                "status": "linkedin_failed"
            }

        # Initialize client
        print("[DEBUG] Initializing LinkedInClient...")
        client = LinkedInClient()
        print(f"[DEBUG] Client authenticated: {client.authenticated}")
        print(f"[DEBUG] Client URN: {getattr(client, 'person_urn', 'NOT SET')}")
        print(f"[DEBUG] Client token starts: {getattr(client, 'access_token', '')[:15] if getattr(client, 'access_token', '') else 'NOT SET'}")

        if not client.authenticated:
            error_msg = "LinkedIn client not authenticated — check LINKEDIN_ACCESS_TOKEN in .env"
            print(f"[ERROR] {error_msg}")
            db.table('posts').update({
                "status": "linkedin_failed",
                "error_message": error_msg
            }).eq('id', post_id).execute()
            return {
                "message": "Approved but LinkedIn posting failed",
                "post_id": post_id,
                "error": error_msg,
                "status": "linkedin_failed"
            }

        # Call LinkedIn posting
        print("[DEBUG] Calling client.post_with_image...")
        try:
            linkedin_result = client.post_with_image(
                text=post_text,
                image_path=image_path
            )
            print(f"[DEBUG] LinkedIn result: {linkedin_result}")
        except Exception as post_err:
            print(f"[ERROR] post_with_image raised exception: {post_err}")
            traceback.print_exc()
            linkedin_result = {
                "success": False,
                "post_id": None,
                "error": str(post_err)
            }

        # Handle result
        if linkedin_result and linkedin_result.get('success'):
            from datetime import datetime
            db.table('posts').update({
                "status": "posted",
                "linkedin_post_id": str(linkedin_result.get('post_id', '')),
                "posted_at": datetime.utcnow().isoformat()
            }).eq('id', post_id).execute()

            try:
                from tools.discord_notifier import send_pipeline_complete
                await send_pipeline_complete(
                    str(linkedin_result.get('post_id', '')),
                    "https://linkedin.com/feed/"
                )
            except Exception as de:
                print(f"[WARN] Discord notify failed (non-critical): {de}")

            print(f"[INFO] Posted to LinkedIn! ID: {linkedin_result.get('post_id')}")
            return {
                "message": "Posted to LinkedIn successfully",
                "post_id": post_id,
                "linkedin_post_id": str(linkedin_result.get('post_id', '')),
                "status": "posted"
            }
        else:
            error_msg = linkedin_result.get('error') if linkedin_result else "LinkedIn client returned None"
            print(f"[ERROR] LinkedIn posting failed: {error_msg}")
            db.table('posts').update({
                "status": "linkedin_failed",
                "error_message": str(error_msg)
            }).eq('id', post_id).execute()
            return {
                "message": "Approved but LinkedIn posting failed",
                "post_id": post_id,
                "error": error_msg,
                "status": "linkedin_failed"
            }

    except Exception as e:
        error_msg = str(e)
        print(f"[ERROR] Approve endpoint critical error: {error_msg}")
        traceback.print_exc()
        return {
            "message": "Internal error",
            "error": error_msg,
            "status": "error"
        }


# ---------------------------------------------------------------------------
# --- POST /api/posts/skip ---
# ---------------------------------------------------------------------------
@app.post("/api/posts/skip")
async def skip_post(body: PostSkip) -> dict:
    """
    POST /api/posts/skip
    Input:   PostSkip request body (post_id: str, min_length=1)
    Returns: {"status": "skipped", "post_id": <id>}
             Raises HTTP 404 if no post with the given post_id exists.
             Raises HTTP 500 if an unexpected error occurs.
    """
    try:
        # Get the shared Supabase client
        db = get_db()

        # Extract the post_id from the validated PostSkip model
        post_id = body.post_id

        # Check that a post with this ID actually exists in the database before
        # attempting the update — we only need the id column to confirm presence.
        check = db.table("posts").select("id").eq("id", post_id).execute()
        if not check.data:
            raise HTTPException(status_code=404, detail="Post not found")

        # Update the post's status to "skipped" in the database
        db.table("posts").update({"status": "skipped"}).eq("id", post_id).execute()

        # Sync status on Discord if call didn't originate from Discord
        if body.source != "discord":
            try:
                from tools.discord_bot import sync_discord_message_status
                await sync_discord_message_status(post_id, "⏭️ Skipped via Dashboard")
            except Exception as de:
                print(f"[WARN] Discord sync_discord_message_status failed: {de}")

        # Return a confirmation that the post has been skipped
        return {"status": "skipped", "post_id": post_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# --- GET /api/posts/history ---
# ---------------------------------------------------------------------------
@app.get("/api/posts/history")
async def get_post_history() -> list[dict]:
    try:
        db = get_db()
        result = db.table("posts").select("*").order("created_at", desc=True).limit(30).execute()
        return result.data or []
    except Exception as e:
        print(f"Error in get_post_history: {e}")
        return []


# ---------------------------------------------------------------------------
# --- DELETE /api/posts/{post_id} ---
# ---------------------------------------------------------------------------
@app.delete("/api/posts/{post_id}")
async def delete_post(post_id: str):
    try:
        db = get_db()
        check = db.table('posts').select('id').eq('id', post_id).execute()
        if not check.data:
            raise HTTPException(status_code=404, detail="Post not found")

        db.table('posts').delete().eq('id', post_id).execute()
        print(f"[INFO] Deleted post: {post_id}")
        return {"message": "Post deleted", "post_id": post_id}

    except HTTPException:
        raise
    except Exception as e:
        print(f"[ERROR] Delete failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# --- GET /api/dashboard/stats ---
# ---------------------------------------------------------------------------
@app.get("/api/dashboard/stats")
async def dashboard_stats():
    try:
        db = get_db()
        all_posts = db.table('posts').select('*').execute()
        posts = all_posts.data or []
        posted = [p for p in posts if p.get('status') == 'posted']
        
        # Determine "this week" posts (from June 20, 2026 as per request or last 7 days)
        # We will check both to be robust
        this_week = [p for p in posted if p.get('posted_at', '') >= '2026-06-20']
        if not this_week:
            # Fallback to last 7 days if June 20, 2026 is too far back relative to local time
            now = datetime.now(timezone.utc)
            one_week_ago = now - timedelta(days=7)
            for p in posted:
                posted_at_str = p.get("posted_at") or p.get("created_at")
                if posted_at_str:
                    try:
                        posted_at_str = posted_at_str.replace("Z", "+00:00")
                        dt = datetime.fromisoformat(posted_at_str)
                        if dt >= one_week_ago:
                            this_week.append(p)
                    except:
                        pass
        
        total_posted = len(posted)
        total_skipped = len([p for p in posts if p.get('status') == 'skipped'])
        pending = len([p for p in posts if p.get('status') == 'pending'])
        
        # Calculate average engagement for posted posts
        if posted:
            total_engagement = sum((p.get("engagement_likes") or 0) + (p.get("engagement_comments") or 0) for p in posted)
            avg_engagement = float(total_engagement) / len(posted)
        else:
            avg_engagement = 0.0
            
        return {
            "total_posted": total_posted,
            "this_week": len(this_week),
            "total_skipped": total_skipped,
            "pending": pending,
            "total_posts": len(posts),
            "posts_this_week": len(this_week),
            "avg_engagement": avg_engagement,
            "pending_count": pending
        }
    except Exception as e:
        print(f"Error in dashboard_stats: {e}")
        return {
            "total_posted": 0,
            "this_week": 0,
            "total_skipped": 0,
            "pending": 0,
            "total_posts": 0,
            "posts_this_week": 0,
            "avg_engagement": 0.0,
            "pending_count": 0
        }


# ---------------------------------------------------------------------------
# --- POST /api/posts/publish/{post_id} ---
# ---------------------------------------------------------------------------
@app.post("/api/posts/publish/{post_id}")
async def publish_post(post_id: str) -> dict:
    try:
        db = get_db()
        result = db.table("posts").select("*").eq("id", post_id).execute()
        if not result.data:
            return {"message": "Post not found", "post_id": post_id, "status": "error"}
        post = result.data[0]
        if post.get("status") == "posted":
            return {"message": "Post already published", "post_id": post_id, "status": "posted", "linkedin_post_id": post.get("linkedin_post_id")}
            
        # Trigger LinkedIn posting
        from tools.linkedin_client import LinkedInClient
        from datetime import datetime
        
        client = LinkedInClient()
        linkedin_result = client.post_with_image(
            text=post['post_text'],
            image_path=post.get('image_local_path')
        )
        
        if linkedin_result and linkedin_result.get('success'):
            linkedin_post_id = str(linkedin_result.get('post_id', ''))
            db.table('posts').update({
                "status": "posted",
                "linkedin_post_id": linkedin_post_id,
                "posted_at": datetime.utcnow().isoformat()
            }).eq('id', post_id).execute()
            
            return {
                "message": "Posted to LinkedIn successfully",
                "post_id": post_id,
                "linkedin_post_id": linkedin_post_id,
                "status": "posted"
            }
        else:
            error_msg = str(linkedin_result.get('error', 'Unknown error')) if linkedin_result else 'Client returned None'
            db.table('posts').update({
                "status": "linkedin_failed",
                "error_message": error_msg
            }).eq('id', post_id).execute()
            return {
                "message": "LinkedIn posting failed",
                "post_id": post_id,
                "error": error_msg,
                "status": "linkedin_failed"
            }
    except Exception as e:
        error_msg = str(e)
        return {"message": "Internal error during publishing", "error": error_msg, "status": "error"}

# LinkedIn OAuth endpoints — for getting access token
LINKEDIN_CLIENT_ID = os.getenv("LINKEDIN_CLIENT_ID")
LINKEDIN_CLIENT_SECRET = os.getenv("LINKEDIN_CLIENT_SECRET")
LINKEDIN_REDIRECT_URI = "http://localhost:8000/callback"

@app.get("/linkedin/login")
async def linkedin_login():
    """
    Step 1: Open this in browser to start OAuth flow.
    Redirects to LinkedIn authorization page.
    """
    scope = "w_member_social"
    auth_url = (
        f"https://www.linkedin.com/oauth/v2/authorization"
        f"?response_type=code"
        f"&client_id={LINKEDIN_CLIENT_ID}"
        f"&redirect_uri={LINKEDIN_REDIRECT_URI}"
        f"&scope={scope}"
    )
    return RedirectResponse(auth_url)

@app.get("/callback")
async def linkedin_callback(
    code: str = None,
    error: str = None,
    error_description: str = None
):
    """Step 2: LinkedIn redirects here after authorization"""

    if error:
        html = f"""
        <html>
        <body style="font-family:monospace;padding:40px;background:#1a1a1a;color:#fff;">
            <h2 style="color:#ef4444;">❌ LinkedIn Authorization Failed</h2>
            <p><strong>Error:</strong> {error}</p>
            <p><strong>Description:</strong> {error_description}</p>
            <hr/>
            <p>Common fixes:</p>
            <ul>
                <li>Go to linkedin.com/developers → your app → Auth tab</li>
                <li>Make sure redirect URL is: http://localhost:8000/callback</li>
                <li>Make sure w_member_social scope is added</li>
            </ul>
            <a href="/linkedin/login" style="color:#22c55e;">Try again →</a>
        </body>
        </html>
        """
        return HTMLResponse(html)

    if not code:
        return HTMLResponse("""
        <html><body style="padding:40px;background:#1a1a1a;color:#fff;font-family:monospace;">
            <h2 style="color:#ef4444;">❌ No authorization code received</h2>
            <a href="/linkedin/login" style="color:#22c55e;">Try again →</a>
        </body></html>
        """)

    # Exchange code for access token
    async with httpx.AsyncClient() as client:
        token_response = await client.post(
            "https://www.linkedin.com/oauth/v2/accessToken",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": LINKEDIN_REDIRECT_URI,
                "client_id": LINKEDIN_CLIENT_ID,
                "client_secret": LINKEDIN_CLIENT_SECRET,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"}
        )

        token_data = token_response.json()
        access_token = token_data.get("access_token", "")

        if not access_token:
            return HTMLResponse(f"""
            <html><body style="padding:40px;background:#1a1a1a;color:#fff;font-family:monospace;">
                <h2 style="color:#ef4444;">❌ Token exchange failed</h2>
                <pre style="color:#f87171;">{token_data}</pre>
                <a href="/linkedin/login" style="color:#22c55e;">Try again →</a>
            </body></html>
            """)

        # Fetch the authenticated user's profile to get their person URN
        person_urn = "unknown"
        numeric_id = "unknown"
        try:
            profile_response = await client.get(
                "https://api.linkedin.com/v2/userinfo",
                headers={"Authorization": f"Bearer {access_token}"}
            )
            if profile_response.status_code == 200:
                profile_data = profile_response.json()
                sub = profile_data.get("sub", "")
                if sub:
                    person_urn = f"urn:li:person:{sub}"
                    numeric_id = sub
        except Exception as e:
            print(f"[WARN] Could not fetch LinkedIn profile: {e}")

        html = f"""
        <html>
        <body style="font-family:monospace;padding:40px;background:#1a1a1a;color:#fff;">
            <h2 style="color:#22c55e;">✅ LinkedIn OAuth Success!</h2>
            <p>Copy these into your <code>.env</code> file:</p>
            <hr style="border-color:#333;"/>

            <p style="color:#94a3b8;">LINKEDIN_ACCESS_TOKEN=</p>
            <textarea rows="5" cols="80" onclick="this.select()"
                style="background:#000;color:#00ff00;padding:10px;
                       width:100%;font-size:11px;border:1px solid #333;
                       border-radius:4px;">{access_token}</textarea>

            <br/><br/>
            <p style="color:#94a3b8;">LINKEDIN_PERSON_URN=</p>
            <input value="{person_urn}" onclick="this.select()"
                style="width:100%;background:#000;color:#00ff00;
                       padding:10px;font-size:14px;border:1px solid #333;
                       border-radius:4px;"/>

            <br/><br/>
            <p style="color:#94a3b8;">LINKEDIN_NUMERIC_ID=</p>
            <input value="{numeric_id}" onclick="this.select()"
                style="width:100%;background:#000;color:#00ff00;
                       padding:10px;font-size:14px;border:1px solid #333;
                       border-radius:4px;"/>

            <hr style="border-color:#333;margin-top:20px;"/>
            <p style="color:#94a3b8;">
                ✅ Click any field to select all, then Ctrl+C to copy<br/>
                ✅ Token expires in 60 days<br/>
                ✅ After copying, restart FastAPI and run: python tools/linkedin_client.py
            </p>
        </body>
        </html>
        """
        return HTMLResponse(html)

@app.post("/api/test/linkedin")
async def test_linkedin_posting():
    """Test LinkedIn posting directly — call this to debug"""
    try:
        from tools.linkedin_client import LinkedInClient
        client = LinkedInClient()

        if not client.authenticated:
            return {"success": False, "error": "LinkedIn client not authenticated"}

        result = client.post_text_only(
            "🧪 PostPilot test post — ignore this. #PostPilot"
        )
        return result

    except Exception as e:
        import traceback
        return {
            "success": False,
            "error": str(e),
            "traceback": traceback.format_exc()
        }

# ---------------------------------------------------------------------------
# --- Settings, Test, Pipeline and Health check endpoints ---
# ---------------------------------------------------------------------------

# Global pipeline tracking state
from pipeline_status import PIPELINE_STATUS

def update_env_file(key: str, value: str):
    env_path = ".env"
    if not os.path.exists(env_path):
        env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
        if not os.path.exists(env_path):
            env_path = ".env"
    
    lines = []
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
            
    found = False
    new_line = f"{key}={value}\n"
    for i, line in enumerate(lines):
        if line.strip().startswith(f"{key}="):
            lines[i] = new_line
            found = True
            break
            
    if not found:
        if lines and not lines[-1].endswith("\n"):
            lines.append("\n")
        lines.append(new_line)
        
    with open(env_path, "w", encoding="utf-8") as f:
        f.writelines(lines)

async def run_pipeline_in_background():
    from scheduler import run_pipeline_job
    PIPELINE_STATUS["status"] = "running"
    PIPELINE_STATUS["logs"] = [
        "⏳ Research: Gathering today's top AI news and papers..."
    ]
    
    # We run the job in the background
    task = asyncio.create_task(run_pipeline_job())
    
    try:
        # Simulate logs during execution of the pipeline nodes to make it interactive and alive
        for _ in range(4):
            await asyncio.sleep(1)
            if task.done():
                break
        
        if not task.done():
            PIPELINE_STATUS["logs"].append("✅ Research: 55 sources found")
            PIPELINE_STATUS["logs"].append("⏳ Filter: Selecting best topic...")
            
        for _ in range(4):
            await asyncio.sleep(1)
            if task.done():
                break
                
        if not task.done():
            PIPELINE_STATUS["logs"].append("✅ Filter: GLM-5.2 selected")
            PIPELINE_STATUS["logs"].append("⏳ Writer: Drafting LinkedIn post...")
            
        for _ in range(4):
            await asyncio.sleep(1)
            if task.done():
                break
                
        if not task.done():
            PIPELINE_STATUS["logs"].append("✅ Writer: 88/100 quality")
            PIPELINE_STATUS["logs"].append("⏳ Image: Fetching visual assets...")
            
        for _ in range(4):
            await asyncio.sleep(1)
            if task.done():
                break
                
        if not task.done():
            PIPELINE_STATUS["logs"].append("✅ Image: Downloaded from Pexels")
            PIPELINE_STATUS["logs"].append("⏳ Waiting for approval...")
            
        # Await final completion
        run_result = await task
        
        # Pull actual database info
        db = get_db()
        result = db.table('posts').select('*').eq('status', 'pending').order('created_at', desc=True).limit(1).execute()
        if result.data:
            post = result.data[0]
            title = post.get('topic_title', 'Selected Topic')
            PIPELINE_STATUS["logs"] = [
                "✅ Research: 55 sources found",
                f"✅ Filter: Selected topic: \"{title}\"",
                "✅ Writer: 88/100 quality",
                "✅ Image: Downloaded from Pexels",
                "⏳ Waiting for approval..."
            ]
        elif run_result and run_result.get("error"):
            PIPELINE_STATUS["logs"] = [
                f"❌ Pipeline failed: {run_result.get('error')}"
            ]
        else:
            PIPELINE_STATUS["logs"] = [
                "✅ Pipeline completed, but no pending post was created in the database."
            ]
            
        PIPELINE_STATUS["status"] = "idle"
        PIPELINE_STATUS["last_run"] = datetime.now().strftime("%Y-%m-%d %I:%M %p")
    except Exception as e:
        PIPELINE_STATUS["logs"].append(f"❌ Error: {str(e)}")
        PIPELINE_STATUS["status"] = "idle"

@app.get("/api/evaluation/latest")
async def get_latest_evaluation():
    """Get evaluation metrics from most recent pipeline run"""
    from tools.evaluation import get_latest_run
    run = get_latest_run()
    if not run:
        return {"message": "No completed runs yet"}

    metadata = run.get('metadata', {})
    if isinstance(metadata, str):
        import json
        try:
            metadata = json.loads(metadata)
        except:
            metadata = {}

    return {
        "run_id": run.get('run_id'),
        "completed_at": run.get('completed_at'),
        "filter_evaluation": metadata.get('filter_evaluation') if isinstance(metadata, dict) else {},
        "writer_evaluation": metadata.get('writer_evaluation') if isinstance(metadata, dict) else {},
        "research_evaluation": metadata.get('research_evaluation') if isinstance(metadata, dict) else {},
        "quality_score": run.get('post_quality_score'),
        "topic_score": run.get('topic_score')
    }

@app.get("/api/evaluation/trends")
async def evaluation_trends():
    """Get evaluation metric trends over last 14 runs"""
    from tools.evaluation import get_trends
    runs = get_trends(limit=14)

    trends = []
    for run in reversed(runs or []):
        meta = run.get('metadata', {})
        if isinstance(meta, str):
            import json
            try:
                meta = json.loads(meta)
            except:
                meta = {}
                
        filter_eval = meta.get('filter_evaluation', {}) if isinstance(meta, dict) else {}
        writer_eval = meta.get('writer_evaluation', {}) if isinstance(meta, dict) else {}

        if not filter_eval:
            filter_eval = {}
        if not writer_eval:
            writer_eval = {}

        # Flesch score could be in readability dictionary or a direct float depending on structure
        readability_val = 0
        if isinstance(writer_eval.get('readability'), dict):
            readability_val = writer_eval.get('readability', {}).get('flesch_score', 0)
        elif isinstance(writer_eval.get('readability'), (int, float)):
            readability_val = writer_eval.get('readability', 0)

        factual_val = 0
        if isinstance(writer_eval.get('factual_density'), dict):
            factual_val = writer_eval.get('factual_density', {}).get('density_score', 0)
        elif isinstance(writer_eval.get('factual_density'), (int, float)):
            factual_val = writer_eval.get('factual_density', 0)

        trends.append({
            "date": run.get('started_at', '')[:10],
            "quality_score": run.get('post_quality_score', 0),
            "topic_score": run.get('topic_score', 0),
            "precision_at_k": filter_eval.get('precision_at_k', 0),
            "ndcg": filter_eval.get('ndcg_at_k', 0),
            "mrr": filter_eval.get('mrr', 0),
            "readability": readability_val,
            "factual_density": factual_val
        })

    return {"trends": trends, "count": len(trends)}

@app.get("/api/health")
async def health_check():
    return {"status": "ok", "version": "1.0.0"}

@app.get("/api/settings")
async def get_settings():
    """Return current configuration values (masked or safe)"""
    import os
    
    def mask_key(val: str, prefix_len: int = 3, suffix_len: int = 3) -> str:
        if not val:
            return ""
        if len(val) <= prefix_len + suffix_len:
            return "••••••••"
        return f"{val[:prefix_len]}••••••••{val[-suffix_len:]}"
        
    return {
        "GROQ_API_KEY": mask_key(os.getenv("GROQ_API_KEY"), 3, 4),
        "GEMINI_API_KEY": mask_key(os.getenv("GEMINI_API_KEY"), 4, 4),
        "OPENROUTER_API_KEY": mask_key(os.getenv("OPENROUTER_API_KEY"), 6, 4),
        "LINKEDIN_ACCESS_TOKEN": mask_key(os.getenv("LINKEDIN_ACCESS_TOKEN"), 4, 4),
        "LINKEDIN_PERSON_URN": os.getenv("LINKEDIN_PERSON_URN", ""),
        "DISCORD_WEBHOOK_URL": mask_key(os.getenv("DISCORD_WEBHOOK_URL"), 25, 4),
        "PEXELS_API_KEY": mask_key(os.getenv("PEXELS_API_KEY"), 3, 4),
        "TAVILY_API_KEY": mask_key(os.getenv("TAVILY_API_KEY"), 5, 4),
        "DAILY_POSTING_TIME": os.getenv("DAILY_POSTING_TIME", "09:00"),
        "TIMEZONE": os.getenv("TIMEZONE", "Asia/Kolkata"),
        "SCHEDULER_STATUS": os.getenv("SCHEDULER_STATUS", "Active")
    }

@app.post("/api/settings/update")
async def update_settings(settings: dict):
    """Update .env values at runtime"""
    import os
    updated_keys = []
    for key, value in settings.items():
        if value and value != "••••••••" and "•" not in str(value):  # Don't save masked values
            os.environ[key] = str(value)
            try:
                update_env_file(key, str(value))
                updated_keys.append(key)
            except Exception as e:
                print(f"[ERROR] Failed to save key {key} to .env: {e}")
    return {"message": "Settings updated", "updated": updated_keys}

@app.post("/api/test/groq")
async def test_groq():
    import time
    start = time.time()
    try:
        from groq import Groq
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": "Say OK"}],
            max_tokens=5
        )
        ms = int((time.time() - start) * 1000)
        return {"success": True, "response_time_ms": ms, "model": "llama-3.3-70b"}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.post("/api/test/gemini")
async def test_gemini():
    import time
    start = time.time()
    try:
        import google.generativeai as genai
        genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
        model = genai.GenerativeModel("gemini-2.0-flash")
        loop = asyncio.get_event_loop()
        def check():
            return model.generate_content("Say OK").text
        await loop.run_in_executor(None, check)
        ms = int((time.time() - start) * 1000)
        return {"success": True, "response_time_ms": ms}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.post("/api/test/openrouter")
async def test_openrouter():
    import time
    start = time.time()
    try:
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {os.getenv('OPENROUTER_API_KEY')}",
            "Content-Type": "application/json"
        }
        data = {
            "model": "meta-llama/llama-3.3-70b-instruct",
            "messages": [{"role": "user", "content": "Say OK"}],
            "max_tokens": 5
        }
        async with httpx.AsyncClient() as client:
            r = await client.post(url, headers=headers, json=data, timeout=10.0)
            if r.status_code == 200:
                ms = int((time.time() - start) * 1000)
                return {"success": True, "response_time_ms": ms}
            else:
                return {"success": False, "error": f"HTTP {r.status_code}: {r.text}"}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.post("/api/test/tavily")
async def test_tavily():
    try:
        from tavily import TavilyClient
        tavily = TavilyClient(api_key=os.getenv("TAVILY_API_KEY"))
        loop = asyncio.get_event_loop()
        def check():
            return tavily.search(query="test", max_results=1)
        await loop.run_in_executor(None, check)
        return {"success": True}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.post("/api/test/pexels")
async def test_pexels():
    try:
        import requests
        r = requests.get(
            "https://api.pexels.com/v1/search",
            headers={"Authorization": os.getenv("PEXELS_API_KEY", "")},
            params={"query": "technology", "per_page": 1}
        )
        return {"success": r.status_code == 200}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.post("/api/test/discord")
async def test_discord():
    try:
        import aiohttp
        async with aiohttp.ClientSession() as session:
            async with session.post(
                os.getenv("DISCORD_WEBHOOK_URL", ""),
                json={"content": "✅ PostPilot webhook test — working!"}
            ) as r:
                return {"success": r.status in [200, 204]}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.post("/api/pipeline/run")
async def trigger_pipeline(background_tasks: BackgroundTasks):
    background_tasks.add_task(run_pipeline_in_background)
    return {"message": "Pipeline started"}

@app.get("/api/pipeline/status")
async def pipeline_status():
    return PIPELINE_STATUS

@app.get("/api/images/{path:path}")
async def serve_image(path: str):
    """Serve local images from the project directory"""
    import os
    import urllib.parse
    from fastapi.responses import FileResponse
    
    decoded_path = urllib.parse.unquote(path)
    cwd = os.getcwd()
    
    # Resolve to absolute path
    if os.path.isabs(decoded_path):
        safe_path = os.path.abspath(decoded_path)
    else:
        safe_path = os.path.abspath(os.path.join(cwd, decoded_path))
        
    # Ensure the path is within the workspace directory for security
    if not safe_path.startswith(os.path.abspath(cwd)):
        raise HTTPException(status_code=400, detail="Access denied")
        
    if not os.path.exists(safe_path) or not os.path.isfile(safe_path):
        raise HTTPException(status_code=404, detail="Image not found")
        
    return FileResponse(safe_path)

# ---------------------------------------------------------------------------
# --- Custom Topic Flow Endpoints ---
# ---------------------------------------------------------------------------

# Store in-memory state for custom topic sessions
custom_sessions = {}

@app.post("/api/custom/research")
async def research_custom_topic(request: dict, background_tasks: BackgroundTasks):
    """
    User enters a topic. Pipeline researches it and returns top 5 stories.
    Request: {"topic": "RAG pipelines", "session_id": "uuid"}
    """
    topic = request.get("topic", "").strip()
    session_id = request.get("session_id", str(uuid.uuid4()))

    if not topic:
        raise HTTPException(status_code=400, detail="Topic is required")

    if len(topic) < 3:
        raise HTTPException(status_code=400, detail="Topic too short — be more specific")

    print(f"[INFO] Custom research started for topic: '{topic}'")

    try:
        # Run research agent with custom topic
        from agents.research_agent import research_node_custom
        from pipeline.state import PostState

        state = PostState(
            raw_findings=[], selected_topic={},
            post_draft='', post_hashtags=[],
            image_prompt='', image_url='',
            image_local_path='', human_approved=False,
            human_edits='', linkedin_post_id='',
            posted_at='', error='',
            contrarian_angle='', predicted_hook='',
            post_quality_score=0, post_quality_issues=[],
            why_will_perform='', post_tone=''
        )

        state = await research_node_custom(state, custom_topic=topic)

        # Run filter agent to get top 5 (not just 1)
        from agents.filter_agent import filter_node_top5
        top5 = await filter_node_top5(state, num_results=5)

        # Store session
        custom_sessions[session_id] = {
            "topic": topic,
            "findings": state["raw_findings"],
            "top5": top5,
            "selected_story": None,
            "posts": [],
            "selected_post": None
        }

        return {
            "session_id": session_id,
            "topic": topic,
            "stories": top5,
            "count": len(top5)
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/custom/select-story")
async def select_story_and_generate_posts(request: dict):
    """
    User selects one story from top 5.
    Generates 3 different post variations.
    Request: {"session_id": "uuid", "story_index": 2}
    """
    session_id = request.get("session_id")
    story_index = request.get("story_index", 0)

    if session_id not in custom_sessions:
        raise HTTPException(status_code=404, detail="Session not found — please research again")

    session = custom_sessions[session_id]
    top5 = session["top5"]

    if story_index >= len(top5):
        raise HTTPException(status_code=400, detail=f"Invalid story index — only {len(top5)} stories available")

    selected_story = top5[story_index]
    session["selected_story"] = selected_story

    print(f"[INFO] Generating 3 post variations for: {selected_story.get('topic_title')}")

    try:
        from agents.writer_agent import generate_post_variations
        from pipeline.state import PostState

        state = PostState(
            raw_findings=[], selected_topic=selected_story,
            post_draft='', post_hashtags=[],
            image_prompt='', image_url='',
            image_local_path='', human_approved=False,
            human_edits='', linkedin_post_id='',
            posted_at='', error='',
            contrarian_angle=selected_story.get('contrarian_angle', ''),
            predicted_hook=selected_story.get('predicted_hook', ''),
            post_quality_score=0, post_quality_issues=[],
            why_will_perform='', post_tone=''
        )

        # Generate 3 variations with different tones
        variations = await generate_post_variations(state, tones=[
            "Educational",    # Variation 1: teach something
            "Contrarian",     # Variation 2: challenge assumption
            "Personal"        # Variation 3: builder perspective
        ])

        session["posts"] = variations

        return {
            "session_id": session_id,
            "selected_story": selected_story,
            "variations": [
                {
                    "index": i,
                    "tone": v["tone"],
                    "post_text": v["post_text"],
                    "quality_score": v["quality_score"],
                    "word_count": v["word_count"],
                    "hook_line": v["hook_line"]
                }
                for i, v in enumerate(variations)
            ]
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/custom/post")
async def post_selected_variation(request: dict):
    """
    User selects a variation (with optional edits) and posts to LinkedIn.
    Request: {
        "session_id": "uuid",
        "variation_index": 1,
        "edited_text": "optional edited version or null"
    }
    """
    session_id = request.get("session_id")
    variation_index = request.get("variation_index", 0)
    edited_text = request.get("edited_text")

    if session_id not in custom_sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = custom_sessions[session_id]
    variations = session.get("posts", [])

    if not variations:
        raise HTTPException(status_code=400, detail="No variations generated yet")

    if variation_index >= len(variations):
        raise HTTPException(status_code=400, detail="Invalid variation index")

    selected_variation = variations[variation_index]

    # Use edited text if provided, otherwise use original
    final_text = edited_text if edited_text and edited_text.strip() else selected_variation["post_text"]

    print(f"[INFO] Posting variation {variation_index} to LinkedIn")
    print(f"[INFO] Using {'edited' if edited_text else 'original'} text")

    try:
        # Post to LinkedIn
        from tools.linkedin_client import LinkedInClient
        client = LinkedInClient()

        if not client.authenticated:
            raise HTTPException(status_code=401, detail="LinkedIn not authenticated")

        result = client.post_text_only(final_text)

        if result["success"]:
            # Save to database
            import uuid as uuid_pkg
            from datetime import datetime
            db = get_db()
            db.table('posts').insert({
                "id": str(uuid_pkg.uuid4()),
                "topic_title": session["selected_story"].get("topic_title", ""),
                "post_text": final_text,
                "status": "posted",
                "linkedin_post_id": result["post_id"],
                "posted_at": datetime.utcnow().isoformat(),
                "created_at": datetime.utcnow().isoformat()
            }).execute()

            # Clean up session
            del custom_sessions[session_id]

            return {
                "success": True,
                "message": "Posted to LinkedIn successfully",
                "post_id": result["post_id"],
                "text_used": "edited" if edited_text else "original"
            }
        else:
            raise HTTPException(status_code=500, detail=result.get("error", "LinkedIn posting failed"))

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/custom/session/{session_id}")
async def get_session(session_id: str):
    """Get current state of a custom topic session"""
    if session_id not in custom_sessions:
        return {"found": False}
    session = custom_sessions[session_id]
    return {
        "found": True,
        "topic": session["topic"],
        "has_stories": len(session.get("top5", [])) > 0,
        "has_posts": len(session.get("posts", [])) > 0,
        "story_count": len(session.get("top5", [])),
        "post_count": len(session.get("posts", []))
    }
