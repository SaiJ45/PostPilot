# tools/discord_bot.py
# Discord bot that handles post review and approval entirely inside Discord
# Uses discord.py with button interactions

import os
import asyncio
import aiohttp
import discord
from discord.ext import commands
from discord import app_commands
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")

DISCORD_BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN")
DISCORD_CHANNEL_ID = int(os.getenv("DISCORD_CHANNEL_ID", "0"))
FASTAPI_URL = os.getenv("FASTAPI_URL", "http://localhost:8000")

# Set up intents
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)


class ApprovalView(discord.ui.View):
    """Discord UI view with Approve and Skip buttons"""

    def __init__(self, post_id: str, post_text: str):
        super().__init__(timeout=86400)  # 24 hour timeout
        self.post_id = post_id
        self.post_text = post_text

    @discord.ui.button(
        label="✅ Approve & Post to LinkedIn",
        style=discord.ButtonStyle.success,
        custom_id="approve_post"
    )
    async def approve_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        """Handle approve button click"""
        await interaction.response.defer()

        # Disable buttons immediately
        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)

        # Show posting status
        status_msg = await interaction.followup.send(
            "⏳ Posting to LinkedIn...",
            ephemeral=False
        )

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{FASTAPI_URL}/api/posts/approve",
                    json={
                        "post_id": self.post_id,
                        "approved": True,
                        "edited_text": None,
                        "source": "discord"
                    },
                    timeout=aiohttp.ClientTimeout(total=120)
                ) as resp:
                    result = await resp.json()

            if result.get("status") in ["posted", "approved"]:
                await status_msg.edit(content=(
                    "🎉 **Posted to LinkedIn successfully!**\n"
                    f"Post ID: `{result.get('linkedin_post_id', 'N/A')}`\n"
                    "Check your LinkedIn profile now!"
                ))
            else:
                await status_msg.edit(content=(
                    f"⚠️ Approved but LinkedIn posting had an issue:\n"
                    f"`{result.get('error', 'Unknown error')}`\n"
                    "Check your terminal for details."
                ))

        except Exception as e:
            await status_msg.edit(
                content=f"❌ Error during posting: `{str(e)}`"
            )

    @discord.ui.button(
        label="✏️ Edit Post",
        style=discord.ButtonStyle.primary,
        custom_id="edit_post"
    )
    async def edit_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        """Handle edit button — opens a modal for editing"""
        modal = EditPostModal(self.post_id, self.post_text)
        await interaction.response.send_modal(modal)

    @discord.ui.button(
        label="❌ Skip Today",
        style=discord.ButtonStyle.danger,
        custom_id="skip_post"
    )
    async def skip_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        """Handle skip button"""
        await interaction.response.defer()

        # Disable all buttons
        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{FASTAPI_URL}/api/posts/skip",
                    json={"post_id": self.post_id, "source": "discord"}
                ) as resp:
                    await resp.json()

            await interaction.followup.send(
                "⏭️ Post skipped for today. See you tomorrow!"
            )

        except Exception as e:
            await interaction.followup.send(
                f"❌ Skip failed: `{str(e)}`"
            )


class EditPostModal(discord.ui.Modal, title="Edit LinkedIn Post"):
    """Modal popup for editing post text"""

    post_text_input = discord.ui.TextInput(
        label="Edit your post",
        style=discord.TextStyle.paragraph,
        placeholder="Edit the post text here...",
        required=True,
        max_length=3000
    )

    def __init__(self, post_id: str, current_text: str):
        super().__init__()
        self.post_id = post_id
        self.post_text_input.default = current_text

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer()

        edited_text = self.post_text_input.value

        status_msg = await interaction.followup.send(
            "⏳ Posting edited version to LinkedIn..."
        )

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{FASTAPI_URL}/api/posts/approve",
                    json={
                        "post_id": self.post_id,
                        "approved": True,
                        "edited_text": edited_text,
                        "source": "discord"
                    },
                    timeout=aiohttp.ClientTimeout(total=120)
                ) as resp:
                    result = await resp.json()

            if result.get("status") in ["posted", "approved"]:
                await status_msg.edit(content=(
                    "🎉 **Edited post published to LinkedIn!**\n"
                    "Check your LinkedIn profile now!"
                ))
            else:
                await status_msg.edit(content=(
                    f"⚠️ Posted with issues: `{result.get('error', 'Unknown')}`"
                ))

        except Exception as e:
            await status_msg.edit(content=f"❌ Error: `{str(e)}`")


