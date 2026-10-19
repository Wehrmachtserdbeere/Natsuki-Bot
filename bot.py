__title__ = "NatsukiBot"
__description__ = "A general purpose Discord bot centered around Natsuki from Doki Doki Literature Club."
__author__ = "Strawberry Software"
__copyright__ = "Copyright 2019-2026"
__credits__ = [
    "Strawberry",
    "Vim - An old Friend of Strawberry's",
    "italy2003 (https://www.pixiv.net/en/users/66835722)"
    ]
__license__ = "MIT"
__version__ = "2.6.1"
__version_info__ = tuple(int(x) for x in __version__.split("."))
__maintainer__ = "Strawberry"
__status__ = "Development"
__repository__ = "https://github.com/Wehrmachtserdbeere/Natsuki-Bot"
__support_discord__ = "https://discord.gg/9EAGVZUt2Y" # EDIT THIS
__invite_link__ = "https://discord.com/api/oauth2/authorize?client_id=883082974252384277&permissions=8&scope=bot" # EDIT THIS

# bot.py

#
# Note to self: DO NOT ADD COGS, they break EVERYTHING! It is NOT worth it, no matter what people say!
#

import asyncio
from collections import defaultdict
import json
import math
import time
import tkinter
import aiohttp

if __name__ == "__main__":
    pass

import random
import os
import sys
import discord
from discord import app_commands
import discord.ext
import discord.utils
from oracle import oracle as oraclewords
from oracle_german import oracle_de as oracle_de_words
import functools
from discord.ext import commands
import eyed3
import datetime
from bs4 import BeautifulSoup
from discord.ext.commands import Context, Greedy
from typing import Optional, Literal
from datetime import datetime, timedelta, timezone
import re
from pathlib import Path
import yt_dlp
from datetime import date
from importlib.metadata import version
import logging
import requests
from datetime import timedelta
import json
import subprocess
from datetime import timedelta
import defusedxml.ElementTree as ET
import settings
import logging
from logging.handlers import RotatingFileHandler
from dotenv import load_dotenv
import sync_gist

load_dotenv()

# Settings
is_phone = settings.is_phone
ping_delay = settings.ping_delay
enable_ascii = settings.enable_ascii
print_guilds_connected = settings.print_guilds_connected
is_debugging = settings.is_debugging
DISCORD_FILE_LIMIT = settings.file_size_limit
waifugame_enabled = settings.enable_waifugame


# Ensure the logs folder exists
if not os.path.exists("logs"):
    os.makedirs("logs")

# Define log files and their paths
log_files = [
    "logs/error.log",           # Current log file
    "logs/error_1.log",         # Previous log
    "logs/error_2.log",         # Older log
    "logs/error_3.log"          # Oldest log
]

# Step 2: Rotate the log files (delete destination if it exists)
for i in range(len(log_files) - 1, 0, -1):
    src = log_files[i - 1]
    dst = log_files[i]
    if os.path.exists(src):
        if os.path.exists(dst):
            os.remove(dst)  # Remove the destination file before renaming
        os.rename(src, dst)


time_now = datetime.now().strftime("%H:%M:%S")
print(f"Bot Started at {time_now}")

client = commands.Bot(
    command_prefix="n!",
    description="A bot of the best character in DDLC!",
    status=discord.Status.online,
    case_insensitive=True,
    intents=discord.Intents.all()
    )

mp3_path = list(Path("/media/HDD/Alles/Alle Musik und Videos/RR/").rglob("*.mp3")) # <-- EDIT this to whatever folder your RR music is in.
folders = [
    "/media/HDD/Alles/Alle Musik und Videos/RR/", # <-- EDIT this to your RR music. RR = Real Rock.
    ""
]

last_stream_event = datetime.now(timezone.utc)

# For on_ready, so it only creates one single task.
has_started = False

@client.command()
@commands.guild_only()
@commands.is_owner()
@app_commands.default_permissions(manage_messages=True)
async def sync(
    interaction: discord.Interaction,
    ctx: Context,
    guilds: Greedy[discord.Object],
    spec: Optional[Literal["~", "*", "^"]] = None) -> None:
    """
    Manually sync the bot (True Natsukian only command)
    """
    if not check_user_is_true_natsukian(interaction.user.id, load_longterm_lists()):
        interaction.channel.send(
            content = "Cannot use command, you are not a Bot Admin.",
            delete_after = 5
            )
        return
    
    if not guilds:
        if spec == "~":
            synced = await ctx.bot.tree.sync(guild=ctx.guild)
        elif spec == "*":
            ctx.bot.tree.copy_global_to(guild=ctx.guild)
            synced = await ctx.bot.tree.sync(guild=ctx.guild)
        elif spec == "^":
            ctx.bot.tree.clear_commands(guild=ctx.guild)
            await ctx.bot.tree.sync(guild=ctx.guild)
            synced = []
        else:
            synced = await ctx.bot.tree.sync()

        await ctx.send(
            f"Synced {len(synced)} commands {'globally' if spec is None else 'to the current guild.'}"
        )
        return

    ret = 0
    for guild in guilds:
        try:
            await ctx.bot.tree.sync(guild=guild)
        except discord.HTTPException:
            pass
        else:
            ret += 1

    await ctx.send(f"Synced the tree to {ret}/{len(guilds)}.")

def shorten(string):
    """
    Replace spaces with underscores
    """
    return string.replace(" ", "_")

### Music

activity_json_file_path = "./activity_texts.json" # <-- EDIT this to your own path!

with open(activity_json_file_path, encoding = "utf8") as file:
    activity_text_data = json.load(file)

ffmpeg_options = {
    "before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
    'options': '-vn ',
}

ytdl_format_options = {
    'format': 'bestaudio/best/18', # Specific fallbacks
    'outtmpl': '%(extractor)s-%(id)s-%(title)s.%(ext)s',
    'restrictfilenames': True,
    'noplaylist': True,
    'nocheckcertificate': True,
    'ignoreerrors': True, # 27-Jul-26 - While remaking the play command, this was set from "False" to "True".
    'logtostderr': False,
    'quiet': True,
    'no_warnings': True,
    'default_search': 'auto',
    'source_address': '0.0.0.0',  # bind to ipv4 since ipv6 addresses cause issues sometimes
    "socket_timeout": 10,
    # Following added to avoid HTTPError 400 in some cases.
    "extractor_args": {
        "youtube": {
            "player_client": ["android"]
        }
    },
}

ytdl = yt_dlp.YoutubeDL(ytdl_format_options) # type: ignore

# Add bot version to the error logger
class VersionLoggerAdapter(logging.LoggerAdapter):
    def process(self, msg, kwargs):
        return f"[Bot Version {__version__}] || {msg}", kwargs

logging.basicConfig(
    level = logging.DEBUG if is_debugging else logging.ERROR,
    format = "%(levelname)s || %(asctime)s || %(filename)s:%(lineno)d || %(message)s",
    handlers = [
        RotatingFileHandler(
            log_files[0], maxBytes=5 * 1024 * 1024, backupCount=3  # 5 MB size limit for logs
        )
    ]
)

logger = VersionLoggerAdapter(logging.getLogger(__name__), {})


class YTDLSource(discord.PCMVolumeTransformer):
    def __init__(self, source, *, data, volume=0.5):
        super().__init__(source, volume)

        self.data = data

        self.title = data.get('title')
        self.url = data.get('url')

    @classmethod
    async def from_url(cls, url, *, loop=None, stream=True):
        loop = loop or asyncio.get_event_loop()
        data = await loop.run_in_executor(None, lambda: ytdl.extract_info(url, download=False))

        if 'entries' in data:
            # take first item from a playlist
            data = data['entries'][0]

        filename = data['url'] if stream else ytdl.prepare_filename(data)
        return cls(discord.FFmpegPCMAudio(filename, **ffmpeg_options), data=data)

def endSong(guild, path):
    os.remove(path)


def search(query):
    with yt_dlp.YoutubeDL({'format': 'bestaudio', 'noplaylist':'True'}) as ydl:
        try: requests.get(query)
        except: info = ydl.extract_info(f"ytsearch:{query}", download=False)['entries'][0]
        else: info = ydl.extract_info(query, download=False)
    return (info, info['url'], info['title'], info['duration'], info['thumbnail'])




### End of Music



print("Initializing...")

# Load blacklist data from a JSON file
def load_longterm_lists(filename="./longterm_lists.json") -> json:
    '''Load data from a file.'''
    with open(filename, 'r') as file:
        return json.load(file)

# Check if user is in blacklist and return details
def check_user_in_blacklist(user_id : int, blacklist_data : json) -> tuple[int, str] | bool:
    """Returns user ID and Blacklist Reason if found. Else returns a bool "False".

    Args:
        user_id (int): The User's ID, as integer.
        blacklist_data (json): The entire JSON, generally called with `load_longterm_lists()`.

    Returns:
        When `user_id` is found, returns `tuple[User ID (int), Reason (str)]`. Else, returns `False`.
    """
    for entry in blacklist_data['blacklist']:
        if entry['uid'] == user_id:
            return entry['uid'], entry['reason']
    return False

# Check if True Natsukian
def check_user_is_true_natsukian(userid : int, natsukian_data : json) -> str | bool:
    '''Returns user ID if found. Else returns a bool "False"'''
    for entry in natsukian_data['true_natsukians']:
        if str(entry) == str(userid):
            return str(entry)
    return False

# Save data to JSON file
def save_data(data, filename="./longterm_lists.json"):
    '''Save data to a JSON file.'''
    with open(filename, 'w') as file:
        json.dump(data, file, indent=4)

# For activity-related things. Discord shows "status" to users, despite it being Activities.
class NatsukiActivity:
    '''Represents a collection of activity-related things.'''
    
    def set_random_activity(activity_text_data : str):
        '''Set a random activity, defaults to "Chilling" if "activity_text_data" is faulty.'''
        try:
            activity_text = random.choice(activity_text_data["default"])
            activity = discord.CustomActivity(
                type = discord.ActivityType.custom,
                name = "Custom Status", # Does nothing, but is required.
                state = activity_text,
            )
        except:
            activity = discord.CustomActivity(
                type = discord.ActivityType.custom,
                name = "Custom Status", # Does nothing, but is required.
                state = "Chilling",
            )
        asyncio.create_task(client.change_presence(
            activity = activity
        ))
    
    def set_voice_activity(activity_text_data : str):
        '''Sets a random voice-related activity'''
        try:
            activity_text = random.choice(activity_text_data["voice"])
            activity = discord.CustomActivity(
                type = discord.ActivityType.custom,
                name = "Custom Status", # Does nothing, but is required.
                state = activity_text,
            )
        except:
            activity = discord.CustomActivity(
                type = discord.ActivityType.custom,
                name = "Custom Status", # Does nothing, but is required.
                state = "Speaking",
            )
        asyncio.create_task(client.change_presence(
            activity = activity
        ))
    
    def set_streaming_activity(activity_text_data : str):
        '''Sets a random streaming-related (i.E. streaming music) activity'''
        try:
            activity_text = random.choice(activity_text_data["streaming"])
            activity = discord.CustomActivity(
                type = discord.ActivityType.custom,
                name = "Custom Status", # Does nothing, but is required.
                state = activity_text,
            )
        except:
            activity = discord.CustomActivity(
                type = discord.ActivityType.custom,
                name = "Custom Status", # Does nothing, but is required.
                state = "Streaming",
            )
        asyncio.create_task(client.change_presence(
            activity = activity
        ))

# Because I often accidentally write the wrong name.
NatsukiStatus = NatsukiActivity

@client.tree.command(name="cute")                                                   # n!you_are_cute
async def you_are_cute(interaction: discord.Interaction) -> None:
    """ Tell me I'm cute """

    blacklist_data = load_longterm_lists()
    result = check_user_in_blacklist(interaction.user.id, blacklist_data)
    
    if result:
        uid, reason = result
        await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
    else:        
        await interaction.response.send_message("I'm NOT cute!!!")


@client.tree.command(name="ping")                                  # n!ping
async def ping(interaction: discord.Interaction) -> None:
    """ Get my Ping """
    await interaction.response.send_message(f"Pong! `{(client.latency * 100):.3f}ms`")



