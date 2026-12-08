"""
Trivia & Blackjack API (the server).

The Discord bot never touches the database directly. It calls these
endpoints instead, and this API does all reading and writing.

Run it with:   python api/main.py
Then open:     http://127.0.0.1:8000/docs   to see and test every endpoint
"""

import random
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

import database
import trivia

app = FastAPI(
    title="Trivia & Blackjack API",
    description="Server for the Trivia & Blackjack Discord bot.",
)

# Create the database table if it doesn't exist yet
database.init_db()


# request bodies
# Pydantic checks these automatically and returns a 422 error for bad input.

class PlayerCreate(BaseModel):
    user_id: int
    username: str = Field(min_length=1, max_length=100)


class PointsUpdate(BaseModel):
    points_change: int


#  players CRUD

@app.post("/players", status_code=201)
def create_player(player: PlayerCreate):
    """CREATE a new player with 0 points."""
    new_player = database.create_player(player.user_id, player.username)
    if new_player is None:
        raise HTTPException(status_code=409, detail="Player already exists.")
    return new_player


@app.get("/players/{user_id}")
def get_player(user_id: int):
    """READ one player's points."""
    player = database.get_player(user_id)
    if player is None:
        raise HTTPException(status_code=404, detail="Player not found.")
    return player


@app.patch("/players/{user_id}")
def update_points(user_id: int, update: PointsUpdate):
    """UPDATE a player's points by adding points_change (never below 0)."""
    player = database.change_points(user_id, update.points_change)
    if player is None:
        raise HTTPException(status_code=404, detail="Player not found.")
    return player


@app.delete("/players/{user_id}")
def delete_player(user_id: int):
    """DELETE a player."""
    if not database.delete_player(user_id):
        raise HTTPException(status_code=404, detail="Player not found.")
    return {"message": "Player deleted."}


@app.get("/leaderboard")
def get_leaderboard():
    """READ the top 10 players by points."""
    return database.get_leaderboard(10)


# trivia

@app.get("/trivia")
def get_trivia(difficulty: Literal["easy", "medium", "hard"]):
    """Get one multiple-choice question from Open Trivia DB, answers shuffled."""
    questions = trivia.get_trivia_questions(amount=1, difficulty=difficulty, qtype="multiple")
    if not questions:
        raise HTTPException(status_code=503, detail="Couldn't get a question from Open Trivia DB.")

    q = questions[0]
    # Shuffle options
    answers = q["incorrect_answers"] + [q["correct_answer"]]
    random.shuffle(answers)

    return {
        "category": q["category"],
        "question": q["question"],
        "answers": answers,
        "correct_answer": q["correct_answer"],
    }


# Main execution block
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)