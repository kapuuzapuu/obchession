"""The board scales with the terminal, with 104x36 as the floor."""

import asyncio
import os
import random

import chess

from obchession import config
from obchession.app import ObchessionApp
from obchession.core.army import army_from_fen
from obchession.core.fight import Fight
from obchession.core.ladder import build_ladder
from obchession.core.postfight import PostFight
from obchession.core.run import new_run
from obchession.data.enemies import POOLS
from obchession.ui.layout import LEFT_COLUMN, MAIN_PAD_X, RIGHT_MIN, board_budget
from obchession.ui.screens.fight import FightScreen
from obchession.ui.screens.postfight import PostFightScreen
from obchession.ui.widgets.board_view import (
    CELL_LADDER,
    BoardView,
    board_size,
    choose_cell,
)

FLOOR = (104, 36)


class FakeEngine:
    def configure(self, elo):
        pass

    def __call__(self, board):
        return next(iter(board.legal_moves))

    def close(self):
        pass


def drive(scenario):
    asyncio.run(scenario())


def make_run():
    army = army_from_fen("8/8/8/8/8/8/PPPPPPPP/RNBQKBNR w - - 0 1")
    ladder = build_ladder(POOLS, config.STAKES[0], random.Random(0))
    return new_run(army, ladder, config.STAKES[0])


def make_fight(run):
    return Fight(
        army=run.army,
        enemy_fen="rnbqkbnr/pppppppp/8/8/8/8/8/8 b - - 0 1",
        opponent=FakeEngine(),
    )


# -- the ladder itself ---------------------------------------------------


def test_the_ladder_only_grows():
    widths = [w for w, _ in CELL_LADDER]
    heights = [h for _, h in CELL_LADDER]
    assert widths == sorted(widths) and len(set(widths)) == len(widths)
    assert heights == sorted(heights) and len(set(heights)) == len(heights)


def test_every_cell_is_odd_so_a_glyph_centres():
    for cell_w, _ in CELL_LADDER:
        assert cell_w % 2 == 1, "cell width %d has no centre column" % cell_w


def test_every_cell_stays_roughly_square_on_screen():
    """Terminal cells are about twice as tall as wide, so squares need ~2:1."""
    for cell_w, cell_h in CELL_LADDER:
        assert abs(cell_w - 2 * cell_h) <= 1, "cell %dx%d is letterboxed" % (
            cell_w, cell_h)


def test_the_minimum_terminal_gets_the_floor_rung():
    assert choose_cell(*board_budget(*FLOOR)) == CELL_LADDER[0]


def test_the_floor_is_never_undercut():
    """Below 104x36 the board stays drawable rather than collapsing."""
    for size in ((70, 20), (40, 12), (1, 1)):
        assert choose_cell(*board_budget(*size)) == CELL_LADDER[0]


def test_a_bigger_terminal_gets_a_bigger_board():
    small = choose_cell(*board_budget(*FLOOR))
    large = choose_cell(*board_budget(160, 50))
    assert large[0] > small[0] and large[1] > small[1]


def test_each_rung_fits_the_size_it_claims():
    """board_size must match what the widget actually draws, or the CSS lies.

    Runs inside a live app because a Textual widget needs a running loop to
    exist at all -- building one standalone works in isolation and then fails
    the moment another async test has run first.
    """
    async def scenario():
        app = ObchessionApp(engine=FakeEngine(), seed=1)
        async with app.run_test(size=FLOOR) as pilot:
            run = make_run()
            await app.push_screen(FightScreen(run, make_fight(run)))
            await pilot.pause()
            view = app.screen.query_one("#board", BoardView)

            for cell_w, cell_h in CELL_LADDER:
                view.cell_w, view.cell_h = cell_w, cell_h
                lines = view._render_board().plain.rstrip("\n").split("\n")
                rendered = (max(len(line) for line in lines), len(lines))
                assert rendered == board_size(cell_w, cell_h), (
                    "cell %dx%d" % (cell_w, cell_h))

    drive(scenario)


