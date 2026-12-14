{
  writeShellApplication,
  dbus,
  desktop,
  kitty,
  btop,
}:
writeShellApplication {
  name = "zzzq-preview";
  runtimeInputs = [
    dbus
    kitty
    btop
  ];
  text = ''
    : "''${WAYLAND_DISPLAY:?Start this preview inside a Wayland session}"
    unset NIRI_SOCKET DISPLAY
    export WLR_BACKENDS=wayland WLR_WL_OUTPUTS=1 ZZZQ_PREVIEW=1
    exec dbus-run-session -- ${desktop}/bin/zzzq "$@"
  '';
}
