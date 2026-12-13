{
  lib,
  stdenvNoCC,
  python3Packages,
  makeWrapper,
  runCommand,
  imagemagick,
  foot,
  glib,
  grim,
  slurp,
  swaylock,
  wl-clipboard,
  cliphist,
  wf-recorder,
  dbus,
  coreutils,
  ...
}:
let
  qtile = python3Packages.qtile;
  clipboard = runCommand "zzzq-cliphist" { } ''
    install -Dm755 ${cliphist}/bin/cliphist $out/bin/cliphist
  '';
  # Map the official artwork once at build time. No wallpaper daemon.
  wallpaper = runCommand "zzzq-aria.jpg" { nativeBuildInputs = [ imagemagick ]; } ''
    magick ${./aria.jpg} -resize '1920x1080>' src.miff
    # Cool grayscale ramp and yellow/cyan chroma mask from the prototype.
    magick src.miff -fx 'max(0,min(1,0.49*r+g+0.13*b-0.45))' \
      \( -size 1x1 xc:'#08090b' xc:'#111215' xc:'#1d1f21' xc:'#2e3034' xc:'#45474d' xc:'#63666b' +append \) -clut base.miff
    magick src.miff -fx 'max(0,min(1,3*(g-min(r,b))-0.38))' mask.miff
    # Bake the sparse signal texture without an idle redraw loop.
    dots=""
    for ((i=1; i<=106; i++)); do
      x=$((i*7919%1920)); y=$((i*i*73%1080)); r=$((1+i%3))
      dots+=" polygon $x,$((y-r)) $((x+r)),$y $x,$((y+r)) $((x-r)),$y"
    done
    magick base.miff \( src.miff -fill '#aec510' -colorize 100 \) mask.miff -compose Over -composite \
      -fx 'u*(1-0.65*pow(abs(2*i/w-1),3))*(1-0.36*pow(abs(2*j/h-1),3))*(j%4==3?0.88:1)' \
      -fill '#cde31c55' -draw 'rectangle 154,282 268,283 rectangle 442,595 483,597 rectangle 615,378 686,379 rectangle 1458,242 1510,244 rectangle 1520,680 1635,681' \
      -fill '#cde31c66' -draw "$dots" -quality 93 jpg:$out
  '';
in
stdenvNoCC.mkDerivation {
  pname = "zzzq";
  version = "0.1.0";
  src = ./desktop;
  nativeBuildInputs = [ makeWrapper ];
  installPhase = ''
    mkdir -p $out/{bin,share/wayland-sessions,lib/zzzq}
    cp *.py $out/lib/zzzq/
    makeWrapper ${qtile}/bin/qtile $out/bin/zzzq \
     --set XDG_CURRENT_DESKTOP ZZZQ --set XDG_SESSION_TYPE wayland \
     --set ZZZQ_WALLPAPER ${wallpaper} \
     --suffix PATH : ${
       lib.makeBinPath [
         foot
         glib
         grim
         slurp
         swaylock
         wl-clipboard
         clipboard
         wf-recorder
         dbus
         coreutils
       ]
     } \
     --add-flags "start -b wayland -c $out/lib/zzzq/config.py"
    cat > $out/share/wayland-sessions/zzzq.desktop <<DESKTOP
    [Desktop Entry]
    Name=ZZZQ
    Comment=Qtile Wayland
    Exec=$out/bin/zzzq
    Type=Application
    DesktopNames=ZZZQ
    DESKTOP
  '';
  passthru = {
    providedSessions = [ "zzzq" ];
    inherit qtile wallpaper;
  };
  meta = {
    mainProgram = "zzzq";
    platforms = lib.platforms.linux;
  };
}
