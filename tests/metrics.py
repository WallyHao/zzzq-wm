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

from appearance import verify_frames, verify_rails, verify_resize

src, package, closure, baseline = map(Path, sys.argv[1:])
files = [
    src / "flake.nix",
    *src.glob("modules/**/*.nix"),
    *src.glob("pkgs/**/*.nix"),
    *src.glob("pkgs/**/*.py"),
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
            if p.endswith("-zzzq-aria.jpg")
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
            report["rail_pixels"] = "transparent gaps, rounded and tilted selection"
            assert usable == w - (
                2 * max(10, min(28, round(w * 0.013)))
                + max(58, min(82, round(w * 0.05)))
            )
            call(left + ".show('apps')")
            time.sleep(0.8)
            assert call("len(" + left + ".rows)") > 0
            stats["launcher"] = memory(proc.pid)
            call(left + ".show(None)")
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
                time.sleep(0.25)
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
            verify_frames(call, env, w, h)
            call(left + ".show('date')")
            time.sleep(0.35)
            for delta in (1, 0, -1):
                x, y, a, b = call(
                    f"next(hit[:4] for hit in {left}.hits if hit[-1]==('month',{delta}))"
                )
                call(f"{left}.button_press({x + a / 2},{y + b / 2},1)")
                assert call(left + ".month_offset") == delta
            call(left + ".process_key_press(0xff50)")
            assert call(left + ".month_offset") == 0
            call(left + ".show(None)")
            assert tiles() == initial

            def click(action):
                a, b, c, d = call(
                    f"next(hit[:4] for hit in {left}.hits if hit[-1]=={action!r})"
                )
                call(f"{left}.button_press({a + c / 2},{b + d / 2},1)")
                time.sleep(0.25)

            for section, child in [
                ("find", "windows"),
                ("control", "audio"),
                ("tools", "session"),
            ]:
                click(section)
                x, area = call("(self.current_screen.dx,self.current_screen.dwidth)")
                assert area == usable - min(w * 45 // 100, 500)
                opened = tiles()
                assert all(x <= p < p + a <= x + area for p, q, a, b in opened)
                click(child)
                assert call(f"repr({left}.mode)") == child
                assert tiles() == opened
                if section == "find":
                    click(("back", None))
                else:
                    call(left + ".process_key_press(65307)")
                assert call(f"repr({left}.mode)") == section
                call(left + ".process_key_press(65307)")
                assert tiles() == initial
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
            (Path(root) / "exit-test").touch()
            time.sleep(0.8)
            for _ in range(10):
                if not call("len(self.current_group.windows)"):
                    break
            else:
                raise AssertionError("Foot windows did not close")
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