async def sync_discord_message_status(post_id: str, status_text: str):
    """
    Look up the discord_message_id for post_id.
    Fetch the message from Discord, disable all buttons on the message's view,
    and update/append the status text to denote the action taken.
    """
    try:
        from api.database import get_db
        db = get_db()
        result = db.table('posts').select('discord_message_id').eq('id', post_id).execute()
        if not result.data or not result.data[0].get("discord_message_id"):
            print(f"[WARN] No discord_message_id found for post {post_id}")
            return

        msg_id = result.data[0]["discord_message_id"]
        if not msg_id:
            return

        channel = bot.get_channel(DISCORD_CHANNEL_ID)
        if not channel:
            print(f"[WARN] Discord channel {DISCORD_CHANNEL_ID} not found during status sync")
            return

        try:
            message = await channel.fetch_message(int(msg_id))
        except Exception as e:
            print(f"[WARN] Failed to fetch Discord message {msg_id}: {e}")
            return

        view = None
        if message.components:
            try:
                view = discord.ui.View.from_message(message)
                for item in view.children:
                    if isinstance(item, discord.ui.Button):
                        item.disabled = True
            except Exception as e:
                print(f"[WARN] Failed to disable buttons in view: {e}")

        if message.embeds:
            embed = message.embeds[0]
            has_status_field = False
            for idx, field in enumerate(embed.fields):
                if field.name == "Status":
                    embed.set_field_at(idx, name="Status", value=status_text, inline=False)
                    has_status_field = True
                    break
            if not has_status_field:
                embed.add_field(name="Status", value=status_text, inline=False)
            await message.edit(embed=embed, view=view)
        else:
            content = f"{message.content}\n\n**Status**: {status_text}"
            await message.edit(content=content, view=view)

        print(f"[INFO] Synced Discord message {msg_id} status to: {status_text}")
    except Exception as e:
        print(f"[WARN] Failed to sync Discord message status: {e}")


async def send_review_message(
    post_id: str,
    post_text: str,
    topic_title: str,
    score: int,
    image_path: str = None
):
    """
    Send post for review to Discord channel with approve/skip buttons.
    Called from the pipeline after post is generated.
    """
    channel = bot.get_channel(DISCORD_CHANNEL_ID)
    if not channel:
        print(f"[ERROR] Discord channel {DISCORD_CHANNEL_ID} not found")
        return

    # Build embed
    score_color = (
        discord.Color.green() if score >= 80
        else discord.Color.orange() if score >= 60
        else discord.Color.red()
    )

    embed = discord.Embed(
        title="📋 PostPilot — Daily Post Ready for Review",
        color=score_color
    )
    embed.add_field(name="Topic", value=topic_title, inline=False)
    embed.add_field(name="Engagement Score", value=f"{score}/100", inline=True)
    embed.add_field(name="Word Count", value=f"{len(post_text.split())} words", inline=True)
    embed.add_field(name="Post Preview", value=f"```{post_text[:500]}```", inline=False)
    embed.set_footer(text="PostPilot AI Agent • Click a button below to approve or skip")

    # Create approval buttons
    view = ApprovalView(post_id=post_id, post_text=post_text)

    sent_message = None
    # Send image if available
    if image_path and os.path.exists(str(image_path)):
        discord_file = discord.File(image_path, filename="post_image.jpg")
        sent_message = await channel.send(embed=embed, file=discord_file, view=view)
    else:
        sent_message = await channel.send(embed=embed, view=view)

    if sent_message:
        try:
            from api.database import get_db
            db = get_db()
            db.table('posts').update({"discord_message_id": str(sent_message.id)}).eq('id', post_id).execute()
            print(f"[INFO] Persisted discord_message_id {sent_message.id} to post {post_id}")
        except Exception as e:
            print(f"[ERROR] Failed to persist discord_message_id to DB: {e}")

    print(f"[INFO] Discord: Review message sent with buttons")


@bot.event
async def on_ready():
    print(f"[INFO] Discord bot logged in as {bot.user}")
    print(f"[INFO] Watching channel: {DISCORD_CHANNEL_ID}")


async def start_bot():
    """Start the Discord bot — call this from scheduler"""
    await bot.start(DISCORD_BOT_TOKEN)


if __name__ == "__main__":
    print("Starting PostPilot Discord bot...")
    asyncio.run(bot.start(DISCORD_BOT_TOKEN))
