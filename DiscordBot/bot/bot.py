"""
Trivia & Blackjack Discord bot (the client).

All data goes through the API. Start the API first (python api/main.py),
then run this file (python bot/bot.py).

Commands:
  /trivia <difficulty>  - answer a question. Easy +/-10, Medium +/-20, Hard +/-30
  /blackjack <wager>    - bet points. Win = double your wager, lose = lose it
  /points               - check your points
  /leaderboard          - top 10 players

Points can never go below 0.
"""

import asyncio
import os
import random

import discord
import requests
from discord import app_commands

API_URL = "http://127.0.0.1:8000"
POINTS = {"easy": 10, "medium": 20, "hard": 30}
TRIVIA_TIME = 30      # seconds to answer a question
BLACKJACK_TIME = 120  # seconds of inactivity before a blackjack hand is forfeited
NO_PINGS = discord.AllowedMentions.none()
API_DOWN = "The game server isn't responding right now. Try again in a bit."


def load_token():
    """
    Get the bot token from the DISCORD_TOKEN environment variable,
    or from token.txt in the same folder as this file.

    :return: The bot token
    """
    token = os.environ.get("DISCORD_TOKEN")
    if token:
        return token
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "token.txt")
    try:
        with open(path) as f:
            return f.read().strip()
    except FileNotFoundError:
        raise SystemExit("No token found. Put your bot token in token.txt next to bot.py.")


# API calls

def api_request(method, path, **kwargs):
    """
    Send a request to our API.

    :param method: 'GET', 'POST', or 'PATCH'
    :param path: Endpoint path, like '/players/123'
    :param kwargs: Extra arguments for requests (json=..., params=...)
    :return: (status code, JSON data), or (None, None) if the API can't be reached
    """
    url = f"{API_URL}{path}"
    try:
        response = requests.request(method, url, timeout=30, **kwargs)
    except requests.RequestException as e:
        print(f"Error contacting API: {e}")
        return None, None

    try:
        data = response.json()
    except ValueError:
        data = None
    return response.status_code, data


async def call_api(method, path, **kwargs):
    """
    Run api_request in a background thread so the bot doesn't freeze
    while waiting for the API.
    """
    return await asyncio.to_thread(api_request, method, path, **kwargs)


async def get_or_create_player(user):
    """
    Get a player from the API, creating them first if they're new.

    :param user: Discord user
    :return: Player dictionary, or None if the API is down
    """
    status, player = await call_api("GET", f"/players/{user.id}")
    if status == 200:
        return player

    if status == 404:
        status, player = await call_api(
            "POST", "/players", json={"user_id": user.id, "username": user.display_name}
        )
        if status == 201:
            return player

    return None


async def change_points(user_id, points_change):
    """
    Add or subtract points through the API.

    :return: The player's new point total, or None if it failed
    """
    status, player = await call_api(
        "PATCH", f"/players/{user_id}", json={"points_change": points_change}
    )
    return player["points"] if status == 200 else None


# bot

class GameBot(discord.Client):
    def __init__(self):
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)
        self.busy = set()  # IDs of users currently in a game

    async def setup_hook(self):
        await self.tree.sync()


bot = GameBot()


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (id {bot.user.id})")


# trivia

class TriviaView(discord.ui.View):
    def __init__(self, player, text, correct, answers, difficulty):
        super().__init__(timeout=TRIVIA_TIME)
        self.player = player
        self.text = text
        self.correct = correct
        self.value = POINTS[difficulty]
        self.done = False
        self.message = None

        for answer in answers:
            button = discord.ui.Button(label=answer[:80], style=discord.ButtonStyle.secondary)
            button.callback = self.make_callback(button, answer)
            self.add_item(button)

    def reveal(self, chosen=None):
        """Disable the buttons, turn the right answer green and a wrong pick red."""
        for item in self.children:
            item.disabled = True
            if item.label == self.correct[:80]:
                item.style = discord.ButtonStyle.success
            elif item is chosen:
                item.style = discord.ButtonStyle.danger

    def make_callback(self, button, answer):
        async def callback(interaction):
            if interaction.user.id != self.player.id:
                await interaction.response.send_message(
                    "That's not your question! Use `/trivia` to get your own.", ephemeral=True)
                return
            if self.done:
                return
            self.done = True
            self.stop()
            await interaction.response.defer()

            if answer == self.correct:
                total = await change_points(self.player.id, self.value)
                result = f"✅ Correct! **+{self.value}** points. You now have **{total}**."
            else:
                total = await change_points(self.player.id, -self.value)
                result = (f"❌ Wrong! The answer was **{self.correct}**. "
                          f"**-{self.value}** points. You now have **{total}**.")
            if total is None:
                result = API_DOWN
            bot.busy.discard(self.player.id)

            self.reveal(button)
            await interaction.edit_original_response(content=f"{self.text}\n\n{result}", view=self)
        return callback

    async def on_timeout(self):
        if self.done:
            return
        self.done = True
        total = await change_points(self.player.id, -self.value)
        bot.busy.discard(self.player.id)

        if total is None:
            result = API_DOWN
        else:
            result = (f"⏰ Time's up! The answer was **{self.correct}**. "
                      f"**-{self.value}** points. You now have **{total}**.")
        self.reveal()
        if self.message:
            await self.message.edit(content=f"{self.text}\n\n{result}", view=self)


