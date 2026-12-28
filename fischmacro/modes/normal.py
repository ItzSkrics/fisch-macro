"""Normal Mode: keep the bar centred on the fish. Works with any rod without a special minigame."""
from .base import FishingMode, fishing_settings


class NormalMode(FishingMode):
    id = "normal"
    order = 10
    name = "Normal"
    icon = "fish"
    accent = "blue"
    summary = "Standard fishing with any regular rod."
    description = "Casts, shakes and keeps your bar on the fish, then casts again. Use this for any rod that doesn't change the reel minigame."
    best_for = ("Regular rods", "Levelling and money runs")
    settings = fishing_settings()


MODE = NormalMode()
