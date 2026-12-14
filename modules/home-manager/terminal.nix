# Shared Base16 accents for the terminal, prompt, monitor and desktop.
let
  base = builtins.fromJSON (builtins.readFile ../../pkgs/zzzq/desktop/palette.json);
  color = i: "#" + builtins.elemAt base i;
in
rec {
  background = color 0;
  foreground = color 5;
  title = color 6;
  subdued = "#929995";
  frame = "#626b6b";
  track = "#343a3c";
  selection = "#424e42";
  accent = color 11;
  cool = color 12;
  warning = color 10;
  error = color 8;
  ansi = [
    "#25282b"
    error
    accent
    warning
    (color 13)
    (color 14)
    cool
    foreground
    "#838986"
    "#e6a19b"
    "#c4da98"
    "#dfc292"
    "#a4bedb"
    "#c7b3d4"
    "#96caca"
    "#e1e3dc"
  ];
}
