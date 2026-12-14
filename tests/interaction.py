"""Exercise live panel geometry and dispatch on an isolated Qtile instance."""


def verify_menu(call, rail):
    def run(expr):
        return call(f"(lambda r: {expr})({rail})")

    run("r.show('find')")
    assert run("[action for _, action in r.items]") == [
        "apps", "windows", "overview", "keys", "capture", "session"
    ]
    assert run("'c' not in __import__('menus').bindings")
    run("r.show('overview')")
    geometry = run("(r.dock.height, r.row_bounds[:1])")
    for n in (0, 1, 6, 7, 8, 20):
        run(f"(setattr(r, 'items', [(str(i), 'capture') for i in range({n})]), r.draw())")
        assert run("len(r.row_bounds)") == min(n, 7)
        assert run("r.dock.height") == geometry[0]
        if n:
            assert run("r.row_bounds[:1]") == geometry[1]
        if n > 7:
            run(f"[r.button_press(1, 1, 5) for _ in range({n})]")
            assert run("(r.selected, r.offset, r.row_bounds[-1][0])") == (n - 1, n - 7, n - 1)
            run("[r.button_press(r.base+x+10, y+10, 1) for i,x,y,w,h in r.row_bounds[-1:]]")
            assert run("repr(r.mode)") == "capture"
            run("r.show('overview')")
    run("r.show('find')")
    run("[r.process_key_press(ord(k)) for k in 'vol']")
    assert run("r.rows[0][1]=='audio'")
    run("[r.process_key_press(k) for k in [65293,104]]")
    assert run("(r.mode,r.selected,r.query)") == ("find", 0, "vol")
    run("r.show(None)")

    assert run("not r.language_task.done() and r.status['ime']=='EN'")
    run("r.show('apps')")
    run("[r.process_key_press(ord(k)) for k in 'hjkl']")
    assert run("(r.mode,r.query,r.selected)") == ("apps", "hjkl", 0)
    # Use inert rows to exercise real keyboard dispatch without launching a host app.
    run("(setattr(r,'items',[('hjkl A','capture'),('hjkl B','keys')]),r.draw())")
    run("[r.process_key_press(k) for k in (0xff54,0xff0d)]")
    assert run("repr(r.mode)") == "keys"
    # Block all hardware writes. Check repeated motion, release and a second drag.
    run("setattr(r,'write_level',lambda:None)")
    for kind, mode in (("brightness", "brightness"), ("volume", "audio")):
        run(f"r.show('{mode}')")
        for level in (31, 77):
            result = run(f"[(r.button_press(x+w*.1,y,1),r.dock_motion(x-r.base+w*{level}/100,y),"
                         f"r.qtile.process_button_release(1,0),r.dock_motion(x-r.base+w*.9,y),"
                         f"r.mode,r.dragging,r.status[k])[-3:] for x,y,w,k in "
                         f"(r.status.update(brightness=50,volume=50),r.draw(),r.sliders)[2] if k=='{kind}']")
            assert result == [(mode, None, level)], result
    run("(delattr(r,'write_level'),r.pending_levels.clear(),r.show(None))")