# These commands point to a local folder.
if not is_phone:
    @client.tree.command(name="img")                                   # Natsuki image from "Natsuki Worship" <-- Oh wow this is an old comment! Has to be from 2019! Thank God I don't store my images on Discord anymore :P.
    async def img(interaction: discord.Interaction) -> None:
        """ Send an image of Natsuki """

        blacklist_data = load_longterm_lists()
        result = check_user_in_blacklist(interaction.user.id, blacklist_data)

        if result:
            uid, reason = result
            await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
        else: 
            imgimg = "/media/HDD/Alles/Alle Bilder/DDLC/" + random.choice(os.listdir("/media/HDD/Alles/Alle Bilder/DDLC")) # <-- EDIT this to any path with images you like.
            await interaction.response.send_message(file=discord.File(imgimg))


    @client.tree.command(name="shdf")                                   # Get image <-- Can ignore unless you find a meaning behind "shdf", I don't remember.
    async def shdf(interaction: discord.Interaction):
        """ Send an SHDF image """

        blacklist_data = load_longterm_lists()
        result = check_user_in_blacklist(interaction.user.id, blacklist_data)

        if result:
            uid, reason = result
            await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
        else: 
            shdfimg = "/media/HDD/Alles/Alle Bilder/Anime People doing Wholesome Thing/" + random.choice(os.listdir("/media/HDD/Alles/Alle Bilder/Anime People doing Wholesome Thing")) # <-- EDIT this to any path with images you like.
            await interaction.response.send_message(file=discord.File(shdfimg))
    
    @client.tree.command(name="fate")                           # Fate image
    async def fate(interaction: discord.Interaction):
        """ Get an image of the anime \"Fate\" """
        blacklist_data = load_longterm_lists()
        result = check_user_in_blacklist(interaction.user.id, blacklist_data)
        
        if result:
            uid, reason = result
            await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
        else:
            fateimg = "/media/HDD/Alles/Alle Bilder/Fate/" + random.choice(os.listdir("/media/HDD/Alles/Alle Bilder/Fate")) # <-- EDIT this if you have a folder for Fate images.
            await interaction.response.send_message(file=discord.File(fateimg))
    
    
    @client.tree.command(name="tanya")                           # Tanya image from
    async def tanya(interaction: discord.Interaction):
        """ Get an image of Tanya von Degurechaff """
        blacklist_data = load_longterm_lists()
        result = check_user_in_blacklist(interaction.user.id, blacklist_data)
        
        if result:
            uid, reason = result
            await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
        else:
            tanyaimg = "/media/HDD/Alles/Alle Bilder/Tanya Degurechaff/" + random.choice(os.listdir("/media/HDD/Alles/Alle Bilder/Tanya Degurechaff")) # <-- EDIT this if you have a folder for images of anything called "tanya".
            await interaction.response.send_message(file=discord.File(tanyaimg))


    @client.tree.command(name="tomboy")                                   # Get image
    async def tomboy(interaction: discord.Interaction):
        """Mmm tomboy abs yummy licky """
        blacklist_data = load_longterm_lists()
        result = check_user_in_blacklist(interaction.user.id, blacklist_data)

        if result:
            uid, reason = result
            await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
        else:
            tomboyimg = "/media/HDD/Alles/Alle Bilder/Anime Tomboys//" + random.choice(os.listdir("/media/HDD/Alles/Alle Bilder/Anime Tomboys")) # <-- EDIT this to your Anime Tomboys folder. I know you have one.
            await interaction.response.send_message(file=discord.File(tomboyimg))


    @client.tree.command(name="rem")
    async def rem(interaction: discord.Interaction):
        """ Get an image of Rem """
        blacklist_data = load_longterm_lists()
        result = check_user_in_blacklist(interaction.user.id, blacklist_data)

        if result:
            uid, reason = result
            await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
        else:
            remimg = "/media/HDD/Alles/Alle Bilder/Rem//" + random.choice(os.listdir("/media/HDD/Alles/Alle Bilder/Rem//")) # <-- EDIT this to images of Rem.
            await interaction.response.send_message(file=discord.File(remimg))


    @client.tree.command(name="klk")
    async def klk(interaction: discord.Interaction):
        """ Get an image of Kill la Kill """
        blacklist_data = load_longterm_lists()
        result = check_user_in_blacklist(interaction.user.id, blacklist_data)

        if result:
            uid, reason = result
            await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
        else:
            klkimg = "/media/HDD/Alles/Alle Bilder/Kill la Kill/" + random.choice(os.listdir("/media/HDD/Alles/Alle Bilder/Kill la Kill")) # <-- EDIT this to Kill La Kill images.
            await interaction.response.send_message(file=discord.File(klkimg))


    @client.tree.command(name="rmeme")
    async def rmeme(interaction: discord.Interaction):
        """ Get one of Strawb's memes """
        blacklist_data = load_longterm_lists()
        result = check_user_in_blacklist(interaction.user.id, blacklist_data)

        if result:
            uid, reason = result
            await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
        else:
            await interaction.response.defer()
            try:
                mp4 = "/media/HDD/Alles/Alle Musik und Videos/" + random.choice(os.listdir("/media/HDD/Alles/Alle Musik und Videos/Alle Musik und Videos")) # <-- EDIT this to a path with video memes.
                await interaction.followup.send(file=discord.File(mp4))
            except discord.errors.HTTPException:
                await interaction.followup.send("File too large, try again.")
            except PermissionError:
                await interaction.followup.send("Permission denied; Folder was auto-blocked, please try again.")
    

    @client.tree.command(name="rr")                                       # EDIT this away if you don't have RR or NS music. RR here means Real Rock, and I forgot what NS stood for.
    async def rr(interaction: discord.Interaction):
        """ Get a NS song (Most likely German) """
        blacklist_data = load_longterm_lists()
        result = check_user_in_blacklist(interaction.user.id, blacklist_data)

        if result:
            uid, reason = result
            await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
        else:
            await interaction.response.defer()
            try:
                mp3 = random.choice(mp3_path)
                try:
                    audiofile = eyed3.load(mp3)
                    try:
                        audTitle = audiofile.tag.title
                    except AttributeError:
                        audTitle = "Unknown Title"
                    try:
                        audArt = audiofile.tag.artist
                    except AttributeError:
                        audArt = "Unknown Artist"
                    try:
                        audAlbum = audiofile.tag.album
                    except AttributeError:
                        audAlbum = "Unknown Album"
                    await interaction.followup.send(f"Song: {audTitle} | Artist: {audArt} | Album: {audAlbum}", file=discord.File(mp3))
                    print(f"RR music -- {mp3}")
                except discord.errors.HTTPException:
                    await interaction.followup.send("File too large, try again.")
                except PermissionError:
                    await interaction.followup.send("Permission denied; Folder was probably auto-blocked.")
            except OSError as e:
                logger.error(f"[v{__version__}] || OSError: {e}")
                await interaction.followup.send("An error occoured, please try again.")


    @client.tree.command(name="christ_chan")
    async def christ_chan(interaction: discord.Interaction):
        """ Get an image of Christ-Chan """
        blacklist_data = load_longterm_lists()
        result = check_user_in_blacklist(interaction.user.id, blacklist_data)

        if result:
            uid, reason = result
            await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
        else:
            chrImg = "/media/HDD/Alles/Alle Bilder/Christ-chan/" + random.choice(os.listdir("/media/HDD/Alles/Alle Bilder/Christ-chan/")) # <-- EDIT this to a path with images of Christ Chan. Not to be confused with Chris Chan.
            await interaction.response.send_message(file=discord.File(chrImg))


    @client.tree.command(name="chan")
    async def chan(interaction: discord.Interaction):
        """ Get an image of another Chan """
        blacklist_data = load_longterm_lists()
        result = check_user_in_blacklist(interaction.user.id, blacklist_data)

        if result:
            uid, reason = result
            await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
        else:
            chanImg = "/media/HDD/Alles/Alle Bilder/Other Chans" + random.choice(os.listdir("/media/HDD/Alles/Alle Bilder/Other Chans/")) # <-- EDIT this to a path with images of other -chan characters.
            await interaction.response.send_message(file=discord.File(chanImg))


    @client.tree.command(name="megu")
    async def megu(interaction: discord.Interaction):
        """ Get an image of Megumin """
        blacklist_data = load_longterm_lists()
        result = check_user_in_blacklist(interaction.user.id, blacklist_data)

        if result:
            uid, reason = result
            await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
        else:
            chanImg = "/media/HDD/Alles/Alle Bilder/Megumin/" + random.choice(os.listdir("/media/HDD/Alles/Alle Bilder/Megumin")) # <-- EDIT this to a path with Megumin images.
            await interaction.response.send_message(file=discord.File(chanImg))


B = ":black_large_square:"
b = B
W = ":white_large_square:"
w = W
R = ":red_square:"
r = R


@client.tree.command(name="draw")
async def draw(
    interaction: discord.Interaction,
    drawmessage: str):
    """ Draw something with B, W, R, and . """
    blacklist_data = load_longterm_lists()
    result = check_user_in_blacklist(interaction.user.id, blacklist_data)
    
    if result:
        uid, reason = result
        await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
    else: 
        drawfinalmessage = []

        for char in drawmessage:
            if char == "B" or char == "b":
                drawfinalmessage.append(str(B))
            elif char == "W" or char == "w":
                drawfinalmessage.append(str(W))
            elif char == "R" or char == "r":
                drawfinalmessage.append(str(R))
            elif char == ".":
                drawfinalmessage.append("\n")
        finalmessage = ''.join(drawfinalmessage)

        if len(finalmessage) <= 2000:
            await interaction.response.send_message(finalmessage)
        else:
            await interaction.response.send_message("Message too long. It has to be ~100 characters or less.\nBecause Discord Emojis vary in string sizes, it may be more or less than 100.")


# Oracle
@client.tree.command(name="oracle")
async def oracle(
    interaction: discord.Interaction,
    amount_of_letters: int):
    """ Terry A. Davis' Oracle """
    blacklist_data = load_longterm_lists()
    result = check_user_in_blacklist(interaction.user.id, blacklist_data)
    
    if result:
        uid, reason = result
        await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
    else: 
        await interaction.response.send_message(functools.reduce(lambda line, word: line + f"{word} ", (random.choice(oraclewords) for _ in range(amount_of_letters)), str()))


# Oracle German
@client.tree.command(name="oracle_ger")
async def oracle_ger(
    interaction: discord.Interaction,
    amount_de: int):
    """ Terry A. Davis' Oracle but in German """
    blacklist_data = load_longterm_lists()
    result = check_user_in_blacklist(interaction.user.id, blacklist_data)
    
    if result:
        uid, reason = result
        await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
    else:
        await interaction.response.send_message(functools.reduce(lambda line, word: line + f"{word} ", (random.choice(oracle_de_words) for _ in range(amount_de)), str()))



@client.tree.command(name="safe")
@app_commands.describe(tags = "Enter tags in a `tag 1, tag 2 (series name), -banned tag, *wildcard` format")
async def safe(
    interaction: discord.Interaction,
    tags: str):
    """ Get an image from Safebooru """
    blacklist_data = load_longterm_lists()
    result = check_user_in_blacklist(interaction.user.id, blacklist_data)
    if result:
        uid, reason = result
        await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
    else:
        try:
            ctxtags1 = tags.replace(", ", "+")
            ctxtags = ctxtags1.replace(" ", "_")
            urlSafePre = "https://safebooru.org/index.php?page=dapi&s=post&q=index&tags=" + ctxtags + "rating:s"
            async with aiohttp.ClientSession() as session:
                async with session.get(urlSafePre) as response:
                    html = await response.text()
            soup = BeautifulSoup(html, 'html.parser')
            file_urls = []
            file_urls_length = 0
            source = []
            for post in soup.find_all('post'):
                file_urls.append(post.get('file_url'))
                file_urls_length += 1
                source.append(post.get('id'))
            the_url_num = random.randint(0, file_urls_length - 1)
            the_url = file_urls[the_url_num]
            await interaction.response.send_message(str(the_url) + f"\nTags recorded: `{ctxtags}`\nID: {source[the_url_num]} | Found `{file_urls_length - 1}` other entries.")
            print(
                f"Someone has searched for \"{tags}\"\nThis has resulted in the bot sending this link: [ {urlSafePre} ]")
        except IndexError:
            await interaction.response.send_message(f"No results found for {tags}.")


