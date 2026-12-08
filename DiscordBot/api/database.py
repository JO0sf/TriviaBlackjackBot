import os
import sqlite3

# File locations
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "..", "database", "game.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "..", "database", "schema.sql")


def get_connection():
    """
    Open a connection to the SQLite database.

    :return: sqlite3 connection whose rows can be read like dictionaries
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """
    Create the table from schema.sql if it doesn't exist yet.
    """
    with open(SCHEMA_PATH) as f:
        schema = f.read()

    conn = get_connection()
    try:
        conn.executescript(schema)
        conn.commit()
    finally:
        conn.close()


def create_player(user_id, username):
    """
    Add a new player with 0 points.

    :param user_id: Discord user ID
    :param username: Discord display name
    :return: The new player as a dictionary, or None if they already exist
    """
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO players (user_id, username) VALUES (?, ?)",
            (user_id, username),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        # user_id is the primary key so this means the player already exists
        return None
    finally:
        conn.close()

    return get_player(user_id)


def get_player(user_id):
    """
    Look up one player.

    :param user_id: Discord user ID
    :return: Player dictionary, or None if not found
    """
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM players WHERE user_id = ?", (user_id,)
        ).fetchone()
    finally:
        conn.close()

    return dict(row) if row else None


def change_points(user_id, points_change):
    """
    Add or subtract points from a player. Points never go below 0.

    :param user_id: Discord user ID
    :param points_change: Points won (positive) or lost (negative)
    :return: Updated player dictionary, or None if not found
    """
    conn = get_connection()
    try:
        # keeps points from going below 0
        conn.execute(
            "UPDATE players SET points = MAX(0, points + ?) WHERE user_id = ?",
            (points_change, user_id),
        )
        conn.commit()
    finally:
        conn.close()

    return get_player(user_id)


def delete_player(user_id):
    """
    Delete a player.

    :param user_id: Discord user ID
    :return: True if a player was deleted, False if they didn't exist
    """
    conn = get_connection()
    try:
        cursor = conn.execute("DELETE FROM players WHERE user_id = ?", (user_id,))
        conn.commit()
        deleted = cursor.rowcount > 0
    finally:
        conn.close()

    return deleted


def get_leaderboard(limit=10):
    """
    Get the players with the most points.

    :param limit: How many players to return
    :return: List of player dictionaries, highest points first
    """
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM players WHERE points > 0 ORDER BY points DESC LIMIT ?",
            (limit,),
        ).fetchall()
    finally:
        conn.close()

    return [dict(row) for row in rows]