{ config, lib, ... }:
let
  cfg = config.programs.zzzq;
in
{
  imports = [
    ./suite.nix
    ./targets.nix
    ./gtk.nix
    (lib.mkRenamedOptionModule
      [ "programs" "zzzq" "kitty" "enable" ]
      [ "programs" "zzzq" "targets" "kitty" "enable" ]
    )
    (lib.mkRenamedOptionModule
      [ "programs" "zzzq" "p10k" "enable" ]
      [ "programs" "zzzq" "targets" "zsh" "enable" ]
    )
    (lib.mkRenamedOptionModule
      [ "programs" "zzzq" "fcitx5" "enable" ]
      [ "programs" "zzzq" "targets" "fcitx5" "enable" ]
    )
    (lib.mkRenamedOptionModule [ "programs" "zzzq" "panelWidth" ] [ "programs" "zzzq" "contextWidth" ])
  ];
  options.programs.zzzq = {
    enable = lib.mkEnableOption "per-user settings for the ZZZQ session";
    terminal = lib.mkOption {
      type = lib.types.nullOr lib.types.nonEmptyStr;
      default =
        if config.programs.kitty.enable then
          "kitty"
        else if config.programs.foot.enable then
          "foot"
        else
          null;
      description = "Terminal command. Null discovers Kitty or Foot on the session PATH.";
    };
    notifications.enable = lib.mkOption {
      type = lib.types.bool;
      default = !config.services.mako.enable;
      description = "Use the Qtile notification server in ZZZQ sessions.";
    };
    notifications.timeout = lib.mkOption {
      type = lib.types.ints.unsigned;
      default = 5000;
      description = "Default notification lifetime in milliseconds. Zero keeps it visible.";
    };
    clipboard = lib.mkEnableOption "persistent clipboard history (may contain sensitive text)";
    weatherCity = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "City sent to wttr.in only when opening the calendar.";
    };
    wallpaper = lib.mkOption {
      type = lib.types.nullOr lib.types.path;
      default = null;
      description = "Override the bundled dark wallpaper.";
    };
    lattice = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = "Brighten fixed wallpaper dots near the pointer on empty workspaces.";
    };
    contextWidth = lib.mkOption {
      type = lib.types.ints.between 240 640;
      default = 380;
      description = "Maximum width of the action context column in logical pixels.";
    };
  };
  config = lib.mkIf cfg.enable {
    xdg.configFile."zzzq/settings.json".text = builtins.toJSON {
      inherit (cfg)
        terminal
        notifications
        clipboard
        weatherCity
        wallpaper
        lattice
        contextWidth
        ;
      fcitx5Enabled = cfg.inputActive;
      monitorEnabled = cfg.monitor.enable;
    };
  };
}
