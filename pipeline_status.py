"""
pipeline_status.py
------------------
Shared module holding the mutable PIPELINE_STATUS dict.

Both api/main.py and lower-level modules (e.g. tools/gemini_client.py) import
this instead of reaching into each other, avoiding circular-import issues.
"""

PIPELINE_STATUS = {
    "status": "idle",
    "next_run": "09:00 AM",
    "last_run": None,
    "logs": []
}