@client.tree.command(name="gelbooru")
@app_commands.describe(tags = "Enter tags in a `tag 1, tag 2 (series name), -banned tag, *wildcard` format")
@app_commands.describe(nsfw = "Filter ratings. Default: `Safe`")
@app_commands.describe(gendered = "Filter `Female Only`, `Male Only`, or `Any` images. Default: `Any`")
async def gel(
    interaction: discord.Interaction,
    tags: str,
    nsfw: Literal['safe', 'safe and questionable', 'questionable', 'explicit only', 'all'] = 'safe',
    gendered: Literal['Female Only', 'Male Only', 'Any'] = 'Any'):
    """ Get an image from Gelbooru (SFW only) """
    blacklist_data = load_longterm_lists()
    result = check_user_in_blacklist(interaction.user.id, blacklist_data)
    if result:
        uid, reason = result
        await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
        return
    elif not interaction.channel.nsfw and nsfw.lower() in ['questionable', 'explicit only', 'all']:
        await interaction.response.send_message(f"Could not run command! This command is for channels marked NSFW only!")
        return
    else:
        urlSafePre = ""
        try:
            print(tags)
            await interaction.response.defer()
            ctxtags3 = tags.replace(", ", "+")
            ctxtags2 = ctxtags3.replace(" ", "_")
            print(ctxtags2)
            if nsfw == 'safe':  # Safe only
                urlSafePre = "https://gelbooru.com/index.php?page=dapi&s=post&q=index&tags=" + ctxtags2 + "+-transgender+-transgender_flag+-transgender_colors+-transsexual+-rating:questionable+-rating:explicit"
            elif nsfw == 'safe and questionable':  # All except explicit
                urlSafePre = "https://gelbooru.com/index.php?page=dapi&s=post&q=index&tags=" + ctxtags2 + "+-transgender+-transgender_flag+-transgender_colors+-transsexual+-rating:explicit"
            elif nsfw == 'all':  # All
                urlSafePre = "https://gelbooru.com/index.php?page=dapi&s=post&q=index&tags=" + ctxtags2 + "+-transgender+-transgender_flag+-transgender_colors+-transsexual"
            elif nsfw == 'explicit only':  # Explicit only
                urlSafePre = "https://gelbooru.com/index.php?page=dapi&s=post&q=index&tags=" + ctxtags2 + "+-transgender+-transgender_flag+-transgender_colors+-transsexual+rating:explicit"
            elif nsfw == 'questionable':  # Questionable only
                urlSafePre = "https://gelbooru.com/index.php?page=dapi&s=post&q=index&tags=" + ctxtags2 + "+-transgender+-transgender_flag+-transgender_colors+-transsexual+rating:questionable"
            if gendered == 'Female Only':
                urlSafePre += "+-1boy+-2boys+-3boys+-4boys+-5boys+-6%2bboys+-penis+-multiple_penises+-muscular_male+-male_focus+-multiple_boys+-futanari+-futa_only+-yaoi"
            elif gendered == 'Male Only':
                urlSafePre += "+-1girl+-2girls+-3girls+-4girls+-5girls+-6%2bgirls+-vagina+-futanari"
            else:
                pass
            async with aiohttp.ClientSession() as session:
                async with session.get(urlSafePre) as response:
                    html = await response.text()
            soup = BeautifulSoup(html, 'html.parser')
            gel_file_urls = []
            gel_file_ratings = []
            source = []
            gel_file_urls_length = 0
            for post in soup.find('posts').find_all('post'):
                # if post.find('rating').get_text().strip().lower() == "general":
                gel_file_urls.append(post.find('file_url').get_text())
                gel_file_ratings.append(post.find('rating').get_text())
                source.append(post.find('id').get_text())
                gel_file_urls_length += 1
            the_url_num = random.randint(0, gel_file_urls_length - 1)
            the_url = gel_file_urls[the_url_num]
            if gel_file_ratings[the_url_num] == 'explicit' or gel_file_ratings[the_url_num] == 'questionable':
                await interaction.followup.send("|| " + str(the_url) + f" ||\nTags recorded: `{ctxtags2}`\nUser searched for: `{nsfw}`\nID: `{source[the_url_num]}`\nFound `{gel_file_urls_length - 1}` other entries.")
            else:
                await interaction.followup.send(str(the_url) + f"\nTags recorded: `{ctxtags2}`\nUser searched for: `{nsfw}`\nID: `{source[the_url_num]}`\nFound `{gel_file_urls_length - 1}` other entries.")
            print(
                f"Someone has searched for \"{tags}\"\nThis has resulted in the bot sending this link: [ {urlSafePre} ]\nThe ID of the post is `{source[the_url_num]}`\n"
                f"This is the link sent: -# {the_url} #-")
        except IndexError or discord.app_commands.errors.CommandInvokeError:
            await interaction.followup.send(f"No results found for `{tags}`.")
        except ValueError:
            await interaction.followup.send(f"Something went wrong. Please check the spelling of each tag and try again.\nPlease check Gelbooru if it s down or if it shows results at all.\nTags used: `{tags.replace('+', ', ')}`")


@client.tree.command(name="rule34xxx")
@app_commands.describe(tags = "Enter tags in a `tag 1, tag 2 (series name), -banned tag, *wildcard` format")
@app_commands.describe(gendered = "Filter `Female Only`, `Male Only`, or `Any` images. Default: `Any`")
@app_commands.describe(blacklists = "Preset Blacklists for various tags considered NSFL or disgusing. Default: Use All Presets")
@app_commands.describe(allow_ai = "Dis/Allow images generated by AI. Default: `False`")
@app_commands.describe(allow_3d = "Dis/Allow '3d' images. Default: `False`")
async def rule34xxx(
    interaction: discord.Interaction,
    tags: str,
    gendered: Literal['Female Only', 'Male Only', 'Any'] = 'Any',
    blacklists: Literal['Guro', 'Futa', 'Scat', 'Guro and Futa', 'Guro and Scat', 'Scat and Futa', 'Guro, Scat and Futa', 'None'] = 'Guro, Scat and Futa',
    allow_lolis: bool = True,
    allow_obesity: bool = False,
    allow_ai: bool = False,
    allow_3d: bool = False):
    """
    Get an image from rule34.xxx (NSFW very likely)\n
    `tags` defines tags. Follow this format: `tag_1, tag_2, -banned_tag, *wild_card`
    """
    blacklist_data = load_longterm_lists()
    result = check_user_in_blacklist(interaction.user.id, blacklist_data)

    female_only = "+-1boy+-2boys+-3boys+-4boys+-5boys+-6%2bboys+-penis+-multiple_penises+-muscular_male+-male_focus+-multiple_boys+-yaoi"
    male_only = "+-1girl+-2girls+-3girls+-4girls+-5girls+-6%2bgirls+-vagina"
    guro = "+-guro+-gore+-death+-murder+-beaten+-decapitated_head+-decapitation+-female_death+-necrophilia+-ryona+-severed_head+-skullfuck+-skull_fucking+-snuff"
    futa = "+-futa+-futadom+-dickgirl+-shemale+-newhalf+-gynomorph+-cuntboy+-hermaphrodite+-intersex+-futa_only"
    scat = "+-scat+-shit+-scat_inflation+-poop+-pooping+-defecating+-shitting_self+-fart+-farting+-fart_cloud+-fart_fetish+-hyper_fart"
    loli = "+-loli+-shota+-lolicon+-shotacon"
    obesity = "+-huge_ass+-hyper_ass+-giant_ass+-gigantic_breasts+-enormous_breasts+-massive_breasts+-colossal_breasts+-astronomical_breasts+-obese+-fat+-fat_man+-fat_woman+-plump"
    ai_tags = "+-ai_generated+-ai_*"
    tags_3d = "+-3d+-3d_(artwork)+-3d_(gif)+-3d_(animation)+-3d_artwork+-3d_background+-3d_custom_girl"

    if result:
        uid, reason = result
        await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
        return
    elif not interaction.channel.nsfw:
        await interaction.response.send_message(f"Could not run command! This command is for channels marked NSFW only!")
        return
    else:
        pass
    
    #try:
    print(tags)
    await interaction.response.defer()
    ctxtags3 = tags.replace(", ", "+")
    ctxtags2 = ctxtags3.replace(" ", "_")
    print(ctxtags2)
    r34xxx_url_pre = 'https://api.rule34.xxx/index.php?page=dapi&s=post&q=index&tags=' + ctxtags2
    
    #Gender Tags
    if gendered == 'Female Only':
        r34xxx_url_pre = r34xxx_url_pre + female_only
    elif gendered == 'Male Only':
        r34xxx_url_pre = r34xxx_url_pre + male_only

    # Disgusting Tags
    if blacklists == 'Guro':
        r34xxx_url_pre = r34xxx_url_pre + guro
    elif blacklists == 'Futa':
        r34xxx_url_pre = r34xxx_url_pre + futa
    elif blacklists == 'Scat':
        r34xxx_url_pre = r34xxx_url_pre + scat
    elif blacklists == 'Guro and Futa':
        r34xxx_url_pre = r34xxx_url_pre + guro + futa
    elif blacklists == 'Guro and Scat':
        r34xxx_url_pre = r34xxx_url_pre + guro + scat
    elif blacklists == 'Scat and Futa':
        r34xxx_url_pre = r34xxx_url_pre + scat + futa
    elif blacklists == 'Guro, Scat and Futa':
        r34xxx_url_pre = r34xxx_url_pre + guro + scat + futa
    
    # Other tags
    if not allow_lolis:
        r34xxx_url_pre = r34xxx_url_pre + loli
    if not allow_obesity:
        r34xxx_url_pre = r34xxx_url_pre + obesity
    if not allow_ai:
        r34xxx_url_pre = r34xxx_url_pre + ai_tags
    if not allow_3d:
        r34xxx_url_pre = r34xxx_url_pre + tags_3d
    
    async with aiohttp.ClientSession() as session:
        async with session.get(r34xxx_url_pre) as response:
            xml_data = await response.text()
    
    r34xxx_file_urls = []
    source = []
    r34xxx_file_urls_length = 0

    root = ET.fromstring(xml_data)
    for post in root.findall('post'):
        r34xxx_file_urls.append(post.get('file_url'))
        source.append(post.get('id'))
        r34xxx_file_urls_length += 1

    the_url_num = random.randint(0, r34xxx_file_urls_length - 1)
    the_url = r34xxx_file_urls[the_url_num]
    await interaction.followup.send(str(the_url) + f"\nTags recorded: `{ctxtags2}`\nID: `{source[the_url_num]}`\nFound `{r34xxx_file_urls_length - 1}` other entries.")
    print(
        f"Someone has searched for \"{tags}\"\nThis has resulted in the bot sending this link: [ {r34xxx_url_pre} ]\nThe ID of the post is `{source[the_url_num]}`\n"
        f"This is the link sent: -# {the_url} #-")


    #except IndexError or discord.app_commands.errors.CommandInvokeError:
    #        await interaction.followup.send(f"No results found for `{tags}`.")
    #except ValueError:
    #    await interaction.followup.send(f"Something went wrong. Please check the spelling of each tag and try again.\nPlease check Rule34.xxx if it s down or if it shows results at all.\nTags used: `{tags.replace('+', ', ')}`")


@client.tree.command(name="bleachbooru")
@app_commands.describe(tags = "Enter tags in a `tag 1, tag 2 (series name), -banned tag, *wildcard` format")
@app_commands.describe(nsfw = "Filter ratings. Default: `Safe`. **WARNING** Even `Safe` will often result in NSFW artwork! Fault: Website Moderation.")
async def bleach(interaction: discord.Interaction, tags: str, nsfw: Literal['safe', 'questionable and safe (high filter)', 'questionable and safe (low filter)', 'all', 'explicit only'] = 'safe'): # <-- This site sucks btw, horrid API, barely any documentation, not even filtered correctly. Be careful, even "safe" will often return porn.
    """ Get an image from Bleachbooru (Severe NSFW warning) """
    blacklist_data = load_longterm_lists()
    result = check_user_in_blacklist(interaction.user.id, blacklist_data)
    if result:
        uid, reason = result
        await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
        return
    elif not interaction.channel.nsfw:
        await interaction.response.send_message(f"Could not run command! This command is for channels marked NSFW only!")
        return
    else:
        urlSafePreBleach = ""
        try:
            print(tags)
            await interaction.response.defer()
            ctxtags6 = tags.replace(", ", "+")
            ctxtags7 = ctxtags6.replace(" ", "_")
            print(ctxtags7)
            if nsfw == 'safe':  # Safe only
                urlSafePreBleach = "https://bleachbooru.org/post.xml?limit=100?tags=" + ctxtags7 + "+-sex+-nipples+-penis+-vaginal_penetration+rating%3As"
            elif nsfw == 'questionable and safe (high filter)':
                urlSafePreBleach = "https://bleachbooru.org/post.xml?limit=100?tags=" + ctxtags7 + "+-sex+-nipples+-penis+-vaginal_penetration+-rating%3Aexplicit"
            elif nsfw == 'questionable and safe (high filter)':
                urlSafePreBleach = "https://bleachbooru.org/post.xml?limit=100?tags=" + ctxtags7 + "+-rating%3Aexplicit"
            elif nsfw == 'all':
                urlSafePreBleach = "https://bleachbooru.org/post.xml?limit=100?tags=" + ctxtags7
            elif nsfw == 'explicit only':
                urlSafePreBleach = "https://bleachbooru.org/post.xml?limit=100?tags=" + ctxtags7 + "+rating%3Aexplicit"
            async with aiohttp.ClientSession() as session:
                async with session.get(urlSafePreBleach) as response:
                    html = await response.text()
            soup = BeautifulSoup(html, 'html.parser')
            bleach_file_urls = []
            bleach_file_urls_length = 0
            source = []
            for post in soup.find('posts').find_all('post'):
                bleach_file_urls.append(post.attrs["file_url"])
                bleach_file_urls_length += 1
                source.append(post.attrs["id"])
            print("I arrived at line 363")
            the_url_num = random.randint(0, bleach_file_urls_length - 1)
            the_url = "https://bleachbooru.org" + bleach_file_urls[the_url_num]
            await interaction.followup.send(the_url + f"\nTags recorded: `{tags}`\nUser searched for: `{nsfw}`  |  ID: `{source[the_url_num]}`\nFound {bleach_file_urls_length - 1} other entries (Max. 39 others).")
            print("I arrived at line 367")
            print(
                f"Someone has searched for \"{tags}\"\nThis has resulted in the bot sending this link: [ {urlSafePreBleach} ]\nThe ID of the post is `{source[the_url_num]}`\n"
                f"This is the link sent: -# {the_url} #-")
        except IndexError or discord.app_commands.errors.CommandInvokeError:
            await interaction.followup.send(f"No results found for `{tags}`.")




