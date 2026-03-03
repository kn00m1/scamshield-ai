"""
Cloud Tasks Callback Scheduler

Schedules delayed callbacks to be sent after conversation ends.
Each new message cancels the previous task and schedules a new one,
so the callback only fires after CALLBACK_DELAY_SECONDS of inactivity.
"""

import os
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from google.cloud import tasks_v2
from google.protobuf import timestamp_pb2

logger = logging.getLogger(__name__)

# Configuration
CALLBACK_DELAY_SECONDS = 10
QUEUE_NAME = "callback-queue"
LOCATION = "asia-south1"
PROJECT_ID = os.environ.get("FIREBASE_PROJECT_ID", "your-gcp-project-id")
CLOUD_TASKS_SA_EMAIL = f"{PROJECT_ID}@appspot.gserviceaccount.com"

# Lazy-initialized client
_tasks_client: Optional[tasks_v2.CloudTasksClient] = None


def _get_tasks_client() -> Optional[tasks_v2.CloudTasksClient]:
    """
    Get Cloud Tasks client with lazy initialization.

    Returns None if Cloud Tasks is unavailable (e.g., local testing).
    """
    global _tasks_client

    if _tasks_client is None:
        try:
            _tasks_client = tasks_v2.CloudTasksClient()
            logger.info("Cloud Tasks client initialized")
        except Exception as e:
            logger.warning(f"Cloud Tasks unavailable: {e}")
            return None

    return _tasks_client


def _sanitize_task_name(session_id: str) -> str:
    """
    Sanitize session ID for use in Cloud Tasks task name.

    Task names can only contain: letters, numbers, hyphens, underscores.
    """
    # Replace invalid characters with hyphens
    sanitized = ""
    for char in session_id:
        if char.isalnum() or char in "-_":
            sanitized += char
        else:
            sanitized += "-"
    return sanitized


def schedule_callback_task(session_id: str) -> bool:
    """
    Schedule a callback task to run after CALLBACK_DELAY_SECONDS.

    If a task already exists for this session, it is cancelled first.
    This ensures the callback only fires after conversation ends
    (defined as no messages for CALLBACK_DELAY_SECONDS).

    Args:
        session_id: The GUVI session ID

    Returns:
        True if task was scheduled successfully, False otherwise
    """
    client = _get_tasks_client()

    if client is None:
        logger.warning(f"Skipping task scheduling for {session_id} - Cloud Tasks unavailable")
        return False

    try:
        parent = client.queue_path(PROJECT_ID, LOCATION, QUEUE_NAME)
        sanitized_id = _sanitize_task_name(session_id)
        task_name = f"{parent}/tasks/callback-{sanitized_id}"

        # Cancel existing task if any (ignore errors - task may not exist)
        try:
            client.delete_task(name=task_name)
            logger.debug(f"Cancelled existing task for session {session_id}")
        except Exception:
            pass  # Task doesn't exist, that's fine

        # Calculate schedule time
        schedule_time = datetime.now(timezone.utc) + timedelta(seconds=CALLBACK_DELAY_SECONDS)
        timestamp = timestamp_pb2.Timestamp()
        timestamp.FromDatetime(schedule_time)

        # Build the callback URL
        callback_url = f"https://asia-south1-{PROJECT_ID}.cloudfunctions.net/send_delayed_callback"

        # Create the task with OIDC authentication
        task = {
            "name": task_name,
            "http_request": {
                "http_method": tasks_v2.HttpMethod.POST,
                "url": callback_url,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"sessionId": session_id}).encode(),
                "oidc_token": {
                    "service_account_email": CLOUD_TASKS_SA_EMAIL,
                    "audience": callback_url,
                },
            },
            "schedule_time": timestamp,
        }

        response = client.create_task(parent=parent, task=task)
        logger.info(f"Scheduled callback task for session {session_id} in {CALLBACK_DELAY_SECONDS}s")
        return True

    except Exception as e:
        logger.error(f"Failed to schedule callback task for {session_id}: {e}")
        return False


def cancel_callback_task(session_id: str) -> bool:
    """
    Cancel a pending callback task for a session.

    Args:
        session_id: The GUVI session ID

    Returns:
        True if task was cancelled (or didn't exist), False on error
    """
    client = _get_tasks_client()

    if client is None:
        return True  # Nothing to cancel

    try:
        parent = client.queue_path(PROJECT_ID, LOCATION, QUEUE_NAME)
        sanitized_id = _sanitize_task_name(session_id)
        task_name = f"{parent}/tasks/callback-{sanitized_id}"

        client.delete_task(name=task_name)
        logger.info(f"Cancelled callback task for session {session_id}")
        return True

    except Exception as e:
        # Task may not exist, which is fine
        logger.debug(f"Could not cancel task for {session_id}: {e}")
        return True
