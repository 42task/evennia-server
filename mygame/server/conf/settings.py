r"""
Evennia settings file.

The available options are found in the default settings file found
here:

https://www.evennia.com/docs/latest/Setup/Settings-Default.html

Remember:

Don't copy more from the default file than you actually intend to
change; this will make sure that you don't overload upstream updates
unnecessarily.

When changing a setting requiring a file system path (like
path/to/actual/file.py), use GAME_DIR and EVENNIA_DIR to reference
your game folder and the Evennia library folders respectively. Python
paths (path.to.module) should be given relative to the game's root
folder (typeclasses.foo) whereas paths within the Evennia library
needs to be given explicitly (evennia.foo).

If you want to share your game dir, including its settings, you can
put secret game- or server-specific settings in secret_settings.py.

"""

# Use the defaults from Evennia unless explicitly overridden
import os
from evennia.settings_default import *
from world.room_limits import parse_capacities

######################################################################
# Evennia base server config
######################################################################



######################################################################
# Settings given in secret_settings.py override those in this file.
######################################################################
try:
    from server.conf.secret_settings import *
except ImportError:
    print("secret_settings.py file not found or failed to import.")

# Keep this tutorial instance on this Mac.
LOCKDOWN_MODE = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]

# Chinese player interface. Keep the database and existing login identities.
SERVERNAME = "风暴海崖 · 古堡之谜"
USE_I18N = True
LANGUAGE_CODE = "zh-hans"
LOCALE_PATHS = [os.path.join(GAME_DIR, "locale"), *LOCALE_PATHS]
COMMAND_PARSER = "server.conf.cmdparser.cmdparser"
SEARCH_AT_RESULT = "server.conf.at_search.at_search_result"
SERVER_SESSION_CLASS = "server.conf.serversession.ServerSession"
INSTALLED_APPS = [*INSTALLED_APPS, "mini"]

# Regional concurrency, independent of the Portal's login and session limits.
STORM_LINE_CAPACITY = int(os.environ.get("STORM_LINE_CAPACITY", "30"))
if STORM_LINE_CAPACITY < 2:
    raise ValueError("STORM_LINE_CAPACITY 至少为 2。")

# Per physical room, not per client, per NPC or per entire region.
STORM_ROOM_CAPACITY = int(os.environ.get("STORM_ROOM_CAPACITY", "5"))
if STORM_ROOM_CAPACITY < 1:
    raise ValueError("STORM_ROOM_CAPACITY 至少为 1。")
STORM_ROOM_CAPACITIES = parse_capacities(os.environ.get("STORM_ROOM_CAPACITIES", ""))

if os.environ.get("EVENNIA_PRODUCTION") == "1":
    from server.conf.production import *
