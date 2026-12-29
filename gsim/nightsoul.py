"""Nightsoul Burst, which the game gives every party with a character from Natlan.

An Elemental hit by anyone triggers it, once every 18, 12 or 9 s with one, two or at least three
characters from Natlan. It deals no damage: it only sets off talents and artifacts, through the event
"nightsoul burst". Someone who is in Nightsoul's Blessing has the status "nightsoul".
"""
NATLAN = {"chasca", "citlali", "iansan", "ifa", "kachina", "kinich", "mavuika", "mualani", "ororon",
          "varesa", "xilonen"}
WAIT = {1: 18 * 60, 2: 12 * 60, 3: 9 * 60, 4: 9 * 60}


def connect(sim):
    count = sum(c.name in NATLAN for c in sim.characters)
    if not count:
        return
    ready = 0

    def on_damage(hit):
        nonlocal ready
        if hit.element != "physical" and hit.amount and sim.now >= ready:
            ready = sim.now + WAIT[count]
            sim.emit("nightsoul burst")
    sim.on("damage", on_damage)