def test_a_chosen_rung_always_fits_its_three_columns():
    for width in range(76, 220, 2):
        for height in range(20, 60, 2):
            cell = choose_cell(*board_budget(width, height))
            board_w, _ = board_size(*cell)
            needed = board_w + LEFT_COLUMN + RIGHT_MIN + MAIN_PAD_X
            if cell != CELL_LADDER[0]:
                assert needed <= width, "%dx%d picked %s" % (width, height, cell)


# -- the mouse follows the squares --------------------------------------


def test_clicking_lands_on_the_right_square_at_every_size():
    """The hit-test has to follow the cell size, or the mouse drifts as it grows."""
    async def scenario():
        app = ObchessionApp(engine=FakeEngine(), seed=1)
        async with app.run_test(size=FLOOR) as pilot:
            run = make_run()
            await app.push_screen(FightScreen(run, make_fight(run)))
            await pilot.pause()
            view = app.screen.query_one("#board", BoardView)

            for cell_w, cell_h in CELL_LADDER:
                view.cell_w, view.cell_h = cell_w, cell_h
                for square in (chess.A8, chess.E4, chess.H1, chess.D5):
                    file = chess.square_file(square)
                    rank = chess.square_rank(square)
                    x = 2 + file * cell_w + cell_w // 2
                    y = 1 + (7 - rank) * cell_h + cell_h // 2
                    assert view._square_at(x, y) == square, (
                        "cell %dx%d square %s" % (
                            cell_w, cell_h, chess.square_name(square)))

    drive(scenario)


# -- live screens --------------------------------------------------------


def _overflow(screen, size):
    worst_w = worst_h = 0
    for widget_id in ("#road", "#left", "#center", "#board", "#right"):
        region = screen.query_one(widget_id).region
        worst_w = max(worst_w, region.x + region.width)
        worst_h = max(worst_h, region.y + region.height)
    return worst_w > size[0] or worst_h > size[1], (worst_w, worst_h)


def test_the_fight_board_grows_and_shrinks_with_the_terminal():
    async def scenario():
        app = ObchessionApp(engine=FakeEngine(), seed=1)
        async with app.run_test(size=FLOOR) as pilot:
            run = make_run()
            await app.push_screen(FightScreen(run, make_fight(run)))
            await pilot.pause()
            view = app.screen.query_one("#board", BoardView)
            assert (view.cell_w, view.cell_h) == CELL_LADDER[0]

            await pilot.resize_terminal(160, 50)
            await pilot.pause()
            await pilot.pause()
            grown = (view.cell_w, view.cell_h)
            assert grown != CELL_LADDER[0], "board never grew"

            # ...and back down again
            await pilot.resize_terminal(*FLOOR)
            await pilot.pause()
            await pilot.pause()
            assert (view.cell_w, view.cell_h) == CELL_LADDER[0]

    drive(scenario)


def test_nothing_overflows_at_any_terminal_size():
    async def scenario():
        app = ObchessionApp(engine=FakeEngine(), seed=1)
        async with app.run_test(size=FLOOR) as pilot:
            run = make_run()
            await app.push_screen(FightScreen(run, make_fight(run)))
            await pilot.pause()
            for size in ((104, 36), (110, 32), (120, 38), (130, 40),
                         (160, 50), (200, 60)):
                await pilot.resize_terminal(*size)
                await pilot.pause()
                await pilot.pause()
                bad, worst = _overflow(app.screen, size)
                assert not bad, "%dx%d overflowed to %s" % (size + (worst,))

    drive(scenario)


def test_the_postfight_board_scales_too():
    async def scenario():
        app = ObchessionApp(engine=FakeEngine(), seed=1)
        async with app.run_test(size=FLOOR) as pilot:
            run = make_run()
            phase = PostFight(run, 5, [])
            await app.push_screen(PostFightScreen(run, phase))
            await pilot.pause()
            view = app.screen.query_one("#board", BoardView)
            assert (view.cell_w, view.cell_h) == CELL_LADDER[0]

            await pilot.resize_terminal(160, 50)
            await pilot.pause()
            await pilot.pause()
            assert (view.cell_w, view.cell_h) != CELL_LADDER[0]
            bad, worst = _overflow(app.screen, (160, 50))
            assert not bad, "post-fight overflowed to %s" % (worst,)

    drive(scenario)