@client.tree.command(name="roll")
@app_commands.describe(sides = "How many sides your dice should have")
@app_commands.describe(rolls = "How many dices you want to roll")
@app_commands.describe(highlight_number = "Highlight the x-th roll (counts from 1 upwards)")
async def roll(interaction: discord.Interaction, sides: int, rolls: int = 1, highlight_number: int = None):
    """ Roll a die """
    blacklist_data = load_longterm_lists()
    result = check_user_in_blacklist(interaction.user.id, blacklist_data)
    
    if result:
        uid, reason = result
        await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
    else:
        result = []
        response = ""
        if sides <= 0:
            await interaction.response.send_message("Please enter a positive, non-zero number when choosing sides.", ephemeral = True)
        elif rolls <= 0:
            await interaction.response.send_message("Please enter a positive, non-zero number when choosing how many rolls you want to make.", ephemeral = True)
        elif sides >= sys.maxsize:
            await interaction.response.send_message("Please enter a smaller number for how many sides your roll has.", ephemeral = True)
        elif rolls >= sys.maxsize:
            await interaction.response.send_message("Please enter a smaller number for how many roll you want to make.", ephemeral = True)
        else:
            try:
                for roll in range(rolls):
                    result.append(random.randint(1, sides))
                response = f"Input: `{rolls}d{sides}`\nResult: " + ", ".join(map(str, result))
                if highlight_number:
                    if highlight_number <= 0:
                        await interaction.response.send_message("Please enter a positive, non-zero number when choosing the highlighted roll.", ephemeral = True)
                    if highlight_number >= rolls + 2:
                        await interaction.response.send_message("Please ensure that the number you want to highlight is not higher than the number of rolls.", ephemeral = True)
                    else:
                        response = response + f"\nHighlighted Roll: {result[highlight_number - 1]}"
                await interaction.response.send_message(response)
            except Exception as e:
                logger.error(f"[v{__version__}] || Error rolling dice: {e}")
                await interaction.response.send_message(f"Error rolling die: {e}", ephemeral = True)


list_ = [
    "cunny",
    "kani",
    "loli",
    "lolicon",
    "shota",
    "shotacon",
    "uoh", "uooh", "uoooh", "uooooh",
    "correction",
    "coney",
    "coni",
    "koney",
    "koni",
    "kuni",
    "cnnuy"
]

class NoTopLevelDomainException(Exception):
    """Custom exception for missing top-level domains in a list of domains.

    Args:
        Exception (_type_): Base exception class.
        bad_domains (list): List of domains that are missing a valid top-level domain.
    """
    def __init__(self, bad_domains):
        message = f"The following domains are missing a valid top-level domain: {', '.join(bad_domains)}"
        super().__init__(message)
        self.bad_domains = bad_domains

@client.event
async def on_message(message: discord.Message):
    if message.author == client.user:
        try:
            await message.add_reaction(trash_emoji)
        except:
            # Message was deleted, don't need to inform about that.
            # print("Couldn't add emoji to own message :/")
            pass
        return

    # Load blacklist only if necessary
    if check_user_in_blacklist(user_id=message.author.id, blacklist_data=load_longterm_lists()):
        return

    message_lowsplit = message.content.lower().split()
    message_set = set(message_lowsplit)  # Convert to set for fast lookup

    if any(substring in message_set for substring in list_):
        await message.add_reaction('😭')
        return

    for word in message_lowsplit:
        # 01-Aug-26 - Added "0-9" to fix messages with numbers between.
        if word.startswith('u') and word.endswith('h') and 'o' in word and not re.search('[a-gi-np-tv-z0-9]', word):
            await message.add_reaction('😭')
            return  # Exit immediately after adding reaction



    ### Link Renamer ###

    ## TODO - Make it so crocodile mouths ("<" and ">", angle brackets) are kept when used!

    # List of domains to exclude from processing
    excluded_domains = [
        
    ]

    links = re.findall(r"(?:(\|\|)?(<)?)?(https?://(?:www\.)?[\w.-]+/[^\s`'\"<>\]]*)(?(2)>)(?(1)\|\|)", message.content)
    has_embed = False

    if links:
        #tiktok_alt = "https://vxtiktok.com" # GoyTok put in a legal demand against dylanpdx, the maintainer of vxtiktok.
        #instagram_alt = "https://www.instagramez.com" # Seems to be broken | Apparently works as of June 19th, 2025? | It does not, don't believe them.
        #reddit_alt = "https://www.redditez.com" # Broken
        pixiv_alt = "https://phixiv.net"
        youtube_alt = "https://youtube.com/watch?v="
        bilibili_alt = "https://www.bilibiliez.com"

    
        # Ensure the `twitter_embedder_settings.json` has the appropriate formatting.
        # E.g. `"vxtwitter.com": [ 12345, 67890 ]`
        try:
            with open("twitter_embedder_settings.json") as twtfile:
                data = json.load(twtfile)

            id = message.guild.id
            first_domain : str
            first_domain = next(iter(data))
            twitter_alt = f"https://{first_domain}"  # default to first domain in file

            tld_pattern = re.compile(r"\.[a-z]{2,}(\.[a-z]{2,})?$", re.IGNORECASE)
            invalid_domains = [domain for domain in data if not tld_pattern.search(domain)]

            if invalid_domains:
                raise NoTopLevelDomainException(invalid_domains)

            for domain, guild_ids in data.items():
                if id in guild_ids:
                    twitter_alt = f"https://{domain}"
                    break
                
        except Exception:
            twitter_alt = "https://fxtwitter.com"

        ###
        ### Quick info
        ###
        ### VXTwitter now adds garbage political data to
        ### the stuff it processes. E.g. you can see someone
        ### say the hard-R N-Word, and have a happy little
        ### 41-er emoji added to it.
        ###
        ### As of March 31st, 2025, VXTiktok is not
        ### compromised.
        ###
        ### - - - UPDATE 03/04/2025 - - -
        ###
        ### VXTwitter seemingly removed the political data.
        ###

        replacements = {
            "https://x.com": twitter_alt,
            "https://www.x.com": twitter_alt,
            "https://twitter.com": twitter_alt,
            "https://www.twitter.com": twitter_alt,
            "https://girlcockx.com": twitter_alt,
            "https://www.girlcockx.com": twitter_alt, # Literally just a VXTwitter referrer
            #"https://tiktok.com": tiktok_alt, # Legal demand, the chinese are just as bad as the japanese when it comes to "muh heckin copyright"
            #"https://www.tiktok.com": tiktok_alt, # Legal demand, the chinese are just as bad as the japanese when it comes to "muh heckin copyright"
            #"https://instagram.com": instagram_alt,
            #"https://www.instagram.com": instagram_alt,
            "https://pixiv.net": pixiv_alt,
            "https://www.pixiv.net": pixiv_alt,
            "https://youtube.com/shorts/": youtube_alt,
            "https://www.youtube.com/shorts/": youtube_alt,
            "https://youtu.be/": youtube_alt,
            "https://www.youtu.be/": youtube_alt,
            #"https://reddit.com/": reddit_alt,
            #"https://www.reddit.com/": reddit_alt,
            "https://bilibili.com/": bilibili_alt,
            "https://www.bilibili.com/": bilibili_alt
        }

        final_list = []
        for spoiler, bracket, url in links:
            clean_url = url.strip('`"\'')  # Avoid stripping angle brackets or pipes

            for original, replacement in replacements.items():
                if clean_url.startswith(original):
                    replaced = clean_url.replace(original, replacement, 1)

                    # Reconstruct the original surround
                    formatted = f"{spoiler or ''}{bracket or ''}{replaced}{'>' if bracket else ''}{spoiler or ''}"
                    final_list.append(formatted)
                    has_embed = True
                    break




        # Remove embeds from the original message
        if has_embed:
            # await asyncio.sleep(0.25) # SLOWDOWN to let embeds load. Default is 0.25, but testing with lower values. # EDIT THIS to be higher if embeds still show up.
            message = await message.channel.fetch_message(message.id)
            await message.edit(suppress=True)

        # Send all converted:
        if final_list:
            endmessage : str = "\n".join(final_list)
            print(f"Sending endmessage | {endmessage}")
            await message.channel.send(endmessage)

    

    ### Webm Converter ###

    # Check if it has *any* attachments
    if message.attachments:
        Converter = WebmConverter()
        await Converter.check_for_webm_attachment(discord_message = message, channel_id = message.channel.id)

        


