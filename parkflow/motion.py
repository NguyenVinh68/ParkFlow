"""Motion for the ParkFlow console: tweens, colour blending and story scenes.

Tk has no CSS transitions, so every effect here is a small ``after`` loop driven
by wall-clock time. Each loop stops by itself when its widget is destroyed, so
re-rendering a page never leaks timers. Set PARKFLOW_REDUCED_MOTION=1 to jump
straight to the final frame (accessibility, slow remote desktops).
"""
import math
import os
import time
import tkinter as tk

from .visuals import BG, PANEL, ALT, FG, MUTED, TEAL, LINE, GOLD, BLUE, FACE, rounded_shape

REDUCED = os.environ.get("PARKFLOW_REDUCED_MOTION", "") == "1"
FRAME = 16          # ~60 fps for short tweens
SCENE_FRAME = 33    # ~30 fps for looping scenes: smooth enough, cheap on CPU
ROAD = "#2E4743"
ROAD_LINE = "#C9D6CC"
RED = "#C2563F"
CAR_COLORS = (TEAL, BLUE, GOLD, "#9A4E7A")


def ease_out(t):
    return 1 - (1 - t) ** 3


def ease_in_out(t):
    return t * t * (3 - 2 * t)


def ease_back(t):
    """Overshoots slightly, then settles: good for things that 'pop'."""
    c = 1.70158
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def blend(a, b, t):
    """Mix two #RRGGBB colours; t=0 gives a, t=1 gives b."""
    t = max(0.0, min(1.0, t))
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(pa, pb))


def alive(widget):
    try:
        return bool(widget.winfo_exists())
    except tk.TclError:
        return False


def later(widget, ms, fn, *args):
    """widget.after that is cancelled automatically when the window closes.

    Plain ``after`` callbacks outlive a destroyed root and then fail with
    'invalid command name'; keeping the ids per root lets us cancel them all.
    """
    try:
        root = widget._root()
    except tk.TclError:
        return None
    timers = root.__dict__.get("_parkflow_timers")
    if timers is None:
        timers = root.__dict__["_parkflow_timers"] = set()

        def cancel_all(event):
            # Use event.widget, not a captured `root`: a closure over root would
            # form a reference cycle, and if the GC later breaks it on a worker
            # thread Tcl aborts with "async handler deleted by the wrong thread".
            owner = event.widget
            if owner is not owner._root():
                return
            for job in list(timers):
                try:
                    owner.after_cancel(job)
                except tk.TclError:
                    pass
            timers.clear()
        root.bind("<Destroy>", cancel_all, add="+")
    job = None

    def run():
        timers.discard(job)
        if alive(widget):
            fn(*args)
    job = widget.after(ms, run)
    timers.add(job)
    return job


def animate(widget, duration, step, done=None, ease=ease_out, delay=0):
    """Call step(progress 0..1) every frame for `duration` ms, then done()."""
    if REDUCED:
        step(1.0)
        if done:
            done()
        return

    def begin():
        start = time.perf_counter()

        def tick():
            if not alive(widget):
                return
            t = min(1.0, (time.perf_counter() - start) * 1000 / duration)
            try:
                step(ease(t))
                if t < 1:
                    later(widget, FRAME, tick)
                elif done:
                    done()
            except tk.TclError:
                return
        tick()

    if delay:
        later(widget, delay, begin)
    else:
        begin()


def count_up(label, start, target, fmt=str, duration=900, delay=0):
    """Roll a Label's number from start to target (numbers feel 'live')."""
    if start == target:
        label.config(text=fmt(target))
        return
    animate(label, duration, lambda t: label.config(text=fmt(round(start + (target - start) * t))), delay=delay)


def fade_text(label, start, end, duration=320, delay=0):
    label.config(fg=start)
    animate(label, duration, lambda t: label.config(fg=blend(start, end, t)), delay=delay)


def typewriter(label, message, speed=18, delay=0, setter=None):
    """Reveal text one character at a time, like a narrator speaking.

    `setter(text)` replaces label.config for targets such as canvas items.
    """
    show = setter or (lambda value: label.config(text=value))
    if REDUCED:
        show(message)
        return
    show("")

    def write(i=0):
        if not alive(label):
            return
        show(message[:i])
        if i < len(message):
            later(label, speed, write, i + 1)
    later(label, delay, write) if delay else write()


