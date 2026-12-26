{ pkgs, palette, ... }:
{
  programs.foot = {
    enable = true;
    settings = {
      main = {
        shell = "${pkgs.fish}/bin/fish";
        font = "JetBrainsMono Nerd Font:size=11";
        pad = "12x12";
        letter-spacing = "0.5";
      };
      mouse = {
        hide-when-typing = "yes";
      };
      scrollback = {
        lines = 10000;
      };
      cursor = {
        style = "beam";
        blink = "yes";
        blink-rate = "500";
      };
      colors = {
        alpha = "0.9";
        background = palette.background;
        foreground = palette.foreground;
        regular0 = palette.background;
        regular1 = palette.accentRose;
        regular2 = palette.highlight;
        regular3 = palette.accentAmber;
        regular4 = palette.accentBlue;
        regular5 = palette.accentViolet;
        regular6 = palette.accentBlue;
        regular7 = palette.foreground;
        bright0 = palette.surface;
        bright1 = palette.accentRose;
        bright2 = palette.highlight;
        bright3 = palette.accentAmber;
        bright4 = palette.accentBlue;
        bright5 = palette.accentViolet;
        bright6 = palette.accentBlue;
        bright7 = palette.foreground;
      };
    };
  };
}
