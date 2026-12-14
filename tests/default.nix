{
  self,
  system,
  nixpkgs,
  home-manager,
  pkgs,
}:
let
  package = self.packages.${system}.default;
  os =
    (nixpkgs.lib.nixosSystem {
      inherit system;
      modules = [
        self.nixosModules.default
        {
          programs.zzzq.enable = true;
          system.stateVersion = "26.11";
        }
      ];
    }).config;
  home =
    overrides:
    (home-manager.lib.homeManagerConfiguration {
      inherit pkgs;
      modules = [
        self.homeManagerModules.default
        overrides
        {
          home = {
            username = "test";
            homeDirectory = "/home/test";
            stateVersion = "26.05";
          };
          programs.zzzq = {
            enable = true;
            contextWidth = 320;
          };
        }
      ];
    }).config;
  minimal = home { };
  styled = home {
    gtk.enable = true;
    programs.kitty.enable = true;
    services.mako.enable = true;
    services.mako.settings.width = 420;
  };
  optedOut = home {
    gtk.enable = true;
    programs.zzzq.targets = {
      kitty.enable = false;
      mako.enable = false;
      gtk.enable = false;
    };
    services.mako.enable = true;
    programs.kitty.enable = true;
  };
  hm = home { programs.zzzq.suite.enable = true; };
  legacy = home {
    programs.zzzq = {
      suite.enable = true;
      terminal = "foot -s";
      p10k.enable = false;
    };
    programs.kitty.settings.font_size = 14;
  };
  noKitty = home {
    programs.zzzq = {
      suite.enable = true;
      targets.kitty.enable = false;
    };
  };
  noIme = home {
    programs.zzzq = {
      suite.enable = true;
      targets.fcitx5.enable = false;
    };
  };
  closure = root: pkgs.closureInfo { rootPaths = [ root ]; };
  metrics = pkgs.writeShellApplication {
    name = "zzzq-metrics";
    runtimeInputs = [
      pkgs.dbus
      pkgs.python3
      package
      package.qtile
      pkgs.foot
      pkgs.systemd
      pkgs.grim
      pkgs.bash
      pkgs.coreutils
    ];
    text = ''
      exec dbus-run-session -- python3 ${./.}/metrics.py ${../.} ${package} ${closure package} ${closure package.qtile}
    '';
  };
in
{
  inherit metrics;
  modules =
    assert builtins.elem os.programs.zzzq.package os.services.displayManager.sessionPackages;
    assert os.programs.zzzq.package.outPath == package.outPath;
    assert
      !minimal.programs.kitty.enable && !minimal.programs.zsh.enable && !minimal.programs.btop.enable;
    assert !minimal.gtk.enable && hm.gtk.enable;
    assert optedOut.gtk.gtk3.extraCss == "" && optedOut.gtk.gtk4.extraCss == "";
    assert styled.gtk.gtk3.theme.name == "adw-gtk3";
    assert pkgs.lib.hasInfix "@define-color accent_bg_color #b8cc86;" styled.gtk.gtk3.extraCss;
    assert pkgs.lib.hasInfix "--accent-bg-color: #b8cc86;" styled.gtk.gtk4.extraCss;
    assert !(optedOut.services.mako.settings ? border-color);
    assert !(optedOut.programs.kitty.settings ? cursor);
    assert !minimal.i18n.inputMethod.enable && !minimal.services.mako.enable;
    assert !minimal.programs.zzzq.monitor.enable && !minimal.programs.zzzq.inputActive;
    assert !(minimal.xdg.dataFile ? "fcitx5/themes/zzzq/theme.conf");
    assert !styled.programs.zzzq.notifications.enable;
    assert styled.programs.kitty.settings.linux_display_server == "auto";
    assert
      styled.services.mako.settings.width == 420
      && styled.services.mako.settings.border-color == "#494949"
      && styled.services.mako.settings.font == "Maple Mono NF CN Bold Italic 13";
    assert hm.programs.zzzq.monitor.enable && !hm.services.mako.enable && hm.programs.zzzq.notifications.enable;
    assert hm.programs.zzzq.terminal == "kitty" && hm.programs.kitty.enable;
    assert hm.programs.btop.settings.color_theme == "zzzq";
    assert !hm.programs.btop.settings.proc_gradient;
    assert hm.programs.kitty.settings.background == "#191b1d";
    assert hm.programs.kitty.settings.color2 == hm.programs.kitty.settings.cursor;
    assert hm.programs.kitty.settings.color2 != hm.programs.kitty.settings.color10;
    assert pkgs.lib.hasInfix "POWERLEVEL9K_SHORTEN_STRATEGY=truncate_to_unique" hm.programs.zsh.initContent;
    assert pkgs.lib.hasInfix "POWERLEVEL9K_DIR_MAX_LENGTH='40%'" hm.programs.zsh.initContent;
    assert pkgs.lib.hasInfix "POWERLEVEL9K_DIR_BACKGROUND='#424e42'" hm.programs.zsh.initContent;
    assert hm.programs.kitty.settings.linux_display_server == "x11";
    assert hm.home.sessionVariables.GLFW_IM_MODULE == "ibus";
    assert hm.programs.kitty.settings.font_family == "Maple Mono NF CN";
    assert hm.programs.kitty.settings.font_size == 16;
    assert builtins.hasAttr "fcitx5/themes/zzzq/panel.png" hm.xdg.dataFile;
    assert hm.programs.kitty.settings.shell == pkgs.lib.getExe hm.programs.zsh.package;
    assert pkgs.lib.hasInfix "Theme=zzzq" hm.xdg.configFile."fcitx5/conf/classicui.conf".text;
    assert pkgs.lib.hasInfix "Bold Italic 19" hm.xdg.configFile."fcitx5/conf/classicui.conf".text;
    assert pkgs.lib.hasInfix "POWERLEVEL9K_LEFT_SEGMENT_SEPARATOR=''" hm.programs.zsh.initContent;
    assert hm.i18n.inputMethod.type == "fcitx5" && hm.programs.zsh.enable;
    assert hm.systemd.user.services ? fcitx5-daemon;
    assert builtins.hasAttr "fcitx5/themes/zzzq/theme.conf" hm.xdg.dataFile;
    assert legacy.programs.kitty.settings.font_size == 14 && !legacy.programs.zsh.enable;
    assert (builtins.fromJSON legacy.xdg.configFile."zzzq/settings.json".text).terminal == "foot -s";
    assert noKitty.programs.zzzq.terminal == null && !noKitty.programs.kitty.enable;
    assert !noIme.i18n.inputMethod.enable;
    assert (builtins.fromJSON hm.xdg.configFile."zzzq/settings.json".text).contextWidth == 320;
    pkgs.runCommand "zzzq-modules" { } ''
      test -f ${package}/share/wayland-sessions/zzzq.desktop
      touch "$out"
    '';
  devices = pkgs.runCommand "zzzq-devices" { } ''
    PYTHONPATH=${../pkgs/zzzq/desktop} ${pkgs.python3.withPackages (ps: [ ps.dbus-fast ])}/bin/python3 ${./devices.py}
    touch "$out"
  '';
  geometry = pkgs.runCommand "zzzq-geometry" { } ''
    PYTHONPATH=${../pkgs/zzzq/desktop} ${pkgs.python3}/bin/python3 ${./geometry_test.py}
    touch "$out"
  '';
}