def underline(parent, color=TEAL, width=64, height=3):
    """An accent rule that grows from the left when a page opens."""
    c = tk.Canvas(parent, width=width, height=height, bg=parent.cget("bg"), highlightthickness=0)
    bar = c.create_rectangle(0, 0, 0, height, fill=color, outline="")
    animate(c, 520, lambda t: c.coords(bar, 0, 0, width * t, height), ease=ease_out)
    c.replay = lambda: animate(c, 520, lambda t: c.coords(bar, 0, 0, width * t, height))
    return c


# ---------------------------------------------------------------- the car ---

def draw_car(canvas, x, ground, color, tag):
    """Side view of a small hatchback whose front bumper sits at x."""
    body = rounded_shape(canvas, x - 46, ground - 15, 46, 13, 6, color)
    cabin = rounded_shape(canvas, x - 37, ground - 25, 25, 13, 6, color)
    glass = rounded_shape(canvas, x - 33, ground - 22, 17, 7, 3, "#DCEBEA")
    lamp = canvas.create_oval(x - 4, ground - 12, x, ground - 8, fill="#FFE6A3", outline="")
    wheels = [canvas.create_oval(cx - 5, ground - 7, cx + 5, ground + 3, fill="#1D2B2A", outline="#55706A")
              for cx in (x - 36, x - 11)]
    for item in (body, cabin, glass, lamp, *wheels):
        canvas.addtag_withtag(tag, item)
    canvas.addtag_withtag(tag + "paint", body)
    canvas.addtag_withtag(tag + "paint", cabin)


# -------------------------------------------------------- journey scene ---

