{
  lib,
  stdenv,
  pkg-config,
  wlroots,
  wayland,
  wayland-protocols,
  cairo,
  pixman,
  libdrm,
  libxkbcommon,
  libxcb,
  xcbutilwm,
  python3,
  python3Packages,
  makeWrapper,
  runCommand,
  imagemagick,
  glib,
  grim,
  slurp,
  swaylock,
  wl-clipboard,
  cliphist,
  wf-recorder,
  dbus,
  coreutils,
  systemd,
  brightnessctl,
  ...
}:
let
  qtile = python3Packages.qtile;
  clipboard = runCommand "zzzq-cliphist" { } ''
    install -Dm755 ${cliphist}/bin/cliphist $out/bin/cliphist
  '';
  # Static color separation and hatching. The pointer only changes lattice illumination.
  wallpaper = runCommand "zzzq-portrait.jpg" { nativeBuildInputs = [ (lib.getBin imagemagick) ]; } ''
    magick ${./portrait.webp} -resize x1150 src.miff
    magick src.miff -alpha extract alpha.miff
    magick src.miff -alpha off -colorspace Gray -colorspace sRGB \
      \( xc:'#08080c' xc:'#242431' xc:'#54505e' xc:'#81737b' xc:'#c0bbaf' +append \) -clut base.miff
    magick src.miff -alpha off -fx 'max(0,min(1,(r-g)*1.65))' mask.miff
    magick base.miff \( src.miff -fill '#bd7886' -colorize 100 \) mask.miff -composite pink.miff
    magick src.miff -alpha off -fx 'max(0,min(1,(g-r)*2))' mask.miff
    magick pink.miff \( src.miff -fill '#b8cc86' -colorize 100 \) mask.miff -composite \
      -fx 'u*((i+j)%8<3?0.55:0.97)*(j%4==0?0.88:1)' \
      alpha.miff -compose CopyOpacity -composite figure.miff
    # Two strokes follow the actual alpha silhouette, including gaps in the hair.
    magick alpha.miff -morphology Dilate Disk:14 outer.miff
    magick alpha.miff -morphology Dilate Disk:9 inner.miff
    magick src.miff -fill '#100f16' -colorize 100 outer.miff -compose CopyOpacity -composite outline.miff
    magick src.miff -fill '#cdcac0' -colorize 100 inner.miff -compose CopyOpacity -composite rim.miff
    magick outline.miff rim.miff -compose Over -composite figure.miff -composite sticker.miff
    magick -size 1080x1080 xc:'#0c0d11' -fill '#ad6c79' \
      -draw 'polygon 0,0 525,0 244,1080 0,1080' -fill '#81985e' \
      -draw 'polygon 0,0 369,0 88,1080 0,1080' \
      -fx 'u*(i<560?((i+j)%9<4?0.52:0.92):1)' \
      sticker.miff -geometry -123-34 -compose Over -composite \
      -fx 'u*(1-0.46*max(0,min(1,(i-450)/600)))' -strip -quality 94 jpg:$out
  '';
in
stdenv.mkDerivation {
  pname = "zzzq";
  version = "0.1.0";
  src = ./desktop;
  nativeBuildInputs = [ makeWrapper pkg-config ];
  buildInputs = [ wlroots wayland cairo pixman libdrm libxkbcommon libxcb wayland-protocols xcbutilwm ];
  buildPhase = ''
    $CC -shared -fPIC -DWLR_USE_UNSTABLE -Wall -Werror -o overview.so overview.c navigation.c \
      -I${qtile}/${python3.sitePackages}/libqtile/backend/wayland/qw \
      -I${qtile}/${python3.sitePackages}/libqtile/backend/wayland/qw/proto \
      $(pkg-config --cflags --libs wlroots-${lib.versions.majorMinor wlroots.version} wayland-server cairo)
  '';
  installPhase = ''
    mkdir -p $out/{bin,share/wayland-sessions,lib/zzzq}
    install -Dm644 ${./LICENSE.zzzUI} $out/share/licenses/zzzq/zzzUI
    cp *.py overview.so palette.json $out/lib/zzzq/
    makeWrapper ${qtile}/bin/qtile $out/bin/zzzq \
     --set XDG_CURRENT_DESKTOP ZZZQ --set XDG_SESSION_TYPE wayland \
     --set ZZZQ_WALLPAPER ${wallpaper} \
     --suffix PATH : ${
       lib.makeBinPath [
         glib
         grim
         slurp
         swaylock
         wl-clipboard
         clipboard
         wf-recorder
         dbus
         coreutils
         systemd
         brightnessctl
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
