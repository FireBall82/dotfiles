{
  config,
  lib,
  pkgs,
  palette,
  ...
}:
let
  kwriteconfig6 = "${pkgs.kdePackages.kconfig}/bin/kwriteconfig6";
  toRgb =
    color:
    lib.concatStringsSep "," (
      map (offset: toString (lib.fromHexString (builtins.substring offset 2 color))) [
        0
        2
        4
      ]
    );
  kdeRgb = builtins.mapAttrs (_: toRgb) {
    background = palette.background;
    surface = palette.surface;
    deepTeal = palette.deepTeal;
    teal = palette.teal;
    highlight = palette.highlight;
    foreground = palette.foreground;
    muted = palette.muted;
    accentBlue = palette.accentBlue;
    accentAmber = palette.accentAmber;
    accentViolet = palette.accentViolet;
    accentRose = palette.accentRose;
  };
  kdeSharedColors = {
    DecorationFocus = kdeRgb.teal;
    DecorationHover = kdeRgb.highlight;
    ForegroundActive = kdeRgb.highlight;
    ForegroundInactive = kdeRgb.muted;
    ForegroundLink = kdeRgb.accentBlue;
    ForegroundNegative = kdeRgb.accentRose;
    ForegroundNeutral = kdeRgb.accentAmber;
    ForegroundNormal = kdeRgb.foreground;
    ForegroundPositive = kdeRgb.highlight;
    ForegroundVisited = kdeRgb.accentViolet;
  };
  kdeColorGroups = [
    {
      groups = [ "Colors:Button" ];
      colors = {
        BackgroundAlternate = kdeRgb.background;
        BackgroundNormal = kdeRgb.surface;
      };
    }
    {
      groups = [ "Colors:Complementary" ];
      colors = {
        BackgroundAlternate = kdeRgb.background;
        BackgroundNormal = kdeRgb.surface;
      };
    }
    {
      groups = [ "Colors:Header" ];
      colors = {
        BackgroundAlternate = kdeRgb.background;
        BackgroundNormal = kdeRgb.surface;
      };
    }
    {
      groups = [
        "Colors:Header"
        "Inactive"
      ];
      colors = {
        BackgroundAlternate = kdeRgb.surface;
        BackgroundNormal = kdeRgb.background;
      };
    }
    {
      groups = [ "Colors:Selection" ];
      colors = {
        BackgroundAlternate = kdeRgb.deepTeal;
        BackgroundNormal = kdeRgb.teal;
        ForegroundActive = kdeRgb.foreground;
        ForegroundNormal = kdeRgb.foreground;
        ForegroundPositive = kdeRgb.foreground;
      };
    }
    {
      groups = [ "Colors:Tooltip" ];
      colors = {
        BackgroundAlternate = kdeRgb.background;
        BackgroundNormal = kdeRgb.surface;
      };
    }
    {
      groups = [ "Colors:View" ];
      colors = {
        BackgroundAlternate = kdeRgb.surface;
        BackgroundNormal = kdeRgb.background;
      };
    }
    {
      groups = [ "Colors:Window" ];
      colors = {
        BackgroundAlternate = kdeRgb.surface;
        BackgroundNormal = kdeRgb.background;
      };
    }
  ];
  kdeColorCommands = lib.concatMapStringsSep "\n" (
    { groups, colors }:
    let
      groupArguments = lib.concatMapStringsSep " " (group: "--group ${lib.escapeShellArg group}") groups;
      settings = kdeSharedColors // colors;
    in
    lib.concatMapStringsSep "\n" (
      key:
      "${kwriteconfig6} --file kdeglobals ${groupArguments} --key ${lib.escapeShellArg key} ${
        lib.escapeShellArg settings.${key}
      }"
    ) (builtins.attrNames settings)
  ) kdeColorGroups;
  kvantumColors = {
    "window.color" = "#${palette.background}";
    "base.color" = "#${palette.background}";
    "alt.base.color" = "#${palette.surface}";
    "button.color" = "#${palette.surface}";
    "light.color" = "#${palette.highlight}";
    "mid.light.color" = "#${palette.surface}";
    "dark.color" = "#${palette.background}";
    "mid.color" = "#${palette.surface}";
    "highlight.color" = "#${palette.teal}";
    "inactive.highlight.color" = "#${palette.deepTeal}";
    "text.color" = "#${palette.foreground}";
    "window.text.color" = "#${palette.foreground}";
    "button.text.color" = "#${palette.foreground}";
    "disabled.text.color" = "#${palette.muted}";
    "tooltip.text.color" = "#${palette.foreground}";
    "highlight.text.color" = "#${palette.foreground}";
    "link.color" = "#${palette.accentBlue}";
    "link.visited.color" = "#${palette.accentViolet}";
    "progress.indicator.text.color" = "#${palette.foreground}";
  };
  kvantumColorCommands = lib.concatMapStringsSep "\n" (
    key:
    "${kwriteconfig6} --file ${lib.escapeShellArg "Kvantum/KvArcDark#/KvArcDark#.kvconfig"} --group GeneralColors --key ${lib.escapeShellArg key} ${
      lib.escapeShellArg kvantumColors.${key}
    }"
  ) (builtins.attrNames kvantumColors);

  formatQtColors = colors: builtins.concatStringsSep ", " (map (color: "#${color}") colors);
  # Qt6ct uses this QPalette order, including NoRole and placeholder/tooltip colors.
  activeQtColors = formatQtColors [
    palette.foreground
    palette.surface
    palette.surface
    palette.surface
    palette.background
    palette.surface
    palette.foreground
    palette.foreground
    palette.foreground
    palette.background
    palette.background
    palette.background
    palette.teal
    palette.foreground
    palette.accentBlue
    palette.accentViolet
    palette.surface
    palette.foreground
    palette.surface
    palette.foreground
    palette.muted
  ];
  inactiveQtColors = formatQtColors [
    palette.foreground
    palette.surface
    palette.surface
    palette.surface
    palette.background
    palette.surface
    palette.foreground
    palette.foreground
    palette.foreground
    palette.background
    palette.background
    palette.background
    palette.deepTeal
    palette.foreground
    palette.accentBlue
    palette.accentViolet
    palette.surface
    palette.foreground
    palette.surface
    palette.foreground
    palette.muted
  ];
  disabledQtColors = formatQtColors [
    palette.muted
    palette.surface
    palette.surface
    palette.surface
    palette.background
    palette.surface
    palette.muted
    palette.foreground
    palette.muted
    palette.background
    palette.background
    palette.background
    palette.deepTeal
    palette.foreground
    palette.accentBlue
    palette.accentViolet
    palette.surface
    palette.muted
    palette.surface
    palette.muted
    palette.muted
  ];

  gtkCommonCss = ''
    window, .background {
      background-color: @theme_bg_color;
      color: @theme_fg_color;
    }

    headerbar, .titlebar {
      background-color: @theme_base_color;
      color: @theme_fg_color;
    }

    button {
      background-color: @theme_base_color;
      color: @theme_fg_color;
    }

    button:hover {
      background-color: @theme_selected_bg_color;
      color: @theme_selected_fg_color;
    }

    entry {
      background-color: @theme_base_color;
      color: @theme_text_color;
    }

    selection {
      background-color: @theme_selected_bg_color;
      color: @theme_selected_fg_color;
    }
  '';
