import wallpaper
from motion import close_window, hide, place
from geometry import cell
from libqtile import bar, hook, layout, qtile
from libqtile.config import Group, Key, Screen
from libqtile.lazy import lazy
from menus import bindings, startup, stop_children
from paint import clear, reserved
from panel import Rail, close, toggle
from settings import preview, settings, terminal


class Sidebar(bar.Bar):
    def _configure(self, qtile, screen, reconfigure=False):
        self.size = reserved(screen.width)
        if self.window and (self.width, self.height) != (self.size, screen.dheight):
            # Retire the Wayland surface, not the widget or its timer. Resizing
            # Internal in place retains the old Cairo buffer on Qtile 0.37.1.
            if self.widgets[0].mode:
                self.widget_ungrab_keyboard()
            self.window.kill()
            self.window = None
            self.drawer.finalize()
            del self.drawer
        super()._configure(qtile, screen, reconfigure)


class Smart(layout.Max):
    def add_client(self, client):
        self.clients.add_client(client, client_position="bottom")

    def configure(self, client, screen_rect):
        if self.group.screen.left.widgets[0].mode:
            return hide(client)
        r = screen_rect
        screen = self.group.screen
        x, y, w, h = cell(
            self.clients.index(client),
            len(self.clients),
            r.width,
            r.height,
            landscape=screen.width >= screen.height,
        )
        place(client, r.x + x, r.y + y, w, h)


class Max(layout.Max):
    def configure(self, client, r):
        if not self.group.screen.left.widgets[0].mode and client is self.clients.current_client:
            place(client, r.x, r.y, r.width, r.height)
        else:
            hide(client)


class Floating(layout.Floating):
    def configure(self, client, screen_rect):
        screen = client.group.screen
        if screen and screen.left.widgets[0].mode:
            return hide(client)
        super().configure(client, screen_rect)


floating_layout = Floating()
groups = [Group(str(i)) for i in range(1, 11)]
layouts = [Smart(), Max()]


# Qtile compares Screen objects by output identity, not Python identity.
# Replacing a Screen on every configure leaves the old bars registered.
_active_screens = []


def generate_screens(outputs):
    screens = []
    available = list(_active_screens)
    for output in outputs:
        for i, screen in enumerate(available):
            if screen.output == output:
                screens.append(available.pop(i))
                break
        else:
            size = reserved(output.rect.width)
            screens.append(
                Screen(
                    left=Sidebar([Rail()], size, background=clear),
                    wallpaper=settings.get("wallpaper"),
                    wallpaper_mode="fill",
                )
            )
    _active_screens[:] = screens
    return screens


mod = "mod1" if preview else "mod4"
keys = [
    Key([mod], "Return", lazy.spawn(terminal)),
    Key([mod], "q", lazy.function(close_window)),
    Key([mod], "f", lazy.next_layout()),
    Key([mod], "l", lazy.spawn(["swaylock", "-c", "101010"])),
    Key([mod], "Left", lazy.layout.previous()),
    Key([mod], "Right", lazy.layout.next()),
    Key([mod], "Up", lazy.layout.previous()),
    Key([mod], "Down", lazy.layout.next()),
    Key([mod], "Escape", lazy.function(close)),
    Key([mod, "shift"], "t", lazy.function(toggle, "date")),
    Key([mod], "space", lazy.function(toggle, "find")),
    Key([], "Print", lazy.function(toggle, "capture")),
]
for key, mode in bindings.items():
    keys.append(
        Key(
            [mod, "shift"] if key == "slash" else [mod],
            key,
            lazy.function(toggle, mode),
        )
    )
for n, g in enumerate(groups, 1):
    keys.extend(
        [
            Key(
                [mod], str(n % 10), lazy.function(close), lazy.group[g.name].toscreen()
            ),
            Key([mod, "shift"], str(n % 10), lazy.window.togroup(g.name)),
        ]
    )
for key, device, action in [
    ("RaiseVolume", "set-volume", "5%+"),
    ("LowerVolume", "set-volume", "5%-"),
    ("Mute", "set-mute", "toggle"),
]:
    keys.append(
        Key(
            [],
            "XF86Audio" + key,
            lazy.spawn(["wpctl", device, "@DEFAULT_AUDIO_SINK@", action]),
        )
    )
if preview:
    keys = [key for key in keys if key.key != "l" and not key.key.startswith("XF86")]
    keys.append(Key([mod, "shift"], "e", lazy.shutdown()))

follow_mouse_focus = False
auto_fullscreen = True


@hook.subscribe.startup_once
def start():
    startup(qtile)


@hook.subscribe.shutdown
def stop():
    stop_children()


hook.subscribe.group_window_remove(wallpaper.depart)


@hook.subscribe.setgroup
@hook.subscribe.group_window_add
@hook.subscribe.group_window_remove
def update(*args):
    for screen in qtile.screens:
        if screen.left and getattr(screen.left, "window", None):
            screen.left.draw()
            qtile.call_soon(wallpaper.refresh, screen.left.widgets[0])