# -- the destination marker ---------------------------------------------


def test_the_destination_marker_sits_at_the_cell_centre():
    """The mark is one row tall at every size, and as near centre as it can be.

    An even-height cell has no middle row. A plain dot on the upper inner row
    floats a twelfth of the cell high; the half block `▄` hugs the boundary
    instead and is half a pixel out. Straddling two rows would be exact but
    reads as a block rather than a dot.
    """
    async def scenario():
        app = ObchessionApp(engine=FakeEngine(), seed=1)
        async with app.run_test(size=(160, 55)) as pilot:
            run = make_run()
            await app.push_screen(FightScreen(run, make_fight(run)))
            await pilot.pause()
            view = app.screen.query_one("#board", BoardView)

            for cell_w, cell_h in CELL_LADDER:
                view.cell_w, view.cell_h = cell_w, cell_h
                view.board = chess.Board(None)
                view.targets = {chess.E4}
                rows = view._render_board().plain.split("\n")
                inked = [i for i, row in enumerate(rows)
                         if any(m in row for m in ("·", "▄", "▀"))]
                assert inked, "cell %dx%d drew no marker" % (cell_w, cell_h)
                assert len(inked) == 1, (
                    "cell %dx%d marker should be one row tall, got %s"
                    % (cell_w, cell_h, inked))
                # no header row any more: the board starts at line 0
                assert inked[0] % cell_h == view.glyph_row, (
                    "cell %dx%d marker is not on the middle row" % (cell_w, cell_h))

    drive(scenario)


def test_the_marker_is_centred_horizontally_too():
    async def scenario():
        app = ObchessionApp(engine=FakeEngine(), seed=1)
        async with app.run_test(size=(160, 55)) as pilot:
            run = make_run()
            await app.push_screen(FightScreen(run, make_fight(run)))
            await pilot.pause()
            view = app.screen.query_one("#board", BoardView)

            for cell_w, cell_h in CELL_LADDER:
                view.cell_w, view.cell_h = cell_w, cell_h
                view.board = chess.Board(None)
                view.targets = {chess.A8}        # first file, nearest the label
                for row in view._render_board().plain.split("\n"):
                    for mark in ("·", "▄", "▀"):
                        if mark in row:
                            assert row.index(mark) == cell_w // 2, (
                                "cell %dx%d marker off centre" % (cell_w, cell_h))

    drive(scenario)


# -- the road ------------------------------------------------------------


def _road_frames():
    """Render the road at every position in a run, inside a live app.

    Textual widgets need a running loop to exist at all, so these go through
    `run_test` like every other widget test here.
    """
    from obchession.ui.widgets.road import Road

    frames = []

    async def scenario():
        app = ObchessionApp(engine=FakeEngine(), seed=1)
        async with app.run_test(size=FLOOR) as pilot:
            run = make_run()
            await app.push_screen(FightScreen(run, make_fight(run)))
            await pilot.pause()
            road = app.screen.query_one("#road", Road)
            for position in range(len(run.ladder) + 1):
                run.fight_index = position
                frames.append(road._build(run).plain)

    drive(scenario)
    return frames


def test_the_road_shows_nine_fights_across_three_antes():
    from obchession import config
    from obchession.ui.widgets.road import BOSS, BOSS_AHEAD, FIGHT_AHEAD

    rows = _road_frames()[0].rstrip("\n").split("\n")
    assert len(rows) == 1 + config.ANTES, "a header and one row per ante"
    nodes = sum(r.count(BOSS) + r.count(BOSS_AHEAD) + r.count(FIGHT_AHEAD)
                + r.count("■") for r in rows[1:])
    assert nodes == config.ANTES * config.FIGHTS_PER_ANTE


def test_the_road_marks_where_you_are():
    frames = _road_frames()[:9]
    assert len(set(frames)) == 9, "every fight should look different"