in
{
  qt = {
    enable = true;
    style.name = "kvantum";
    platformTheme.name = "qt6ct";
  };
  gtk = {
    enable = true;
    theme = {
      name = "Adwaita-dark";
      package = pkgs.gnome-themes-extra;
    };
  };

  home.packages = with pkgs; [
    libsForQt5.qt5ct
    kdePackages.qt6ct
    qt5.qtwayland
    qt6.qtwayland
    kdePackages.qtstyleplugin-kvantum
  ];

  home.sessionVariables = {
    QT_STYLE_OVERRIDE = "kvantum";
    QT_QPA_PLATFORMTHEME = "qt6ct";
  };

  home.activation.setKdePalette = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    ${kdeColorCommands}
    # Kvantum's own theme palette takes precedence over the Qt and KDE palettes.
    ${kvantumColorCommands}
    ${kwriteconfig6} --file kdeglobals --group Colors:Window --key BackgroundNormal ${lib.escapeShellArg kdeRgb.background} --notify
  '';

  # Qt6ct palette selected by the generated qt6ct configuration.
  xdg.configFile."qt6ct/colors/Pure.conf".text = ''
    [ColorScheme]
    active_colors=${activeQtColors}
    inactive_colors=${inactiveQtColors}
    disabled_colors=${disabledQtColors}
  '';

  xdg.configFile."qt6ct/qt6ct.conf".text = ''
    [Appearance]
    color_scheme_path=${config.xdg.configHome}/qt6ct/colors/Pure.conf
    custom_palette=true
    style=kvantum
  '';

  xdg.configFile."gtk-3.0/gtk.css".text = ''
    @define-color theme_bg_color #${palette.background};
    @define-color theme_fg_color #${palette.foreground};
    @define-color theme_base_color #${palette.surface};
    @define-color theme_text_color #${palette.foreground};
    @define-color theme_selected_bg_color #${palette.teal};
    @define-color theme_selected_fg_color #${palette.foreground};
    ${gtkCommonCss}
  '';

  xdg.configFile."gtk-4.0/gtk.css".text = ''
    @define-color accent_color #${palette.teal};
    @define-color accent_bg_color #${palette.teal};
    @define-color window_bg_color #${palette.background};
    @define-color window_fg_color #${palette.foreground};
    @define-color view_bg_color #${palette.surface};
    @define-color view_fg_color #${palette.foreground};
    @define-color headerbar_bg_color #${palette.surface};
    @define-color headerbar_fg_color #${palette.foreground};
    @define-color card_bg_color #${palette.surface};
    @define-color dialog_bg_color #${palette.background};
    @define-color popover_bg_color #${palette.surface};
    @define-color popover_fg_color #${palette.foreground};
    @define-color theme_bg_color #${palette.background};
    @define-color theme_fg_color #${palette.foreground};
    @define-color theme_base_color #${palette.surface};
    @define-color theme_text_color #${palette.foreground};
    @define-color theme_selected_bg_color #${palette.teal};
    @define-color theme_selected_fg_color #${palette.foreground};
    ${gtkCommonCss}
  '';
}
