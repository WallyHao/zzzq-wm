{
  config,
  lib,
  pkgs,
  options,
  ...
}:
let
  cfg = config.programs.zzzq;
in
{
  options.programs.zzzq = {
    enable = lib.mkEnableOption "the ZZZQ Qtile Wayland session";
    users = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [ ];
      description = "Home Manager users for whom to enable the integrated desktop.";
    };
    package = lib.mkOption {
      type = lib.types.package;
      default = pkgs.callPackage ../../pkgs/zzzq { };
      defaultText = lib.literalExpression "pkgs.callPackage ../../pkgs/zzzq { }";
      description = "ZZZQ package providing a Wayland session.";
    };
  };
  config = lib.mkIf cfg.enable (
    {
      assertions = [
        {
          assertion = cfg.users == [ ] || options ? home-manager;
          message = "programs.zzzq.users requires the Home Manager NixOS module.";
        }
      ];
      services.displayManager.sessionPackages = [ cfg.package ];
      services.graphical-desktop.enable = true;
      environment.systemPackages = [ cfg.package ];
      programs.xwayland.enable = lib.mkDefault true;
      security.pam.services.swaylock = { };
      security.polkit.enable = true;

      # graphical-session.target is RefuseManualStart=yes. Pull it in through a
      # target the compositor can start explicitly.
      systemd.user.targets.zzzq-session = {
        description = "ZZZQ graphical session";
        bindsTo = [ "graphical-session.target" ];
        startLimitBurst = 5;
        startLimitIntervalSec = 10;
      };

      xdg.portal = {
        enable = true;
        wlr.enable = true;
        extraPortals = [ pkgs.xdg-desktop-portal-gtk ];
        config.zzzq = {
          default = [ "gtk" ];
          "org.freedesktop.impl.portal.ScreenCast" = [ "wlr" ];
          "org.freedesktop.impl.portal.Screenshot" = [ "wlr" ];
        };
      };
    }
    // lib.optionalAttrs (options ? home-manager) {
      home-manager.users = lib.genAttrs cfg.users (_: {
        imports = [ ../home-manager ];
        programs.zzzq.enable = lib.mkDefault true;
      });
    }
  );
}
