{
  description = "ZZZQ • Qtile Wayland desktop";
  inputs.nixpkgs.url = "https://github.com/NixOS/nixpkgs/archive/f4a03c008967841f2a0b3cb7c436fc6fc31671f6.tar.gz";
  inputs.home-manager = {
    url = "https://github.com/nix-community/home-manager/archive/2c0c1f01521469cf0271180c453c79782d53c2f6.tar.gz";
    inputs.nixpkgs.follows = "nixpkgs";
  };
  outputs =
    {
      self,
      nixpkgs,
      home-manager,
    }:
    let
      each = nixpkgs.lib.genAttrs [
        "x86_64-linux"
        "aarch64-linux"
      ];
    in
    {
      nixosModules.default = import ./modules/nixos;
      homeManagerModules.default = import ./modules/home-manager;
      packages = each (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
        in
        {
          default = pkgs.callPackage ./pkgs/zzzq { };
        }
      );
      checks = each (
        system:
        import ./tests {
          inherit
            self
            system
            nixpkgs
            home-manager
            ;
          pkgs = nixpkgs.legacyPackages.${system};
        }
      );
      apps = each (system: {
        preview =
          let
            app = nixpkgs.legacyPackages.${system}.callPackage ./pkgs/zzzq/preview.nix {
              desktop = self.packages.${system}.default;
            };
          in
          {
            type = "app";
            meta.description = "Preview ZZZQ inside Wayland";
            program = "${app}/bin/zzzq-preview";
          };
        metrics = {
          type = "app";
          meta.description = "Measure ZZZQ resource usage in an isolated Wayland session";
          program = "${self.checks.${system}.metrics}/bin/zzzq-metrics";
        };
      });
      formatter = each (system: nixpkgs.legacyPackages.${system}.nixfmt);
    };
}
