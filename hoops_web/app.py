import re
from collections.abc import Callable
from datetime import date, timedelta
from functools import partial
from pathlib import Path

from flask import Flask, Response, abort, flash, redirect, render_template, request, url_for

from hoops_season.cap_sheet import CapSheet
from hoops_season.commentary import Commentary, PeriodStory, get_ordinal
from hoops_season.draft_pick import DraftPick
from hoops_season.enums import Per, Role, Source, Stage
from hoops_season.forum_posts import ForumPosts, format_pct, get_thread_title
from hoops_season.history_service import CHAMPION_AWARD, Award, HistoryService
from hoops_season.league_games import PlayedGame
from hoops_season.league_office import LeagueOffice
from hoops_season.player_inputs import STYLE_RATES, get_player_inputs, get_stock_watch
from hoops_season.record_book import RecordBook, get_season_leaders
from hoops_season.rating_service import HIGHEST_RATING, LOWEST_RATING, RatedPlayer, RatingService
from hoops_season.schedule_reader import read_schedule
from hoops_season.season import Season
from hoops_season.season_service import SeasonOverError, SeasonService
from hoops_season.season_store import DayAlreadyPlayedError, SeasonStore
from hoops_season.sim_service import SimService
from hoops_season.standings import CONFERENCES
from hoops_season.statistics import LEADER_CATEGORIES, PlayerTotals
from hoops_season.trade import MOST_TEAMS, PROTECTIONS, Trade, TradeSide, get_assets
from hoops_season.trade_post import TradePost
from hoops_sim.game import Play
from hoops_sim.league_data import IMPACT_FILES
from hoops_sim.minutes_penalty import PENALTIES

from .access import Access, admin_only, refuse_other_sites
from .daily_update import DailyUpdate
from .data_folder import DataFolder
from .team_view import TeamView

LAST_UPDATE = "last-update.txt"
MOST_NAME_LETTERS, MOST_AWARD_LETTERS = 40, 60
RECORD_STATS = {"pts": "Points", "reb": "Rebounds", "ast": "Assists", "stl": "Steals", "blk": "Blocks", "tpm": "Threes"}
DAY_POSTS = {"results": ("Results", ForumPosts.get_results), "standings": ("Standings", ForumPosts.get_standings), "leaders": ("League leaders", ForumPosts.get_leaders),
             "players": ("Player stats", ForumPosts.get_player_statistics), "teams": ("Team stats", ForumPosts.get_team_statistics)}
STAGE_NAMES = {Stage.REGULAR: "Regular season", Stage.PLAY_IN: "Play-In", Stage.FIRST_ROUND: "First Round", Stage.SECOND_ROUND: "Second Round",
               Stage.CONFERENCE_FINALS: "Conference Finals", Stage.FINALS: "Finals"}

ADMIN_PAGES = {"show_playoffs", "show_stock_watch", "show_lineups", "show_draft_rights", "show_trade", "show_history",
               "get_day_post", "get_game_post", "get_series_post", "get_tiebreaker_post"}
RESTARTS = {"without-nba-live": True, "with-nba-live": False}


