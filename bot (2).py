
import json
import logging
import os
from io import BytesIO
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands

DATA_FILE = "inventories.json"
TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = os.getenv("GUILD_ID")  # optional, faster slash-command sync for one server

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)


def load_db() -> dict[str, Any]:
    if not os.path.exists(DATA_FILE):
        return {}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        logging.exception("Failed to load %s", DATA_FILE)
        return {}


def save_db(db: dict[str, Any]) -> None:
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, indent=2, ensure_ascii=False)


db: dict[str, Any] = load_db()


def user_key(user_id: int) -> str:
    return str(user_id)


def _ensure_str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    cleaned: list[str] = []
    for item in value:
        if item is None:
            continue
        text = str(item).strip()
        if text:
            cleaned.append(text)
    return cleaned


def normalize_inventory(raw: dict[str, Any], fallback_username: str) -> dict[str, Any]:
    username = str(raw.get("username") or fallback_username).strip() or fallback_username

    operators_raw = raw.get("operators", {})
    weapons_raw = raw.get("weapons", {})
    charms_raw = raw.get("charms", [])
    attachment_skins_raw = raw.get("attachment_skins", [])

    operators: dict[str, dict[str, Any]] = {}
    if isinstance(operators_raw, dict):
        for op_name, op_data in operators_raw.items():
            op_name = str(op_name).strip()
            if not op_name:
                continue
            op_data = op_data if isinstance(op_data, dict) else {}
            operators[op_name] = {
                "headgear": _ensure_str_list(op_data.get("headgear", [])),
                "uniforms": _ensure_str_list(op_data.get("uniforms", [])),
                "elite": bool(op_data.get("elite", False)),
            }

    weapons: dict[str, list[str]] = {}
    if isinstance(weapons_raw, dict):
        for weapon_name, skins in weapons_raw.items():
            weapon_name = str(weapon_name).strip()
            if not weapon_name:
                continue
            weapons[weapon_name] = _ensure_str_list(skins)

    return {
        "username": username,
        "operators": operators,
        "weapons": weapons,
        "charms": _ensure_str_list(charms_raw),
        "attachment_skins": _ensure_str_list(attachment_skins_raw),
    }


def get_user_inventory(user_id: int) -> dict[str, Any] | None:
    return db.get(user_key(user_id))


def set_user_inventory(user_id: int, inventory: dict[str, Any]) -> None:
    db[user_key(user_id)] = inventory
    save_db(db)


def delete_user_inventory(user_id: int) -> bool:
    key = user_key(user_id)
    if key not in db:
        return False
    del db[key]
    save_db(db)
    return True


def count_weapon_skins(inventory: dict[str, Any]) -> int:
    return sum(len(skins) for skins in inventory.get("weapons", {}).values())


def get_black_ice_weapons(inventory: dict[str, Any]) -> list[str]:
    matches: list[str] = []
    for weapon, skins in inventory.get("weapons", {}).items():
        if any(skin.lower() == "black ice" for skin in skins):
            matches.append(weapon)
    return sorted(matches, key=str.lower)


def get_elite_operators(inventory: dict[str, Any]) -> list[str]:
    matches = [
        operator
        for operator, data in inventory.get("operators", {}).items()
        if data.get("elite")
    ]
    return sorted(matches, key=str.lower)


def fuzzy_find_key(mapping: dict[str, Any], query: str) -> str | None:
    query = query.strip().lower()
    if not query:
        return None

    for key in mapping:
        if key.lower() == query:
            return key
    for key in mapping:
        if query in key.lower():
            return key
    return None


def search_inventory(inventory: dict[str, Any], query: str) -> list[str]:
    q = query.strip().lower()
    if not q:
        return []

    results: list[str] = []

    for weapon, skins in inventory.get("weapons", {}).items():
        for skin in skins:
            if q in skin.lower() or q in weapon.lower():
                results.append(f"Weapon • {weapon} • {skin}")

    for operator, data in inventory.get("operators", {}).items():
        for headgear in data.get("headgear", []):
            if q in headgear.lower() or q in operator.lower():
                results.append(f"Operator • {operator} • Headgear • {headgear}")
        for uniform in data.get("uniforms", []):
            if q in uniform.lower() or q in operator.lower():
                results.append(f"Operator • {operator} • Uniform • {uniform}")
        if data.get("elite") and (q in "elite" or q in operator.lower()):
            results.append(f"Operator • {operator} • Elite")

    for charm in inventory.get("charms", []):
        if q in charm.lower():
            results.append(f"Charm • {charm}")

    for attachment_skin in inventory.get("attachment_skins", []):
        if q in attachment_skin.lower():
            results.append(f"Attachment Skin • {attachment_skin}")

    return results


