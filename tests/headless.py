"""Set a custom mode on the single private Qtile headless output used by metrics.

Minimal client of wlr-output-management-unstable-v1. Only used in tests, so
the test runner needs neither a second compositor nor a display utility.
"""
import socket
import struct
from pathlib import Path


def resize(env, port, width, height):
    assert env["WLR_BACKENDS"] == "headless" and port.startswith("HEADLESS-")
    with socket.socket(socket.AF_UNIX) as display:
        display.settimeout(5)
        display.connect(str(Path(env["XDG_RUNTIME_DIR"]) / "wayland-0"))

        def send(target, opcode, *args):
            data = bytearray()
            for arg in args:
                if isinstance(arg, bytes):
                    data.extend(struct.pack("I", len(arg) + 1))
                    data.extend(arg + bytes(4 - len(arg) % 4))
                else:
                    data.extend(struct.pack("I", arg))
            display.sendall(struct.pack("IHH", target, opcode, len(data) + 8) + data)

        def receive():
            target, opcode, size = struct.unpack("IHH", display.recv(8, socket.MSG_WAITALL))
            data = display.recv(size - 8, socket.MSG_WAITALL) if size > 8 else b""
            if target == 1 and opcode == 0:
                raise RuntimeError(data[12:].rstrip(bytes(1)))
            return target, opcode, data

        # Client ids 2..5 are registry, manager, configuration and configured head.
        send(1, 1, 2)
        interface = b"zwlr_output_manager_v1"
        head = None
        name = None
        while True:
            obj, event, data = receive()
            if obj == 2 and event == 0 and data[8:].split(bytes(1))[0] == interface:
                send(2, 0, int.from_bytes(data[:4], "little"), interface, 1, 3)
            elif obj == 3 and event == 0:
                assert head is None
                head, = struct.unpack("I", data)
            elif obj == head and event == 0:
                name = data[4:].split(bytes(1))[0].decode()
            elif obj == 3 and event == 1:
                assert name == port
                serial, = struct.unpack("I", data)
                break
        send(3, 0, 4, serial)
        send(4, 0, 5, head)
        send(5, 1, width, height, 0)
        send(4, 2)
        while True:
            obj, event, _ = receive()
            if obj == 4:
                assert event == 0, "Output configuration failed or was cancelled"
                return
