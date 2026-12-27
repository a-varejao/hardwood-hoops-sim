from collections.abc import Callable
from datetime import date, timedelta
from functools import partial
from pathlib import Path

from flask import Flask, Response, abort, flash, redirect, render_template, request, url_for

from hoops_season.enums import Source, Stage
from hoops_season.forum_posts import ForumPosts, format_pct, get_thread_title
from hoops_season.league_games import PlayedGame, ScheduledGame
from hoops_season.schedule_reader import read_schedule
from hoops_season.season import Season
from hoops_season.season_service import SeasonOverError, SeasonService
from hoops_season.season_store import DayAlreadyPlayedError, SeasonStore
from hoops_season.sim_service import SimService
from hoops_season.standings import CONFERENCES
from hoops_season.statistics import LEADER_CATEGORIES
from hoops_sim.league_data import IMPACT_FILES

from .access import Access, commissioner_only, refuse_other_sites
from .daily_update import DailyUpdate
from .data_folder import DataFolder

LAST_UPDATE = "last-update.txt"
DAY_POSTS = {"results": ("Results", ForumPosts.get_results), "standings": ("Standings", ForumPosts.get_standings), "leaders": ("League leaders", ForumPosts.get_leaders),
             "players": ("Player stats", ForumPosts.get_player_statistics), "teams": ("Team stats", ForumPosts.get_team_statistics)}
STAGE_NAMES = {Stage.REGULAR: "Regular season", Stage.PLAY_IN: "Play-In", Stage.FIRST_ROUND: "First Round", Stage.SECOND_ROUND: "Second Round",
               Stage.CONFERENCE_FINALS: "Conference Finals", Stage.FINALS: "Finals"}