class JourneyScene(tk.Canvas):
    """A looping, clickable story of one parking visit.

    chapters: list of dicts {title, value, fmt, detail, action}. A car drives
    from chapter to chapter; the chapter it stops at lights up. `clock` is a
    perf_counter timestamp shared by the App so the story continues where it
    left off when the overview re-renders with fresh data.
    """
    MOVE = 1.15
    DWELL = 1.75
    HEIGHT = 178
    ARM = 26        # barrier arm length; short enough to clear the titles when raised

    def __init__(self, parent, chapters, clock, previous=None):
        super().__init__(parent, height=self.HEIGHT, bg=parent.cget("bg"), highlightthickness=0)
        self.chapters = chapters
        self.clock = clock
        self.previous = previous or {}
        self.active = None
        self.cycle = None
        self.car_x = None
        self.xs = []
        self.job = None
        self.counted = False
        self.bind("<Configure>", self.layout)
        self.bind("<Destroy>", self.stop)

    # timeline ----------------------------------------------------------
    def keyframes(self, w):
        xs = [-60] + self.xs + [w + 70]
        frames, t = [], 0.0
        for i in range(len(xs) - 1):
            frames.append((t, t + self.MOVE, xs[i] + (20 if i else 0), xs[i + 1] + 20, None))
            t += self.MOVE
            if i < len(self.xs):
                frames.append((t, t + self.DWELL, xs[i + 1] + 20, xs[i + 1] + 20, i))
                t += self.DWELL
        return frames, t

    def position(self, elapsed, w):
        frames, total = self.keyframes(w)
        cycle, local = divmod(elapsed, total)
        for start, end, a, b, station in frames:
            if local < end:
                p = (local - start) / (end - start)
                return int(cycle), a + (b - a) * ease_in_out(p), station
        return int(cycle), frames[-1][3], None

    # static layer ------------------------------------------------------
    def layout(self, event=None):
        w, h = self.winfo_width(), self.HEIGHT
        if w < 200:
            return
        self.delete("all")
        n = len(self.chapters)
        margin = w * 0.09
        self.xs = [margin + i * (w - 2 * margin) / (n - 1) for i in range(n)]
        self.ground = 108
        g = self.ground
        # road with lane dashes and a progress rail that fills behind the car
        rounded_shape(self, 0, g - 1, w, 14, 7, ROAD)
        self.create_line(0, g + 6, w, g + 6, fill=ROAD_LINE, dash=(10, 12), width=2)
        self.rail = self.create_line(0, g - 2, 0, g - 2, fill=TEAL, width=3, capstyle="round")
        self.gates = {}
        for i, (x, ch) in enumerate(zip(self.xs, self.chapters)):
            tag = f"st{i}"
            # chapter badge + title
            self.create_oval(x - 12, 4, x + 12, 28, fill=ALT, outline="", tags=(tag, tag + "badge"))
            self.create_text(x, 16, text=str(i + 1), font=(FACE, 10, "bold"), fill=MUTED, tags=(tag, tag + "num"))
            self.create_text(x, 42, text=ch["title"], font=(FACE, 10, "bold"), fill=MUTED, tags=(tag, tag + "title"))
            # value + detail under the road
            shown = ch["value"] if self.counted else self.previous.get(i, 0 if isinstance(ch["value"], (int, float)) else ch["value"])
            self.create_text(x, 140, text=ch.get("fmt", str)(shown) if ch["value"] is not None else "",
                             font=(FACE, 16, "bold"), fill=FG, tags=(tag, tag + "value"))
            self.create_text(x, 164, text=ch["detail"], font=(FACE, 9), fill=MUTED, tags=(tag, tag + "detail"))
            self.prop(i, x, g)
            if ch.get("action"):
                self.tag_bind(tag, "<Button-1>", lambda e, a=ch["action"]: a())
                self.tag_bind(tag, "<Enter>", lambda e: self.config(cursor="hand2"))
                self.tag_bind(tag, "<Leave>", lambda e: self.config(cursor=""))
        self.active = None
        self.cycle = None
        self.car_x = None
        if not self.counted:
            self.counted = True
            for i, ch in enumerate(self.chapters):
                if isinstance(ch["value"], (int, float)):
                    start = self.previous.get(i, 0)
                    fmt = ch.get("fmt", str)
                    item = self.find_withtag(f"st{i}value")
                    animate(self, 1000, lambda t, it=item, a=start, b=ch["value"], f=fmt:
                            self.itemconfig(it, text=f(round(a + (b - a) * t))), delay=180 + i * 140)
        if self.job is None:
            self.tick()

    def prop(self, i, x, g):
        """Scenery that tells each chapter at a glance."""
        if i == 0:      # kiosk booth with a glowing screen
            rounded_shape(self, x - 40, g - 34, 16, 34, 4, "#C5D6CC")
            self.create_rectangle(x - 37, g - 30, x - 27, g - 22, fill=TEAL, outline="", tags="screen")
        elif i == 2:    # parking sign
            self.create_line(x + 34, g - 2, x + 34, g - 38, fill=MUTED, width=2)
            rounded_shape(self, x + 26, g - 52, 17, 17, 4, BLUE)
            self.create_text(x + 34.5, g - 43.5, text="P", fill="white", font=(FACE, 9, "bold"))
        else:           # barrier gates at check-in (1) and exit (3)
            post = x + 28
            self.create_rectangle(post - 2, g - 30, post + 2, g, fill="#5D6F6A", outline="")
            arm = self.create_line(post, g - 27, post - self.ARM, g - 27, fill=RED, width=4, capstyle="round")
            light = self.create_oval(post + 4, g - 34, post + 11, g - 27, fill=RED, outline="")
            if i == 3:
                self.create_text(post + 20, g - 12, text="₫", fill=GOLD, font=(FACE, 13, "bold"))
            self.gates[i] = (post, g - 27, arm, light)

    # animation ---------------------------------------------------------
    def tick(self):
        self.job = None
        if not alive(self):
            return
        w = self.winfo_width()
        if w < 200 or not self.xs:
            self.job = later(self, SCENE_FRAME, self.tick)
            return
        elapsed = 0 if REDUCED else time.perf_counter() - self.clock
        cycle, x, station = self.position(elapsed, w)
        if REDUCED:
            x, station = self.xs[1] + 20, 1
        if cycle != self.cycle:
            self.delete("car")
            draw_car(self, x, self.ground, CAR_COLORS[cycle % len(CAR_COLORS)], "car")
            self.cycle, self.car_x = cycle, x
        elif x != self.car_x:
            self.move("car", x - self.car_x, 0)
            self.car_x = x
        self.coords(self.rail, 0, self.ground - 2, max(0, x - 44), self.ground - 2)
        for i, (post, y, arm, light) in self.gates.items():
            # lift the arm as the car approaches, lower it once it has passed
            # open while the car's front is within [post-70, post+45] (its rear
            # has cleared the post by then), easing over 30 px either side
            front = x - post
            lift = 1.0 if -70 < front < 45 else max(0.0, 1 - min(abs(front + 70), abs(front - 45)) / 30)
            angle = math.radians(84 * ease_in_out(lift))
            self.coords(arm, post, y, post - self.ARM * math.cos(angle), y - self.ARM * math.sin(angle))
            self.itemconfig(light, fill=TEAL if lift > .5 else RED)
        nearest = station
        if nearest is None:
            ahead = [i for i, sx in enumerate(self.xs) if sx + 20 >= x]
            nearest = ahead[0] if ahead and abs(self.xs[ahead[0]] + 20 - x) < 60 else None
        if nearest != self.active:
            self.highlight(self.active, False)
            self.highlight(nearest, True)
            self.active = nearest
        blink = int(elapsed * 2) % 2
        self.itemconfig("screen", fill=TEAL if blink else "#5FB5A3")
        if not REDUCED:
            self.job = later(self, SCENE_FRAME, self.tick)

    def highlight(self, i, on):
        if i is None:
            return
        tag = f"st{i}"
        if on:
            animate(self, 260, lambda t: (self.itemconfig(tag + "badge", fill=blend(ALT, TEAL, t)),
                                          self.itemconfig(tag + "title", fill=blend(MUTED, TEAL, t))))
            self.itemconfig(tag + "num", fill="white")
        else:
            animate(self, 400, lambda t: (self.itemconfig(tag + "badge", fill=blend(TEAL, ALT, t)),
                                          self.itemconfig(tag + "title", fill=blend(TEAL, MUTED, t))))
            self.itemconfig(tag + "num", fill=MUTED)

    def stop(self, event=None):
        if event is not None and event.widget is not self:
            return
        if self.job:
            try:
                self.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None


