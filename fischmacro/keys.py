"""Key names used by the app, mapped to Windows virtual-key codes."""
VK = {f"F{i}": 0x6F + i for i in range(1, 25)}          # F13 and up exist only on devices like a Stream Deck
VK |= {c: ord(c) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"}
VK |= {"Enter": 0x0D, "Insert": 0x2D, "Delete": 0x2E, "Home": 0x24, "End": 0x23,
       "PageUp": 0x21, "PageDown": 0x22, "Pause": 0x13, "Backslash": 0xDC, "Backquote": 0xC0}
VK |= {"Shift": 0xA0}
VK |= {f"Numpad{i}": 0x60 + i for i in range(10)}

# Keys the game or typing needs constantly; not allowed as global hotkeys.
# F9 to F12 are Roblox's own: console, graphics, fullscreen, recording.
HOTKEY_BLOCKED = set("WASD") | {"Enter", "Shift", "F9", "F10", "F11", "F12"}
