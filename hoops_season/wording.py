from hoops_sim.enums import ShotStyle

from .play_reader import OLD_RIM_SHOT, Facts, Kind

MAKES = {
    OLD_RIM_SHOT: ("{player} scores at the rim", "{player} finishes at the rim", "{player} gets it to go at the rim"),
    ShotStyle.DUNK: ("{player} throws it down", "{player} hammers home the dunk", "{player} gets to the rim and slams it",
                     "{player} goes up strong for the dunk",
                     "{player} flushes it with two hands", "{player} dunks it", "{player} rises up and jams it",
                     "{player} attacks the rim and throws down the dunk"),
    ShotStyle.PUTBACK_DUNK: ("{player} slams home the miss", "{player} with the putback dunk", "{player} goes right back up and dunks it"),
    ShotStyle.PUTBACK: ("{player} puts it back in", "{player} goes right back up and scores", "{player} cleans up the miss",
                        "{player} with the putback"),
    ShotStyle.LAYUP: ("{player} lays it in", "{player} takes it in for the layup", "{player} drops in the finger roll",
                      "{player} banks in the layup", "{player} goes in for the easy two"),
    ShotStyle.DRIVING_LAYUP: ("{player} drives and lays it in", "{player} gets into the lane and finishes", "{player} slices to the rim and scores",
                              "{player} beats his man for the layup",
                              "{player} spins in the lane and lays it in", "{player} drives baseline for the reverse layup",
                              "{player} hesitates, goes by his man and scores",
                              "{player} takes the contact and still lays it in"),
    ShotStyle.CLOSE_RANGE: ("{player} powers it in down low", "{player} backs his man down and scores", "{player} muscles it in",
                            "{player} drop steps and scores inside",
                            "{player} scores inside with the up-and-under"),
    ShotStyle.FLOATER: ("{player} drops in the floater", "{player} floats one in from the lane", "{player} gets the floater to fall",
                        "{player} lofts it over the big man and in"),
    ShotStyle.HOOK: ("{player} drops in the hook shot", "{player} turns and hits the baby hook", "{player} gets the hook to fall",
                     "{player} hooks it in over his man"),
    ShotStyle.SHORT_JUMPER: ("{player} hits the short jumper", "{player} pulls up in the lane and scores", "{player} banks in the short jumper",
                             "{player} knocks it down from close range"),
    ShotStyle.MID_RANGE: ("{player} hits the mid-range jumper", "{player} knocks down the open jumper", "{player} is good from mid-range",
                          "{player} sinks the jumper from the elbow"),
    ShotStyle.PULL_UP: ("{player} pulls up and hits the jumper", "{player} stops on a dime and drains the jumper",
                        "{player} rises up from mid-range and scores",
                        "{player} gets to his spot and hits the jumper"),
    ShotStyle.STEP_BACK: ("{player} steps back and hits the jumper", "{player} creates space and knocks down the jumper",
                          "{player} buries the step-back jumper"),
    ShotStyle.FADEAWAY: ("{player} hits the fadeaway", "{player} fades away and scores", "{player} drops in the tough fadeaway",
                         "{player} fades to the baseline and hits it"),
    ShotStyle.TURNAROUND: ("{player} turns around and hits the jumper", "{player} spins and scores over his man",
                           "{player} knocks down the turnaround"),
    ShotStyle.THREE: ("{player} hits a three", "{player} drains a three", "{player} knocks down the three", "{player} connects from downtown",
                      "{player} buries the three", "{player} splashes the three",
                      "{player} hits from the top of the arc", "{player} lets it fly from deep and hits"),
    ShotStyle.CORNER_THREE: ("{player} hits the corner three", "{player} buries it from the corner", "{player} drains the three from the corner",
                             "{player} is all alone in the corner, and he hits the three"),
    ShotStyle.PULL_UP_THREE: ("{player} pulls up for three and hits it", "{player} pulls up from deep and knocks it down",
                              "{player} rises up from deep and drains the three", "{player} walks into a three and buries it",
                              "{player} rises over his man and hits the three"),
    ShotStyle.STEP_BACK_THREE: ("{player} hits the step-back three", "{player} steps back and drains the three",
                                "{player} creates space with the stepback and buries the three",
                                "{player} shakes his man and hits the step-back three")}