class WebmConverter(commands.Cog):
    def __int__(self, bot):
        self.bot = bot
        self._last_member = None
    DOWNLOAD_DIR = "webm_downloads"
    try:
        channelID # type: ignore
    except:
        channelID = 123

    ### Basic things, these will be called on an already running subprocess.to_thread() thread instead of the main thread
    # Get the video framerate
    async def get_video_frame_rate(file_path: str):
        """
        Extracts framerate as `int` from a video\n
        `file_path` defines the path to the video as a `str`.\n
        Returns `-1` on error
        """
        command = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of", "json", file_path]
        result = subprocess.run(command, capture_output=True, text=True)

        if result.returncode == 0:
            data = json.loads(result.stdout)
            frame_rate = data['streams'][0]['r_frame_rate']
            numerator, denominator = frame_rate.split('/')
            return int(numerator) / int(denominator)
        else:
            print(f"Error: Unable to get video frame rate. Return Code: {result.returncode}")
            return -1

    # Check if the video size is under the file limit as defined under DISCORD_FILE_LIMIT and returns a bool
    def is_file_under_limit(file_path, file_limit = DISCORD_FILE_LIMIT):
        """
        Checks if the file is under the defined file limit and returns `bool`.\n
        `file_limit` defines the file limit in megabytes as an `int`. By default slightly lower than the actual file limit, defined under `DISCORD_FILE_LIMIT`.
        """
        max_size = DISCORD_FILE_LIMIT * 1024 * 1024
        file_size = os.path.getsize(file_path)
        return file_size < max_size

    def get_video_resolution(video_path):
        """
        Gets the video resolution and returns a touple `width, height`: `int, int`.\n
        `video_path` defined the path to the video as a `str`.
        """
        # Run FFprobe to get video stream info
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", 
             "stream=width,height", "-of", "csv=s=x:p=0", video_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT
        )

        # Parse the result
        resolution = result.stdout.decode('utf-8').strip()
        width, height = map(int, resolution.split('x'))

        return width, height

    def video_is_divisible_by_2(video_path):
        """
        Checks if the video width and height are divisible by 2 and returns a `bool`.\n
        `video_path` defines the path to the video as a `str`.
        """
        width, height = WebmConverter.get_video_resolution(video_path)
        return width % 2 == 0 and height % 2 == 0

    async def download_attachment(attachment: discord.Attachment):
        """
        Downloads an attachment to the folder defined in `WebmConverter.DOWNLOAD_DIR` and returns `file_path` as `str`, and `None` in case of an error.\n
        `attachment` is a `discord.Attachment`.
        """
        # Ensure the download directory exists
        if not os.path.exists(WebmConverter.DOWNLOAD_DIR):
            os.makedirs(WebmConverter.DOWNLOAD_DIR)

        # Define the path where the file will be saved
        file_path = os.path.join(WebmConverter.DOWNLOAD_DIR, attachment.filename)

        async with aiohttp.ClientSession() as session:
            async with session.get(attachment.url) as response:
                if response.status == 200:
                    with open(file_path, 'wb') as f:
                        f.write(await response.read())
                    print(f'Successfully downloaded {attachment.filename} to {file_path}')
                    return file_path
                else:
                    print(f'Failed to download {attachment.filename}, status code: {response.status}')
                    return None

    async def check_for_webm_attachment(self, discord_message: discord.Message, channel_id: int, return_result: bool = False):
        """
        Takes a message and checks if there are any webm videos.\n
        `message` is a `discord.Message`. Should be called after a `if message.attachments` check.\n
        `return_result` (default: False) checks whether it should return webm videos as a `touple list` with each touple consisting of the `command` and a `video_file_path` pointing to the final video location, or if it should call `WebmConverter.Convert_Webm`.
        """
        webm_video_list = []
        # Check for attachments in the message
        for attachment in discord_message.attachments:
            if attachment.filename.lower().endswith('.webm'):
                print(f'Found a WebM attachment: {attachment.filename}')
                # Download the WebM file
                file_path = await WebmConverter.download_attachment(attachment) # Await to wait until it is finished. Necessary.
                file_name, ext = os.path.splitext(file_path)
                output_name = f"{file_name}.mp4"
                framerate = await WebmConverter.get_video_frame_rate(file_path) # Await to wait until it is finished. Necessary.

                if WebmConverter.video_is_divisible_by_2(file_path):
                    command = [
                        "ffmpeg",
                        "-y",
                        "-fflags",
                        "+genpts",
                        "-i",
                        file_path,
                        "-r",
                        str(framerate),
                        output_name
                    ]
                else:
                    width, height = WebmConverter.get_video_resolution(file_path)
                    new_width = math.ceil(width / 2) * 2
                    new_height = math.ceil(height / 2) * 2
                    command = [
                        "ffmpeg",
                        "-y",
                        "-fflags",
                        "+genpts",
                        "-i",
                        file_path,
                        "-vf",
                        f"scale={new_width}:{new_height},pad={new_width}:{new_height}:(ow-iw)/2:(oh-ih)/2",
                        "-r",
                        str(framerate),
                        output_name
                    ]
                # Append the command and location as a touple to the webm_video_list
                webm_video_list.append((command, output_name))
        if return_result:
            return webm_video_list
        else:
            ConvertWebms = WebmConverter()
            await ConvertWebms.ConvertWebms(video_touple_list = webm_video_list, channel_id = channel_id)

    async def ConvertWebms(self, video_touple_list: list, channel_id):
        """
        Converts all videos to mp4 with compression to fit under Discord's File Size Limit.
        `video_touple_list` is a touple list structured as `(command, video_file_path)`.
        """
        interaction = discord.Interaction
        # Ensure all items in the list are tuples
        if all(isinstance(item, tuple) for item in video_touple_list):
            # Prepare a list to store running tasks
            conversion_tasks = []
            
            # Loop through all video command tuples
            for i, (command, video_file_path) in enumerate(video_touple_list):
                # Use asyncio's subprocess for non-blocking conversion
                conversion_tasks.append(self.run_ffmpeg_command(command, video_file_path))

            # Wait for all the conversions to finish
            await asyncio.gather(*conversion_tasks)

            channel_obj = client.get_channel(channel_id)

            # Send the converted videos after all are processed
            ### for _, video_file_path in video_touple_list:
            ###     # Make sure the file exists before sending
            ###     if os.path.exists(video_file_path):
            ###         await channel_obj.send(file=discord.File(video_file_path))
            ###         os.remove(video_file_path)
            ###         print(f"Successfully deleted {video_file_path}")
            ###         webm_path = Path(video_file_path).with_suffix('.webm')
            ###         if os.path.exists(webm_path):
            ###             os.remove(webm_path)
            ###             print(f"Successfully deleted {webm_path}")
            ###     else:
            ###         print(f"Failed to locate converted file {video_file_path}")

            # Initialize two lists:
            # - to_delete: file paths we need to delete after sending
            # - to_send: discord.File objects to send in the message
            to_delete = []
            to_send = []
            
            # Iterate through all videos provided in video_touple_list
            for _, video_file_path in video_touple_list:
                # If we have less than 10 videos queued for sending
                if len(to_send) < 10:
                    # Check if the file actually exists (avoid errors)
                    if os.path.exists(video_file_path):
                        # Add original video file path to the list of files to delete later
                        to_delete.append(video_file_path)
                        # Also add the corresponding .webm file (assuming a conversion process created it)
                        to_delete.append(Path(video_file_path).with_suffix('.webm'))
                        # Create a Discord file object and add it to the sending queue
                        to_send.append(discord.File(video_file_path))
                else:
                    # When 10 files are queued up, send them as a batch
            
                    print("Sending mp4s...")
                    await channel_obj.send(files=to_send)  # Actually send the files to the Discord channel
                    print("Sent!")
            
                    # After sending, clear the sending queue
                    to_send.clear()
            
                    # Now delete all files related to this batch
                    for i in to_delete:
                        if os.path.exists(i):
                            os.remove(i)
                            print(f"Successfully deleted {i}")
                    # After deletion, clear the deletion queue
                    to_delete.clear()
            
            # After the loop is finished, there might still be some files left (less than 10)
            # Handle any remaining files
            if to_send:
                print("Sending remaining mp4s...")
                await channel_obj.send(files=to_send)  # Send the remaining files
                print("Sent remaining!")
            
                # Clear the sending queue
                to_send.clear()
            
                # Delete any leftover files
                for i in to_delete:
                    if os.path.exists(i):
                        os.remove(i)
                        print(f"Successfully deleted {i}")
                # Clear the deletion queue
                to_delete.clear()



        else:
            raise WebmConverter.WebmFailures.NotAToupleList(
                "The parameter `video_touple_list` does not consist exclusively of tuples. "
                "List consisting of tuples required."
            )

    async def run_ffmpeg_command(self, command, video_file_path):
        """
        Runs an individual ffmpeg command asynchronously.

        `command` is the list of ffmpeg command arguments.

        `video_file_path` is the output file path.
        """

        # Start the ffmpeg process
        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )

        # Wait for the process to complete and capture stdout/stderr
        stdout, stderr = await process.communicate()

        if process.returncode == 0:
            print(f"Successfully converted {video_file_path}")
        else:
            print(f"Failed to convert {video_file_path}. Error: {stderr.decode()}")
    
    class WebmFailures:
        class NotAToupleList:
            """
            Generally raised if a touple list was expected but not received.
            """
            pass
        



@client.tree.command(name="doompilled")
async def doom(interaction: discord.Interaction):
    """ Send when someone is doompilling again """
    await interaction.response.send_message("You have no receding hairline, you have no negative chin, you have no bad physiognomy."
        "\n\nYou are a heterosexual man twisted by goyslob and kabbalah magic into a self-hating mockery of what you really are."
        "\n\nAll the “hate” you get is two-faced and half-hearted. Behind your back people love"
        " you. Your parents are happy and proud of you, your “friends” are worried about your depressed appearance"
        " behind closed doors."
        "\n\nMen are utterly jealous of you. Thousands of years of evolution have allowed men to sniff out competitors"
        " with incredible efficiency. Even incels who “doom” look retarded and pathetic to a man. Your bone structure is"
        " a dead giveaway of your superiority. And even if you manage to get a drunk guy to agree with you, he’ll turn tail"
        " and bolt the second he gets a look of your supreme, unrivaled physiognomy."
        "\n\nYou will be happy. You wrench out a fake frown every single morning and tell yourself it’s never going to be"
        " ok, but deep inside you feel the happiness creeping up like a flower, ready to lift you from the unbearable weight."
        "\n\nEventually it’ll be too much to bear - you’ll get a girlfriend, marry her, have a family, and plunge into the"
        " warm embrace of God. Your parents will love you, heartbroken but reliefed that they no longer have to live with the"
        " unbearable shame and disappointment of being inferior to you. They’ll bury you with a headstone marked with"
        " the millions of flowers of all who love you, and every passerby for the rest of eternity will know a legend is buried"
        " there. Your body will decay and go back to the dust, and all that will remain of your legacy is a family that"
        " is unmistakably yours.")

# IMPORTANT:
#
# If this bot starts acting up, examples
# include showing the wrong title, length,
# or thumbnail, you will have to restart
# the bot. That means the queue messed up
# and will inevitably start playing the
# wrong songs.
# Avoid requesting multiple songs
# at the same time. Queue command is
# slightly bugged, skip command *should*
# work. Please be aware that this is a
# rudamentary solution to play YT stuff
# after all big bots removed the feature.
# Stay safe and backup your fave vids!
#
# If you manage to fix the bugs, send
# me a message and I'll push it to main!
#
# ~ Strawb ^-^


# TODO: Instead of a single yt_playlist that is shared among Servers, make a "player_state" object.
# Something like this:
#
# guild_queues = {
#    guild_id: []
#}
#
# guild_id here is the actual guild ID.
# ^^^ Done! ^^^
#
# CLEAR THE QUEUE regularly. Perhaps run a check in a free thread, which checks if it is in a VC in any
# of its servers, then clear that Server's queue?
#

class AloneInVoiceChatException(Exception): ...
class NotInVoiceChatException(Exception): ...
class NotValidURL(Exception): ...
class UnavailableVideoError(Exception): ...

# This will be our playlist for Youtube.
guild_queues = defaultdict(list)

@client.tree.command(name="play")
async def _play(interaction: discord.Interaction, url: str):
    """
    Play a Youtube song or playlist.
    """
    queue = get_queue_from_interaction(interaction)
    await interaction.response.defer()

    try:
        # Is user in voice channel?
        if interaction.user.voice is None:
            await interaction.edit_original_response(
                content="You're not in a voice channel!"
            )
            return

        vc: discord.VoiceClient = interaction.guild.voice_client

        # Is bot in voice channel? If not, connect to user's voice channel.
        if vc is None:
            await interaction.user.voice.channel.connect()
            vc = interaction.guild.voice_client

        was_playing = vc.is_playing()

        # Add songs to queue
        added_songs, is_playlist = await handle_url(url, queue)

        # Playlist added: always show paginator
        if is_playlist:
            view = AddedPlaylistView(
                added_songs,
                len(queue) - len(added_songs)
            )

            await interaction.edit_original_response(
                embed=view.get_embed(),
                view=view
            )

        # Single song added while already playing
        elif was_playing:
            song = added_songs[0]

            embed = discord.Embed(
                title="NatsukiBot - Playlist",
                color=discord.Color.from_rgb(255, 0, 200)
            )

            if song["thumbnail"]:
                embed.set_thumbnail(url=song["thumbnail"])

            embed.add_field(
                name="Added to queue:",
                value=(
                    f"[{song['title']}]({song['webpage_url']})\n"
                    f"Length: [ {timedelta(seconds=song['duration'])} ]"
                )
            )

            await interaction.edit_original_response(embed=embed)

        # Single song, nothing playing
        else:
            await interaction.delete_original_response()

        # Start playback if needed
        if not was_playing:
            await play_next(interaction)

    except NotValidURL:
        await interaction.edit_original_response(
            content="Error! You sent an invalid URL :("
        )

    except UnavailableVideoError:
        await interaction.edit_original_response(
            content="The video you tried to play is unavailable :("
        )
    
    except yt_dlp.DownloadError as e:
        logger.error(e)
        await interaction.edit_original_response(
            content="YouTube failed to provide this video/playlist."
        )

    #except Exception as e:
    #    logger.error(f"Play command error: {e}")
    #    await interaction.edit_original_response(
    #        content="Oops... Something went wrong."
    #    )



async def play_next(interaction : discord.Interaction) -> None:
    """
    Handles playing. Invoking this will play the first entry of the playlist, then remove it, and continue until nothing is left.\n
    Expects to have finished playing, or it will skip the currently playing song!
    """
    queue = get_queue_from_interaction(interaction)
    # Is the playlist already empty?
    if not queue:
        await interaction.channel.send(content = "Finished playing!")
        NatsukiActivity.set_random_activity(activity_text_data)
        return
    
    try:
        vc: discord.VoiceClient
        vc = interaction.guild.voice_client
    except Exception:
        await interaction.channel.send(content = "A critical error happened when getting the voice client! Quitting for safety!")
        queue.clear()
        return

    # Is bot alone in voice channel?
    if len(vc.channel.members) == 1:
        await interaction.channel.send(content = "I'm alone in the voice chat. Clearing the playlist and exiting. See you next time!")
        queue.clear()
        await vc.disconnect()
        return

    song = queue[0]

    if song["stream_url"] is None:
        with yt_dlp.YoutubeDL(ytdl_format_options) as ydl:
            info = ydl.extract_info(
                song["webpage_url"],
                download=False
            )

        song["stream_url"] = info["url"]

        # Fill missing metadata
        if song["thumbnail"] is None:
            song["thumbnail"] = info.get("thumbnail")

        if song["duration"] == 0:
            song["duration"] = info.get("duration", 0)

        if song["title"] is None:
            song["title"] = info.get("title")
    
    # Prepare the embed
    embed : discord.Embed = discord.Embed(
        title = "NatsukiBot - Playlist",
        color = discord.Color.from_rgb(255, 0, 200)
    )
    if song["thumbnail"]:
        embed.set_thumbnail(url = song["thumbnail"])
    embed.add_field(
        name = "Now playing:",
        value = f"[{song['title']}]({song['webpage_url']})\n"
            f"Length: [ {timedelta(seconds=song['duration'])} ]"
    )

    await interaction.channel.send(embed = embed)

    playnow = discord.PCMVolumeTransformer(
        discord.FFmpegPCMAudio(
            song["stream_url"],
            executable="ffmpeg",
            **ffmpeg_options
        )
    )

    # Add flavor
    if not vc.is_playing():
        NatsukiActivity.set_streaming_activity(activity_text_data)
    
    try:
        vc.play(
            playnow,
            after=lambda error: after_song(error, interaction)
        )
        # Remove the now loaded video from the playlist
        queue.pop(0)
    except:
        await interaction.channel.send(content = "A critical error happened! Check my logs and ping whoever maintains this bot instance!")
        return

    pass

