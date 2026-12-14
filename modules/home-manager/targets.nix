{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.programs.zzzq;
  base = builtins.fromJSON (builtins.readFile ../../pkgs/zzzq/desktop/palette.json);
  color = i: "#" + builtins.elemAt base i;
  terminal = import ./terminal.nix;
  ink = color 0;
  lime = color 11;
  white = color 6;
  t = cfg.targets;
  prompt = t.zsh.enable && config.programs.zsh.enable && cfg.p10k.package != null;
  angle = "-13";
  defaults = lib.mapAttrs (_: lib.mkDefault);
  family = "Maple Mono NF CN";
  pointSize = 16;
  # Keep each slanted edge in one vertical slice. Only the transparent
  # preedit clearance stays fixed when the candidate line changes height.
  panelSvg = pkgs.writeText "zzzq-input.svg" ''
    <svg xmlns="http://www.w3.org/2000/svg" width="112" height="94">
      <g transform="translate(10 14) skewX(${angle})">
        <rect x="12" y="3" width="88" height="74" rx="15" fill="${ink}" stroke="#050505" stroke-width="6"/>
        <rect x="14" y="5" width="84" height="70" rx="13" fill="none" stroke="#48484a" stroke-width="3"/>
      </g>
    </svg>
  '';
  panelImage = pkgs.runCommand "zzzq-input.png" { } ''
    ${pkgs.librsvg}/bin/rsvg-convert ${panelSvg} -o "$out"
  '';
  margins = horizontal: vertical: {
    Left = horizontal;
    Right = horizontal;
    Top = vertical;
    Bottom = vertical;
  };
  theme = {
    Metadata = {
      Name = "ZZZQ";
      Version = 1;
      ScaleWithDPI = true;
    };
    InputPanel = {
      NormalColor = white;
      HighlightColor = ink;
      HighlightCandidateColor = ink;
      HighlightBackgroundColor = lime;
    };
    "InputPanel/TextMargin" = margins 14 9;
    # Kitty reports the preedit baseline. Leave room for the underline.
    "InputPanel/ContentMargin" = margins 24 14 // {
      Top = 28;
    };
    "InputPanel/Background" = {
      Image = "panel.png";
      Color = "#00000000";
      BorderWidth = 0;
    };
    "InputPanel/Background/Margin" = margins 40 0 // {
      Top = 14;
    };
    "InputPanel/Highlight" = {
      Color = lime;
      Image = "highlight.png";
    };
    # Match the text padding. The 34 px glyph line stretches as a unit.
    "InputPanel/Highlight/Margin" = margins 28 9;
    Menu = {
      NormalColor = white;
      HighlightColor = ink;
    };
    "Menu/Background" = {
      Color = ink;
      BorderColor = color 2;
      BorderWidth = 2;
    };
    "Menu/Highlight".Color = lime;
  };
  im = cfg.fcitx5;