def test_the_road_fills_in_as_you_clear_fights():
    """The map used to carry a "4/9" as well. It does not any more, so the
    thing that counter asserted now has to be asserted of the nodes."""
    from obchession.ui.widgets.road import BOSS, FIGHT_DONE

    total = config.ANTES * config.FIGHTS_PER_ANTE
    for position, frame in enumerate(_road_frames()):
        filled = frame.count(FIGHT_DONE) + frame.count(BOSS)
        assert filled == min(position + 1, total), (
            "at fight %d the map shows %d filled nodes" % (position, filled))


def test_the_road_is_flush_with_the_column():
    """Same left margin as the bench under it, or the column reads as two
    lists that happen to be stacked."""
    for row in _road_frames()[0].rstrip("\n").split("\n"):
        assert not row.startswith(" "), "indented: %r" % row


def test_the_road_fits_the_rail_it_is_drawn_in():
    """17 columns, and the old top bar is not there to spill into."""
    from obchession.ui.layout import LEFT_COLUMN

    for frame in _road_frames():
        for line in frame.split("\n"):
            assert len(line) <= LEFT_COLUMN, (
                "%r is %d wide, rail is %d" % (line, len(line), LEFT_COLUMN))


# -- board coordinates ---------------------------------------------------


def test_a_coordinate_can_never_land_on_a_piece():
    """Labels live in the two corners `piece_art` promises to keep clear.

    That promise is what makes in-cell coordinates possible at all, and it is
    enforced one module away -- so assert it here too, at the point that
    depends on it. If a sprite ever grows into a corner this fails instead of
    quietly swallowing a letter.
    """
    from obchession.ui import piece_art

    for cell_w, cell_h in CELL_LADDER:
        for piece_type in (chess.PAWN, chess.KNIGHT, chess.BISHOP,
                           chess.ROOK, chess.QUEEN, chess.KING):
            sprite = piece_art.art_for(cell_w, cell_h, piece_type)
            if sprite is None:
                continue
            assert sprite[0][cell_w - 1] == " ", (
                "%dx%d piece %d has ink in the rank corner" % (cell_w, cell_h, piece_type))
            assert sprite[cell_h - 1][0] == " ", (
                "%dx%d piece %d has ink in the file corner" % (cell_w, cell_h, piece_type))


def test_every_rank_and_file_is_labelled_exactly_once():
    async def scenario():
        app = ObchessionApp(engine=FakeEngine(), seed=1)
        async with app.run_test(size=(160, 55)) as pilot:
            run = make_run()
            await app.push_screen(FightScreen(run, make_fight(run)))
            await pilot.pause()
            view = app.screen.query_one("#board", BoardView)

            for cell_w, cell_h in CELL_LADDER:
                view.cell_w, view.cell_h = cell_w, cell_h
                view.board = chess.Board()
                plain = view._render_board().plain
                for mark in "12345678abcdefgh":
                    assert plain.count(mark) == 1, (
                        "cell %dx%d drew %r %d times"
                        % (cell_w, cell_h, mark, plain.count(mark)))

    drive(scenario)


def test_the_board_spends_no_columns_on_gutters():
    for cell_w, cell_h in CELL_LADDER:
        assert board_size(cell_w, cell_h) == (8 * cell_w, 8 * cell_h)


# -- the CSS mirror ------------------------------------------------------
#
# `ui.layout` hardcodes sizes that also appear in `ObchessionApp.CSS`, and
# derives the board and the scoresheet from them. The duplication is
# deliberate -- measuring sibling widgets mid-layout is the mis-measurement
# that has broken this UI repeatedly -- but it was unprotected, and it has
# grown from three constants to ten. Changing either copy alone produces no
# error: the board quietly stops fitting, or the scoresheet overflows its
# panel. These read the CSS back and refuse the drift.


def _css_rules():
    """{selector: {property: value}} parsed out of the app's stylesheet."""
    import re

    from obchession.app import ObchessionApp

    rules = {}
    for selector, body in re.findall(r"([#.][\w-]+)\s*\{([^}]*)\}", ObchessionApp.CSS):
        rules[selector] = {
            k.strip(): v.strip()
            for k, _, v in (p.partition(":") for p in body.split(";"))
            if k.strip()
        }
    return rules


