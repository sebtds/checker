Siege Inventory Bot Setup

Files:
- bot.py
- requirements.txt
- inventory_template.json

What this bot does:
- Saves each Discord user's own Siege inventory locally in inventories.json
- Lets users import/export their inventory as JSON
- Lets users search saved skins with slash commands
- Includes commands for Black Ice, elites, operators, weapons, and summary

Commands:
- /inventory summary
- /inventory help
- /inventory template
- /inventory import_json
- /inventory export
- /inventory clear
- /skins weapon
- /skins operator
- /skins blackice
- /skins elites
- /skins search
- /skins has

How to run:
1. Put bot.py and requirements.txt in the same folder.
2. Install packages:
   pip install -r requirements.txt
3. Set your bot token in an environment variable named DISCORD_TOKEN.
4. Optional: set GUILD_ID to your server ID for faster slash command sync while testing.
5. Run the bot:
   python bot.py

Notes:
- This bot is designed for users to upload/import their own inventory JSON.
- It does not log into Ubisoft accounts or check random accounts.
- Data is stored in inventories.json in the same folder as the bot.
