-- Database schema for the Trivia & Blackjack Discord bot.
-- The API runs this file automatically on startup, so the table is
-- created the first time the API starts.

-- One row for each Discord user who has played
CREATE TABLE IF NOT EXISTS players (
    user_id     INTEGER PRIMARY KEY,                          -- Discord user ID
    username    TEXT    NOT NULL,                             -- Discord display name
    points      INTEGER NOT NULL DEFAULT 0 CHECK (points >= 0),
    created_at  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
