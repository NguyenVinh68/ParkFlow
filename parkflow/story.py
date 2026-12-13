"""The narrator: one plain sentence that tells the shift what is happening now.

The overview shows numbers in the journey scene; this sentence answers the
question a staff member actually asks when they glance at the screen:
"what should I pay attention to right now?"
"""


def lot_figures(state):
    """Counts the narrator can talk about, derived from an overview payload."""
    spots = state["spots"]
    occupied = sum(bool(s["ticket"]) for s in spots)
    paused = sum(bool(s["disabled"]) for s in spots)
    usable = len(spots) - paused
    return dict(
        name=state["lot"]["name"],
        occupied=occupied,
        free=usable - occupied,
        usable=usable,
        rate=round(100 * occupied / usable) if usable else 0,
        waiting=state["request_count"],
        revenue=state.get("receipts", {}).get("total"),   # None for staff
    )


def narrate(state, role):
    """Return one Vietnamese sentence (≤ ~90 chars) that opens today's chapter."""
    f = lot_figures(state)
    # TODO(human): choose what the narrator says, most urgent situation first.
    return f'{f["name"]}: {f["occupied"]} xe đang đỗ, còn {f["free"]} chỗ trống.'