# ---------------------------------------------------------- ambient lot ---

class AmbientLot(tk.Canvas):
    """Background for the sign-in screen: a quiet lot where cars come and go."""

    def __init__(self, parent):
        super().__init__(parent, bg=BG, highlightthickness=0)
        self.start = time.perf_counter()
        self.lanes = []
        self.captions = {}   # tag -> [text, relx, y offset from centre, font, colour, wrap]

    def caption(self, tag, relx, dy, font, color, wrap=0):
        """Text painted on the floor itself, so no opaque box hides the lot."""
        self.captions[tag] = ["", relx, dy, font, color, wrap]
        self.paint_caption(tag)
        return lambda value: self.set_caption(tag, value)

    def set_caption(self, tag, value):
        self.captions[tag][0] = value
        self.itemconfig(tag, text=value)

    def paint_caption(self, tag):
        value, relx, dy, font, color, wrap = self.captions[tag]
        self.delete(tag)
        self.create_text(self.winfo_width() * relx, self.winfo_height() / 2 + dy, text=value, anchor="w",
                         font=font, fill=color, width=wrap, tags=tag)
        self.job = None
        self.bind("<Configure>", self.layout)
        self.bind("<Destroy>", lambda e: e.widget is self and self.job and self.after_cancel(self.job))

    def layout(self, event=None):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 50:
            return
        self.delete("all")
        # faint painted bays across the floor
        for row in range(0, h, 120):
            for col in range(-20, w, 74):
                self.create_line(col, row + 20, col, row + 74, fill=LINE, width=2)
            self.create_line(0, row + 98, w, row + 98, fill="#E9ECE2", width=26)
            self.create_line(0, row + 98, w, row + 98, fill="#DCE3D8", dash=(14, 18), width=2)
        # traffic on the outer aisles, clear of the text in the middle band
        self.lanes = []
        mid = h / 2
        rows = [r for r in range(98, h, 120) if abs(r - mid) > 120]
        lanes = list(zip(rows[:1] + rows[-2:], (70, -52, 88), (TEAL, BLUE, GOLD)))
        for i, (row, speed, color) in enumerate(lanes):
            tag = f"car{i}"
            draw_car(self, 0, row + 6, color, tag)
            if speed < 0:  # mirror: drive right-to-left
                self.scale(tag, 0, 0, -1, 1)
            self.lanes.append((tag, speed, 0.0))
        for tag in self.captions:
            self.paint_caption(tag)
        if self.job is None:
            self.tick()

    def tick(self):
        self.job = None
        if not alive(self):
            return
        w = self.winfo_width()
        elapsed = time.perf_counter() - self.start
        moved = []
        for i, (tag, speed, last) in enumerate(self.lanes):
            span = w + 140
            x = (elapsed * speed + i * 260) % span - 70
            if speed < 0:
                x = span - ((elapsed * -speed + i * 260) % span) - 70
            self.move(tag, x - last, 0)
            moved.append((tag, speed, x))
        self.lanes = moved
        if not REDUCED:
            self.job = later(self, SCENE_FRAME, self.tick)