def after_song(error, interaction):
    if error:
        logger.error(f"Audio playback error: {error}")

    asyncio.run_coroutine_threadsafe(
        play_next(interaction),
        client.loop
    )

def get_queue_from_interaction(interaction: discord.Interaction) -> list[dict]:
    """
    Returns the interaction's guild's queue. If none exists, creates an empty one to use.
    """
    return guild_queues[interaction.guild.id]

def get_queue_from_id(guild_id : int) -> list[dict]:
    """
    Returns the entered guild's queue. If none exists, creates an empty one to use.
    """
    return guild_queues[guild_id]

async def handle_url(url: str, queue: list[dict]) -> tuple[list[dict], bool]:
    """
    Processes a YouTube URL and appends video(s) to the queue.
    """

    added_songs = []

    with yt_dlp.YoutubeDL({
        **ytdl_format_options,
        "ignoreerrors": True,
        "extract_flat": "in_playlist"
    }) as ydl:
        info = ydl.extract_info(url, download=False)

    if info is None:
        raise NotValidURL()

    entries = info.get("entries")

    if entries is not None:
        for entry in entries:
            if entry is None:
                continue

            song_url = entry.get("url")

            if song_url is None:
                continue

            song = {
                "title": entry.get("title"),
                "duration": entry.get("duration") or 0,
                "thumbnail": entry.get("thumbnail"),
                "stream_url": None,   # Get later
                "webpage_url": entry.get("webpage_url") or song_url
            }

            queue.append(song)
            added_songs.append(song)

        if not added_songs:
            raise UnavailableVideoError()

        return added_songs, True


    elif info:
        song = {
            "title": info.get("title"),
            "duration": info.get("duration") or 0,
            "thumbnail": info.get("thumbnail"),
            "stream_url": info.get("url"),
            "webpage_url": info.get("webpage_url")
        }

        queue.append(song)
        added_songs.append(song)

        return added_songs, False


    raise NotValidURL()


