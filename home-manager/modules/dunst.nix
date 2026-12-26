{ palette, ... }:
{
  services.dunst = {
    enable = true;
    settings = {
      global = {
        width = 300;
        height = 80;
        offset = "10x40";
        origin = "bottom-right";
        font = "JetBrains Mono 10";
        format = "<b>%a</b>\\n%s\\n%b";
        corner_radius = 0;
        frame_width = 1;
        frame_color = "#${palette.deepTeal}";
        separator_color = "#${palette.deepTeal}";
        background = "#${palette.background}";
        foreground = "#${palette.foreground}";
        timeout = 5;
        alignment = "left";
        word_wrap = true;
        markup = "full";
        padding = 5;
        horizontal_padding = 2;
        gap_size = 2;
      };

      urgency_low = {
        background = "#${palette.surface}";
        foreground = "#${palette.highlight}";
        frame_color = "#${palette.deepTeal}";
        timeout = 3;
      };

      urgency_normal = {
        background = "#${palette.background}";
        foreground = "#${palette.foreground}";
        frame_color = "#${palette.deepTeal}";
        timeout = 5;
      };

      urgency_critical = {
        background = "#${palette.background}";
        foreground = "#${palette.foreground}";
        frame_color = "#${palette.teal}";
        timeout = 0;
      };
    };
  };
}
