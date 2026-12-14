{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.programs.zzzq;
  palette = builtins.fromJSON (builtins.readFile ../../pkgs/zzzq/desktop/palette.json);
  color =
    i: cfg.gtk.palette."base0${lib.toUpper (lib.toHexString i)}" or "#${builtins.elemAt palette i}";
  ink = color 0;
  surface = color 1;
  raised = color 2;
  text = color 6;
  lime = color 11;

  # adw-gtk3 uses named colors. Libadwaita uses CSS custom properties.
  # Map the same roles to each toolkit's native spelling.
  roles = {
    accent_color = lime;
    accent_bg_color = lime;
    accent_fg_color = ink;
    destructive_color = color 8;
    destructive_bg_color = color 8;
    destructive_fg_color = ink;
    error_color = color 8;
    success_color = lime;
    warning_color = color 10;
    window_bg_color = ink;
    window_fg_color = text;
    view_bg_color = ink;
    view_fg_color = text;
    headerbar_bg_color = surface;
    headerbar_fg_color = text;
    headerbar_backdrop_color = ink;
    sidebar_bg_color = surface;
    sidebar_fg_color = text;
    sidebar_backdrop_color = ink;
    card_bg_color = surface;
    card_fg_color = text;
    dialog_bg_color = surface;
    dialog_fg_color = text;
    popover_bg_color = surface;
    popover_fg_color = text;
  };
  gtk3Colors = lib.concatStringsSep "\n" (
    lib.mapAttrsToList (name: value: "@define-color ${name} ${value};") roles
  );
  gtk4Colors = lib.concatStringsSep "\n" (
    lib.mapAttrsToList (name: value: "  --${lib.replaceStrings [ "_" ] [ "-" ] name}: ${value};") roles
  );
  common = ''
    /* ZZZQ GTK */
    headerbar {
      background: ${surface};
      color: ${text};
      border-bottom: 1px solid ${raised};
      box-shadow: none;
    }
    entry, button:not(.flat) {
      border-radius: 9px;
    }
    entry:focus {
      border-color: ${lime};
      box-shadow: inset 0 0 0 1px ${lime};
    }
    selection, button.suggested-action, switch:checked, progressbar progress, scale highlight {
      background: ${lime};
      color: ${ink};
      border-color: ${lime};
      text-shadow: none;
    }
    button.suggested-action:hover {
      background: ${color 7};
      color: ${ink};
    }
    row:selected, treeview.view:selected {
      background: ${lime};
      color: ${ink};
    }
    row:selected label {
      color: ${ink};
    }
  '';
in
{
  options.programs.zzzq.gtk = {
    palette = lib.mkOption {
      type = lib.types.attrsOf (lib.types.strMatching "#[0-9a-fA-F]{6}");
      default = { };
      description = "Base16 overrides for GTK, keyed by base00 through base0F.";
    };
    polarity = lib.mkOption {
      type = lib.types.enum [
        "dark"
        "light"
      ];
      default = "dark";
      description = "Preferred GTK color scheme.";
    };
  };

  config = lib.mkIf (cfg.enable && cfg.targets.gtk.enable && config.gtk.enable) {
    gtk = {
      font = lib.mkDefault {
        name = "Sans";
        size = 16;
      };
      gtk3 = {
        theme = lib.mkIf (config.gtk.theme == null) (
          lib.mkDefault {
            name = "adw-gtk3";
            package = pkgs.adw-gtk3;
          }
        );
        colorScheme = lib.mkDefault cfg.gtk.polarity;
        extraCss = lib.mkBefore ''
          ${gtk3Colors}
          ${common}
          /* Satty adds its own toolbar backgrounds. Leave paint swatches alone. */
          .outer_box .toolbar {
            background: ${surface};
            color: ${text};
          }
          .outer_box .toolbar button.editing, .outer_box .toolbar button:checked {
            background: ${lime};
            color: ${ink};
          }
          menu, tooltip {
            background: ${surface};
            color: ${text};
          }
          menuitem:hover {
            background: ${raised};
            color: ${color 7};
          }
          dialog .dialog-action-area button {
            min-height: 28px;
            padding: 4px 12px;
          }
        '';
      };
      gtk4 = {
        extraConfig.gtk-interface-color-scheme = lib.mkDefault cfg.gtk.polarity;
        extraCss = lib.mkBefore ''
          :root {
          ${gtk4Colors}
          }
          ${common}
          /* Satty adds its own toolbar backgrounds. Leave paint swatches alone. */
          .outer_box .toolbar {
            background: ${surface};
            color: ${text};
          }
          .outer_box .toolbar button.editing, .outer_box .toolbar button:checked {
            background: ${lime};
            color: ${ink};
          }
        '';
      };
    };
  };
}