def test_the_column_widths_match_the_stylesheet():
    from obchession.ui.layout import LEFT_COLUMN, MAIN_PAD_X, RIGHT_MIN

    css = _css_rules()
    assert int(css["#left"]["width"]) == LEFT_COLUMN
    assert int(css["#right"]["width"]) == RIGHT_MIN
    assert "min-width" not in css["#right"], \
        "the rail is fixed now; an elastic one drew wider empty boxes"
    # `#main`'s padding is "top right bottom left"; the layout budgets both sides
    padding = css["#main"]["padding"].split()
    assert int(padding[1]) + int(padding[-1]) == MAIN_PAD_X


def test_the_panel_heights_match_the_stylesheet():
    """`sheet_rows` subtracts these to decide how many move rows fit. If the
    CSS says 5 and the layout says 4, the sheet is a row out and nothing
    complains."""
    from obchession.ui.layout import (ENEMY_PANEL_ROWS, PANEL_GAP,
                                      PURSE_PANEL_ROWS)

    css = _css_rules()
    assert int(css["#enemy"]["height"]) == ENEMY_PANEL_ROWS
    assert int(css["#payout"]["height"]) == PURSE_PANEL_ROWS
    for selector in ("#enemy", "#payout", "#log"):
        assert int(css[selector].get("margin-bottom", 1)) == PANEL_GAP, (
            "%s disagrees with PANEL_GAP" % selector)


def test_the_sheet_panel_reserves_the_rows_it_claims_to():
    """SHEET_CHROME is 'two of border and one of header'. Assert the border
    is really there rather than trusting the comment."""
    from obchession.ui.layout import SHEET_CHROME, sheet_height, sheet_rows

    css = _css_rules()
    assert css[".panel"]["border"].startswith("round"), \
        "the scoresheet is a .panel; SHEET_CHROME assumes it has a border"
    assert SHEET_CHROME == 2 + 1
    for board_height in (24, 32, 48):
        assert sheet_height(board_height) == sheet_rows(board_height) + SHEET_CHROME


def test_the_composition_is_centred_with_even_margins():
    """It has only two sizes, so every spare column and row is margin. Left
    elastic, the board sat in the top-left corner of a large terminal with a
    growing void under and beside it."""
    from obchession.ui.layout import minimum_terminal

    async def scenario():
        for size in (minimum_terminal(), (140, 44), (220, 62)):
            # a fresh app per size: one app cannot be run_test'd twice
            app = ObchessionApp(engine=FakeEngine(), seed=1)
            async with app.run_test(size=size) as pilot:
                run = make_run()
                await app.push_screen(FightScreen(run, make_fight(run)))
                for _ in range(6):
                    await pilot.pause()
                main = app.screen.query_one("#main").region
                left, right = main.x, size[0] - main.right
                top, bottom = main.y, size[1] - main.bottom
                assert abs(left - right) <= 1, (
                    "%s: %d cols left, %d right" % (size, left, right))
                assert abs(top - bottom) <= 1, (
                    "%s: %d rows above, %d below" % (size, top, bottom))

    drive(scenario)


def test_the_chrome_budget_matches_what_the_screen_actually_draws():
    """CHROME_ROWS counted a row for the top bar long after that bar was
    deleted, so the game asked for one row more than it used and the largest
    squares arrived a rung late. Derive it, then check it against reality."""
    from obchession.ui.layout import CHROME_ROWS

    async def scenario():
        app = ObchessionApp(engine=FakeEngine(), seed=1)
        async with app.run_test(size=(140, 44)) as pilot:
            run = make_run()
            await app.push_screen(FightScreen(run, make_fight(run)))
            for _ in range(6):
                await pilot.pause()
            board = app.screen.query_one("#board").region
            main = app.screen.query_one("#main").region
            assert main.height == board.height + CHROME_ROWS, (
                "#main is %d tall around a %d-row board; CHROME_ROWS says %d"
                % (main.height, board.height, CHROME_ROWS))

    drive(scenario)
