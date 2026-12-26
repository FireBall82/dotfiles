{ ... }:
let
  palette = {
    background = "121212";
    surface = "1E1E1E";
    deepTeal = "104F55";
    teal = "32746D";
    highlight = "9EC5AB";
    foreground = "F0F0F0";
    muted = "8A8A8A";
    accentBlue = "8AB4F8";
    accentAmber = "E5C07B";
    accentViolet = "C678DD";
    accentRose = "E06C75";
  };
in
{
  home.username = "diller";
  home.homeDirectory = "/home/diller";
  home.stateVersion = "24.11";

  _module.args.palette = palette;

  imports = [
    ./modules/hyprland/hyprland.nix
    ./modules/waybar/waybar.nix
    ./modules/fish.nix
    ./modules/fuzzel.nix
    ./modules/mako.nix
    ./modules/foot.nix
    ./modules/git.nix
    ./modules/niri/niri.nix
    ./modules/qt.nix
    ./modules/helix.nix
    # ./modules/noctalia/noctalia.nix
    ./modules/hyprland_minimal/hyprland_minimal.nix
    ./modules/dunst.nix
  ];

  programs.home-manager.enable = true;
}