# TODO: Test!
# UNTESTED
class QueueView(discord.ui.View):
    def __init__(self, guild_id: int):
        super().__init__(timeout=120)
        self.guild_id = guild_id
        self.page = 0
        self.pages = self.generate_pages()

        self.update_buttons()

    def generate_pages(self):
        queue = get_queue_from_id(self.guild_id)

        pages = []
        current_page = []
        length = 0

        for index, song in enumerate(queue, start=1):
            line = (
                f"{index} - [{song['title'][:80]}]({song['webpage_url']}) "
                f"({timedelta(seconds=song['duration'])})\n"
            )

            if length + len(line) > 1024:
                pages.append(current_page)
                current_page = []
                length = 0

            current_page.append((index, song))
            length += len(line)

        if current_page:
            pages.append(current_page)

        return pages

    def update_buttons(self):
        self.previous.disabled = self.page == 0
        self.next_page.disabled = self.page >= len(self.pages) - 1

    def get_page_embed(self):
        embed = discord.Embed(
            title="NatsukiBot - Playlist",
            color=discord.Color.from_rgb(255, 0, 200)
        )

        lines = []

        for index, song in self.pages[self.page]:
            lines.append(
                f"{index} - [{song['title'][:80]}]({song['webpage_url']}) "
                f"({timedelta(seconds=song['duration'])})"
            )

        embed.add_field(
            name=f"Page {self.page + 1}/{len(self.pages)}",
            value="\n".join(lines)
        )

        return embed

    @discord.ui.button(
        label="Previous",
        style=discord.ButtonStyle.primary
    )
    async def previous(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        if self.page > 0:
            self.page -= 1

        self.update_buttons()

        await interaction.response.edit_message(
            embed=self.get_page_embed(),
            view=self
        )


    @discord.ui.button(
        label="Next Page",
        style=discord.ButtonStyle.primary
    )
    async def next_page(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        if self.page < len(self.pages) - 1:
            self.page += 1

        self.update_buttons()

        await interaction.response.edit_message(
            embed=self.get_page_embed(),
            view=self
        )


class AddedPlaylistView(discord.ui.View):
    def __init__(self, songs: list[dict], queue_offset: int):
        super().__init__(timeout=60)

        self.songs = songs
        self.queue_offset = queue_offset
        self.page = 0

        self.pages = self.create_pages()

        self.update_buttons()


    def create_pages(self) -> list[list[dict]]:
        pages = []
        current_page = []
        current_length = 0

        for song in self.songs:
            index = self.queue_offset + len(
                sum(pages, []) 
            ) + len(current_page) + 1

            line = (
                f"{index} - [{song['title'][:80]}]({song['webpage_url']})\n"
                f"Length: {timedelta(seconds=song['duration'])}\n"
            )

            # Discord field limit
            if current_page and current_length + len(line) > 1024:
                pages.append(current_page)
                current_page = []
                current_length = 0

            current_page.append(song)
            current_length += len(line)

        if current_page:
            pages.append(current_page)

        return pages


    def get_embed(self) -> discord.Embed:
        embed = discord.Embed(
            title="NatsukiBot - Added Playlist",
            color=discord.Color.from_rgb(255, 0, 200)
        )

        songs = self.pages[self.page]

        lines = []

        start_index = self.queue_offset + sum(
            len(page) for page in self.pages[:self.page]
        ) + 1

        for index, song in enumerate(songs, start=start_index):
            lines.append(
                f"{index} - [{song['title'][:80]}]({song['webpage_url']})\n"
                f"Length: {timedelta(seconds=song['duration'])}"
            )

        embed.add_field(
            name=f"Songs {start_index}-{start_index + len(songs) - 1}",
            value="\n".join(lines)
        )

        embed.set_footer(
            text=f"Page {self.page + 1}/{len(self.pages)}"
        )

        return embed


    def update_buttons(self):
        self.previous.disabled = self.page == 0
        self.next.disabled = self.page >= len(self.pages) - 1


    @discord.ui.button(
        label="Previous",
        style=discord.ButtonStyle.gray
    )
    async def previous(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        if self.page > 0:
            self.page -= 1

        self.update_buttons()

        await interaction.response.edit_message(
            embed=self.get_embed(),
            view=self
        )


    @discord.ui.button(
        label="Next",
        style=discord.ButtonStyle.gray
    )
    async def next(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        if self.page < len(self.pages) - 1:
            self.page += 1

        self.update_buttons()

        await interaction.response.edit_message(
            embed=self.get_embed(),
            view=self
        )

@client.tree.command(name="queue")
async def _queue(interaction: discord.Interaction):
    await interaction.response.defer()

    view = QueueView(interaction.guild.id)
    view.update_buttons()

    await interaction.edit_original_response(
        embed=view.get_page_embed(),
        view=view
    )
            


def get_video_info(url: str) -> tuple[str, int, str, str]:
    """Get information about the video linked.

    Args:
        url: The URL of the video to check.

    Returns:
        tuple[str, int, str, str]: A tuple containing, in order:
            - title (str): Video title.
            - duration (int): Video duration in seconds.
            - thumbnail (str): A link to the thumbnail.
            - url (str): The URL to the stream.
    """
    with yt_dlp.YoutubeDL(ytdl_format_options) as ydl:
        info_dict = ydl.extract_info(url, download = False)
        title = info_dict.get("title", None)
        length = info_dict.get("duration", None) # Duration in seconds
        thumbnail = info_dict.get("thumbnail", None)
        url = info_dict.get("url", None)
        return title, length, thumbnail, url



@client.tree.command(name="stop")
async def stop(interaction: discord.Interaction):
    """Stop playing and clear the playlist."""
    await interaction.response.defer()

    vc = interaction.guild.voice_client

    if vc is None:
        await interaction.edit_original_response(
            content="I'm not connected to anything, dummy!"
        )
        return

    queue = get_queue_from_interaction(interaction)

    queue.clear()
    vc.stop()

    await interaction.edit_original_response(
        content="Cleared!"
    )


@client.tree.command(name="disconnect")
async def _disconnect(interaction: discord.Interaction):
    """Disconnect from the current voice channel."""
    await interaction.response.defer()

    vc = interaction.guild.voice_client

    if vc is None:
        await interaction.edit_original_response(
            content="I'm not in a voice channel, dummy :P"
        )
        return

    queue = get_queue_from_interaction(interaction)

    queue.clear()
    await vc.disconnect(force=True)

    if interaction.guild.voice_client is None:
        await interaction.edit_original_response(
            content="Disconnected. See you next time! :D"
        )
    else:
        await interaction.edit_original_response(
            content="Something unexpected happened, please disconnect me manually =)"
        )


@client.tree.command(name="skip")
async def skip(interaction: discord.Interaction):
    """Skip the currently playing song."""
    await interaction.response.defer()

    try:
        vc = interaction.guild.voice_client

        if vc is None:
            await interaction.edit_original_response(
                content="I'm not connected to a voice channel!"
            )
            return

        if not vc.is_playing():
            await interaction.edit_original_response(
                content="Nothing is currently playing!"
            )
            return

        vc.stop()

        await interaction.edit_original_response(
            content="Skipped!"
        )

    except Exception as e:
        logger.error(f"[v{__version__}] || Unknown Exception: {e}")

        await interaction.edit_original_response(
            content=f"Error! Something happened!\n{e}"
        )

@client.tree.command(name="remove", description="Remove the selected song from the queue. Index starts at 1.")
async def _remove(interaction: discord.Interaction, index : int):
    await interaction.response.defer()

    # 0-base index so code is cleaner. Users without programming knowledge will be too used to 1-base.
    index -= 1

    queue = get_queue_from_interaction(interaction)
    if len(queue) < index or index < 0:
        interaction.response.send_message(content = "Index is outside of the playlist bounds.", mention_author=True, ephemeral=True)
    else:
        try:
            item = queue.pop(index)
            interaction.response.send_message(content = f"Removed [{item["title"]}]({item["webpage_url"]}) (Original index: {index}) from queue!")
        except Exception:
            interaction.response.send_message(content = f"An awkward error happened when trying to remove the song from the queue. Oops!")
    
    if interaction.response is not None:
        interaction.delete_original_response()











et_names = ['User 1', 'User 2', 'User 3']
et_links = ['https://www.youtube.com/', 'https://www.google.com/', 'https://www.twitter.com/']
et_titles = ['Video 1', 'Video 2', 'Video 3']

@client.tree.command(name="embedtest")
async def embedtest(interaction : discord.Interaction):
    ''' Sends a testing embed. '''
    await interaction.response.defer()
    embed = discord.Embed(title = "YouTube Player", color = 0xff00cc)
    embed.set_author(name=interaction.client.user.display_name, icon_url=interaction.client.user.avatar, url=__repository__)
    j = 0
    for _ in et_names:
        embed.add_field(name=et_names[j], value=f"[{et_titles[j]}]({et_links[j]})", inline=False)
        j += 1
    embed.set_footer(text=f"Bot Version: {__version__} - Running on Germany's best internet connection!")

    await interaction.followup.send(embed=embed)



@client.tree.command(name="rr_play")
async def rr_play(interaction : discord.Interaction):
    ''' Play a song from my private collection ''' # <-- EDIT with your flavor text
    blacklist_data = load_longterm_lists()
    result = check_user_in_blacklist(interaction.user.id, blacklist_data)
    
    if result:
        uid, reason = result
        await interaction.response.send_message(f"Could not run command! User <@{interaction.user.id}> is blacklisted.\nReason: {reason}.")
    else:
        await interaction.response.defer()
        try:
            channel = interaction.user.voice.channel
            if interaction.guild.voice_client == None:
                await channel.connect(self_mute = False, self_deaf = True)
            vc = interaction.guild.voice_client
            if interaction.user.voice is None:
                await interaction.edit_original_response(content = 'Hey, doofus, you\'re not in a voice channel! Join one first and *ten* ask me to play something!')
            mp3 = random.choice(mp3_path)
            try:
                print("Arrived here 1")
                audiofile = eyed3.load(mp3)
                try:
                    audTitle = audiofile.tag.title
                except AttributeError:
                    audTitle = "Unknown Title"
                try:
                    audArt = audiofile.tag.artist
                except AttributeError:
                    audArt = "Unknown Artist"
                try:
                    audAlbum = audiofile.tag.album
                except AttributeError:
                    audAlbum = "Unknown Album"

                process = await asyncio.create_subprocess_shell(
                    f'ffmpeg -i "{mp3}" -f s16le -ar 48000 -ac 2 pipe:1',
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )

                stdout, stderr = await process.communicate()

                await interaction.edit_original_response(content = f"Song: {audTitle} | Artist: {audArt} | Album: {audAlbum}")

                song = discord.PCMVolumeTransformer(discord.FFmpegPCMAudio(mp3))

                NatsukiActivity.set_streaming_activity(activity_text_data)
                vc.play(song, after=lambda x: NatsukiActivity.set_voice_activity(activity_text_data))

            except discord.errors.HTTPException:
                await interaction.edit_original_response(content = "File too large, try again.")
            except PermissionError:
                await interaction.edit_original_response(content = "Permission denied; Folder was probably auto-blocked, please try again.")
        except OSError as e:
            logger.error(f"[v{__version__}] || OSError: {e}")
            await interaction.edit_original_response(content = "An error occoured, please try again.")




@client.tree.command(name="about_me")
async def about_me(interaction : discord.Interaction, complexity : Literal['Simplified', 'Complex'] = 'Simplified'):
    '''Show general info about me'''
    embed = discord.Embed(colour = 0xff00cc, title = "Natsuki Bot", timestamp = datetime.now())
    embed.set_thumbnail(url = "https://img3.gelbooru.com/images/dc/b0/dcb07993482d9b81ab3d521c7d0d504a.jpg") # <-- EDIT this to your desired thumbnail
    embed.add_field(name = "Author:", value = f"[{__author__}](https://wehrmachtserdbeere.github.io/)", inline = False) # <-- EDIT this to your website
    embed.add_field(name = "Support:", value = f"[Support Server]({__support_discord__})", inline = False)
    embed.add_field(name = "Invite:", value = __invite_link__, inline = False)
    if complexity == 'Complex':
        embed.add_field(name = "Python Version:", value = f"`{sys.version}`", inline = False)
        embed.add_field(name = "Discord.py Version:", value = f"`{version('discord')}`", inline = False)
        embed.add_field(name = "FFMPEG Version:", value = f"`{version('ffmpeg')}`", inline = False)
    embed.set_footer(text = f"Bot Version: v{__version__}")
    await interaction.response.send_message(embed = embed)



@client.tree.command(name="neet_ai")
async def neet_ai(interaction : discord.Interaction, chat_message : str):
    ''' Chat with NEET Natsuki '''
    await interaction.response.defer(ephemeral = False, thinking = True)
    await asyncio.sleep(3)
    if random.randint(0,10) > 7:
        await interaction.followup.send(content = "Can you repeat that?")
    elif random.randint(0,10) > 7:
        await interaction.followup.send(content = "Huh?")
    else:
        await interaction.followup.send(content = "*She's not responding...*")



# The "-> dict" part is the return type. It's not necessary, but it's apparently good practice.
def waifugame_get_data(link : str) -> dict:
    '''
    Get gelbooru data of a card from WaifuGame because they block non-logged in users from accessing their API.
    
    As a side effect, this requires several unnecessary steps just to be able to find the actual source, which is fairly evil in my opinion, because it makes it harder to find the original artist while still using their copyrighted art.
    '''

    response = requests.get(link)

    if response.status_code != 200:
        return None
    
    soup = BeautifulSoup(response.text, 'html.parser')

    image_html = soup.find("img", {"id": "cardInfoImg"})
    image_src = image_html["src"]

    print(f"Image source: {image_src}")

    # Turn Waifugame image link to Gelbooru API link
    match = re.search(r'G-(\d+)@', image_src)
    if match:
        image_id = match.group(1)
        new_url = f"https://gelbooru.com/index.php?page=dapi&s=post&q=index&id={image_id}"
        print(f"New URL: {new_url}")
    else:
        print("ID not found in the URL.")
        return None
    
    # Get XML
    response = requests.get(new_url)

    if response.status_code != 200:
        print("No Gelbooru data :(")
        return None
    
    # Request to String
    gelbooru_xml = response.text

    # Parse the XML
    root = ET.fromstring(gelbooru_xml)

    # Find the first post element
    post = root.find("post")

    # Convert it to a dictionary
    post_dict = {child.tag: child.text.strip() if child.text else "" for child in post}

    # Print the resulting dictionary
    print(post_dict)

    return post_dict

banned_tags = [ # <-- EDIT this with tags you want to BAN (i.E. no image shown, warning added)
    "transgender",
    "transgender_flag",
    "transgender_colors",
    "transsexual",
    "guro",
    "gore",
    "death",
    "murder",
    "beaten",
    "decapitated_head",
    "decapitation",
    "female_death",
    "necrophilia",
    "ryona",
    "severed_head",
    "skullfuck",
    "skull_fucking",
    "snuff",
    "scat",
    "shit",
    "scat_inflation",
    "poop",
    "pooping",
    "defecating",
    "shitting_self",
    "fart",
    "farting",
    "fart_cloud",
    "fart_fetish",
    "hyper_fart",
]

blocked_tags = [ # <-- EDIT this with tags you want to block (i.E. no image preview).
    "penis",
    "multiple_penises",
    "futanari",
    "futa_only",
    "yaoi",
    "hyper_ass",
    "giant_ass",
    "gigantic_breasts",
    "enormous_breasts",
    "massive_breasts",
    "colossal_breasts",
    "astronomical_breasts",
    "obese",
    "fat",
    "fat_man",
    "fat_woman",
    "plump"
]

if waifugame_enabled:
    @client.tree.command(name="waifugame_id_grabber")
    async def waifugame_id_grabber(interaction : discord.Interaction, card_id : int = -1, message_link : str = None):
        ''' Check a Waifugame Card's ID (currently non-functional due to Waifugame incompetency) '''
        await interaction.response.defer()

        result = check_user_in_blacklist(interaction.user.id, load_longterm_lists())
        if result:
            uid, reason = result
            await interaction.response.send_message(f"Could not run command! User <@{uid}> is blacklisted.\nReason: {reason}.")
            return

        # Prepare embed
        embed = discord.Embed()

        embed.title = "Waifugame Card Checker"

        if message_link:
            message_link_parts = message_link.split('/')
            channel_id = message_link_parts[-2]
            message_id = message_link_parts[-1]

            # Get the message
            message = await client.get_channel(int(channel_id)).fetch_message(int(message_id))

            # Get the first embed of the message
            message_embed = message.embeds[0]

            # Get the description of the embed
            message_description = str(message_embed.description)

            # Search for the card ID in the description
            match = re.search(r"№ (\d+)", message_description)

            card_id = int(match.group(1)) # Get the card ID


        if card_id != -1:
            link_to_card = f"https://waifugame.com/c/{card_id}"
            data = waifugame_get_data(link_to_card)
        else:
            await interaction.edit_original_response("Invalid Card ID. Please spam ping the developer to fix this.") # <-- EDIT this if you don't like to be notified of errors.



        nsfw = {
            "general": False,
            "questionable": True,
            "explicit": True
        }

        # Check if NSFW. By default, assume it is.
        isNSFW = nsfw.get(data["rating"], True)

        tags : str
        tags = data["tags"]
        tags = tags.split()

        isBanned = False
        isBlocked = False

        for tag in tags:
            if tag in banned_tags:
                isBanned = True
                break
            elif tag in blocked_tags:
                isBlocked = True
                break

        # Math that I am too stupid to understand
        gcd = math.gcd(int(data['width']), int(data['height']))
        ratio = f"{int(data['width']) // gcd}:{int(data['height']) // gcd}"

        # Source image, height and width, and ratio
        embed.add_field(
            name = "",
            value = f"Source: <{data['source']}>\n" +
                f"-# Width x Height: {data['width']} x {data['height']} ; Ratio: {ratio}",
        )

        # Rating
        embed.add_field(
            name = "",
            value = f"Rating: {str.capitalize(data['rating'])}",
            inline = False
        )

        # Hide image preview if NSFW in a non-NSFW channel
        if isBanned:
            embed.add_field(
                name = "",
                value = "Image: Not provided due to banned tags.",
                inline = False
            )
        elif isNSFW and not (interaction.channel.is_nsfw or isBlocked):
            embed.add_field(
                name = "",
                value = f"Image: (NSFW!) <{data['file_url']}>",
                inline = False
            )
        else:
            if isBlocked:
                embed.add_field(
                    name = "",
                    value = f"Image: (Blocked tags!) <{data['file_url']}>",
                    inline = False
                )
            else:
                embed.add_field(
                    name = "",
                    value = f"Image: {data['file_url']}",
                    inline = False
                )
                embed.set_image(
                    url = data['file_url']
                )

        # Basic Information
        embed.set_footer(
            text = f"Card ID: {card_id} ; Gelbooru ID: {data['id']} ; Uploader: {data['owner']}"
        )


        message = await interaction.edit_original_response(embed = embed)


trash_emoji = "🗑️"

@client.event
async def on_raw_reaction_add(payload: discord.RawReactionActionEvent):
    """Handles reactions on messages even if the current iteration of the bot wasn't running when the message was sent."""

    # Get channel
    channel: discord.TextChannel = client.get_channel(payload.channel_id)
    if not channel:
        channel = await client.fetch_channel(payload.channel_id)

    # Get message
    message: discord.Message = await channel.fetch_message(payload.message_id)

    if not payload.user_id == client.user.id:
        print(f"User {payload.user_id} is in blacklist - {str(check_user_in_blacklist(payload.user_id, load_longterm_lists()))}")

    # If it's the correct emoji
    if payload.emoji.name == trash_emoji:
        # Remove reaction if user is in blacklist
        if check_user_in_blacklist(payload.user_id, load_longterm_lists()):
            print("In blacklist") # <-------------------------------------- THIS CURRENTLY DOES NOT RUN! Idk why. Using "check_user_in_blacklist" normally works.
            # Get the user object for the reaction
            guild = message.guild
            member = guild.get_member(payload.user_id) or await guild.fetch_member(payload.user_id)
            # Finally, remove the reaction
            try:
                await message.remove_reaction(payload.emoji, member)
                print("Removed.")
            except Exception as e:
                logger.error(f"[v{__version__}] || Unknown exception: {e}")
                pass
            return  # Exit early
        # If the message author is the bot, AND the payload was NOT sent by the bot...
        if message.author.id == client.user.id and payload.user_id != client.user.id and not check_user_in_blacklist(payload.user_id, load_longterm_lists()):
            member_count = 0
            for member in message.guild.members:
                if not member.bot:
                    member_count += 1
            # If 4 or more people are in the server...
            if member_count >= 4:
                # And the message already has 2 reactions...
                for reaction in message.reactions:
                    if reaction.emoji == trash_emoji and reaction.count >= 2:
                        await message.delete()
            else:
                await message.delete()
















@client.tree.command(name="privacy")
async def privacy(interaction : discord.Interaction):
    '''See the Privacy Policy of the bot'''
    await interaction.response.send_message(file = discord.File("./privacypolicy.txt")) # <-- EDIT this to your privacy policy location.

bot_info = (
    "About me --- " + str(date.today()) + "\n" +
    "Running on Python: " + sys.version + "\n" +
    "Discord.py version: " + version('discord') + "\n" +
    "ffmpeg version: " + version('ffmpeg') + "\n" +
    "Bot version: " + __version__
)


@client.tree.command(name="bug_report")
async def bug_report(interaction : discord.Interaction, short_desc : str, steps_to_repeat : str, urgent : Literal['Yes', 'No'] = 'No'):
    blacklist_data = load_longterm_lists()
    result = check_user_in_blacklist(interaction.user.id, blacklist_data)
    
    if result:
        uid, reason = result
        await interaction.response.send_message(f"Could not run command! User <@{uid}> is blacklisted.\nReason: {reason}.")
    else:
        await interaction.response.defer()
        embed = discord.Embed(title="Bug Report")
        embed.set_thumbnail(url="https://i.imgur.com/W7FtFry.png")
        embed.add_field(name="**Short Description**", value="**"+short_desc+"**", inline=False)
        embed.add_field(name="Steps to Repeat", value=steps_to_repeat, inline=False)
        embed.add_field(name="Urgent?", value=urgent, inline=False)
        embed.set_footer(text=bot_info)
        channel = interaction.client.get_channel(1124728423810596914) # <-- EDIT this to the your own dev channel if you have one.
        user = interaction.user.name
        userid = interaction.user.id
        if urgent == "Yes":
            await channel.send(content=f"***__!!! URGENT !!!__***\nUser `{user}` - ID `{userid}` has sent a bug report!\n<@883054741263888384>", embed=embed)
        else:
            await channel.send(content=f"User `{user}` - ID `{userid}` has sent a bug report!", embed=embed)
        await interaction.followup.send("Sent bug report:", embed=embed)


@client.tree.command(name="blacklist_add")
@app_commands.describe(user_id_str = "The UserID of the User you wish to add.")
@app_commands.describe(user_mention = "The Mention of the User you wish to add.")
@app_commands.describe(validate = "Whether you wish to checking if the user exists first or go straight to removing them.")
async def blacklist_add(interaction: discord.Interaction, reason: str, user_id_str: str = None, user_mention: discord.Member = None, validate: bool = False):
    """Add User ID to blacklist based on provided ID or mention.

    Args:
        interaction (discord.Interaction): The interaction itself.
        reason (str): The provided reason as to why the User is being added.
        user_id (int, optional): The User ID. Defaults to -1.
        user_mention (discord.Member, optional): The `discord.Member` akin to a Discord mention. Defaults to None.
        validate (bool, optional): Whether to forcibly validate that the User exists. Defaults to False.
    """
    ''' Bot Owner only command - Adds someone to blacklist using their UserID '''
    await interaction.response.defer()
    owner_id = 883054741263888384  # Replace with your user ID

    if user_id_str:
        try:
            user_id = int(user_id_str)
        except:
            await interaction.edit_original_response(content = "Invalid User ID set in `user_id_str`. Please retry.")
            return

    # Required validation
    if user_id == None and user_mention == None:
        await interaction.edit_original_response(content = "UserID and Ping not provided. Please retry.")
        raise UserNotFound
        return
    elif validate:
        if user_mention != None:
            try:
                user_id = user_mention.id
            except:
                await interaction.edit_original_response(content = "User could not be found.")
                return
        if user_id == None:
            await interaction.edit_original_response(content = "User could not be found.")
            return
        
    # Quickly pull gist
    await sync_gist.pull_gist()

    
    # Load the blacklist and whitelist data
    data: dict
    whitelist: list
    blacklist: list
    data = load_longterm_lists()
    admins = data.get("true_natsukians", [])
    whitelist = data.get("whitelist", [])
    blacklist = data.get("blacklist", [])

    if interaction.user.id in admins:
        # Check if whitelist exists and if the user is in it
        if user_id in whitelist:
            await interaction.edit_original_response(content = "User is in the whitelist and cannot be added to the blacklist.")
            return

        if user_id == owner_id:
            await interaction.edit_original_response(content = "You cannot add the Owner to the blacklist. Nice try.")
            return

        if user_id == client.user.id:
            await interaction.edit_original_response(content = "You cannot add the Bot to the blacklist. Nice try.")
            return

        # Add to blacklist if not already present
        if user_id not in blacklist:
            blacklist.append({"uid": user_id, "reason": reason})
            data["blacklist"] = blacklist
            save_data(data)
            await interaction.edit_original_response(content = "Added to blacklist!")
            await sync_gist.push_gist()
            return
        else:
            await interaction.edit_original_response(content = "User is already in the blacklist.")
            return
    else:
        await interaction.edit_original_response(content = "You're not recognized as a Natsukian. You can't add people to the blacklist.")
        return


#@client.tree.command(name="blacklist")
#async def blacklist(interaction : discord.Interaction):
#    ''' Show the Blacklist '''
#    await interaction.response.defer()
#
#    with open("longterm_lists.yaml", "r") as file:
#        data = yaml.safe_load(file)
#
#    embed = discord.Embed(title="Blacklist")
#
#    if "blacklist" in data and data["blacklist"]:
#        blacklist = data["blacklist"]
#
#        i = 0
#        for _ in blacklist:
#            username = interaction.client.get_user(blacklist[i])
#            if username == "None":
#                embed.add_field(name=f"Username: {username}", value=f"User ID: {blacklist[i]}", inline=False)
#            else:
#                embed.add_field(name=f"Unknown Username", value=f"User ID: {blacklist[i]}", inline=False)
#            i += 1
#    else:
#        embed.add_field(name=f"Empty Blacklist", value="Looks like the blacklist is empty. Awesome!", inline=False)
#    
#    await interaction.followup.send(embed=embed)

class UserNotFound(Exception): ...

@client.tree.command(name="blacklist_remove")
@app_commands.describe(user_id_str = "The UserID of the User you wish to add.")
@app_commands.describe(user_mention = "The Mention of the User you wish to add.")
@app_commands.describe(force_remove = "Whether you wish to skip checking if the user exists and go straight to removing them.")
async def blacklist_remove(interaction: discord.Interaction, user_id_str: str = None, user_mention: discord.Member = None, force_remove: bool = False):
    """Remove user from blacklist via ID or mention.

    Args:
        interaction (discord.Interaction): The interaction itself.
        user_id_str (int, optional): The user ID to remove. Defaults to None.
        user_mention (discord.Member, optional): A `discord.Member` akin to pinging someone. Defaults to None.
        force_remove (bool, optional): Skip validating the User and simply check if `user_id` or `user_mention.id` can be removed. Defaults to False.

    Raises:
        UserNotFound: User ID could not be found.
    """
    ''' Bot Owner only command - Removes someone from blacklist using their UserID '''
    await interaction.response.defer()

    
    if user_id_str:
        try:
            user_id = int(user_id_str)
        except:
            await interaction.edit_original_response(content = "Invalid User ID set in `user_id_str`. Please retry.")
            return

    # Cover invalid things.
    if user_id == None and user_mention == None:
        await interaction.edit_original_response(content = "UserID and Ping not provided. Please retry.")
    
    # Make sure both exist properly.
    if not force_remove:
        if user_mention != None:
            try:
                user_id = user_mention.id
            except:
                await interaction.edit_original_response(content = f"User could not be found.")
                return
        if user_id == None:
            await interaction.edit_original_response(content = "User could not be found.")
            return
        
    # Quickly pull gist
    await sync_gist.pull_gist()


    # Load the blacklist and whitelist data
    data: dict
    whitelist: list
    blacklist: list
    data = load_longterm_lists()
    admins = data.get("true_natsukians", [])
    whitelist = data.get("whitelist", [])
    blacklist = data.get("blacklist", [])

    if interaction.user.id in admins:
        # Check if the user is in the whitelist
        if user_id in whitelist:
            await interaction.edit_original_response("User is in the whitelist and cannot be removed from the blacklist.")
            return

        # Remove from blacklist if present
        updated_blacklist = [entry for entry in blacklist if entry['uid'] != user_id]

        if len(updated_blacklist) < len(blacklist):
            data["blacklist"] = updated_blacklist
            save_data(data)
            await interaction.edit_original_response(content = f"Removed user {user_id} from the blacklist.")
            await sync_gist.push_gist()
        else:
            await interaction.edit_original_response(content = "User not found in the blacklist.")
    else:
        await interaction.edit_original_response(content = "You're not recognized as a Natsukian. You can't add people to the blacklist.")
        

@client.tree.command(name="test_error")
async def test_error(interaction: discord.Interaction):
    ''' Sends a test error to test the error logger. '''
    if check_user_is_true_natsukian(interaction.user.id, load_longterm_lists()):
        logger.error(f"[{__version__}] || Test Error! Part 1.")
        try:
            raise Exception("Test Error -_-")
        except Exception as e:
            logger.error(f"[{__version__}] || Test Error! Part 2. --- {e}")


async def print_latency(client):
    while True:
        print(f"Current ping: {(client.latency * 100):.3f}")
        await asyncio.sleep(ping_delay)


# Update and so on the longterm_lists.json


@client.event
async def on_voice_state_update(member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
    await client.wait_until_ready()

    # If bot is in VC but everyone else left
    # For some reason, this doesn't work? When leaving VC, this event might not be firing.
    if after.channel is not None:
        vc_channel = after.channel
        if len(vc_channel.members) <= 1 and vc_channel.members[0].id == client.user.id:
            print("Bot is alone in VC")
            vc = vc_channel.guild.voice_client
            if vc:
                asyncio.create_task(wait_and_disconnect(vc))

    # Only care about the bot's own voice status
    if member.id == client.user.id:
        return
    
    # Bot joined VC
    if before.channel is None and after.channel is not None:
        NatsukiActivity.set_voice_activity(activity_text_data)
    
    # Bot left VC
    elif before.channel is not None and after.channel is None:
        NatsukiActivity.set_random_activity(activity_text_data)
    
    # Bot started streaming
    elif not before.self_stream and after.self_stream:
        await safe_stream_update()
    
    # Bot stopped streaming but still in VC
    elif before.self_stream and not after.self_stream:
        NatsukiActivity.set_voice_activity(activity_text_data)
    

    #
    # Temporarily commented out to see its behavior with the new handling above.
    # Will be deleted if the above works consistently.
    #
    ## Check if the bot is in a voice channel
    #if before.channel is not None:
    #    vc_channel: discord.VoiceChannel = before.channel
    #else:
    #    vc_channel: discord.VoiceChannel = after.channel
    #
    ## If the bot is in the voice channel (if client's user ID is in the list of member IDs)
    #if client.user.id in [member.id for member in vc_channel.members]:
    #    # If there are no members in the voice channel apart from the bot. BOT IS COUNTED! Aka. size is "1" if bot is still in.
    #    if len(vc_channel.members) < 2:
    #        vc: discord.VoiceClient = vc_channel.guild.voice_client
    #        if vc is None:
    #            NatsukiActivity.set_random_activity(activity_text_data)
    #            return  # Bot is not connected to a voice channel
    #
    #        if vc.is_playing():
    #            # Run a loop until the bot finishes playing
    #            while vc.is_playing():
    #                await asyncio.sleep(1)
    #            NatsukiActivity.set_random_activity(activity_text_data)
    #            await vc.disconnect()
    #        else:
    #            # Disconnect the bot immediately
    #            NatsukiActivity.set_random_activity(activity_text_data)
    #            await vc.disconnect()


async def wait_and_disconnect(vc : discord.VoiceClient):
    ''' Waits while VC is playing, and disconnects upon finishing. '''
    if vc is None:
        print("No VC.")
        return

    while vc.is_playing():
        print("Playing...")
        await asyncio.sleep(1)
    NatsukiActivity.set_random_activity(activity_text_data)
    await vc.disconnect()


async def safe_stream_update():
    global last_stream_event
    now = datetime.now(timezone.utc)
    if now - last_stream_event > timedelta(seconds=2):
        last_stream_event = now
        NatsukiActivity.set_streaming_activity(activity_text_data)



@client.event
async def on_ready():      # Check if it runs
    
    global has_started

    # Print Guilds connected
    if print_guilds_connected:
        num = 0
        await client.tree.sync()
        print(f'{client.user} is connected to the following guilds:\n')
        for _ in client.guilds:
            guild = client.guilds[num]
            print(
                f'{num} - {guild.name} (id: {guild.id})'
            )
            num += 1
    
    if (has_started := has_started) is None:
        has_started = False

    # Print latency every 30 seconds
    # Don't do if disabled (set to -1)
    if not has_started:
        NatsukiActivity.set_random_activity(activity_text_data)
        if not ping_delay == -1:
            asyncio.create_task(print_latency(client))
            has_started = True

    # Print ASCII image of Natsuki
    if enable_ascii:
        with open("./natsukis.json", encoding = "utf8") as file:
            image_data = json.load(file)
        image = random.choice(image_data["natsukis"])
        image_id = image["id"]
        image_ascii = image["image"]
        print(f"Choose image <<{image_id}>>")
        print(image_data["logo"])
        print(f"{image_ascii}")
    
    if not os.path.isfile("twitter_embedder_settings.json"):
        with open("twitter_embedder_settings.json", "w") as twitter_embedder_file:
            twitter_embedder_file.write(
                "{\n"
                "   \"vxtwitter\": [],\n"
                "   \"fxtwitter\": [],\n"
                "   \"niggerx\": []\n"
                "}"
            )
    

    # Save loop for usage later (currently in the `play` command)
    client.loop_holder = asyncio.get_running_loop()

    # Check if sync has already been started
    ###if not hasattr(client, 'sync_task_started'):

        # Set the guard attribute so it doesn't start again
        ### client.sync_task_started = True

        # Start the sync loop
        # Temporarily disabled to check if it works without it.
        ### client.loop.create_task(sync_gist.start_sync_loop())

        ###print("Started sync loop.")


print("Please wait a few seconds for the bot to connect")

if is_debugging:
    client.run(os.getenv("DISCORD_TOKEN"))
else:
    client.run(os.getenv("DISCORD_TOKEN"), log_handler=None)