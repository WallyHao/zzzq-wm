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
            verify_rails(call, env, w, h)
            # Only the right lattice changes with pointer motion. No time-based pulse.
            call("self.core.warp_pointer(250,250)")
            a = frame(env, w, h)
            call("self.core.warp_pointer(987,315)")
            b = frame(env, w, h)
            c = frame(env, w, h)
            dot = (315 * w + 987) * 3
            gap = dot + 15
            assert b[dot + 1] > a[dot + 1] + 100
            assert a[gap:gap+3] == b[gap:gap+3]
            assert a[-w:] == b[-w:] == c[-w:]
            assert b[dot:dot+3] == c[dot:dot+3]
            report["lattice"] = "responds to pointer, stable at rest"
            report["rail_pixels"] = "transparent gaps, rounded and tilted selection"
            assert usable == w - (
                2 * max(10, min(28, round(w * 0.013)))
                + max(58, min(82, round(w * 0.05)))
            )
            call("self.core.warp_pointer(250,250)")
            call(f"({left}.show('apps'), self.call_later(.065, lambda r={left}: "
                 "setattr(r, 'mid_alpha', r.dock.opacity))) and None")
            time.sleep(.8)
            assert call(f"0 < {left}.mid_alpha < 1 and {left}.dock.opacity == 1")
            assert not call(left + ".phase[2]")
            panel = frame(env, w, h)
            corner = (17 * w + w - 18) * 3
            assert panel[corner:corner+3] == a[corner:corner+3]
            assert panel[w * 2:w * 3] == a[w * 2:w * 3]
            assert panel[w * h:w * h + w] != a[w * h:w * h + w]
            assert call("len(" + left + ".rows)") > 0
            stats["launcher"] = memory(proc.pid)
            call(f"({left}.show(None), self.call_later(.065, lambda r={left}: "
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
                    "[(w.x,w.y,w.width,w.height) for w in self.current_group.windows]"
                )
                assert len(rects) == 3 and len({x for x, y, a, b in rects}) == 2, rects
                for i, (x, y, a, b) in enumerate(rects):
                    assert a > 0 and b > 0 and 0 <= y < y + b <= h
                    for p, q, c, d in rects[:i]:
                        assert x + a <= p or p + c <= x or y + b <= q or q + d <= y
                return rects

            initial = tiles()
            assert call(f"{left}.phase[2] and {left}.phase[3] is None")
            for index in (1, 0):
                call(f"(self.groups[{index}].toscreen(), self.call_later(.09, "
                     f"lambda r={left}: setattr(r, 'mid_wall', r.phase[5]))) and None")
                time.sleep(.32)
                assert call(f"0 < {left}.mid_wall < 1 and {left}.phase[5] == {1-index}")
            report["wallpaper"] = "crossfade in both directions, fixed dots on empty workspace"
            verify_frames(call, env, w, h)
            call("self.current_window.toggle_floating()")
            call(left + ".show('data')")
            assert not call("any(w.is_visible() for w in self.current_group.windows)")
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

            for mode in ("date", "data", "control", "find"):
                click(mode)
                assert call(left + ".dock.width") == usable
                assert not call("any(w.is_visible() for w in self.current_group.windows)")
                if mode in ("date", "data"):
                    keys("j", "l", "/", 0xff53)
                    assert state() == (mode, 0, "")
                    assert call(f"len({left}.hits)==9 and not {left}.rows")
                elif mode == "control":
                    # Cross several rows without yielding between motion events.
                    bounds = call(left + ".row_bounds")
                    points = [(x + a / 2, y + b / 2) for _, x, y, a, b in bounds]
                    _, x, y, a, b = bounds[3]
                    gap = (x + a / 2, y + b + 3)
                    moves = [points[i] for i in (5, 0, 4, 1, 3)] + [gap, (-1, -1)]
                    assert call(f"[({left}.dock.process_pointer_motion(x,y), "
                                f"{left}.selected)[1] for x,y in {moves!r}]") == [5, 0, 4, 1, 3, 3, 3]
                    assert call(f"'row' not in {left}.transitions")
                    keys(0xff0d)
                    assert state() == ("audio", 0, "")
                    keys("h", "k", "k", "k")
                    assert state() == ("control", 0, "")
                    keys("/", "a")
                    assert call(f"0 < len({left}.rows) < 8")
                    keys(0xff1b)
                    report["selection"] = "rapid hover, separator, leave, Enter, keyboard and filter"
                    keys("l", "j", "j", "l")
                    assert state() == ("brightness", 0, "")
                    keys("h")
                    assert state() == ("devices", 2, "")
                    keys(0xff51, 0xff54, 0xff53, 0xff51)
                    assert state() == ("control", 1, "")
                else:
                    keys("j", "j", "k", "l", "h")
                    assert state() == ("find", 1, "")
                    keys("/", "k", "e", "y", 0xff0d, "l")
                    assert state() == ("keys", 0, "")
                    click(("back", None))
                    assert state() == ("find", 0, "key")
                    keys(0xff1b)
                keys(0xff1b)
                assert call(left + ".mode is None")
                assert tiles() == initial
                assert call("all(w.is_visible() for w in self.current_group.windows)")
            report["panels"] = "transparent margins, rounded frame, hidden clients, read-only dashboards, keyboard and mouse history"
            stats["three_clients"] = memory(proc.pid)
            for cycle in (20, 40, 60):
                # Let the compositor paint between resizes, without launching 120 IPC clients.
                call(
                    "[self.call_later(i*.055, "
                    + left
                    + ".show, mode) for i,mode in enumerate(['control',None]*20)] and None"
                )
                time.sleep(2.6)
                assert tiles() == initial
                stats[f"after_{cycle}_cycles"] = memory(proc.pid)
            report["rss_change_20_to_60_KiB"] = (
                stats["after_60_cycles"]["Rss"] - stats["after_20_cycles"]["Rss"]
            )
            call("(__import__('motion').close_window(self), "
                 "self.call_later(.055, lambda c=self.current_window, r=self: "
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
