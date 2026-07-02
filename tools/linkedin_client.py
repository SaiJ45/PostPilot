# tools/linkedin_client.py
# Uses LinkedIn REST API /rest/posts — correct 2026 endpoint
# Requires: LINKEDIN_ACCESS_TOKEN and LINKEDIN_PERSON_URN in .env

import os
import time
import requests
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")

class LinkedInClient:
    def __init__(self):
        """Initialize with OAuth access token"""
        self.access_token = os.getenv("LINKEDIN_ACCESS_TOKEN")
        self.person_urn = os.getenv("LINKEDIN_PERSON_URN")
        self.authenticated = False

        if not self.access_token:
            print("[ERROR] LINKEDIN_ACCESS_TOKEN missing from .env")
            print("Run: http://localhost:8000/linkedin/login to get token")
            return

        if not self.person_urn:
            print("[ERROR] LINKEDIN_PERSON_URN missing from .env")
            return

        # Convert any old URN format to correct member URN
        # urn:li:person:XXX → urn:li:member:NUMERIC_ID
        if "fs_miniProfile" in self.person_urn:
            numeric_id = os.getenv("LINKEDIN_NUMERIC_ID")
            if not numeric_id:
                print("[ERROR] LINKEDIN_NUMERIC_ID required for fs_miniProfile URN conversion")
                return
            self.person_urn = f"urn:li:member:{numeric_id}"
            print(f"[INFO] Converted URN to: {self.person_urn}")

        # New 2026 headers — LinkedIn-Version is REQUIRED
        self.headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
            "X-Restli-Protocol-Version": "2.0.0",
            "LinkedIn-Version": "202604"
        }

        self.authenticated = True
        print(f"[INFO] LinkedInClient: Ready")
        print(f"[INFO] Using URN: {self.person_urn}")
        print(f"[INFO] Token starts with: {self.access_token[:15]}...")

    def post_text_only(self, text: str) -> dict:
        """
        Post text to LinkedIn using the new /rest/posts endpoint.
        This is the correct 2026 method — NOT /v2/ugcPosts.
        Uses 'commentary' field instead of 'specificContent'.
        """
        if not self.authenticated:
            return {"success": False, "post_id": None,
                    "error": "Not authenticated — check LINKEDIN_ACCESS_TOKEN"}

        try:
            print("[INFO] LinkedInClient: Posting via /rest/posts API...")
            time.sleep(1)

            # New 2026 payload format — completely different from old ugcPosts
            payload = {
                "author": self.person_urn,
                "commentary": text,
                "visibility": "PUBLIC",
                "distribution": {
                    "feedDistribution": "MAIN_FEED",
                    "targetEntities": [],
                    "thirdPartyDistributionChannels": []
                },
                "lifecycleState": "PUBLISHED",
                "isReshareDisabledByAuthor": False
            }

            print(f"[DEBUG] Endpoint: https://api.linkedin.com/rest/posts")
            print(f"[DEBUG] Author URN: {self.person_urn}")
            print(f"[DEBUG] Text length: {len(text)} chars")

            response = requests.post(
                "https://api.linkedin.com/rest/posts",
                headers=self.headers,
                json=payload,
                timeout=30
            )

            print(f"[DEBUG] Response status: {response.status_code}")
            print(f"[DEBUG] Response body: {response.text[:300]}")
            print(f"[DEBUG] Response headers: {dict(response.headers)}")

            if response.status_code == 201:
                # Post ID comes from response header not body
                post_id = response.headers.get("x-restli-id", "posted_successfully")
                print(f"[INFO] Posted successfully! ID: {post_id}")
                return {
                    "success": True,
                    "post_id": str(post_id),
                    "error": None
                }

            elif response.status_code == 401:
                return {
                    "success": False,
                    "post_id": None,
                    "error": "Token expired. Run http://localhost:8000/linkedin/login to refresh"
                }

            elif response.status_code == 403:
                try:
                    error_detail = response.json()
                except:
                    error_detail = response.text
                return {
                    "success": False,
                    "post_id": None,
                    "error": f"403 Forbidden: {error_detail}"
                }

            elif response.status_code == 422:
                try:
                    error_detail = response.json()
                except:
                    error_detail = response.text
                return {
                    "success": False,
                    "post_id": None,
                    "error": f"422 Validation error: {error_detail}"
                }

            else:
                try:
                    error_detail = response.json()
                except:
                    error_detail = response.text
                return {
                    "success": False,
                    "post_id": None,
                    "error": f"HTTP {response.status_code}: {error_detail}"
                }

        except requests.Timeout:
            return {"success": False, "post_id": None, "error": "Request timed out"}
        except Exception as e:
            import traceback
            traceback.print_exc()
            return {"success": False, "post_id": None, "error": str(e)}

    def post_with_image(self, text: str, image_path: str = None) -> dict:
        """Post to LinkedIn — text only for now, image support coming"""
        return self.post_text_only(text)

    def get_post_engagement(self, post_id: str) -> dict:
        """Get engagement stats"""
        return {"likes": 0, "comments": 0}


if __name__ == "__main__":
    print("=" * 50)
    print("LinkedIn REST API Test — 2026 /rest/posts endpoint")
    print("=" * 50)

    client = LinkedInClient()

    if not client.authenticated:
        print("\n❌ Not authenticated. Steps:")
        print("1. Start FastAPI: uvicorn api.main:app --reload --port 8000")
        print("2. Open: http://localhost:8000/linkedin/login")
        print("3. Authorize and copy token to .env")
        exit(1)

    print(f"\nTesting with URN: {client.person_urn}")
    print("Posting test message to LinkedIn...\n")

    result = client.post_text_only(
        "🧪 Testing PostPilot automation with LinkedIn REST API. "
        "Ignore this test post. #PostPilot #AI #BuildInPublic"
    )

    print(f"\nResult: {result}")

    if result["success"]:
        print(f"\nSUCCESS! Post ID: {result['post_id']}")
        print("Check your LinkedIn profile now!")
    else:
        print(f"\nFAILED: {result['error']}")
        print("\nIf you see 403 author error:")
        print("Your token may not match your member URN.")
        print("Re-run OAuth flow: http://localhost:8000/linkedin/login")
