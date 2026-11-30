"""Custom exceptions for the Tower Defense game.

Every game-specific error inherits from GameError, so the GUI can catch
all of them with a single `except GameError` and show a friendly message.
"""


class GameError(Exception):
    """Base class for all custom game errors."""


class InsufficientCoinsError(GameError):
    """Raised when the player tries to buy something they cannot afford."""

    def __init__(self, needed, available):
        self.needed = needed
        self.available = available
        super().__init__(f"Not enough coins! Need {needed}, you have {available}.")


class InvalidPlacementError(GameError):
    """Raised when a tower is placed on the road, outside the map, or on another tower."""


class MaxLevelReachedError(GameError):
    """Raised when upgrading a tower that is already at its maximum level."""


class LevelFileError(GameError):
    """Raised when maps.json / waves.json is missing or badly formatted."""


class InvalidPlayerNameError(GameError):
    """Raised when the player name typed in the launcher is not valid."""


class SpellOnCooldownError(GameError):
    """Raised when casting a spell that is still recharging."""

    def __init__(self, spell_name, seconds_left):
        self.seconds_left = seconds_left
        super().__init__(f"{spell_name} is recharging ({seconds_left:.0f}s left).")


class SaveNotAllowedError(GameError):
    """Raised when the player tries to save while a wave is running."""


class CorruptedSaveError(GameError):
    """Raised when save_game.json / profiles.json is missing data or broken."""