def create_app(database: str, bundled_data: Path, google_client_id: str | None = None, admin_emails: str | None = None,
               updates_daily: bool = False) -> Flask:
    app = Flask(__name__, static_folder="../public/static")
    store = SeasonStore(database)
    folder = DataFolder(bundled_data, store)
    folder.load_updates(with_stats=False)
    sim = SimService(folder.path)
    seasons = SeasonService(store, sim, folder.path)
    access = app.extensions["access"] = Access(google_client_id, admin_emails, store.get_secret("cookie-secret"), is_hosted=store.is_postgres)
    app.secret_key = access.secret_key
    app.config.update(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=store.is_postgres, PERMANENT_SESSION_LIFETIME=timedelta(days=180),
                      MAX_CONTENT_LENGTH=4_400_000)
    app.jinja_env.filters.update(title_date=get_thread_title, long_date=format_long_date, pct=format_pct)
    app.before_request(refuse_other_sites)

    def get_posts(season: Season) -> ForumPosts:
        return ForumPosts(season, seasons.data.players)

    def get_date(season: Season) -> str:
        day = request.args.get("date")
        return day if day and is_date(day) else season.last_date or min(season.schedule)

    def reload_league_file() -> None:
        folder.load_updates(with_stats=False)
        seasons.load_data()

    def get_impact_dates() -> dict[str, str]:
        return {"EPM": seasons.data.epm_date} | {name: table.date for name, table in seasons.data.impact_tables.items()}

    def update_impact(name: str, download: Callable[[], bool]) -> str:
        try:
            folder.load_updates(with_stats=False)
            if not download():
                return f"{name} is already up to date."
            reload_league_file()
            return f"{name} updated to {format_long_date(get_impact_dates()[name])}."
        except Exception as error:
            app.logger.exception("%s failed", name)
            return f"{name} couldn't be updated, so the last numbers stay in use ({error})."

    def update_stats() -> str:
        try:
            if not folder.download_stats():
                return "The new NBA season has only just begun, so last season's stats stay in use."
            sim.forget()
            return "Player stats updated."
        except Exception as error:
            app.logger.exception("Player stats failed")
            return f"Player stats couldn't be updated, so the last ones stay in use ({error})."

    def update_everything() -> str:
        results = [update_impact("EPM", folder.download_epm)]
        results += [update_impact(name, partial(folder.download_impact, name)) for name in IMPACT_FILES]
        results.append(update_stats())
        report = f"{format_long_date(date.today().isoformat())}: {' '.join(results)}"
        store.save_file(LAST_UPDATE, report.encode())
        return report

    def update_data() -> None:
        if folder.load_updates():
            seasons.load_data()

    daily_update = DailyUpdate(store, update_everything) if updates_daily else None

    @app.before_request
    def start_daily_update() -> None:
        if daily_update and request.endpoint != "static":
            daily_update.start()

    @app.context_processor
    def add_shared_values() -> dict:
        return {"teams": seasons.data.teams, "is_commissioner": access.is_commissioner, "league_season": seasons.data.season,
                "impact_dates": get_impact_dates(), "Stage": Stage, "stage_names": STAGE_NAMES}

    @app.get("/")
    @app.get("/day/<day>")
    def show_day(day: str | None = None):
        season = seasons.get_season()
        if day and not is_date(day):
            abort(404)
        day = day or get_date(season)
        dates, games, played = season.get_dates(), season.get_games(day), season.days.get(day)
        records = season.get_standings(day).records
        is_regular = bool(games) and games[0].stage == Stage.REGULAR
        return render_template("day.html", season=season, day=day, games=games, played=played, records=records, is_regular=is_regular,
                               can_undo=bool(played) and played.source == Source.SIM, day_posts=DAY_POSTS if played and is_regular else {},
                               is_season_end=day == max(season.schedule), previous=max((other for other in dates if other < day), default=None),
                               following=min((other for other in dates if other > day), default=None), dates=dates)

    @app.get("/game/<day>/<key>")
    def show_game(day: str, key: str):
        season = seasons.get_season()
        return render_template("game.html", season=season, game=find_game(season, day, key), day=day)

    @app.get("/standings")
    def show_standings():
        season = seasons.get_season()
        day = get_date(season)
        return render_template("standings.html", season=season, day=day, standings=season.get_standings(day), conferences=CONFERENCES)

    @app.get("/stats")
    def show_stats():
        season = seasons.get_season()
        day, playoffs = get_date(season), request.args.get("playoffs") == "1"
        view = request.args.get("view", "leaders")
        return render_template("stats.html", season=season, day=day, playoffs=playoffs, view=view, categories=LEADER_CATEGORIES,
                               statistics=season.get_statistics(day, playoffs))

    @app.get("/team/<int:team_id>")
    def show_team(team_id: int):
        season = seasons.get_season()
        if team_id not in season.teams:
            abort(404)
        upcoming = [game for day in season.get_dates() if day not in season.days for game in season.get_games(day) if team_id in game.team_ids]
        return render_template("team.html", season=season, team_id=team_id, record=season.get_standings().records[team_id], statistics=season.get_statistics(),
                               played=[game for game in season.games if team_id in game.team_ids], upcoming=upcoming)

    @app.get("/playoffs")
    def show_playoffs():
        season = seasons.get_season()
        posts = get_posts(season)
        return render_template("playoffs.html", season=season, playoffs=season.playoffs, conferences=CONFERENCES, get_title=posts.get_series_title)

    @app.get("/lineups")
    def show_lineups():
        update_data()
        lineups = sim.get_lineups()
        return render_template("lineups.html", lineups=lineups, players=sim.league.players)

    @app.route("/matchup", methods=["GET", "POST"])
    def show_matchup():
        away, home = (request.values.get(side, type=int) for side in ("away", "home"))
        game = post = None
        if request.method == "POST":
            if away == home or not {away, home} <= seasons.data.teams.keys():
                flash("Pick two different teams.")
            else:
                update_data()
                game = sim.play(ScheduledGame(date.today().isoformat(), home, away, key="matchup"))
                post = get_posts(seasons.get_season()).get_game(game)
        return render_template("matchup.html", away=away, home=home, game=game, post=post)

    @app.get("/post/<kind>/<day>")
    def get_day_post(kind: str, day: str):
        season = seasons.get_season()
        if day not in season.days or kind not in DAY_POSTS:
            abort(404)
        return get_text(DAY_POSTS[kind][1](get_posts(season), day))

    @app.get("/post/game/<day>/<key>")
    def get_game_post(day: str, key: str):
        season = seasons.get_season()
        game = find_game(season, day, key)
        posts = get_posts(season)
        return get_text(posts.get_game(game) if game.stage == Stage.REGULAR else posts.get_playoff_game(game))

    @app.get("/post/series/<key>")
    def get_series_post(key: str):
        season = seasons.get_season()
        series = next((series for series in season.playoffs.series if series.key == key), None) or abort(404)
        return get_text(get_posts(season).get_series(series))

    @app.get("/post/tiebreakers")
    def get_tiebreaker_post():
        return get_text(get_posts(seasons.get_season()).get_tiebreakers())

    @app.post("/sim")
    @commissioner_only
    def sim_next_day():
        if daily_update:
            daily_update.finish()
        update_data()
        try:
            day = seasons.sim_next_day()
        except (SeasonOverError, DayAlreadyPlayedError) as error:
            return {"error": str(error)}, 409
        except Exception as error:
            app.logger.exception("Sim failed")
            return {"error": f"The sim stopped: {error}"}, 500
        season = seasons.get_season()
        return {"date": day.date, "title": get_thread_title(day.date), "stage": day.games[0].stage, "next_date": season.next_date,
                "next_stage": season.next_games[0].stage if season.next_games else None, "fixes": sum(map(len, day.lineup_changes.values()))}

    @app.post("/undo")
    @commissioner_only
    def undo():
        seasons.undo_from(request.form["date"])
        return redirect(url_for("show_day"))

    @app.get("/commissioner")
    def commissioner():
        return render_template("commissioner.html", season=seasons.get_season(), google_client_id=google_client_id, is_open=access.is_open,
                               last_update=store.get_text(LAST_UPDATE), can_start_new_season=access.is_commissioner and seasons.can_start_new_season())

    @app.post("/sign-in")
    def sign_in():
        if not access.sign_in(request.form.get("credential", "")):
            flash("That Google account isn't on the admin list.")
        return redirect(url_for("commissioner"))

    @app.post("/sign-out")
    def sign_out():
        access.sign_out()
        return redirect(url_for("commissioner"))

    @app.post("/update")
    @commissioner_only
    def update_now():
        flash(update_everything())
        return redirect(url_for("commissioner"))

    @app.post("/new-season")
    @commissioner_only
    def start_new_season():
        season = request.form.get("season", "").strip()
        try:
            schedule = read_schedule(season, request.form.get("schedule", ""), seasons.data.teams)
            if not seasons.can_start_new_season():
                raise ValueError("This season isn't over yet")
            if season <= seasons.data.season:
                raise ValueError(f"{season} doesn't come after {seasons.data.season}")
        except ValueError as error:
            flash(str(error))
            return redirect(url_for("commissioner"))
        seasons.put_away_season()
        folder.save_new_season(season, schedule)
        reload_league_file()
        flash(f"The {season} season is ready.")
        return redirect(url_for("commissioner"))

    return app


def find_game(season: Season, day: str, key: str) -> PlayedGame:
    played = season.days.get(day) or abort(404)
    return next((game for game in played.games if game.key == key), None) or abort(404)


def get_text(content: str) -> Response:
    return Response(content, mimetype="text/plain")


def is_date(day: str) -> bool:
    try:
        return date.fromisoformat(day).isoformat() == day
    except ValueError:
        return False


def format_long_date(day: str) -> str:
    when = date.fromisoformat(day)
    return f"{when:%A, %B} {when.day}, {when.year}"
