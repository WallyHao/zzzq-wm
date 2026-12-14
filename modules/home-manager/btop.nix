{ terminal }:
let
  t = terminal;
  # Keep structural lines neutral, with color for data and selection.
  fields = {
    main_bg = t.background;
    main_fg = t.foreground;
    title = t.title;
    hi_fg = t.accent;
    selected_bg = t.selection;
    selected_fg = t.title;
    inactive_fg = t.subdued;
    graph_text = t.subdued;
    meter_bg = t.track;
    proc_misc = t.cool;
    cpu_box = t.frame;
    mem_box = t.frame;
    net_box = t.frame;
    proc_box = t.frame;
    div_line = "#495051";
  };
  gradients = {
    temp = [
      t.cool
      t.foreground
      t.error
    ];
    cpu = [
      t.frame
      t.accent
      t.warning
    ];
    free = [
      t.frame
      t.cool
      "#a6c5c0"
    ];
    cached = [
      t.frame
      t.subdued
      t.cool
    ];
    available = [
      t.frame
      "#8da487"
      t.accent
    ];
    used = [
      "#80998c"
      t.accent
      t.warning
    ];
    download = [
      t.frame
      t.cool
      "#a4bedb"
    ];
    upload = [
      t.frame
      "#94a782"
      t.accent
    ];
    process = [
      t.subdued
      t.foreground
      t.accent
    ];
  };
  line = name: value: ''theme[${name}]="${value}"'';
  render = f: attrs: builtins.map (key: f key attrs.${key}) (builtins.attrNames attrs);
  gradient =
    name: values:
    builtins.concatStringsSep "\n" (
      builtins.genList (
        i: line (name + "_" + builtins.elemAt [ "start" "mid" "end" ] i) (builtins.elemAt values i)
      ) 3
    );
in
builtins.concatStringsSep "\n" (render line fields ++ render gradient gradients) + "\n"