def build_summary_embed(user: discord.abc.User, inventory: dict[str, Any]) -> discord.Embed:
    operators = inventory.get("operators", {})
    weapon_count = count_weapon_skins(inventory)
    black_ice_count = len(get_black_ice_weapons(inventory))
    elite_count = len(get_elite_operators(inventory))
    charms_count = len(inventory.get("charms", []))
    attachment_count = len(inventory.get("attachment_skins", []))

    embed = discord.Embed(
        title=f"Inventory Summary • {inventory.get('username', user.name)}",
        color=discord.Color.blue(),
    )
    embed.add_field(name="Operators Tracked", value=str(len(operators)), inline=True)
    embed.add_field(name="Weapon Skins", value=str(weapon_count), inline=True)
    embed.add_field(name="Black Ice Skins", value=str(black_ice_count), inline=True)
    embed.add_field(name="Elite Skins", value=str(elite_count), inline=True)
    embed.add_field(name="Charms", value=str(charms_count), inline=True)
    embed.add_field(name="Attachment Skins", value=str(attachment_count), inline=True)
    embed.set_footer(text=f"Discord ID: {user.id}")
    return embed


skins_group = app_commands.Group(name="skins", description="Search your saved Siege skins")
inventory_group = app_commands.Group(name="inventory", description="Manage your saved Siege inventory")


@inventory_group.command(name="summary", description="Show a summary of your saved inventory")
async def inventory_summary(interaction: discord.Interaction) -> None:
    inventory = get_user_inventory(interaction.user.id)
    if not inventory:
        await interaction.response.send_message(
            "No inventory saved yet. Use `/inventory template` and `/inventory import_json` first.",
            ephemeral=True,
        )
        return

    await interaction.response.send_message(embed=build_summary_embed(interaction.user, inventory))


@inventory_group.command(name="help", description="Show the JSON format this bot expects")
async def inventory_help(interaction: discord.Interaction) -> None:
    message = (
        "**Expected JSON format**\n"
        "```json\n"
        "{\n"
        '  "username": "seb",\n'
        '  "operators": {\n'
        '    "Ash": {\n'
        '      "headgear": ["Sidewinder"],\n'
        '      "uniforms": ["Tomb Raider"],\n'
        '      "elite": true\n'
        "    }\n"
        "  },\n"
        '  "weapons": {\n'
        '    "R4-C": ["Black Ice", "Plasma Pink"]\n'
        "  },\n"
        '  "charms": ["Gold Chibi"],\n'
        '  "attachment_skins": ["Velveteen"]\n'
        "}\n"
        "```"
    )
    await interaction.response.send_message(message, ephemeral=True)


@inventory_group.command(name="template", description="Download a blank inventory template JSON")
async def inventory_template(interaction: discord.Interaction) -> None:
    template = {
        "username": interaction.user.name,
        "operators": {
            "Ash": {
                "headgear": ["Example Headgear"],
                "uniforms": ["Example Uniform"],
                "elite": False,
            }
        },
        "weapons": {
            "R4-C": ["Example Skin"]
        },
        "charms": ["Example Charm"],
        "attachment_skins": ["Example Attachment Skin"],
    }

    payload = json.dumps(template, indent=2, ensure_ascii=False).encode("utf-8")
    file = discord.File(BytesIO(payload), filename="inventory_template.json")
    await interaction.response.send_message(
        "Fill this out with **your own** inventory, then upload it with `/inventory import_json`.",
        file=file,
        ephemeral=True,
    )