@bot.tree.command(name="trivia", description="Answer a trivia question for points")
@app_commands.describe(difficulty="How hard the question is")
@app_commands.choices(difficulty=[
    app_commands.Choice(name="Easy (±10)", value="easy"),
    app_commands.Choice(name="Medium (±20)", value="medium"),
    app_commands.Choice(name="Hard (±30)", value="hard"),
])
async def trivia(interaction: discord.Interaction, difficulty: app_commands.Choice[str]):
    user = interaction.user
    if user.id in bot.busy:
        await interaction.response.send_message("Finish your current game first!", ephemeral=True)
        return
    bot.busy.add(user.id)

    try:
        await interaction.response.defer()  # getting a question can take a few seconds

        if await get_or_create_player(user) is None:
            bot.busy.discard(user.id)
            await interaction.followup.send(API_DOWN)
            return

        status, q = await call_api("GET", "/trivia", params={"difficulty": difficulty.value})
        if status != 200:
            bot.busy.discard(user.id)
            await interaction.followup.send("Couldn't get a trivia question right now, try again in a bit.")
            return

        diff = difficulty.value
        text = (f"**{user.display_name}**, {diff.capitalize()} question "
                f"({q['category']}) - worth ±{POINTS[diff]} points, "
                f"{TRIVIA_TIME}s to answer:\n\n**{q['question']}**")
        view = TriviaView(user, text, q["correct_answer"], q["answers"], diff)
        view.message = await interaction.followup.send(text, view=view, wait=True)
    except Exception:
        bot.busy.discard(user.id)
        raise


# blackjack

SUITS = ["♠", "♥", "♦", "♣"]
RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]


def new_deck():
    """
    :return: A shuffled 52-card deck as a list of (rank, suit) tuples
    """
    deck = [(rank, suit) for suit in SUITS for rank in RANKS]
    random.shuffle(deck)
    return deck


def hand_value(hand):
    """
    :param hand: List of (rank, suit) cards
    :return: Best blackjack total for the hand
    """
    total, aces = 0, 0
    for rank, _ in hand:
        if rank == "A":
            total += 11
            aces += 1
        elif rank in ("J", "Q", "K"):
            total += 10
        else:
            total += int(rank)
    # Count aces as 1 instead of 11 when needed
    while total > 21 and aces:
        total -= 10
        aces -= 1
    return total


def show(hand):
    """
    :return: The hand as text, like `A♠` `10♥`
    """
    return " ".join(f"`{rank}{suit}`" for rank, suit in hand)