ASSISTED_MAKES = {
    OLD_RIM_SHOT: ("{other} finds {player} at the rim", "{other} sets up {player} at the rim",
                   "{player} finishes at the rim off the pass from {other}"),
    ShotStyle.DUNK: ("{other} finds {player} for the dunk", "{other} drops it off to {player} for the slam",
                     "{player} throws it down off the pass from {other}", "{player} cuts, takes the pass from {other} and dunks it",
                     "{other} threads it to {player}, who slams it home", "{other} sets up {player} for the big dunk"),
    ShotStyle.ALLEY_OOP: ("{other} lobs it to {player} for the alley-oop", "{player} throws down the alley-oop from {other}",
                          "{other} tosses it up and {player} slams it home", "{player} goes up and gets the lob from {other}"),
    ShotStyle.LAYUP: ("{other} finds {player} for the layup", "{other} hits {player} on the cut for the layup",
                      "{player} lays it in off the pass from {other}", "{other} drops it off to {player} for the easy two",
                      "{other} slips it to {player}, who lays it in"),
    ShotStyle.FLOATER: ("{player} drops in the floater off the pass from {other}", "{other} finds {player} for the floater",
                        "{player} takes the pass from {other} and floats it in"),
    ShotStyle.HOOK: ("{other} feeds {player} for the hook shot", "{player} hooks it in off the feed from {other}",
                     "{other} gets it to {player} on the block for the hook"),
    ShotStyle.SHORT_JUMPER: ("{other} finds {player} for the short jumper", "{player} hits the short jumper off the pass from {other}",
                             "{player} takes the pass from {other} and scores in the lane"),
    ShotStyle.MID_RANGE: ("{other} finds {player} for the mid-range jumper", "{player} hits from mid-range off the pass from {other}",
                          "{other} kicks it to {player}, who knocks down the jumper",
                          "{player} catches it from {other} and hits the jumper"),
    ShotStyle.THREE: ("{other} finds {player} for three", "{other} sets up {player} for three", "{player} drains a three off the pass from {other}",
                      "{other} kicks it out to {player} for three", "{player} catches it from {other} and buries the three",
                      "{other} swings it to {player}, who hits the three", "{other} finds {player} wide open from deep, and he hits it"),
    ShotStyle.CORNER_THREE: ("{other} kicks it to {player} in the corner for three", "{other} finds {player} for the corner three",
                             "{player} hits the corner three off the pass from {other}",
                             "{other} drives and kicks to {player}, who buries the corner three",
                             "{player} spots up in the corner, gets it from {other} and drains the three")}
MISSES = ("{player} misses the {shot}", "{player} can't get the {shot} to fall", "{player}'s {shot} won't go", "{player}'s {shot} rims out",
          "{player}'s {shot} is off the mark", "{player} leaves the {shot} short")
BLOCKS = ("{other} blocks {player}'s {shot}", "{other} swats away {player}'s {shot}", "{other} rejects {player}'s {shot}",
          "{other} sends back {player}'s {shot}", "{other} gets a hand on {player}'s {shot}")
FAST_BREAK = (" on the break", " in transition")
FREE_THROWS = {(1, 1): "{player} makes the free throw", (0, 1): "{player} misses the free throw",
               (2, 2): "{player} makes both free throws", (1, 2): "{player} makes 1 of 2 at the line", (0, 2): "{player} misses both free throws",
               (3, 3): "{player} makes all three free throws", (2, 3): "{player} makes 2 of 3 at the line", (1, 3): "{player} makes 1 of 3 at the line",
               (0, 3): "{player} misses all three free throws"}
OTHERS = {
    Kind.AND_ONE: ("And one! Foul on {other}", "Counts, and {other} is called for the foul", "And the foul on {other}!"),
    Kind.SHOOTING_FOUL: ("{other} fouls {player} on the shot", "{player} draws a shooting foul on {other}",
                         "{player} gets {other} in the air and draws the foul", "{other} hacks {player} on the way up"),
    Kind.FLOOR_FOUL: ("Non-shooting foul on {other}", "{other} is called for a non-shooting foul", "{other} reaches in and gets called for it"),
    Kind.BONUS_FOUL: ("Foul on {other}, and {player} goes to the line in the bonus",),
    Kind.STEAL: ("{other} steals it from {player}", "{other} takes it away from {player}", "{other} picks {player}'s pocket",
                 "{other} jumps the lane and picks off {player}'s pass",
                 "{other} strips {player}", "{player}'s pass is stolen by {other}"),
    Kind.OFFENSIVE_FOUL: ("Offensive foul on {player}", "{player} is called for an offensive foul",
                          "{player} lowers the shoulder and is called for the charge"),
    Kind.TURNOVER: ("{player} throws it out of bounds", "{player} loses the handle, and it goes out of bounds", "{player} steps out of bounds",
                    "{player}'s pass sails out of bounds"),
    Kind.OFFENSIVE_REBOUND: ("{player} grabs the offensive rebound", "{player} keeps it alive with the offensive rebound",
                             "{player} crashes the glass and gets it", "{player} outworks everybody for the offensive rebound"),
    Kind.TEAM_OFFENSIVE_REBOUND: ("The {team} keep it after the miss",),
    Kind.REBOUND: ("{player} grabs the rebound", "{player} pulls down the rebound", "Rebound, {player}", "{player} clears the glass",
                   "{player} rips down the board"),
    Kind.TEAM_REBOUND: ("{team} ball after the miss",),
    Kind.SUBSTITUTION: ("Checking in for the {team}: {player}",),
    Kind.SHOT_CLOCK: ("Shot clock violation on the {team}",),
    Kind.TIME_EXPIRED: ("Time runs out on the {team}",),
    Kind.RAN_OUT_CLOCK: ("The {team} run out the clock",)}


def get_options(facts: Facts) -> tuple[str, ...]:
    if facts.kind in (Kind.MAKE, Kind.MISS):
        options = get_shot_options(facts)
        return tuple(option + ending for option in options for ending in FAST_BREAK) if facts.fast_break else options
    if facts.kind == Kind.FREE_THROWS:
        return (FREE_THROWS[facts.made, facts.tried],)
    if facts.kind == Kind.TECHNICAL:
        return ("Technical foul on the {opponent}. " + FREE_THROWS[facts.made, 1],)
    if facts.kind == Kind.SHOOTING_FOUL and facts.shot == "three":
        return ("{other} fouls {player} on a three",)
    return OTHERS.get(facts.kind, ())


def get_shot_options(facts: Facts) -> tuple[str, ...]:
    if facts.kind == Kind.MISS:
        return BLOCKS if facts.other else MISSES
    return (ASSISTED_MAKES if facts.other else MAKES)[facts.style]
