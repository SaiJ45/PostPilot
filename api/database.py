"""
api/database.py
---------------
This module is responsible for connecting to the Supabase database.
It runs once when the application starts (at import time), loads your
credentials from the .env file, and creates a single shared database
client that every endpoint in main.py will reuse.

SQL SCHEMA — run this once in your Supabase SQL Editor to create the table:
----------------------------------------------------------------------------
create table posts (
  id uuid default gen_random_uuid() primary key,
  topic_title text,
  topic_summary text,
  post_text text,
  hashtags text,
  image_url text,
  status text default 'pending',
  linkedin_post_id text,
  engagement_likes integer default 0,
  engagement_comments integer default 0,
  created_at timestamp default now(),
  posted_at timestamp,
  error_message text
);
----------------------------------------------------------------------------
"""

import os

import supabase
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Load environment variables from the .env file.
# Without this call, os.getenv() would only see variables that were already
# set in the shell — it would miss anything written in your .env file.
# This must happen before any os.getenv() calls below.
# ---------------------------------------------------------------------------
load_dotenv()

# ---------------------------------------------------------------------------
# Read the Supabase project URL from the environment.
# SUPABASE_URL looks like: https://<project-ref>.supabase.co
# It tells the SDK which Supabase project to connect to.
# ---------------------------------------------------------------------------
SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")

# ---------------------------------------------------------------------------
# Read the Supabase anonymous/service-role API key from the environment.
# SUPABASE_KEY is a long JWT string that authenticates our server with
# Supabase.  Keep it secret — never commit it to source control.
# ---------------------------------------------------------------------------
SUPABASE_KEY: str = os.getenv("SUPABASE_KEY", "")

# ---------------------------------------------------------------------------
# Guard: if either credential is missing or empty, raise a clear error now
# (at import time) rather than letting a confusing failure happen later when
# an endpoint tries to query the database.
# ---------------------------------------------------------------------------
if not SUPABASE_URL:
    raise ValueError(
        "SUPABASE_URL is missing or empty. "
        "Please set it in your .env file."
    )

if not SUPABASE_KEY:
    raise ValueError(
        "SUPABASE_KEY is missing or empty. "
        "Please set it in your .env file."
    )

# ---------------------------------------------------------------------------
# Create the Supabase client — once, at module load time.
# Storing it in a module-level variable (_client) means the SDK performs its
# setup work exactly once.  Every call to get_db() returns this same object,
# so no new connection overhead is paid per request.
# ---------------------------------------------------------------------------
_client: supabase.Client = supabase.create_client(SUPABASE_URL, SUPABASE_KEY)


# ---------------------------------------------------------------------------
# get_db() is the public interface for the rest of the application.
# Any module that needs to talk to Supabase should call get_db() to obtain
# the client, rather than importing _client directly.  This keeps the
# singleton pattern clean and makes it easy to swap the client in tests.
# ---------------------------------------------------------------------------
def get_db() -> supabase.Client:
    """
    Return the singleton Supabase client.

    Preconditions:  SUPABASE_URL and SUPABASE_KEY were non-empty strings
                    when this module was first imported.
    Postconditions: returns the exact same supabase.Client object that was
                    created at module load time (same identity every call).
    """
    return _client
