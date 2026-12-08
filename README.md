# Trivia & Blackjack Discord Bot

A Discord bot where players earn points by answering trivia questions and bet those points on blackjack.

| Part | Folder | What it does |
| --- | --- | --- |
| Relational database | `database/` | Stores each player's points (SQLite) |
| API | `api/` | FastAPI server that does all CRUD operations on the database and gets questions from Open Trivia DB |
| Discord bot | `bot/` | Handles slash commands on Discord and calls the API's endpoints |

The bot never touches the database directly. Everything goes through the API.

## Commands

- `/trivia <difficulty>`: answer a multiple-choice question. Right answers earn points, and wrong answers lose the same amount.

  | Difficulty | Points |
  | --- | --- |
  | Easy | ±10 |
  | Medium | ±20 |
  | Hard | ±30 |

- `/blackjack <wager>`: bet points you've earned. A win doubles your wager, a loss loses it, a tie changes nothing.
- `/points`: check your points.
- `/leaderboard`: top 10 players.

## Rules

- Points never drop below 0.
- Running out of time on a trivia question counts as a wrong answer, so there's no dodging hard questions.
- You can't bet more points than you have.
- You can't play two games at once.

## Database

`database/schema.sql` creates the `players` table:

| Column | Type | Notes |
| --- | --- | --- |
| user_id | INTEGER | Primary key (Discord user ID) |
| username | TEXT | Discord display name |
| points | INTEGER | Never below 0 |
| created_at | TEXT | When the player first played |

## API endpoints

| CRUD | Method | Endpoint | Used for |
| --- | --- | --- | --- |
| Create | POST | `/players` | adding a player the first time they use the bot |
| Read | GET | `/players/{user_id}` | `/points` and checking a player's balance before blackjack |
| Update | PATCH | `/players/{user_id}` | adding or subtracting points after trivia and blackjack |
| Delete | DELETE | `/players/{user_id}` | removing a player |
| Read | GET | `/leaderboard` | `/leaderboard` |
| Read | GET | `/trivia?difficulty=easy` | `/trivia` (gets a question from Open Trivia DB) |

While the API is running, open http://127.0.0.1:8000/docs to see and test every endpoint in the browser.

## Setup

1. Install Python 3.10 or newer, then install the packages from the project folder:
   ```
   pip install -r requirements.txt
   ```
2. Create a bot in the [Discord Developer Portal](https://discord.com/developers/applications), copy its token from the **Bot** tab, and paste only the token into a new file at `bot/token.txt`.
3. Invite the bot: **OAuth2 → URL Generator**, tick `bot` and `applications.commands`, then **Send Messages**, and open the generated link.

## Running

Use two terminals, both opened in the project folder.

Terminal 1, the API:
```
python api/main.py
```

Terminal 2, the bot:
```
python bot/bot.py
```

The database file is created automatically the first time the API starts.
