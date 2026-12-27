"""Errors with a message for whoever wrote the team file."""


class TeamFileError(Exception):
    """Something in a team file is wrong. The message says what and where."""


class RotationError(TeamFileError):
    """A rotation line can't be read or used."""


class ArtifactError(TeamFileError):
    """An artifact can't be read. The message says which one and why."""


class EffectError(TeamFileError):
    """An effect in a TOML file is wrong. The message says what and where."""


class UnsupportedMechanic(Exception):
    """The fight reached something the simulator does not model yet."""