@inventory_group.command(name="import_json", description="Import your inventory from a JSON file")
@app_commands.describe(file="Upload your inventory .json file")
async def inventory_import_json(
    interaction: discord.Interaction,
    file: discord.Attachment,
) -> None:
    if not file.filename.lower().endswith(".json"):
        await interaction.response.send_message(
            "Upload a `.json` file.",
            ephemeral=True,
        )
        return

    if file.size > 2 * 1024 * 1024:
        await interaction.response.send_message(
            "That file is too large. Keep it under 2 MB.",
            ephemeral=True,
        )
        return

    try:
        raw_bytes = await file.read()
        raw_data = json.loads(raw_bytes.decode("utf-8"))
    except UnicodeDecodeError:
        await interaction.response.send_message(
            "The file must be UTF-8 encoded JSON.",
            ephemeral=True,
        )
        return
    except json.JSONDecodeError:
        await interaction.response.send_message(
            "Invalid JSON file. Check your commas, quotes, and brackets.",
            ephemeral=True,
        )
        return

    if not isinstance(raw_data, dict):
        await interaction.response.send_message(
            "The JSON root must be an object.",
            ephemeral=True,
        )
        return

    inventory = normalize_inventory(raw_data, interaction.user.name)
    set_user_inventory(interaction.user.id, inventory)

    await interaction.response.send_message(
        f"Saved inventory for **{inventory['username']}**.\n"
        f"- Operators: {len(inventory['operators'])}\n"
        f"- Weapon skins: {count_weapon_skins(inventory)}\n"
        f"- Black Ice: {len(get_black_ice_weapons(inventory))}",
        ephemeral=True,
    )


@inventory_group.command(name="export", description="Export your saved inventory as JSON")
async def inventory_export(interaction: discord.Interaction) -> None:
    inventory = get_user_inventory(interaction.user.id)
    if not inventory:
        await interaction.response.send_message(
            "No inventory saved yet.",
            ephemeral=True,
        )
        return

    payload = json.dumps(inventory, indent=2, ensure_ascii=False).encode("utf-8")
    file = discord.File(BytesIO(payload), filename=f"inventory_{interaction.user.id}.json")
    await interaction.response.send_message(
        "Here is your saved inventory JSON.",
        file=file,
        ephemeral=True,
    )


@inventory_group.command(name="clear", description="Delete your saved inventory")
async def inventory_clear(interaction: discord.Interaction) -> None:
    deleted = delete_user_inventory(interaction.user.id)
    if not deleted:
        await interaction.response.send_message(
            "You do not have saved inventory data yet.",
            ephemeral=True,
        )
        return

    await interaction.response.send_message(
        "Your saved inventory has been deleted.",
        ephemeral=True,
    )


@skins_group.command(name="weapon", description="Show saved skins for a weapon")
@app_commands.describe(weapon="Weapon name, for example R4-C")
async def skins_weapon(interaction: discord.Interaction, weapon: str) -> None:
    inventory = get_user_inventory(interaction.user.id)
    if not inventory:
        await interaction.response.send_message(
            "No inventory saved yet.",
            ephemeral=True,
        )
        return

    weapons = inventory.get("weapons", {})
    match = fuzzy_find_key(weapons, weapon)
    if not match:
        await interaction.response.send_message(
            f"No weapon found matching `{weapon}`.",
            ephemeral=True,
        )
        return

    skins = weapons[match]
    embed = discord.Embed(
        title=f"{match} Skins",
        description="\n".join(f"• {skin}" for skin in skins) if skins else "No skins saved.",
        color=discord.Color.orange(),
    )
    await interaction.response.send_message(embed=embed)


@skins_group.command(name="operator", description="Show saved cosmetics for an operator")
@app_commands.describe(operator="Operator name, for example Ash")
async def skins_operator(interaction: discord.Interaction, operator: str) -> None:
    inventory = get_user_inventory(interaction.user.id)
    if not inventory:
        await interaction.response.send_message(
            "No inventory saved yet.",
            ephemeral=True,
        )
        return

    operators = inventory.get("operators", {})
    match = fuzzy_find_key(operators, operator)
    if not match:
        await interaction.response.send_message(
            f"No operator found matching `{operator}`.",
            ephemeral=True,
        )
        return

    data = operators[match]
    embed = discord.Embed(title=f"{match} Cosmetics", color=discord.Color.green())
    embed.add_field(
        name="Headgear",
        value="\n".join(f"• {item}" for item in data.get("headgear", [])) or "None",
        inline=False,
    )
    embed.add_field(
        name="Uniforms",
        value="\n".join(f"• {item}" for item in data.get("uniforms", [])) or "None",
        inline=False,
    )
    embed.add_field(
        name="Elite",
        value="Yes" if data.get("elite") else "No",
        inline=False,
    )
    await interaction.response.send_message(embed=embed)


