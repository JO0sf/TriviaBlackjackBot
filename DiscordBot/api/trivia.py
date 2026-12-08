import html
import threading
import time

import requests

# Open Trivia DB only allows about 1 request every 5 seconds per IP,
# so requests wait their turn using this lock.
_lock = threading.Lock()
_last_request = 0.0


def get_trivia_questions(amount=10, category=None, difficulty=None, qtype=None):
    """
    Fetch trivia questions from the Open Trivia DB API.

    :param amount: Number of questions (1–50)
    :param category: Category ID
    :param difficulty: 'easy', 'medium', or 'hard'
    :param qtype: 'multiple' or 'boolean'
    :return: List of question dictionaries (empty list if something went wrong)
    """
    global _last_request

    # Validate amount
    if not (1 <= amount <= 50):
        raise ValueError("Amount must be an integer between 1 and 50.")

    # Base API URL
    url = "https://opentdb.com/api.php"

    # Build query parameters
    params = {"amount": amount}
    if category:
        params["category"] = category
    if difficulty:
        params["difficulty"] = difficulty.lower()
    if qtype:
        params["type"] = qtype.lower()

    with _lock:
        # Try up to 2 times in case we hit the rate limit
        for attempt in range(2):
            # Wait until 5 seconds have passed since the last request
            wait = 5.1 - (time.monotonic() - _last_request)
            if wait > 0:
                time.sleep(wait)
            _last_request = time.monotonic()

            try:
                response = requests.get(url, params=params, timeout=10)
                response.raise_for_status()
                data = response.json()
            except requests.RequestException as e:
                print(f"Error fetching trivia questions: {e}")
                return []

            # API response code handling (5 = rate limited, so try again)
            if data.get("response_code") == 5:
                continue
            if data.get("response_code") != 0:
                print(f"API returned error code: {data.get('response_code')}")
                return []
            break
        else:
            print("Still rate limited by Open Trivia DB.")
            return []

    # Decode HTML entities in questions/answers
    questions = []
    for item in data.get("results", []):
        questions.append({
            "category": html.unescape(item["category"]),
            "type": item["type"],
            "difficulty": item["difficulty"],
            "question": html.unescape(item["question"]),
            "correct_answer": html.unescape(item["correct_answer"]),
            "incorrect_answers": [html.unescape(ans) for ans in item["incorrect_answers"]]
        })

    return questions