class BlackjackView(discord.ui.View):
    def __init__(self, player, wager):
        super().__init__(timeout=BLACKJACK_TIME)
        self.player = player
        self.wager = wager
        self.deck = new_deck()
        self.hand = [self.deck.pop(), self.deck.pop()]
        self.dealer = [self.deck.pop(), self.deck.pop()]
        self.done = False
        self.message = None

    def render(self, result=None):
        """
        :param result: Result line to show at the end, or None while still playing
        :return: The game as message text
        """
        if result is None:
            dealer_line = f"{show(self.dealer[:1])} `??`"  # hide the dealer's second card
        else:
            dealer_line = f"{show(self.dealer)} (**{hand_value(self.dealer)}**)"
        text = (f"**{self.player.display_name}'s blackjack** - wager **{self.wager}**\n\n"
                f"Dealer: {dealer_line}\n"
                f"You: {show(self.hand)} (**{hand_value(self.hand)}**)")
        if result:
            text += f"\n\n{result}"
        return text

    async def finish(self):
        """
        Play out the dealer's hand and update points through the API.

        :return: The line of text describing the result
        """
        self.done = True
        self.stop()
        for item in self.children:
            item.disabled = True

        player_total = hand_value(self.hand)
        if player_total > 21:
            outcome, reason = "loss", "You busted!"
        else:
            # Dealer draws until 17 or higher
            while hand_value(self.dealer) < 17:
                self.dealer.append(self.deck.pop())
            dealer_total = hand_value(self.dealer)
            if dealer_total > 21:
                outcome, reason = "win", "Dealer busted!"
            elif player_total > dealer_total:
                outcome, reason = "win", "You beat the dealer!"
            elif player_total < dealer_total:
                outcome, reason = "loss", "Dealer wins."
            else:
                outcome, reason = "push", "It's a tie."

        change = {"win": self.wager, "loss": -self.wager, "push": 0}[outcome]
        total = await change_points(self.player.id, change)
        bot.busy.discard(self.player.id)
        if total is None:
            return f"{reason} {API_DOWN}"

        if outcome == "win":
            return f"🎉 {reason} You won **{self.wager}** points. You now have **{total}**."
        if outcome == "push":
            return f"🤝 {reason} You keep your wager. You have **{total}**."
        return f"💀 {reason} You lost **{self.wager}** points. You now have **{total}**."

    async def check_player(self, interaction):
        """Only the person who started the game can press its buttons."""
        if interaction.user.id != self.player.id:
            await interaction.response.send_message(
                "That's not your game! Use `/blackjack` to play.", ephemeral=True)
            return False
        return not self.done

    @discord.ui.button(label="Hit", style=discord.ButtonStyle.primary)
    async def hit(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self.check_player(interaction):
            return
        self.hand.append(self.deck.pop())
        if hand_value(self.hand) >= 21:  # bust, or 21 = automatically stand
            await interaction.response.defer()
            result = await self.finish()
            await interaction.edit_original_response(content=self.render(result), view=self)
        else:
            await interaction.response.edit_message(content=self.render(), view=self)

    @discord.ui.button(label="Stand", style=discord.ButtonStyle.secondary)
    async def stand(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self.check_player(interaction):
            return
        await interaction.response.defer()
        result = await self.finish()
        await interaction.edit_original_response(content=self.render(result), view=self)

    async def on_timeout(self):
        if self.done:
            return
        self.done = True
        for item in self.children:
            item.disabled = True
        total = await change_points(self.player.id, -self.wager)
        bot.busy.discard(self.player.id)
        lost = f"Wager of **{self.wager}** lost." if total is not None else API_DOWN
        if self.message:
            await self.message.edit(
                content=self.render(f"⏰ You walked away from the table. {lost}"), view=self)


@bot.tree.command(name="blackjack", description="Bet points on a hand of blackjack")
@app_commands.describe(wager="How many points to bet")
async def blackjack(interaction: discord.Interaction, wager: app_commands.Range[int, 1]):
    user = interaction.user
    if user.id in bot.busy:
        await interaction.response.send_message("Finish your current game first!", ephemeral=True)
        return
    bot.busy.add(user.id)

    try:
        await interaction.response.defer()

        player = await get_or_create_player(user)
        if player is None:
            bot.busy.discard(user.id)
            await interaction.followup.send(API_DOWN)
            return
        if wager > player["points"]:
            bot.busy.discard(user.id)
            await interaction.followup.send(
                f"You only have **{player['points']}** points. Play `/trivia` to earn more!")
            return

        view = BlackjackView(user, wager)

        # A natural blackjack on the deal ends the game right away
        if hand_value(view.hand) == 21 or hand_value(view.dealer) == 21:
            result = await view.finish()
            await interaction.followup.send(view.render(result), view=view)
            return

        view.message = await interaction.followup.send(view.render(), view=view, wait=True)
    except Exception:
        bot.busy.discard(user.id)
        raise


# points

@bot.tree.command(name="points", description="Check your points")
async def points(interaction: discord.Interaction):
    await interaction.response.defer()
    player = await get_or_create_player(interaction.user)
    if player is None:
        await interaction.followup.send(API_DOWN)
        return
    await interaction.followup.send(
        f"**{interaction.user.display_name}**, you have **{player['points']}** points.")


@bot.tree.command(name="leaderboard", description="Top 10 players")
async def leaderboard(interaction: discord.Interaction):
    await interaction.response.defer()
    status, rows = await call_api("GET", "/leaderboard")
    if status != 200:
        await interaction.followup.send(API_DOWN)
        return
    if not rows:
        await interaction.followup.send("Nobody has any points yet. Try `/trivia`!")
        return

    medals = ["🥇", "🥈", "🥉"]
    lines = []
    for i, row in enumerate(rows):
        place = medals[i] if i < 3 else f"**{i + 1}.**"
        lines.append(f"{place} <@{row['user_id']}> - {row['points']}")
    await interaction.followup.send(
        "🏆 **Leaderboard**\n" + "\n".join(lines), allowed_mentions=NO_PINGS)


bot.run(load_token())
