"""Lines for when the user does something. Keep it short. Keep it mean, fondly."""

from __future__ import annotations

import random

MARK = (
    "Well, I hope this doesn't break it.",
    "Bold. We'll see.",
    "Sure. What could go wrong. Probably.",
    "Noted. This is a feature until it isn't.",
    "Adding that. Emotionally.",
)

UNMARK = (
    "Changed your mind. Growth.",
    "Fine. It stays off the disk.",
    "Second thoughts. The disk thanks you.",
)

ALREADY = (
    "That's already here. Try to look surprised.",
    "Installed. Doing it twice will not make it love you.",
)

EMPTY = (
    "You marked nothing. Commitment issues.",
    "Space first. Enter is for people who have decided.",
)

QUIT = (
    "Leaving already. The software will cope.",
    "Esc. The coward's deploy.",
)

START = (
    "Alright. Well, I hope this doesn't break it.",
    "Installing. If it catches fire, the wallpaper still looks good.",
    "Here we go. Reversible-ish.",
)

WORKING = (
    "Fetching {label}. Try to look sure.",
    "{label}. No takebacks. Only history.",
    "Putting {label} on the machine. Emotionally prepared. Barely.",
)

OK = (
    "Motherfucker. Oh wait, never mind. It worked.",
    "{label} landed. Weirdly fine.",
    "It worked. I'm as shocked as you are.",
    "Done. Something is slightly borked. This one isn't.",
)

FAIL = (
    "{label} faceplanted. The rest can still try.",
    "That one broke. The others are pretending not to know it.",
    "{label} failed. At least it failed with style.",
)

DONE = (
    "All of it worked. Don't tell anyone. They'll expect this.",
    "Clean run. Suspicious, but I'll take it.",
)

MIXED = (
    "Some of it worked. The rest is a conversation.",
    "Partial success. The traditional kind.",
)

VIRT = (
    "{user} is in libvirt. Log out once. virt-manager can wait.",
    "Group's on. Log out before you open virt-manager, hotshot.",
)

USAGE = """Borked. Beautifully broken.

  borked apps     optional software. hope you're sure.
  borked duo      write Duo Unix keys. optionally wire SSH.
  borked kiwi     Cytrence Kiwi, in an Ubuntu distrobox.
  borked theme    switch the Hyprland look. or install more.

That's the list. It will get longer. Unfortunately.
"""

DUO_USAGE = """borked duo — Cisco Duo Unix after the packages land.

  borked duo
  borked duo --ikey=KEY --skey=SECRET --host=api-XXXX.duosecurity.com
  borked duo --ssh
  borked duo --failmode=secure

Install with `borked apps` first if needed. Keys go in /etc/duo/login_duo.conf.
`--ssh` drops ForceCommand into /etc/ssh/sshd_config.d/50-borked-duo.conf.
failmode defaults to safe so a Duo outage does not lock you out. On purpose.
"""

DUO_MISS = (
    "Duo Unix is not installed. Fixing that first. Emotionally prepared. Barely.",
    "No duo_unix yet. Installing it so the secrets have somewhere to live.",
)

DUO_START = (
    "Pulling Duo Unix from Fedora. Hope the admin panel is open.",
    "Installing Duo. Your phone will hate you later.",
)

DUO_DONE = (
    "Keys written to {path}. Mode 600. Don't screenshot that.",
    "{path} has the secrets. Fail open until you say otherwise.",
)

DUO_SSH = (
    "SSH now runs through login_duo. Drop-in at {path}. Don't lose your phone.",
    "ForceCommand is live. Remove {path} if you want the old kind of broken.",
)

KIWI_USAGE = """borked kiwi — Cytrence Kiwi in an Ubuntu 24.04 distrobox.

  borked kiwi
  borked kiwi --yes
  borked apps --install kiwi

Fedora is not on their list. The box is named kiwi. The package prints
the EULA and this answers yes. The zip's sha256 is checked. It is not
a signature. Afterward, log out once so dialout applies to the serial device.
"""

KIWI_GROUP = (
    "{user} is in dialout. Log out once so this session can open the serial device.",
    "dialout is on the account. This login doesn't have it yet. Log out once.",
)

KIWI_DONE = (
    "Cytrence Kiwi is in the {name} box. Launcher is {path}.",
    "{path} starts Kiwi inside {name}. Plug the dongle in after you log back in.",
)

THEME_USAGE = """borked theme — the Hyprland look.

  borked theme                  pick from a list
  borked theme --list           list them, mark the active one
  borked theme apply <name>     switch now (reloads a running session)
  borked theme install <name>   fetch an extra theme from the project repo

The six palettes ship in the image. `install` pulls more from the repo as
the current file. Not pinned, not signed. You trust your own taste.
"""

THEME_APPLIED = (
    "{label} is on. If the bar looks the same, waybar just needed a beat.",
    "Applied {label}. The wallpaper agrees with you for once.",
)

THEME_INSTALLED = (
    "{label} is in ~/.config/hypr/themes. It's not the base image's problem anymore.",
    "Downloaded {label}. Somewhere a vendor is relieved.",
)

THEME_PRESENT = (
    "{name} is already here. Applying it again, for the attention.",
    "That one's installed. Try to look surprised.",
)

THEME_CHOICE = (
    "Pick a number:",
    "Choose:",
)


def say(lines: tuple[str, ...], **fmt: str) -> str:
    return random.choice(lines).format(**fmt)
