import navigation
import notices
import grid
import wallpaper
from motion import close_window, hide, place
from geometry import column, scroll_start, spacing
from libqtile.command.base import expose_command
from libqtile import bar, hook, layout, qtile
from libqtile.backend.wayland import InputConfig
from libqtile.config import Group, Key, Screen
from libqtile.lazy import lazy
from libqtile.utils import create_task
from menus import bindings, startup, stop_children
from paint import clear, reserved
from panel import Rail, close, toggle
from settings import ink, preview, settings, terminal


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


class Scroll(layout.Max):
    first = 0

    def add_client(self, client):
        self.clients.add_client(client, client_position="bottom")

    @expose_command("previous")
    def up(self):
        if self.clients.current_index > 0:
            self.group.focus(self.clients[self.clients.current_index - 1], False)

    @expose_command("next")
    def down(self):
        if self.clients.current_index + 1 < len(self.clients):
            self.group.focus(self.clients[self.clients.current_index + 1], False)

    def configure(self, client, r):
        screen = self.group.screen
        count = len(self.clients)
        self.first = scroll_start(count, self.clients.current_index, self.first)
        slot = self.clients.index(client) - self.first
        if slot not in (0, 1) or screen.left.widgets[0].covers_windows:
            return hide(client)
        x, y, w, h = column(slot, count, r.width, r.height, spacing(screen.width)[0])
        place(client, r.x + x, r.y + y, w, h)


class Max(layout.Max):
    def configure(self, client, r):
        if not self.group.screen.left.widgets[0].covers_windows and client is self.clients.current_client:
            place(client, r.x, r.y, r.width, r.height)
        else:
            hide(client)


class Floating(layout.Floating):
    def configure(self, client, screen_rect):
        screen = client.group.screen
        if screen and screen.left.widgets[0].covers_windows:
            return hide(client)
        super().configure(client, screen_rect)


floating_layout = Floating()
groups = [Group(str(i)) for i in range(1, 11)]
layouts = [Scroll(), Max()]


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


def close_active(q):
    if q.current_screen.left.widgets[0].mode:
        close(q)
    else:
        close_window(q)


mod = "mod1" if preview else "mod4"
def monitor_active():
    return qtile.current_screen.left.widgets[0].mode == "btop"


keys = [
    Key([], "Escape", lazy.function(close).when(func=monitor_active)),
    Key([], "q", lazy.function(close).when(func=monitor_active)),
    Key([mod], "q", lazy.function(close_active)),
    Key([mod], "f", lazy.next_layout()),
    Key([mod], "Escape", lazy.function(close)),
    Key([], "Print", lazy.function(toggle, "capture")),
]
def in_overview():
    return qtile.current_screen.left.widgets[0].mode == "grid"


for direction, (letter, _) in navigation.directions.items():
    for key in (direction, letter):
        keys.append(Key([mod], key, lazy.function(navigation.navigate, direction)))
    keys.append(Key(["shift"], direction, lazy.function(grid.move, direction).when(func=in_overview)))

if terminal:
    keys.append(Key([mod], "Return", lazy.function(close), lazy.spawn(terminal)))
for binding, mode in bindings.items():
    *modifiers, key = binding.split("+")
    keys.append(Key([mod, *modifiers], key, lazy.function(toggle, mode)))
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
    keys = [key for key in keys if not key.key.startswith("XF86")]
    keys.append(Key([mod, "shift"], "q", lazy.shutdown()))
else:
    keys.append(Key([mod, "shift"], "l", lazy.spawn(["swaylock", "-c", ink])))

# Preserve libinput's click timing for single-finger double/triple taps.
wl_input_rules = {
    "type:touchpad": InputConfig(
        tap=True, tap_button_map="lrm", click_method="clickfinger",
        drag=True, drag_lock=False,
    ),
}

follow_mouse_focus = False
auto_fullscreen = True


@hook.subscribe.startup
def register_gestures():
    navigation.listen(qtile)


@hook.subscribe.locked
def cancel_navigation():
    for screen in qtile.screens:
        navigation.stop(screen.left.widgets[0])


@hook.subscribe.startup_once
def start():
    create_task(notices.stack.start())
    startup(qtile)


@hook.subscribe.shutdown
def stop():
    navigation.unlisten(qtile)
    cancel_navigation()
    notices.stack.stop()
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


@hook.subscribe.client_focus_by_click
def dismiss_search(client):
    for screen in qtile.screens:
        rail = screen.left.widgets[0]
        if rail.popup and client not in (rail.dock, rail.bar.window):
            rail.show(None)


@hook.subscribe.screens_reconfigured
def refocus_panel():
    cancel_navigation()
    notices.stack.schedule()
    # Qtile's post-resize layout_all() can focus a hidden client after
    # Sidebar._configure, leaving the bar grab set but not receiving keys.
    side = qtile.current_screen.left
    for screen in qtile.screens:
        screen.left.widgets[0].resize_monitor()
    if side and side.widgets[0].mode not in (None, "btop"):
        side.widget_grab_keyboard(side.widgets[0])


@hook.subscribe.client_new
def attach_monitor(client):
    # Convert before Qtile adds the terminal to a group or a tiling layout.
    for name in client.get_wm_class() or ():
        if not name or not name.startswith("zzzq-btop-"):
            continue
        for screen in qtile.screens:
            rail = screen.left.widgets[0]
            if name == rail.monitor_id and not rail.monitor:
                client.static(screen.index, *rail.monitor_bounds())
                rail.monitor = qtile.windows_map[client.wid]
                rail.resize_monitor()
                return
        # The panel was closed before Kitty mapped its surface.
        client.kill()
        return


@hook.subscribe.client_killed
def detach_monitor(client):
    for screen in qtile.screens:
        rail = screen.left.widgets[0]
        if rail.monitor is client:
            rail.monitor = rail.monitor_id = None
            if rail.mode == "btop":
                rail.show(None)
            break
