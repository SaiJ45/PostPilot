# tools/imagen_client.py
# Downloads relevant real photos from Pexels based on post topic
# Free tier: plenty for daily posting

import os
import time
import requests
import urllib.parse
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")

class ImagenClient:
    def __init__(self):
        """Initialize Pexels image downloader"""
        self.access_key = os.getenv("PEXELS_API_KEY")
        self.base_url = "https://api.pexels.com/v1"

        if not self.access_key:
            print("[WARN] PEXELS_API_KEY not set in .env")
            print("Get free key at: pexels.com/api")
        else:
            print("[INFO] ImagenClient: Pexels ready (free real photos)")

    def _extract_search_keywords(self, prompt: str, topic_title: str = "") -> str:
        """
        Extract best search keywords from image prompt and topic title.
        Maps AI topics to good Pexels search terms.
        """
        combined = f"{topic_title} {prompt}".lower()

        keyword_map = {
            "agent": "autonomous robot AI technology",
            "agentic": "autonomous AI system technology",
            "rag": "data retrieval search technology dark",
            "attention": "neural network visualization dark",
            "context": "memory data technology abstract",
            "reasoning": "thinking brain AI dark background",
            "benchmark": "performance testing technology chart",
            "codex": "code programming developer dark screen",
            "llm": "language model AI chip technology",
            "multimodal": "computer vision AI eyes technology",
            "sparse": "network connections minimal dark",
            "transformer": "architecture blueprint technology dark",
            "fine-tuning": "precision engineering technology",
            "inference": "speed computing processor technology",
            "embedding": "vector space mathematics visualization",
            "openai": "artificial intelligence future technology",
            "anthropic": "AI safety research technology",
            "google": "technology research laboratory",
            "robotics": "robot arm automation factory",
            "autonomous": "self-driving automation technology"
        }

        # Find best matching keyword
        for key, search_term in keyword_map.items():
            if key in combined:
                return search_term

        # Default fallback
        return "artificial intelligence technology future"

    def generate_image(self, prompt: str, filename: str, topic_title: str = "") -> str:
        """
        Search and download relevant image from Pexels.
        Returns local file path on success, None on failure.
        """
        if not self.access_key:
            print("[WARN] No Pexels key — skipping image")
            return None

        try:
            # Get best search keywords
            search_query = self._extract_search_keywords(prompt, topic_title)
            print(f"[INFO] ImagenClient: Searching Pexels for '{search_query}'...")

            # Search Pexels for relevant photos
            search_response = requests.get(
                f"{self.base_url}/search",
                headers={
                    "Authorization": self.access_key
                },
                params={
                    "query": search_query,
                    "per_page": 10,
                    "orientation": "landscape",
                    "size": "large"
                },
                timeout=15
            )

            if search_response.status_code != 200:
                print(f"[ERROR] Pexels search failed: {search_response.status_code}")
                return self._get_fallback_image(filename)

            results = search_response.json().get("photos", [])

            if not results:
                print(f"[WARN] No results for '{search_query}' — trying broader search")
                return self._search_and_download(
                    "artificial intelligence technology",
                    filename
                )

            # Pick the best result (first one, highest relevance)
            best_photo = results[0]
            photo_url = best_photo["src"]["large"]
            photographer = best_photo["photographer"]
            photo_id = best_photo["id"]

            print(f"[INFO] Found photo by {photographer} (ID: {photo_id})")

            # Download the image
            return self._download_image(photo_url, filename, photographer)

        except Exception as e:
            print(f"[ERROR] Pexels search failed: {e}")
            return self._get_fallback_image(filename)

    def _search_and_download(self, query: str, filename: str) -> str:
        """Backup search with different query"""
        try:
            response = requests.get(
                f"{self.base_url}/search",
                headers={"Authorization": self.access_key},
                params={"query": query, "per_page": 5, "orientation": "landscape"},
                timeout=15
            )
            results = response.json().get("photos", [])
            if results:
                return self._download_image(
                    results[0]["src"]["large"],
                    filename,
                    results[0]["photographer"]
                )
            return None
        except:
            return None

    def _download_image(self, url: str, filename: str, photographer: str = "") -> str:
        import tempfile
        # Avoid duplicate extensions if filename already ends with .jpg
        clean_filename = filename if filename.endswith(".jpg") else f"{filename}.jpg"

        # Always use system temp dir — works on both Windows and Linux
        if os.name == 'nt':
            output_path = os.path.join(tempfile.gettempdir(), clean_filename)
        else:
            output_path = f"/tmp/{clean_filename}"

        print(f"[INFO] Saving image to: {output_path}")
        try:
            print(f"[INFO] Downloading image...")

            img_response = requests.get(url, timeout=30, stream=True)

            if img_response.status_code == 200:
                with open(output_path, "wb") as f:
                    for chunk in img_response.iter_content(chunk_size=8192):
                        f.write(chunk)

                file_size = os.path.getsize(output_path)
                print(f"[INFO] Image downloaded: {output_path}")
                print(f"[INFO] Size: {file_size} bytes | Photo by: {photographer}")
                return output_path

            else:
                print(f"[ERROR] Download failed: {img_response.status_code}")
                return None

        except Exception as e:
            print(f"[ERROR] Download error: {e}")
            return None

    def _get_fallback_image(self, filename: str) -> str:
        """Download a generic AI tech image from Pexels as fallback"""
        fallback_url = "https://images.pexels.com/photos/8386440/pexels-photo-8386440.jpeg?w=1024"
        print("[INFO] Using fallback Pexels image")
        return self._download_image(fallback_url, filename, "Pexels")


if __name__ == "__main__":
    print("=" * 50)
    print("POSTPILOT — Pexels Image Test")
    print("=" * 50)

    client = ImagenClient()

    if not client.access_key:
        print("❌ Add PEXELS_API_KEY to .env")
        print("Get free key at: pexels.com/api")
        exit(1)

    # Test with different topics
    test_cases = [
        ("cybersecurity AI diagram dark background", "test_cyber", "GPT-5.5-Cyber Security Model"),
        ("neural network machine learning visualization", "test_neural", "New LLM Research Paper"),
        ("robot automation future technology", "test_robot", "AI Agent Framework Released"),
    ]

    for prompt, fname, topic in test_cases:
        print(f"\nTesting: {topic}")
        result = client.generate_image(prompt, fname, topic)
        if result:
            print(f"[OK] Saved to: {result}")
        else:
            print(f"[FAIL] Failed")
        time.sleep(1)
