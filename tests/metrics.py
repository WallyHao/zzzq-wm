"""Run inside dbus-run-session. Only the temporary compositor is controlled."""

import ast
import json
import os
import platform
import shutil
import statistics
import subprocess as sp
import sys
import tempfile
import time
from pathlib import Path

from appearance import frame, verify_frames, verify_rails, verify_resize
from interaction import verify_menu

src, package, closure, baseline = map(Path, sys.argv[1:])
files = [
    src / "flake.nix",
    * src.glob("modules/**/*.nix"),
    * src.glob("pkgs/**/*.nix"),
    * src.glob("pkgs/**/*.py"),
]
lines = {
    str(p.relative_to(src)): len(p.read_text().splitlines()) for p in sorted(files)
}
nar = int((closure / "total-nar-size").read_text())
qtile = int((baseline / "total-nar-size").read_text())
report = {
    "machine": platform.machine(),
    "qtile": next(
        Path(p).name.split("-qtile-")[-1]
        for p in (baseline / "store-paths").read_text().splitlines()
        if "-qtile-" in p
    ),
    "lines": lines,
    "total_lines": sum(lines.values()),
    "bytes": {
        "source_code": sum(p.stat().st_size for p in files),
        "package_files": sum(
            p.stat().st_size for p in package.rglob("*") if p.is_file()
        ),
        "wallpaper": sum(
            Path(p).stat().st_size
            for p in (closure / "store-paths").read_text().splitlines()
            if p.endswith("-zzzq-portrait.jpg")
        ),
        "closure_nar": nar,
        "qtile_nar": qtile,
        "delta_nar": nar - qtile,
    },
}
assert nar >= qtile and report["bytes"]["wallpaper"] > 0


# System profile overlap excludes other GC roots and build-time dependencies.
if Path("/run/current-system").exists() and shutil.which("nix-store"):
    system_paths = set(
        sp.check_output(
            ["nix-store", "-qR", "/run/current-system"], text=True
        ).splitlines()
    )
    missing = set((closure / "store-paths").read_text().splitlines()) - system_paths
    sizes = (
        sp.check_output(["nix-store", "-q", "--size", *missing], text=True)
        if missing
        else ""
    )
    report["bytes"]["outside_system_nar"] = sum(map(int, sizes.split()))


def memory(pid):
    samples = []
    for _ in range(7):
        fields = Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines()
        samples.append(
            {
                line.split(":")[0]: int(line.split()[1])
                for line in fields
                if line.startswith(("Rss:", "Pss:", "Private_Clean:", "Private_Dirty:"))
            }
        )
        time.sleep(0.1)
    return {k: statistics.median(s[k] for s in samples) for k in samples[0]}


def verify_notifications(call, env):
    def db(*args):
        return sp.check_output([
            "busctl", "--user", "call", "org.freedesktop.Notifications",
            "/org/freedesktop/Notifications", "org.freedesktop.Notifications", *args
        ], env=env, text=True, timeout=5).strip()

    def send(replace, ms, body="Completed"):
        return db("Notify", "susssasa{sv}i", "Test", replace, "", "Build", body,
                  "2", "open", "Details", "2", "value", "i", "75", "resident", "b", "true", ms).split()[1]

    assert "qtile-notify-daemon" in db("GetServerInformation")
    stack = "__import__('notices').stack"
    nid = send("0", "0")
    assert send(nid, "0") == nid
    assert call(f"len({stack}.surfaces)") == 1
    card = stack + ".surfaces[0][0]"
    assert call(f"({card}.width, {card}.height)") == (448, 232)
    assert send(nid, "0", "测试换行" * 12) == nid
    assert call(f"{card}.height") == 266
    # Resident actions stay visible. A missed button would dismiss the card.
    call(f"{card}.process_button_click(120, 222, 1)")
    assert call(f"len({stack}.items)") == 1
    call(f"{card}.process_button_click(414, 34, 1)")
    assert call(f"not {stack}.items and not {stack}.surfaces")
    nid = send("0", "0")
    db("CloseNotification", "u", nid)
    send("0", "60")
    time.sleep(.2)
    assert call(f"not {stack}.items and not {stack}.surfaces and not {stack}.timers")


