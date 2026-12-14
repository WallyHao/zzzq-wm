{
  config,
  lib,
  pkgs,
  osConfig ? { },
  ...
}:
let
  cfg = config.programs.zzzq;
  t = cfg.targets;
  systemIME = osConfig.i18n.inputMethod.enable or false;
  systemFcitx = systemIME && osConfig.i18n.inputMethod.type == "fcitx5";
  localIME = config.i18n.inputMethod;
in
{
  options.programs.zzzq = {
    suite.enable = lib.mkEnableOption "installation of the recommended desktop applications";
    targets = lib.genAttrs [ "kitty" "zsh" "fcitx5" "btop" "mako" "gtk" ] (name: {
      enable = lib.mkEnableOption "ZZZQ styling for ${name}" // {
        default = true;
      };
    });
    p10k.package = lib.mkOption {
      type = lib.types.nullOr lib.types.package;
      default = if cfg.suite.enable then pkgs.zsh-powerlevel10k else null;
      description = "Powerlevel10k package to source for an enabled Zsh.";
    };
    monitor.enable = lib.mkOption {
      type = lib.types.bool;
      default = config.programs.kitty.enable && config.programs.btop.enable;
      description = "Use a dedicated Kitty window for the btop panel.";
    };
    inputActive = lib.mkOption {
      type = lib.types.bool;
      internal = true;
      readOnly = true;
      default =
        t.fcitx5.enable
        && (systemFcitx || (localIME.enable && localIME.type == "fcitx5") || cfg.fcitx5.external);
    };
    fcitx5 = {
      external = lib.mkEnableOption "integration with Fcitx5 outside this module system";
      manageService = lib.mkOption {
        type = lib.types.bool;
        default = cfg.suite.enable && !systemIME && !cfg.fcitx5.external;
        description = "Provision Fcitx5 through Home Manager.";
      };
      addons = lib.mkOption {
        type = lib.types.listOf lib.types.package;
        default = [ pkgs.qt6Packages.fcitx5-chinese-addons ];
        description = "Engines installed by the Home Manager service.";
      };
      engines = lib.mkOption {
        type = lib.types.listOf lib.types.nonEmptyStr;
        default = [
          "keyboard-us"
          "pinyin"
        ];
        description = "Initial ordered input methods for a new profile. Empty keeps Fcitx defaults.";
      };
      classic = lib.mkOption {
        type = lib.types.attrsOf lib.types.str;
        default = { };
        description = "Overrides for Classic UI global options.";
      };
    };
  };

  config = lib.mkIf cfg.enable (
    lib.mkMerge [
      (lib.mkIf cfg.suite.enable {
        programs.kitty.enable = lib.mkDefault t.kitty.enable;
        gtk.enable = lib.mkDefault t.gtk.enable;
        programs.btop.enable = lib.mkDefault t.btop.enable;
        programs.zsh.enable = lib.mkDefault t.zsh.enable;
        fonts.fontconfig.enable = lib.mkDefault true;
        home.packages = [ pkgs.maple-mono.NF-CN ];
      })
      (lib.mkIf (t.fcitx5.enable && cfg.fcitx5.manageService) {
        assertions = [
          {
            assertion = !systemIME && !cfg.fcitx5.external;
            message = "Only one service may own the input method. Disable programs.zzzq.fcitx5.manageService.";
          }
        ];
        i18n.inputMethod = {
          enable = lib.mkDefault true;
          type = lib.mkDefault "fcitx5";
          fcitx5.addons = cfg.fcitx5.addons;
        };
      })
    ]
  );
}
