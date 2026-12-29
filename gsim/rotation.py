"""The rotation: a list of lines such as "durin E E Q", repeated until time runs out.

  N C E Q     Normal Attack, Charged Attack, Elemental Skill, Elemental Burst
  Eh          hold the Elemental Skill
  D           dash, mostly to cut an animation short
  J           jump, to cut an animation short or to plunge
  PL PH       low or high Plunging Attack, right after J
  N3          three Normal Attacks in a row
  C!          the empowered Charged Attack only (Varka's Azure Devour), never the normal one
  W30         wait 30 frames (0.5 s), for example to catch energy particles
  Q?          use it only if it is ready right now, otherwise skip it
  while X:    repeat the rest of the line while the character has status X
  E? | N      try from left to right and do the first group whose first action is ready

A normal jump is too low to plunge, except that tall characters can do PL. For the rest, someone has to give
the status "high-jump", as Xianyun's Burst does. After such a jump, PL or PH has to follow.

Without "?", the character waits until the action is ready, however long that takes. The report
shows how long was spent waiting.
"""
import re

from .errors import RotationError

TOKEN = re.compile(r"(C!|Eh|P[LH]|[NCEQDJW])(\d*)(\??)")


class Rotation:
    def __init__(self, lines, names, aliases=None):
        self.aliases = aliases or {}
        if not lines:
            raise RotationError("the team file has no rotation")
        self.lines = [self._parse(line, names) for line in lines]
        self.first_character = self.lines[0][0]

    def _parse(self, line, names):
        name, _, rest = line.strip().partition(" ")
        name = self.aliases.get(name, name)
        if name not in names:
            raise RotationError(f"rotation line {line!r}: {name!r} is not in the team")
        status = None
        if match := re.fullmatch(r"while ([\w-]+):(.*)", rest.strip()):
            status, rest = match.groups()
        groups = []
        for group in rest.split("|"):
            actions = []
            for word in group.split():
                if TOKEN.sub("", word):
                    raise RotationError(f"rotation line {line!r}: can't read {word!r}")
                for kind, count, optional in TOKEN.findall(word):
                    if kind == "W":
                        actions.append((f"W{count or 1}", False))
                        continue
                    actions += [(kind, bool(optional))] * int(count or 1)
            if not actions:
                raise RotationError(f"rotation line {line!r}: nothing to do")
            groups.append(actions)
        return name, status, groups

    def play(self, sim):
        """Yields (character, action) one at a time, deciding each when the last one allows."""
        while True:
            before = len(sim.actions)
            sim.rotation_starts.append(before)
            if before:
                sim.last_whole = sim.now, dict(sim.damage), dict(sim.hits)
            for name, status, groups in self.lines:
                character = sim.by_name[name]
                if status is None:
                    yield from self._once(character, groups)
                else:
                    while character.has_status(status):
                        started = len(sim.actions)
                        yield from self._once(character, groups)
                        if len(sim.actions) == started:
                            raise RotationError(f"{name}: nothing usable while {status} is active. "
                                                "Add a fallback, such as '| N'")
            if len(sim.actions) == before:
                raise RotationError("nothing in the rotation can be used")

    @staticmethod
    def _once(character, groups):
        for number, actions in enumerate(groups):
            last = number == len(groups) - 1
            kind, optional = actions[0]
            if not last and character.why_not_ready(kind):
                continue
            for position, (kind, optional) in enumerate(actions, 1):
                if optional and character.why_not_ready(kind):
                    continue
                character.sim.next_button = actions[position][0] if position < len(actions) else None
                yield character, kind
            return