# ------------------------------------------------------------- stepper ---

class Stepper(tk.Canvas):
    """Numbered steps joined by a line; the progress bar slides between them."""

    def __init__(self, parent, steps, width=420):
        super().__init__(parent, width=width, height=58, bg=parent.cget("bg"), highlightthickness=0)
        self.steps = steps
        self.current = 0
        pad = 40   # room for the outer labels, which are centred on their dots
        self.xs = [pad + i * (width - 2 * pad) / (len(steps) - 1) for i in range(len(steps))]
        self.create_line(self.xs[0], 16, self.xs[-1], 16, fill=LINE, width=3)
        self.bar = self.create_line(self.xs[0], 16, self.xs[0], 16, fill=TEAL, width=3)
        for i, (x, label) in enumerate(zip(self.xs, steps)):
            self.create_oval(x - 12, 4, x + 12, 28, fill=ALT, outline="", tags=f"dot{i}")
            self.create_text(x, 16, text=str(i + 1), font=(FACE, 9, "bold"), fill=MUTED, tags=f"num{i}")
            self.create_text(x, 45, text=label, font=(FACE, 9), fill=MUTED, tags=f"lab{i}")
        self.go(0)

    def go(self, index):
        start_x = self.coords(self.bar)[2]
        end_x = self.xs[index]
        for i in range(len(self.steps)):
            done = i <= index
            self.itemconfig(f"dot{i}", fill=TEAL if done else ALT)
            self.itemconfig(f"num{i}", fill="white" if done else MUTED)
            self.itemconfig(f"lab{i}", fill=FG if i == index else MUTED,
                            font=(FACE, 9, "bold" if i == index else "normal"))
        animate(self, 380, lambda t: self.coords(self.bar, self.xs[0], 16, start_x + (end_x - start_x) * t, 16))
        self.current = index


class ArrivalCheck(tk.Canvas):
    """Kiosk success moment: the car rolls up, the barrier lifts, a tick pops."""

    def __init__(self, parent, width=420):
        super().__init__(parent, width=width, height=92, bg=parent.cget("bg"), highlightthickness=0)
        self.w = width

    def play(self):
        self.delete("all")
        g, w = 72, self.w
        rounded_shape(self, 0, g - 1, w, 12, 6, ROAD)
        post = w * .62
        self.create_rectangle(post - 2, g - 34, post + 2, g, fill="#5D6F6A", outline="")
        arm = self.create_line(post, g - 30, post - 56, g - 30, fill=RED, width=4, capstyle="round")
        draw_car(self, -10, g, TEAL, "car")
        state = {"x": -10}

        def drive(t):
            x = -10 + (post - 66 + 10) * t
            self.move("car", x - state["x"], 0)
            state["x"] = x

        def lift(t):
            a = math.radians(80 * t)
            self.coords(arm, post, g - 30, post - 56 * math.cos(a), g - 30 - 56 * math.sin(a))

        def tick_mark():
            cx, cy = w * .86, g - 30
            ring = self.create_oval(cx, cy, cx, cy, fill=TEAL, outline="")
            mark = self.create_line(cx - 8, cy, cx - 2, cy + 6, cx + 9, cy - 7, fill="white", width=3,
                                    capstyle="round", joinstyle="round", state="hidden")

            def pop(t):
                r = 20 * t
                self.coords(ring, cx - r, cy - r, cx + r, cy + r)
                if t > .6:
                    self.itemconfig(mark, state="normal")
            animate(self, 420, pop, ease=ease_back)

        animate(self, 900, drive, ease=ease_out,
                done=lambda: animate(self, 360, lift, done=tick_mark, ease=ease_in_out))
