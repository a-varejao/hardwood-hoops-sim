from .play_reader import Facts, Kind

MAKES = {"rim": ("{player} scores at the rim", "{player} finishes at the rim", "{player} gets it to go at the rim"),
         "mid-range": ("{player} hits a mid-range jumper", "{player} knocks down a mid-range jumper", "{player} scores from mid-range"),
         "three": ("{player} hits a three", "{player} drains a three", "{player} knocks down a three", "{player} connects from three")}
ASSISTED_MAKES = {"rim": ("{other} finds {player} at the rim", "{other} sets up {player} at the rim", "{player} finishes at the rim off the pass from {other}"),
                  "mid-range": ("{other} finds {player} for a mid-range jumper", "{player} hits from mid-range off the pass from {other}"),
                  "three": ("{other} finds {player} for three", "{other} sets up {player} for three", "{player} drains a three off the pass from {other}")}
MISSES = {"rim": ("{player} misses at the rim", "{player} can't finish at the rim"),
          "mid-range": ("{player} misses from mid-range", "{player} is off from mid-range"),
          "three": ("{player} misses a three", "{player} is off on a three", "{player} can't connect from three")}
BLOCKS = {"rim": ("{other} blocks {player} at the rim", "{other} turns {player} away at the rim", "{other} denies {player} at the rim"),
          "mid-range": ("{other} blocks {player}'s jumper", "{other} gets to {player}'s mid-range jumper"),
          "three": ("{other} blocks {player}'s three",)}
FREE_THROWS = {(1, 1): "{player} makes the free throw", (0, 1): "{player} misses the free throw",
               (2, 2): "{player} makes both free throws", (1, 2): "{player} makes 1 of 2 at the line", (0, 2): "{player} misses both free throws",
               (3, 3): "{player} makes all three free throws", (2, 3): "{player} makes 2 of 3 at the line", (1, 3): "{player} makes 1 of 3 at the line",
               (0, 3): "{player} misses all three free throws"}
OTHERS = {
    Kind.AND_ONE: ("And one! Foul on {other}", "Counts, and {other} is called for the foul"),
    Kind.SHOOTING_FOUL: ("{other} fouls {player} on the shot", "{player} draws a shooting foul on {other}"),
    Kind.FLOOR_FOUL: ("Non-shooting foul on {other}", "{other} is called for a non-shooting foul"),
    Kind.BONUS_FOUL: ("Foul on {other}, and {player} goes to the line in the bonus",),
    Kind.STEAL: ("{other} steals it from {player}", "{other} takes it away from {player}"),
    Kind.OFFENSIVE_FOUL: ("Offensive foul on {player}", "{player} is called for an offensive foul"),
    Kind.TURNOVER: ("{player} turns it over out of play", "{player} loses it out of play"),
    Kind.OFFENSIVE_REBOUND: ("{player} grabs the offensive rebound", "{player} keeps it alive with the offensive rebound"),
    Kind.TEAM_OFFENSIVE_REBOUND: ("The {team} keep it after the miss",),
    Kind.REBOUND: ("{player} grabs the rebound", "{player} pulls down the rebound", "Rebound, {player}"),
    Kind.TEAM_REBOUND: ("{team} ball after the miss",),
    Kind.SUBSTITUTION: ("Checking in for the {team}: {player}",),
    Kind.SHOT_CLOCK: ("Shot clock violation on the {team}",),
    Kind.TIME_EXPIRED: ("Time runs out on the {team}",),
    Kind.RAN_OUT_CLOCK: ("The {team} run out the clock",)}


def get_options(facts: Facts) -> tuple[str, ...]:
    if facts.kind == Kind.MAKE:
        options = (ASSISTED_MAKES if facts.other else MAKES)[facts.shot]
        return tuple(option + " on the break" for option in options) if facts.fast_break else options
    if facts.kind == Kind.MISS:
        options = (BLOCKS if facts.other else MISSES)[facts.shot]
        return tuple(option + " on the break" for option in options) if facts.fast_break else options
    if facts.kind == Kind.FREE_THROWS:
        return (FREE_THROWS[facts.made, facts.tried],)
    if facts.kind == Kind.TECHNICAL:
        return ("Technical foul on the {opponent}. " + FREE_THROWS[facts.made, 1],)
    if facts.kind == Kind.SHOOTING_FOUL and facts.shot == "three":
        return ("{other} fouls {player} on a three",)
    return OTHERS.get(facts.kind, ())
