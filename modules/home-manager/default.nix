{ config, lib, ... }:
let
  cfg = config.programs.zzzq;
in
{
  options.programs.zzzq = {
    enable = lib.mkEnableOption "per-user settings for the ZZZQ session";
    terminal = lib.mkOption {
      type = lib.types.nonEmptyStr;
      default = "foot";
      description = "Terminal command.";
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
    panelWidth = lib.mkOption {
      type = lib.types.ints.between 240 640;
      default = 500;
      description = "Preferred width of the expanded panel in logical pixels.";
    };
  };
  config = lib.mkIf cfg.enable {
    xdg.configFile."zzzq/settings.json".text = builtins.toJSON (builtins.removeAttrs cfg [ "enable" ]);
  };
}