def probe(root):
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        in (
            "PATH",
            "DBUS_SESSION_BUS_ADDRESS",
            "FONTCONFIG_FILE",
            "LANG",
            "XDG_DATA_DIRS",
        )
    }
    env.update(
        HOME=root,
        XDG_RUNTIME_DIR=root,
        WLR_BACKENDS="headless",
        WLR_RENDERER="pixman",
        WLR_HEADLESS_OUTPUTS="1",
        LANG="C.UTF-8",
    )
    settings = Path(root) / ".config/zzzq/settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text(json.dumps({"terminal": "foot", "fcitx5Enabled": True, "monitorEnabled": True}))
    sock = root + "/qtile.sock"
    log = Path(root) / "log"

    def call(expr):
        data = sp.check_output(
            ["qtile", "cmd-obj", "-s", sock, "-o", "root", "-f", "eval", "-a", expr],
            env=env,
            timeout=8,
            text=True,
        )
        return ast.literal_eval(json.loads(data))

    with sp.Popen(
        ["zzzq", "-s", sock, "-p", str(log)],
        cwd=root,
        env=env,
        stdout=sp.DEVNULL,
        stderr=(Path(root) / "stderr").open("w"),
    ) as proc:
        try:
            for _ in range(160):
                if Path(sock).exists() or proc.poll() is not None:
                    break
                time.sleep(0.05)
            time.sleep(1)
            assert proc.poll() is None and Path(sock).exists()
            stats = report["qtile_process_KiB"] = {}
            stats["idle"] = memory(proc.pid)
            screen = "self.current_screen"
            left = screen + ".left.widgets[0]"
            assert call(screen + ".right is None")
            w, h, usable = call(
                "(self.current_screen.width,self.current_screen.height,self.current_screen.dwidth)"
            )
            report["resolution"] = [w, h]
            verify_notifications(call, env)
            report["notifications"] = "Qtile D-Bus, replacement, action, close and expiry"
            verify_rails(call, env, w, h)
            # Only the right lattice changes with pointer motion. No time-based pulse.
            call("self.core.warp_pointer(250,250)")
            a = frame(env, w, h)
            call("self.core.warp_pointer(985,315)")
            b = frame(env, w, h)
            c = frame(env, w, h)
            dot = (315 * w + 985) * 3
            gap = dot + 15
            assert b[dot + 1] > a[dot + 1] + 100
            assert a[gap:gap+3] == b[gap:gap+3]
            assert a[-w:] == b[-w:] == c[-w:]
            assert b[dot:dot+3] == c[dot:dot+3]
            report["lattice"] = "responds to pointer, stable at rest"
            report["rail_pixels"] = "transparent gaps, rounded upright selection"
            assert usable == w - (
                12 + max(10, min(16, w // 100))
                + max(54, min(66, round(w * .043)))
            )
            call("self.core.warp_pointer(250,250)")
            call(f"({left}.show('apps'), self.call_later(.04, lambda r={left}: "
                 "setattr(r, 'mid_alpha', r.dock.opacity))) and None")
            time.sleep(.8)
            assert call(f"0 < {left}.mid_alpha < 1 and {left}.dock.opacity == 1")
            assert not call(left + ".phase[2]")
            panel = frame(env, w, h)
            corner = (12 * w + w - 13) * 3
            assert panel[corner:corner+3] == a[corner:corner+3]
            assert panel[w * 2:w * 3] == a[w * 2:w * 3]
            px, py, pw, ph = call(f"(lambda d: (d.x,d.y,d.width,d.height))({left}.dock)")
            assert 0 < px < px + pw < w and 0 < py < py + ph < h
            start = ((py + 37) * w + px + 23) * 3
            assert panel[start:start + 90] != a[start:start + 90]
            assert panel[start + pw*3:start + pw*3+90] == a[start + pw*3:start + pw*3+90]
            assert call("len(" + left + ".rows)") > 0
            stats["launcher"] = memory(proc.pid)
            call(f"({left}.show(None), self.call_later(.04, lambda r={left}: "
                 "setattr(r, 'mid_exit', r.dock.opacity))) and None")
            time.sleep(.55)
            assert call(f"0 < {left}.mid_exit < 1")
            for _ in range(3):
                assert (
                    call(
                        "self.spawn(['foot','-e','bash','-c','until test -f exit-test; do sleep .2; done'])"
                    )
                    > 0
                )
            for _ in range(12):
                if call("len(self.current_group.windows)") == 3:
                    break

            def tiles():
                time.sleep(.52)
                rects = call(
                    "[(w.x,w.y,w.width,w.height) for w in self.current_group.windows if w.is_visible()]"
                )
                assert len(rects) == 2 and len({x for x, y, a, b in rects}) == 2, rects
                for i, (x, y, a, b) in enumerate(rects):
                    assert a > 0 and b > 0 and 0 <= y < y + b <= h
                    for p, q, c, d in rects[:i]:
                        assert x + a <= p or p + c <= x or y + b <= q or q + d <= y
                return rects

            initial = tiles()
            assert call(f"{left}.phase[2] and {left}.phase[3] is None")
            for index in (1, 0):
                call(f"(self.groups[{index}].toscreen(), self.call_later(.05, "
                     f"lambda r={left}: setattr(r, 'mid_wall', r.phase[5]))) and None")
                time.sleep(.32)
                assert call(f"0 < {left}.mid_wall < 1 and {left}.phase[5] == {1-index}")
            report["wallpaper"] = "crossfade in both directions, fixed dots on empty workspace"
            verify_frames(call, env, w, h)
            call("self.current_window.toggle_floating()")
            call(left + ".show('date')")
            assert call("sum(w.is_visible() for w in self.current_group.windows) == 3")
            call(left + ".show(None)")
            assert call("sum(w.is_visible() for w in self.current_group.windows) == 3")
            call(left + ".show('grid')")
            assert call(f"{left}.copied >= 3 and not any(w.is_visible() for w in self.current_group.windows)")
            call(left + ".show(None)")
            assert call("all(w.is_visible() for w in self.current_group.windows)")
            call("self.current_window.toggle_floating()")
            initial = tiles()

            def keys(*codes):
                # Exercise Qtile's keyboard grab, including symbol dispatch.
                values = [ord(k) if isinstance(k, str) else k for k in codes]
                assert call(f"[self.core.handle_keyboard_key(k,0) for k in {values}]") == [True] * len(values)

            def state():
                return call(f"({left}.mode,{left}.selected,{left}.query)")

            def click(action):
                a, b, c, d = call(f"next(hit[:4] for hit in {left}.hits if hit[-1]=={action!r})")
                call(f"{left}.button_press({a+c/2},{b+d/2},1)")
                time.sleep(.48)

            def visible():
                time.sleep(.22)
                return call("[w.wid for w in self.current_group.layout.clients.clients if w.is_visible()]")

            ids = call("[w.wid for w in self.current_group.layout.clients.clients]")
            assert visible() == ids[1:]
            for direction, expected in [("Left", ids[1:]), ("Left", ids[:2]), ("Left", ids[:2]),
                                         ("Right", ids[:2]), ("Right", ids[1:])]:
                call(f"self.simulate_keypress(['mod4'], '{direction}')")
                assert visible() == expected
            assert call("bool(self.core.zzzq_swipe[0])")
            assert call("(lambda c: c.tap and c.drag and not c.drag_lock and "
                        "c.tap_button_map=='lrm' and c.click_method=='clickfinger')"
                        "(self.config.wl_input_rules['type:touchpad'])")
            assert call("sorted(sorted(k.modifiers) for k in self.config.keys if k.key=='l') "
                        "== [['mod4'],['mod4','shift']]")
            def step(key, sample):
                call(f"(self.simulate_keypress(['mod4'], '{key}'), "
                     f"self.call_later(.046, lambda r={left}: setattr(r,'nav_sample',{sample}))) and None")
                time.sleep(.28)
                assert call(f"{left}.slide is None and {left}.nav_sample")

            def swipe(dx, dy, end=3):
                call(f"[self.core.zzzq_swipe[1](*event) for event in "
                     f"[(1,0,0),(2,{dx},{dy}),({end},0,0)]]")

            step("h", "0 < r.slide.marker < r.bar.screen.dwidth and r.slide.pair")
            assert call("self.current_window.wid") == ids[1]
            step("h", "len(r.slide.parts)==3 and r.slide.marker < r.slide.glow_to and any(x<0 for x,y in r.slide.positions.values())")
            assert visible() == ids[:2]
            step("l", "r.slide.pair")
            step("l", "len(r.slide.parts)==3 and r.slide.marker > r.slide.glow_to and bool(r.slide.overlay)")
            assert visible() == ids[1:]
            swipe(70, 0)
            assert call("self.current_window.wid") == ids[1]
            swipe(-80, 0)
            time.sleep(.26)
            for dx, dy, end in [(-9, 0, 3), (-80, 78, 3), (-80, 0, 0)]:
                swipe(dx, dy, end)
            assert call("self.current_group.name=='1' and self.current_window.wid") == ids[-1]
            step("j", "bool(r.slide.overlay) and 0 < r.slide.line < r.bar.screen.dheight and len(r.slide.parts)==2")
            assert call("self.current_group.name=='2'")
            step("Down", "bool(r.slide.overlay) and 0 < r.slide.line < r.bar.screen.dheight")
            assert call("self.current_group.name=='3'")
            swipe(1, 78)
            assert call("self.current_group.name=='2'")
            swipe(1, -70)
            assert call("self.current_group.name=='3'")
            step("Up", "bool(r.slide.overlay) and 0 < r.slide.line < r.bar.screen.dheight")
            step("k", "bool(r.slide.overlay) and 0 < r.slide.line < r.bar.screen.dheight")
            call("self.simulate_keypress(['mod4'],'k')")
            assert call("self.current_group.name=='1'")
            call("(self.simulate_keypress(['mod4'],'j'), self.call_later(.045, "
                 "lambda q=self: q.simulate_keypress(['mod4'],'k'))) and None")
            assert visible() == ids[1:] and call("self.current_group.name=='1'")
            report["navigation"] = "HJKL, arrows, three-finger callback, intermediate frames and reversal"
            report["scroll"] = "two visible columns, bounded scrolling in both directions"
            call("self.simulate_keypress(['mod4'], 'Tab')")
            assert call(f"len({left}.canvases) == 2")
            call("self.simulate_keypress(['mod4'], 'Tab')")
            assert state()[0] is None and visible() == ids[1:]
            call("self.simulate_keypress(['mod4'], 'Tab')")
            assert state()[0] == "grid" and call(f"{left}.copied >= 3")
            assert visible() == []
            assert call("[(w.x,w.y,w.width,w.height) for w in self.current_group.windows[-2:]]") == initial
            # Sample a clear patch to the right of the thumbnails.
            def stripe():
                pixels = frame(env, w, h)
                i = (h//2*w + w-70)*3
                return pixels[i:i+96]

            hatch = stripe()
            assert len(set(hatch[::3])) > 1
            # Sample a real intermediate frame inside the compositor.
            call(f"(self.core.handle_keyboard_key(0xff54,0), self.call_later(.085, "
                 f"lambda r={left}: setattr(r,'mid_scroll',r.scroll_y))) and None")
            time.sleep(.28)
            assert call(f"0 < {left}.mid_scroll < {left}.scroll_y")
            keys(0xff52)
            time.sleep(.22)
            assert call(f"{left}.scroll_y == 0 and len({left}.canvases) == 2")
            keys(0xff09, 0xff1b)
            assert state()[0] is None and tiles() == initial
            # Confirm within this group, then add a fourth client. The
            # viewport must follow the fourth client without shrinking the others.
            call("self.simulate_keypress(['mod4'], 'Tab')")
            keys(0xff51, 0xff0d)
            assert tiles() == initial
            assert call(f"not {left}.replica and not {left}.covers_windows")
            call("self.spawn(['foot','-T','Split probe','-e','bash','-c','until test -f end-split; do sleep .2; done'])")
            for _ in range(12):
                if call("len(self.current_group.windows)") == 4:
                    break
            time.sleep(.35)
            assert call("len({(w.x,w.y) for w in self.current_group.windows if w.is_visible() and not w.floating}) == 2")
            (Path(root) / 'end-split').touch()
            for _ in range(12):
                if call("len(self.current_group.windows)") == 3:
                    break
            assert tiles() == initial
            # Preview a hidden group without moving its window. Check cancel
            # first, then enter the same window from an empty workspace.
            remote = call("self.current_group.windows[-1].wid")
            call(f"self.windows_map[{remote}].togroup('2')")
            origin = call("self.current_window.wid")
            call("self.simulate_keypress(['mod4'], 'Tab')")
            assert call(f"{left}.copied >= 3 and not self.windows_map[{remote}].is_visible()")
            keys(0xff54)
            time.sleep(.22)
            assert call(f"{left}.preview_focus.wid") == remote
            # Group 1 has scrolled out. Only the remote client on group 2 remains.
            assert call(f"list({left}.preview_rects) == [self.windows_map[{remote}]] "
                        f"and {left}.copied and not self.windows_map[{remote}].is_visible()")
            keys(0xff1b)
            assert call("self.current_window.wid") == origin
            call("self.groups[2].toscreen()")
            call("self.simulate_keypress(['mod4'], 'Tab')")
            assert call(f"{left}.phase[5] == 1") and stripe() == hatch
            keys(0xff52, 0xff0d)
            assert call("(self.current_group.name, self.current_window.wid)") == ("2", remote)
            call("self.current_window.togroup('1', switch_group=True)")
            assert tiles() == initial
            call("self.simulate_keypress(['mod4'], 'Tab')")

            def pointer(wid, pressed=None):
                a,b,c,d = call(f"{left}.preview_rects[self.windows_map[{wid}]]")
                x, y = a+c//2+call(f"{left}.dock.x"), b+d//2
                call(f"self.core.warp_pointer({x},{y},True)")
                assert call(f"self.hovered_window is {left}.dock")
                if pressed is not None:
                    call(f"self.core.handle_cursor_button(1,0,{pressed},{x},{y})")
            order = call("[w.wid for w in self.current_group.layout.clients.clients]")
            pointer(order[0], True)
            assert call(f"bool({left}.pick)")
            x,y,c,d = call(f"{left}.preview_rects[self.windows_map[{order[1]}]]")
            dx = x + c//4 + call(f"{left}.dock.x")
            call(f"self.core.warp_pointer({dx},{y+d//2+30},True)")
            time.sleep(.2)
            # The dragged highlight must be above the destination buffer.
            x,y,c,d = call(f"{left}.preview_rects[self.windows_map[{order[0]}]]")
            x += call(f"{left}.dock.x")
            pixels = frame(env, w, h)
            for px, py in ((x, y+d//2), (x+c, y+d//2), (x+c//2, y)):
                i = (py*w+px)*3
                assert pixels[i:i+3] == bytes((184,204,134)), (px,pixels[i:i+3])
            call("self.core.handle_cursor_button(1,0,False,0,0)")
            assert call("[w.wid for w in self.current_group.layout.clients.clients]") == [order[1], order[0], *order[2:]]
            call("self.simulate_keypress(['shift'],'Left')")
            assert call("[w.wid for w in self.current_group.layout.clients.clients]") == order
            keys(0xff53, 0xff53)
            call("self.simulate_keypress(['shift'],'Down')")
            assert call(f"{left}.preview_focus.group.name == '2'")

            # The real group order must remain unchanged until release.
            def preview(wid):
                return call(f"{left}.preview_rects[self.windows_map[{wid}]]")

            def group_order(index):
                return call(f"[w.wid for w in self.groups[{index}].layout.clients.clients]")

            def release():
                call("self.core.handle_cursor_button(1,0,False,0,0)")

            x, y, cw, ch = call(f"{left}.canvases[self.groups[1]]")
            dx = x + call(f"{left}.dock.x")
            def hover(fraction):
                call(f"self.core.warp_pointer({dx+round(cw*fraction)},{y+ch//2},True)")
                time.sleep(.2)

            original = preview(order[2])
            pointer(order[1], True)
            call(f"(self.core.warp_pointer({dx+cw//4},{y+ch//2},True), self.call_later(.085, "
                 f"lambda r={left}, w=self.windows_map[{order[2]}]: setattr(r,'mid_width',r.preview_rects[w][2]))) and None")
            time.sleep(.25)
            shifted = preview(order[2])
            assert shifted[0] > original[0] and shifted[2] < call(f"{left}.mid_width") < original[2]
            hover(.75)
            assert preview(order[2])[0] < shifted[0]
            assert group_order(0) == order[:2] and group_order(1) == order[2:]
            hover(-.4)
            assert preview(order[2]) == original
            release()
            assert group_order(0) == order[:2]
            pointer(order[1], True)
            hover(.25)
            release()
            assert group_order(1) == order[1:] and preview(order[2]) == shifted
            pointer(order[0], True)
            hover(.5)
            before = [preview(wid) for wid in order[1:]]
            assert group_order(1) == order[1:]
            release()
            assert group_order(1) == [order[1], order[0], order[2]]
            assert before == [preview(wid) for wid in order[1:]]
            # Return using the overview's own move command, keeping its grab.
            for i, wid in enumerate(order):
                if i:
                    keys(0xff54, 0xff51)
                assert call(f"{left}.preview_focus.wid") == wid
                call("self.simulate_keypress(['shift'],'Up')")
                assert call(f"{left}.preview_focus.group.name == '1'")
            assert group_order(0) == order
            time.sleep(.25)
            pointer(order[1], True)
            pointer(order[1], False)
            assert state()[0] is None and call("self.current_window.wid") == order[1]
            initial = tiles()
            report["overview"] = "scaled buffers, unchanged geometry, mouse and keyboard moves, focus"

            call("self.simulate_keypress(['mod4', 'shift'], 'e')")
            assert state() == ("date", 0, "")
            keys(0xff1b)
            assert call("__import__('menus').shortcuts['btop'] == 'Super + E'")
            for modifiers, mode in [(["mod4"], "find"), (["mod4", "shift"], "capture")]:
                call(f"self.simulate_keypress({modifiers!r}, 's')")
                assert state() == (mode, 0, "")
                keys(0xff1b)
            assert call("__import__('menus').shortcuts['capture'] == 'Super + Shift + S'")
            assert call("__import__('menus').shortcuts['find'] == 'Super + S'")
            for mode in ("date", "find"):
                click(mode)
                assert call(left + ".dock.width") < usable and tiles() == initial
                assert call("sum(w.is_visible() for w in self.current_group.windows) == 2")
                if mode == "date":
                    keys(0xff53)
                    assert call(left + ".chosen is not None")
                    keys(0xff56, 0xff50)
                    assert call(left + ".chosen is None")
                    assert call(f"(lambda r: [(r.dock_motion(x+5,y+5), r.button_press(r.base+x+5,y+5,1), (r.chosen or day.today()) == day) for x,y,w,h,day in r.day_boxes[8:9]][0][-1])({left})")
                    keys("t")
                    assert state() == (mode, 0, "")
                    assert call(f"len({left}.hits)==8 and not {left}.rows")
                else:
                    # Cross several rows without yielding between motion events.
                    bounds = call(left + ".row_bounds")
                    points = [(x + a / 2, y + b / 2) for _, x, y, a, b in bounds]
                    _, x, y, a, b = bounds[1]
                    gap = (x + a / 2, y + b + 3)
                    moves = [points[i] for i in (2, 0, 4, 3, 1)] + [gap, (-1, -1)]
                    assert call(f"[({left}.dock.process_pointer_motion(x,y), "
                                f"{left}.selected)[1] for x,y in {moves!r}]") == [2, 0, 4, 3, 1, 1, 1]
                    assert call(f"'row' not in {left}.transitions")
                    keys(0xff0d)
                    assert state() == ("windows", 0, "")
                    keys(0xff51)
                    report["selection"] = "rapid hover, separator, leave, Enter, keyboard and filter"
                    assert state() == ("find", 1, "")
                    keys("k", "e", "y", 0xff0d)
                    assert state() == ("keys", 0, "")
                    click(("back", None))
                    assert state() == ("find", 0, "key")
                    keys(0xff1b)
                    click("capture")
                    assert state() == ("capture", 0, "")
                    assert call(f"[a[1] for _,a in {left}.rows]") == ["all","region","record"]
                    assert call("sum(w.is_visible() for w in self.current_group.windows) == 2")
                    keys(0xff1b)
                    keys(*"screenshot")
                    assert call(f"[a for _,a in {left}.rows[:2]]") == [("capture","all"), ("capture","region")]
                    keys(0xff1b)
                    click("session")
                    assert state() == ("session", 0, "")
                    keys(0xff54, 0xff0d)
                    assert state() == ("confirm", 0, "")
                    keys(0xff1b, 0xff1b)
                    assert state()[0] == "find"
                keys(0xff1b)
                assert call(left + ".mode is None")
                assert tiles() == initial
                assert call("sum(w.is_visible() for w in self.current_group.windows) == 2")
            report["panels"] = "transparent margins, floating search, session cancellation, capture actions, interactive calendar, keyboard and mouse history"
            verify_menu(call, left)
            time.sleep(.4)
            stats["three_clients"] = memory(proc.pid)
            for cycle in (20, 40, 60):
                # Let the compositor paint between resizes, without launching 120 IPC clients.
                call(
                    "[self.call_later(i*.055, "
                    + left
                    + ".show, mode) for i,mode in enumerate(['capture',None]*20)] and None"
                )
                time.sleep(2.6)
                assert tiles() == initial
                stats[f"after_{cycle}_cycles"] = memory(proc.pid)
            report["rss_change_20_to_60_KiB"] = (
                stats["after_60_cycles"]["Rss"] - stats["after_20_cycles"]["Rss"]
            )
            call("(__import__('motion').close_window(self), "
                 "self.call_later(.035, lambda c=self.current_window, r=self: "
                 "setattr(r, 'mid_close', c.opacity))) and None")
            time.sleep(.95)
            assert call("0 < self.mid_close < 1 and len(self.current_group.windows) == 2")
            assert call("all(c._rect == c._target for c in self.current_group.windows)")
            report["motion"] = "panel entry and exit, window fade and reflow, interrupted transitions"
            (Path(root) / "exit-test").touch()
            time.sleep(0.8)
            for _ in range(10):
                if not call("len(self.current_group.windows)"):
                    break
            else:
                raise AssertionError("Foot windows did not close")
            assert call(f"not {left}.phase[2] and {left}.phase[4] is None")
            stats["idle_again"] = memory(proc.pid)
            report["resize_modes"] = verify_resize(call, env, w, h)
            assert "ERROR" not in log.read_text(), log.read_text()
        finally:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(4)
            except sp.TimeoutExpired:
                proc.kill()
            if not log.exists():
                print((Path(root) / "stderr").read_text()[-1500:], file=sys.stderr)
            if log.exists() and "ERROR" in log.read_text():
                print(log.read_text(), file=sys.stderr)


with tempfile.TemporaryDirectory(prefix="zzzq-") as temp:
    probe(temp)
print(json.dumps(report, indent=2))
