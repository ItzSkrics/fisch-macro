"""Mode registry. To add modes, drop a file in this folder that defines MODE = YourMode() or MODES = [...]."""
import importlib
import pkgutil


def load_modes():
    found = []
    for info in pkgutil.iter_modules(__path__):
        module = importlib.import_module(f"{__name__}.{info.name}")
        found += getattr(module, "MODES", None) or [m for m in [getattr(module, "MODE", None)] if m]
    found.sort(key=lambda m: m.order)
    return {m.id: m for m in found}
