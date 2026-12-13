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
  hm =
    (home-manager.lib.homeManagerConfiguration {
      inherit pkgs;
      modules = [
        self.homeManagerModules.default
        {
          home = {
            username = "test";
            homeDirectory = "/home/test";
            stateVersion = "26.05";
          };
          programs.zzzq = {
            enable = true;
            panelWidth = 320;
          };
        }
      ];
    }).config;
  closure = root: pkgs.closureInfo { rootPaths = [ root ]; };
  metrics = pkgs.writeShellApplication {
    name = "zzzq-metrics";
    runtimeInputs = [
      pkgs.dbus
      pkgs.python3
      package
      package.qtile
      pkgs.foot
      pkgs.grim
      pkgs.wlr-randr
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
    assert (builtins.fromJSON hm.xdg.configFile."zzzq/settings.json".text).panelWidth == 320;
    pkgs.runCommand "zzzq-modules" { } ''
      test -f ${package}/share/wayland-sessions/zzzq.desktop
      touch "$out"
    '';
  geometry = pkgs.runCommand "zzzq-geometry" { } ''
    PYTHONPATH=${../pkgs/zzzq/desktop} ${pkgs.python3}/bin/python3 ${./geometry_test.py}
    touch "$out"
  '';
}