def create_app(database: str, bundled_data: Path, google_client_id: str | None = None, admin_emails: str | None = None,
               updates_daily: bool = False) -> Flask:
    app = Flask(__name__, static_folder="../public/static")
    store = SeasonStore(database)
    folder = DataFolder(bundled_data, store)
    folder.load_updates(with_stats=False)
    ratings = RatingService(store)
    sim = SimService(folder.path, ratings)
    seasons = SeasonService(store, sim, folder.path)
    history = HistoryService(store, seasons, bundled_data)
    office = LeagueOffice(lambda: seasons.data.teams)
    access = app.extensions["access"] = Access(google_client_id, admin_emails, store)
    app.secret_key = store.get_secret("cookie-secret").encode()
    app.config.update(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=store.is_postgres, PERMANENT_SESSION_LIFETIME=timedelta(days=180),
                      MAX_CONTENT_LENGTH=4_400_000)
    app.jinja_env.filters.update(title_date=get_thread_title, long_date=format_long_date, short_date=format_short_date, pct=format_pct, ordinal=get_ordinal)
    app.before_request(refuse_other_sites)

    def tell_game(game: PlayedGame, plays: list[Play]) -> list[PeriodStory]:
        home, away = (seasons.data.teams[team_id]["name"] for team_id in (game.home_team_id, game.away_team_id))
        return Commentary(home, away, plays).tell()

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

    def update_overalls() -> str:
        try:
            folder.load_updates(with_stats=False)
            if not folder.download_overalls():
                return "League overalls are already up to date."
            reload_league_file()
            return "League overalls updated."
        except Exception as error:
            app.logger.exception("League overalls failed")
            return f"League overalls couldn't be updated, so the last ones stay in use ({error})."

    def update_stats() -> str:
        try:
            if not folder.download_stats():
                return "The new NBA season has only just begun, so last season's stats stay in use."
            sim.forget()
            return "Player stats updated."
        except Exception as error:
            app.logger.exception("Player stats failed")
            return f"Player stats couldn't be updated, so the last ones stay in use ({error})."

    def update_dunks() -> str:
        try:
            folder.download_dunks()
            return "Dunks updated."
        except Exception as error:
            app.logger.exception("Dunks failed")
            return f"Dunks couldn't be updated, so the last ones stay in use ({error})."

    def update_raw_ratings() -> str:
        try:
            sim.forget()
            sim.get_lineups()
            return "Blend updated."
        except Exception as error:
            app.logger.exception("Blend failed")
            return f"The blend couldn't be updated, so the last one stays ({error})."

    def update_everything() -> str:
        results = [update_impact("EPM", folder.download_epm)]
        results += [update_impact(name, partial(folder.download_impact, name)) for name in IMPACT_FILES]
        results += [update_overalls(), update_stats(), update_dunks(), update_raw_ratings()]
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

    @app.before_request
    def hide_admin_pages() -> Response | None:
        return redirect(url_for("show_day")) if request.endpoint in ADMIN_PAGES and not access.is_admin else None

    @app.context_processor
    def add_shared_values() -> dict:
        return {"teams": seasons.data.teams, "user": access.user, "is_admin": access.is_admin, "can_sign_in": bool(google_client_id),
                "league_season": seasons.data.season, "uses_ratings": ratings.is_in_use,
                "impact_dates": get_impact_dates(), "Stage": Stage, "stage_names": STAGE_NAMES}

    @app.get("/")
    @app.get("/team/<int:team_id>")
    def home(team_id: int | None = None):
        if team_id is None and access.user and access.user.is_new:
            return render_template("home.html", get_open_teams=get_open_teams, most_name_letters=MOST_NAME_LETTERS)
        season = seasons.get_season()
        if team_id is None:
            chosen = request.args.get("team", type=int)
            team_id = chosen if chosen in season.teams else get_own_team()
        if team_id not in season.teams:
            abort(404)
        per = next((per for per in Per if per == request.args.get("per")), Per.GAME)
        return render_template("home.html", season=season, team_id=team_id, per=per, roster=get_roster_stats(season, team_id), **get_team_view(team_id))

    def get_own_team() -> int:
        if access.user and access.user.team_id is not None:
            return access.user.team_id
        return min(seasons.data.teams.values(), key=lambda team: team["name"])["team_id"]

    def get_team_view(team_id: int) -> dict:
        view = next((view for view in TeamView if view == request.args.get("view")), TeamView.STATS)
        if view == TeamView.CAP_SHEET:
            return {"view": view, "sheet": (office.get_cap_sheets() or {}).get(team_id)}
        if view == TeamView.DRAFT_PICKS:
            return {"view": view, "picks": get_draft_picks()}
        return {"view": view}

    def get_draft_picks() -> list[DraftPick] | None:
        return office.get_draft_picks(int(seasons.data.season[:4]) + 1)

    def get_roster_stats(season, team_id: int) -> list[tuple]:
        totals = season.get_statistics().players
        roster = [(player, totals.get(player.player_id) or PlayerTotals()) for player in ratings.get_roster(team_id)]
        return sorted(roster, key=lambda row: -row[1].get_average("minutes"))

    @app.get("/games")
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

    def get_open_teams() -> list[dict]:
        taken = {user.team_id for user in access.get_users()}
        return sorted((team for team_id, team in seasons.data.teams.items() if team_id not in taken), key=lambda team: team["name"])

    @app.post("/join")
    def join():
        if not access.user:
            abort(403)
        name, team_id = get_name(), request.form.get("team_id", type=int)
        if not name and not access.user.name:
            flash("Enter your forum name.")
            return redirect(url_for("home"))
        store.add_name(access.user.email, name)
        if access.user.team_id is not None:
            return redirect(url_for("home"))
        if team_id not in seasons.data.teams:
            abort(404)
        if not store.claim_team(access.user.email, team_id):
            flash("That team is taken.")
        return redirect(url_for("home"))

    @app.get("/game/<day>/<key>")
    def show_game(day: str, key: str):
        season = seasons.get_season()
        game = find_game(season, day, key)
        plays = seasons.get_plays(game)
        return render_template("game.html", season=season, game=game, day=day, plays=plays, stories=tell_game(game, plays), view=request.args.get("view"))

    @app.get("/standings")
    def show_standings():
        viewed = get_viewed_season()
        return render_template("standings.html", **viewed, standings=viewed["season"].get_standings(), conferences=CONFERENCES)

    @app.get("/stats")
    def show_stats():
        viewed, playoffs = get_viewed_season(), access.is_admin and request.args.get("playoffs") == "1"
        return render_template("stats.html", **viewed, playoffs=playoffs, view=request.args.get("view", "leaders"), categories=LEADER_CATEGORIES,
                               statistics=viewed["season"].get_statistics(playoffs=playoffs))

    def get_viewed_season() -> dict:
        past_names, name = history.get_past_season_names(), request.args.get("season")
        if name in past_names:
            season, day = history.get_past_season(name), None
        else:
            season, name = seasons.get_season(), seasons.data.season
            day = season.last_date
        return {"season": season, "season_name": name, "season_names": [seasons.data.season, *past_names], "day": day}

    @app.get("/draft-rights")
    def show_draft_rights():
        return render_template("draft_rights.html", picks=get_draft_picks())

    @app.get("/trade")
    def show_trade():
        trade = get_trade()
        return render_template("trade.html", trade=trade, post=trade and TradePost(trade, seasons.data.teams), protections=PROTECTIONS, most_teams=MOST_TEAMS)

    def get_trade() -> Trade | None:
        sheets, picks, season = office.get_cap_sheets(), get_draft_picks(), seasons.get_season()
        if not sheets or not picks:
            return None
        first_draft = int(seasons.data.season[:4]) + 1
        teams = get_trade_teams(sheets)
        sides = {letter: TradeSide(team_id, sheets[team_id], get_assets(team_id, sheets[team_id], picks, first_draft)) for letter, team_id in teams.items()}
        for letter, side in sides.items():
            new_teams = {key: teams.get(value) for key, value in get_choices(f"to-{letter}-").items()}
            side.send(request.args.getlist(f"send-{letter}"), get_choices("terms-"), new_teams, [other for other in sides.values() if other is not side])
        return Trade(list(sides.values()), picks, season.last_date or min(season.schedule), first_draft, is_offseason=not season.next_games)

    def get_trade_teams(sheets: dict[int, CapSheet]) -> dict[str, int]:
        by_name = sorted(sheets, key=lambda team_id: seasons.data.teams[team_id]["name"])
        own_team = access.user.team_id if access.user else None
        teams = {}
        for letter in "abcd"[:MOST_TEAMS]:
            if letter in "ab" or (letter in request.args and letter != request.args.get("remove")):
                choices = [request.args.get(letter, type=int), own_team if letter == "a" else None, *by_name]
                teams[letter] = next(team_id for team_id in choices if team_id in sheets and team_id not in teams.values())
        return teams

    def get_choices(prefix: str) -> dict[str, str]:
        return {name.removeprefix(prefix): value for name, value in request.args.items() if name.startswith(prefix)}

    @app.get("/playoffs")
    def show_playoffs():
        season = seasons.get_season()
        posts = get_posts(season)
        return render_template("playoffs.html", season=season, playoffs=season.playoffs, conferences=CONFERENCES, get_title=posts.get_series_title)

    @app.get("/lineups")
    def show_lineups():
        update_data()
        league, lineups = sim.get_last_loaded()
        return render_template("lineups.html", lineups=lineups, players=league.players)

    @app.get("/players")
    def show_players():
        update_data()
        league, lineups = sim.get_last_loaded()
        return render_template("players.html", players=get_player_inputs(league, lineups), view=request.args.get("view", "impact"), style_rates=STYLE_RATES,
                               penalties=PENALTIES)

    @app.get("/model")
    def show_model():
        return redirect(url_for("show_players", **request.args))

    def get_rated_players() -> list[RatedPlayer]:
        if not ratings.get_players():
            update_data()
            sim.get_lineups()
        return ratings.get_players()

    @app.get("/ratings")
    def show_ratings():
        if not ratings.is_in_use:
            return redirect(url_for("show_players"))
        return render_template("ratings.html", players=get_rated_players(), penalties=PENALTIES, lowest=LOWEST_RATING, highest=HIGHEST_RATING)

    @app.get("/stock-watch")
    def show_stock_watch():
        update_data()
        league, lineups = sim.get_last_loaded()
        return render_template("stock_watch.html", players=get_stock_watch(league, lineups))

    @app.post("/ratings")
    @admin_only
    def change_rating():
        if not ratings.is_in_use:
            abort(404)
        player_id = request.form.get("player_id", type=int)
        before = next((player for player in ratings.get_players() if player.player_id == player_id), None) or abort(404)
        try:
            ratings.change(player_id, int(request.form["offense"]), int(request.form["defense"]))
        except ValueError as error:
            flash(f"{before.name} wasn't changed: {error}.")
        else:
            sim.forget()
            flash(f"{before.name} went from {before.rating.overall} to {ratings.get_ratings()[player_id].overall} OVR.")
        return redirect(url_for("show_ratings", _anchor=f"player-{player_id}"))

    @app.get("/history")
    def show_history():
        summaries, awards = history.get_summaries(), history.get_awards()
        playoffs, sim_only = "playoffs" in request.args, "sim" in request.args
        return render_template("history.html", summaries=summaries, records=RecordBook(summaries, playoffs, with_live=not sim_only), playoffs=playoffs, sim_only=sim_only,
                               has_sim=any(not player.is_live for summary in summaries for player in summary.players), stat_names=RECORD_STATS,
                               team_names={summary.season: summary.teams for summary in summaries}, get_season_leaders=get_season_leaders,
                               winners={(award.season, award.name): award.winner for award in awards}, champion_award=CHAMPION_AWARD,
                               award_names=list(dict.fromkeys(award.name for award in awards if award.name != CHAMPION_AWARD)), award_seasons=sorted({award.season for award in awards}))

    @app.post("/history/award")
    @admin_only
    def give_award():
        season, name, winner = (request.form.get(field, "").strip()[:MOST_AWARD_LETTERS] for field in ("season", "award", "winner"))
        if not re.fullmatch(r"20\d\d/\d\d", season) or not name:
            flash("An award needs a season like 2026/27 and a name.")
        else:
            history.give_award(Award(season, name, winner))
            flash(f"{season} {name}: {winner or 'nobody'}.")
        return redirect(url_for("show_history"))

    @app.post("/history/count")
    @admin_only
    def count_season():
        history.count_current_season("counts" in request.form)
        flash(f"{seasons.data.season} {'counts' if history.counts_current_season else 'does not count'} in league history.")
        return redirect(url_for("commissioner"))

    @app.get("/privacy")
    def show_privacy():
        return render_template("privacy.html")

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
    @admin_only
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
    @admin_only
    def undo():
        choice = request.form["date"]
        if choice in RESTARTS:
            seasons.restart(sims_every_game=RESTARTS[choice])
        else:
            seasons.undo_from(choice)
        return redirect(url_for("show_day"))

    @app.get("/commissioner")
    @admin_only
    def commissioner():
        return render_template("commissioner.html", season=seasons.get_season(), is_open=access.is_open, counts_in_history=history.counts_current_season, users=access.get_users(), roles=list(Role), most_name_letters=MOST_NAME_LETTERS,
                               admin_emails=access.admin_emails, last_update=store.get_text(LAST_UPDATE), can_start_new_season=seasons.can_start_new_season(),
                               has_nba_live_days=bool(seasons.data.nba_live_days), sims_every_game=seasons.sims_every_game)

    @app.post("/users")
    @admin_only
    def change_user():
        user = store.get_user(request.form.get("email", "")) or abort(404)
        team_id = request.form.get("team_id", type=int)
        name = get_name() or user.name
        store.change_user(user.email, name, {role for role in Role if role in request.form.getlist("role")}, team_id if team_id in seasons.data.teams else None)
        flash(f"{name or user.email} is saved.")
        return redirect(url_for("commissioner", _anchor="users"))

    @app.route("/sign-in", methods=["GET", "POST"])
    def sign_in():
        if request.method == "POST" and not access.sign_in(request.form.get("credential", "")):
            flash("Google couldn't confirm that account. Try again.")
        elif request.method == "POST" or access.user:
            return redirect(get_next_page() if access.user.name else url_for("home"))
        return render_template("sign_in.html", google_client_id=google_client_id)

    @app.post("/sign-out")
    def sign_out():
        access.sign_out()
        return redirect(url_for("home"))

    @app.post("/update")
    @admin_only
    def update_now():
        flash(update_everything())
        return redirect(url_for("commissioner"))

    @app.post("/new-season")
    @admin_only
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
        history.put_away_season()
        seasons.put_away_season()
        folder.save_new_season(season, schedule)
        reload_league_file()
        flash(f"The {season} season is ready.")
        return redirect(url_for("commissioner"))

    return app


def find_game(season: Season, day: str, key: str) -> PlayedGame:
    played = season.days.get(day) or abort(404)
    return next((game for game in played.games if game.key == key), None) or abort(404)


def get_name() -> str:
    return request.form.get("name", "").strip()[:MOST_NAME_LETTERS]


def get_next_page() -> str:
    page = request.args.get("next", "")
    return page if re.fullmatch(r"(/[\w-]+)+", page) else url_for("home")


def get_text(content: str) -> Response:
    return Response(content, mimetype="text/plain")


def format_short_date(day: str) -> str:
    played = date.fromisoformat(day)
    return f"{played:%b} {played.day}, {played.year}"


def is_date(day: str) -> bool:
    try:
        return date.fromisoformat(day).isoformat() == day
    except ValueError:
        return False


def format_long_date(day: str) -> str:
    when = date.fromisoformat(day)
    return f"{when:%A, %B} {when.day}, {when.year}"
