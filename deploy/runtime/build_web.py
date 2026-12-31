"""Render the public client at image build time, offline and without a game."""
from importlib.util import find_spec
from pathlib import Path
import shutil

from django.apps import apps
from django.conf import settings
from django.template import Engine, Context

settings.configure(STATIC_URL="/mud/static/", USE_I18N=False)
apps.populate([])
engine = Engine(
    dirs=["web/templates"],
    libraries={"static": "django.templatetags.static"},
)
html = engine.get_template("webclient/webclient.html").render(Context({
    "game_name": "风暴海崖 · 古堡之谜",
    "websocket_url": "wss://g.4mr.cn/mud/ws",
}))
if "mud_sessionid" in html or 'src="/mud/static/connection.js"' not in html:
    raise RuntimeError("Unexpected static client template")

# Match collectstatic's project-over-framework precedence. No Django project
# setup, database, agent service, migrations or private settings are needed.
root = Path("server/.static")
framework = Path(find_spec("evennia").origin).parent / "web/static"
for source in (framework, Path("web/static")):
    shutil.copytree(source / "webclient", root / "webclient", dirs_exist_ok=True)
    logo = Path("website/images/evennia_logo.png")
    if (source / logo).is_file():
        (root / logo).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / logo, root / logo)
(root / "index.html").write_text(html, encoding="utf-8")
