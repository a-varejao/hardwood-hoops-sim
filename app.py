import os
from pathlib import Path

from hoops_web.app import create_app
from hoops_web.keep_awake import keep_awake

ROOT = Path(__file__).resolve().parent
PORT = 8770


def update_from_gm_app() -> None:
    from hoops_season.gm_app_export import GM_DATABASE, export_league
    from hoops_sim.league_data import LEAGUE_FILE

    if GM_DATABASE.exists():
        try:
            export_league(ROOT / "data")
        except Exception as error:
            print(f"{LEAGUE_FILE} not updated: {error}")


if __name__ == "__main__":
    update_from_gm_app()

if "RENDER" in os.environ and not os.environ.get("DATABASE_URL"):
    raise RuntimeError("Set DATABASE_URL: this host can't keep results in a file")

app = create_app(os.environ.get("DATABASE_URL") or str(ROOT / "results" / "season.sqlite"), ROOT / "data",
                 os.environ.get("GOOGLE_CLIENT_ID"), os.environ.get("ADMIN_EMAILS"), updates_daily="DATABASE_URL" in os.environ)

if "RENDER_EXTERNAL_URL" in os.environ:
    keep_awake(os.environ["RENDER_EXTERNAL_URL"])

if __name__ == "__main__":
    app.run("localhost", PORT)