in
{
  config = lib.mkIf cfg.enable (
    lib.mkMerge [
      (lib.mkIf (t.mako.enable && config.services.mako.enable) {
        services.mako.settings = defaults {
          font = "${family} Bold Italic 13";
          background-color = ink;
          text-color = white;
          border-color = "#494949";
          border-size = 2;
          border-radius = 12;
          progress-color = "over ${color 2}";
          padding = "12,16";
          margin = 6;
          outer-margin = 16;
          width = 380;
          height = 160;
          "urgency=critical".border-color = color 8;
        };
      })
      (lib.mkIf (t.btop.enable && config.programs.btop.enable) {
        programs.btop = {
          settings = defaults {
            color_theme = "zzzq";
            truecolor = true;
            theme_background = true;
            proc_gradient = false;
          };
          themes.zzzq = import ./btop.nix { inherit terminal; };
        };
      })
      (lib.mkIf (t.kitty.enable && config.programs.kitty.enable) {
        home.sessionVariables.GLFW_IM_MODULE = lib.mkIf cfg.inputActive (lib.mkDefault "ibus");
        programs.kitty = {
          settings = defaults (
            {
              font_family = family;
              font_size = pointSize;
              # Qtile 0.37 lacks Wayland text-input. Kitty uses the Fcitx IBus frontend.
              linux_display_server = if cfg.inputActive then "x11" else "auto";
              background = terminal.background;
              foreground = terminal.foreground;
              selection_background = terminal.selection;
              selection_foreground = terminal.title;
              cursor = terminal.accent;
              cursor_text_color = terminal.background;
              active_border_color = terminal.accent;
              inactive_border_color = terminal.track;
              window_padding_width = 10;
              hide_window_decorations = "yes";
              tab_bar_style = "powerline";
              tab_powerline_style = "slanted";
              tab_bar_edge = "top";
              tab_title_template = " {index:02}  {title} ";
              active_tab_background = terminal.selection;
              active_tab_foreground = terminal.title;
              active_tab_font_style = "bold-italic";
              inactive_tab_background = terminal.background;
              inactive_tab_foreground = terminal.subdued;
            }
            // lib.optionalAttrs prompt { shell = lib.getExe config.programs.zsh.package; }
            // builtins.listToAttrs (
              lib.imap0 (i: value: lib.nameValuePair "color${toString i}" value) terminal.ansi
            )
          );
        };
      })
      (lib.mkIf prompt {
        programs.zsh = {
          initContent = lib.mkOrder 1100 ''
            typeset -g POWERLEVEL9K_DISABLE_CONFIGURATION_WIZARD=true
            typeset -g POWERLEVEL9K_INSTANT_PROMPT=quiet
            typeset -g POWERLEVEL9K_STATUS_ERROR_FOREGROUND='${terminal.background}'
            typeset -g POWERLEVEL9K_STATUS_OK_FOREGROUND='${terminal.subdued}'
            typeset -g POWERLEVEL9K_COMMAND_EXECUTION_TIME_BACKGROUND='${terminal.track}'
            typeset -g POWERLEVEL9K_COMMAND_EXECUTION_TIME_FOREGROUND='${terminal.warning}'
            typeset -g POWERLEVEL9K_PROMPT_ADD_NEWLINE=true
            typeset -g POWERLEVEL9K_MODE=nerdfont-v3
            typeset -ga POWERLEVEL9K_LEFT_PROMPT_ELEMENTS=(dir vcs prompt_char)
            typeset -ga POWERLEVEL9K_RIGHT_PROMPT_ELEMENTS=(status command_execution_time)
            typeset -g POWERLEVEL9K_LEFT_SEGMENT_SEPARATOR=''
            typeset -g POWERLEVEL9K_RIGHT_SEGMENT_SEPARATOR=''
            typeset -g POWERLEVEL9K_DIR_BACKGROUND='${terminal.selection}' POWERLEVEL9K_DIR_FOREGROUND='${terminal.title}'
            typeset -g POWERLEVEL9K_DIR_ANCHOR_BOLD=true
            typeset -g POWERLEVEL9K_SHORTEN_STRATEGY=truncate_to_unique
            typeset -g POWERLEVEL9K_SHORTEN_DIR_LENGTH=1
            typeset -g POWERLEVEL9K_SHORTEN_DELIMITER='…'
            typeset -g POWERLEVEL9K_DIR_MAX_LENGTH='40%'
            typeset -g POWERLEVEL9K_DIR_MIN_COMMAND_COLUMNS=24
            typeset -g POWERLEVEL9K_VCS_BACKGROUND='${terminal.track}' POWERLEVEL9K_VCS_FOREGROUND='${terminal.accent}'
            # Let P10k derive both Powerline edges from the adjoining backgrounds.
            typeset -g POWERLEVEL9K_PROMPT_CHAR_BACKGROUND='${terminal.title}'
            typeset -g POWERLEVEL9K_PROMPT_CHAR_FOREGROUND='${terminal.background}'
            typeset -g POWERLEVEL9K_PROMPT_CHAR_ERROR_VIINS_BACKGROUND='${terminal.error}'
            typeset -g POWERLEVEL9K_STATUS_ERROR_BACKGROUND='${terminal.error}'
            if (( $+functions[p10k] )); then
              p10k reload
            else
              source ${cfg.p10k.package}/share/zsh-powerlevel10k/powerlevel10k.zsh-theme
            fi
          '';
        };
      })
      (lib.mkIf cfg.inputActive {
        xdg.dataFile."fcitx5/themes/zzzq/theme.conf".text = lib.generators.toINI {
          mkKeyValue = lib.generators.mkKeyValueDefault {
            mkValueString = v: if builtins.isBool v then "True" else toString v;
          } "=";
        } theme;
        xdg.dataFile."fcitx5/themes/zzzq/panel.png".source = panelImage;
        xdg.dataFile."fcitx5/themes/zzzq/highlight.png".source =
          let
            svg = pkgs.writeText "highlight.svg" ''
              <svg xmlns="http://www.w3.org/2000/svg" width="68" height="52">
                <rect x="14" y="2" width="40" height="48" rx="7" transform="translate(6 0) skewX(${angle})" fill="${lime}" stroke="${ink}" stroke-width="2"/>
              </svg>
            '';

          in
          pkgs.runCommand "zzzq-highlight.png" { } ''
            ${pkgs.librsvg}/bin/rsvg-convert ${svg} -o "$out"
          '';
        xdg.configFile."fcitx5/conf/classicui.conf".text = lib.mkDefault (
          lib.generators.toKeyValue { } (
            {
              Theme = "zzzq";
              DarkTheme = "zzzq";
              UseDarkTheme = "False";
              Font = "${family} Bold Italic 19";
              MenuFont = "${family} ${toString pointSize}";
              "Vertical Candidate List" = "False";
            }
            // im.classic
          )
        );
        home.activation.zzzqProfile = lib.mkIf (im.manageService && im.engines != [ ]) (
          lib.hm.dag.entryAfter [ "writeBoundary" ] ''
            profile=${lib.escapeShellArg config.xdg.configHome}/fcitx5/profile
            if [[ ! -e "$profile" && ! -L "$profile" ]]; then
              run install -Dm600 ${
                pkgs.writeText "zzzq-profile" (
                  lib.generators.toINI { } (
                    {
                      GroupOrder."0" = "Default";
                      "Groups/0" = {
                        Name = "Default";
                        "Default Layout" = "us";
                        DefaultIM = lib.last im.engines;
                      };
                    }
                    // builtins.listToAttrs (
                      lib.imap0 (i: name: lib.nameValuePair "Groups/0/Items/${toString i}" { Name = name; }) im.engines
                    )
                  )
                )
              } "$profile"
            fi
          ''
        );
      })
    ]
  );
}