@skins_group.command(name="blackice", description="List all Black Ice skins in your saved inventory")
async def skins_blackice(interaction: discord.Interaction) -> None:
    inventory = get_user_inventory(interaction.user.id)
    if not inventory:
        await interaction.response.send_message(
            "No inventory saved yet.",
            ephemeral=True,
        )
        return

    black_ices = get_black_ice_weapons(inventory)
    if not black_ices:
        await interaction.response.send_message("No Black Ice skins found.")
        return

    embed = discord.Embed(
        title="Black Ice Skins",
        description="\n".join(f"• {weapon}" for weapon in black_ices),
        color=discord.Color.blurple(),
    )
    await interaction.response.send_message(embed=embed)


@skins_group.command(name="elites", description="List all operators with elite skins")
async def skins_elites(interaction: discord.Interaction) -> None:
    inventory = get_user_inventory(interaction.user.id)
    if not inventory:
        await interaction.response.send_message(
            "No inventory saved yet.",
            ephemeral=True,
        )
        return

    elites = get_elite_operators(inventory)
    if not elites:
        await interaction.response.send_message("No elite skins found.")
        return

    embed = discord.Embed(
        title="Elite Skins",
        description="\n".join(f"• {operator}" for operator in elites),
        color=discord.Color.gold(),
    )
    await interaction.response.send_message(embed=embed)


@skins_group.command(name="search", description="Search your saved inventory")
@app_commands.describe(name="Skin, operator, weapon, charm, or attachment skin name")
async def skins_search(interaction: discord.Interaction, name: str) -> None:
    inventory = get_user_inventory(interaction.user.id)
    if not inventory:
        await interaction.response.send_message(
            "No inventory saved yet.",
            ephemeral=True,
        )
        return

    results = search_inventory(inventory, name)
    if not results:
        await interaction.response.send_message(
            f"No matches found for `{name}`.",
            ephemeral=True,
        )
        return

    preview = results[:20]
    embed = discord.Embed(
        title=f"Search Results • {name}",
        description="\n".join(f"• {item}" for item in preview),
        color=discord.Color.teal(),
    )
    if len(results) > 20:
        embed.set_footer(text=f"Showing 20 of {len(results)} matches")
    await interaction.response.send_message(embed=embed)


@skins_group.command(name="has", description="Check whether you own a certain skin/item")
@app_commands.describe(name="Name to look for, for example Black Ice")
async def skins_has(interaction: discord.Interaction, name: str) -> None:
    inventory = get_user_inventory(interaction.user.id)
    if not inventory:
        await interaction.response.send_message(
            "No inventory saved yet.",
            ephemeral=True,
        )
        return

    results = search_inventory(inventory, name)
    if not results:
        await interaction.response.send_message(f"No, `{name}` was not found in your saved inventory.")
        return

    preview = results[:10]
    embed = discord.Embed(
        title=f"Yes, `{name}` was found",
        description="\n".join(f"• {item}" for item in preview),
        color=discord.Color.brand_green(),
    )
    if len(results) > 10:
        embed.set_footer(text=f"Showing 10 of {len(results)} matches")
    await interaction.response.send_message(embed=embed)


@bot.event
async def on_ready() -> None:
    try:
        if GUILD_ID:
            guild = discord.Object(id=int(GUILD_ID))
            bot.tree.copy_global_to(guild=guild)
            synced = await bot.tree.sync(guild=guild)
            logging.info("Synced %s guild commands to %s", len(synced), GUILD_ID)
        else:
            synced = await bot.tree.sync()
            logging.info("Synced %s global commands", len(synced))
    except Exception:
        logging.exception("Slash command sync failed")

    if bot.user:
        logging.info("Logged in as %s (%s)", bot.user, bot.user.id)


@bot.tree.error
async def on_app_command_error(
    interaction: discord.Interaction,
    error: app_commands.AppCommandError,
) -> None:
    logging.exception("App command error: %s", error)

    message = "Something went wrong while running that command."
    if isinstance(error, app_commands.CommandOnCooldown):
        message = f"That command is on cooldown. Try again in {error.retry_after:.1f}s."

    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


bot.tree.add_command(skins_group)
bot.tree.add_command(inventory_group)

if not TOKEN:
    raise RuntimeError("Missing DISCORD_TOKEN environment variable.")

bot.run(TOKEN)
