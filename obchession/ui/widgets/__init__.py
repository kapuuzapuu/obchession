"""Screen furniture: the board, the bench, and the panels beside them.

Widgets here come in two shapes, and the difference is deliberate rather
than historical.

**Stateless readouts** -- `Road`, `EnemyCard`, `Purse`, `Scoresheet`,
`DevBar` -- expose a single `show(...)` that takes the game state and draws
all of it. They hold nothing between calls, so there is no way for what is
on screen to disagree with the run. A screen calls `show` on every refresh
and never thinks about it again.

**Cursor-bearing widgets** -- `BoardView`, `BenchView` -- expose `set_*`
methods and a `redraw()`. They cannot collapse into `show(...)`, because
they own something the game state does not know about: where the cursor is
and whether it is active. Those setters also earn their keep twice over.
They compare before redrawing, so dragging the mouse across a 64-square
board costs one comparison per square instead of 64 repaints; and moving a
cursor posts a message, which is how hover and the arrow keys end up driving
the same highlight rather than two competing ones.

The rule, for anything added later: if the widget can be drawn purely from
`RunState` and friends, give it `show(...)`. Give it setters only when it
owns state of its own, and say in its docstring what that state is.

Geometry belongs to the widget that draws it. `bench.step` walks a bench
cursor because `bench.COLUMNS` is what decides where the cursor can go; the
screens ask rather than re-deriving it. Both screens used to carry their own
copy of that arithmetic.
"""
