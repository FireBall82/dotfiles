{ pkgs, palette, ... }:
{
  home.file.".config/fuzzel/fuzzel.ini".text = ''
    [main]
    terminal = ${pkgs.foot}/bin/foot
    layer = overlay
    font = JetBrainsMono Nerd Font:size=12:weight=bold
    dpi-aware = no
    icons-enabled = no
    show-actions = no
    anchor = right
    x-margin = 3
    horizontal-pad = 10
    vertical-pad = 8
    inner-pad = 8
    lines = 30
    tabs = 3

    [colors]
    background=${palette.background}eF
    text=${palette.foreground}ff
    prompt=${palette.highlight}ff
    placeholder=${palette.highlight}ff
    input=${palette.foreground}ff
    match=${palette.highlight}ff
    selection=${palette.teal}ff
    selection-text=${palette.foreground}ff
    counter=${palette.highlight}ff
    border=${palette.teal}ff

    [border]
    width = 2
    radius = 10

    [dmenu]
    exit-immediately-if-empty = yes
  '';
}
