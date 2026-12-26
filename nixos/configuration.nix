{
  config,
  inputs,
  pkgs,
  ...
}:
{
  imports = [
    inputs.spicetify-nix.nixosModules.default
    ./hardware-configuration.nix
    ./packages.nix
    ./overlays/default.nix
  ];

  # Bootloader.
  boot = {
    loader = {
      systemd-boot.enable = true;
      efi.canTouchEfiVariables = true;
    };
    kernelModules = [
      "ideapad_laptop"
      "legion_laptop"
      "kvm-intel"

    ];

    extraModprobeConfig = ''
      options legion_laptop force=1
    '';
  };
  networking.hostName = "nixos";
  #Enable OpenGL
  hardware.graphics = {
    enable = true;
  };
  services.xserver.videoDrivers = [
    "nvidia"
    "modesetting"
  ];
  #nvidia config
  hardware.nvidia = {
    # Modesetting is required.
    modesetting.enable = true;

    powerManagement.enable = true;
    powerManagement.finegrained = true; # enables suspending the unused dGPU - only works with offload, not sync
    open = false;
    nvidiaSettings = true;

    branch = "latest";

    prime = {
      offload = {
        enable = true;
        enableOffloadCmd = true; # gives you the `nvidia-offload` wrapper command
      };

      # PCI 0000:00:02.0 (Intel) and 0000:01:00.0 (NVIDIA); bus:device:function.
      intelBusId = "PCI:0:2:0";
      nvidiaBusId = "PCI:1:0:0";
    };
  };
  # Enable networking
  networking.networkmanager = {
    enable = true;
    ethernet.macAddress = "permanent";
    settings.main.no-auto-default = "*";

    ensureProfiles.profiles."enp7s0" = {
      connection = {
        id = "enp7s0";
        type = "ethernet";
        interface-name = "enp7s0";
        autoconnect = true;
      };
      ethernet = {
        auto-negotiate = true;
        cloned-mac-address = "permanent";
      };
      ipv4 = {
        method = "auto";
      };
      ipv6 = {
        method = "disabled";
      };
    };
  };
  # Bluetooth
  hardware.bluetooth = {
    enable = true;
    powerOnBoot = false;
    settings = {
      General = {
        ControllerMode = "bredr"; # Intentional audio workaround; disables Bluetooth LE.
        Experimental = true;
        FastConnectable = true;
      };
    };
  };
  # Set your time zone.
  time.timeZone = "Europe/Kyiv";

  # Select internationalisation properties.
  i18n.defaultLocale = "en_US.UTF-8";

  i18n.extraLocaleSettings = {
    LC_ADDRESS = "uk_UA.UTF-8";
    LC_IDENTIFICATION = "uk_UA.UTF-8";
    LC_MEASUREMENT = "uk_UA.UTF-8";
    LC_MONETARY = "uk_UA.UTF-8";
    LC_NAME = "uk_UA.UTF-8";
    LC_NUMERIC = "uk_UA.UTF-8";
    LC_PAPER = "uk_UA.UTF-8";
    LC_TELEPHONE = "uk_UA.UTF-8";
    LC_TIME = "uk_UA.UTF-8";
  };
  services.xserver.enable = false;
  services.tor.enable = true;

  services.resolved = {
    enable = true;
    fallbackDns = [
      "1.1.1.1"
      "8.8.8.8"
    ];
  };
  networking.networkmanager.dns = "systemd-resolved";
  #Required by networking
  security.polkit.enable = true;
  services.gnome.gnome-keyring.enable = true;
  # Enable the KDE Plasma Desktop Environment.
  services.desktopManager.plasma6.enable = true;
  services.displayManager.defaultSession = "niri";
  services.displayManager.sddm = {
    enable = true;
    wayland.enable = true;
    theme = "sddm-astronaut-theme";
    extraPackages = [ pkgs.sddm-astronaut ];
  };
  xdg.portal = {
    enable = true;
    extraPortals = [
      pkgs.xdg-desktop-portal-gtk
      pkgs.xdg-desktop-portal-hyprland
    ];
    config = {
      # programs.niri supplies GNOME/GTK routing, including screen sharing.
      hyprland = {
        default = [
          "hyprland"
          "gtk"
        ];
        "org.freedesktop.impl.portal.Secret" = [ "gnome-keyring" ];
        "org.freedesktop.impl.portal.Settings" = [ "gtk" ];
      };
    };
  };

  # Create custom SDDM session for user-installed Hyprland
  services.displayManager.sessionPackages = [
    (pkgs.runCommand "hyprland-user-session"
      {
        passthru.providedSessions = [ "hyprland-user" ];
      }
      ''
        mkdir -p $out/share/wayland-sessions
        cat > $out/share/wayland-sessions/hyprland-user.desktop << EOF
        [Desktop Entry]
        Name=Hyprland (User)
        Comment=Hyprland installed via Home Manager
        Exec=start-hyprland
        Type=Application
        DesktopNames=Hyprland
        EOF
      ''
    )
    (pkgs.runCommand "hyprland-minimal-session"
      {
        passthru.providedSessions = [ "hyprland-minimal" ];
      }
      ''
        mkdir -p $out/share/wayland-sessions
        cat > $out/share/wayland-sessions/hyprland-minimal.desktop << EOF
        [Desktop Entry]
        Name=Hyprland Minimal
        Exec=/home/diller/.local/bin/hyprland-minimal
        Type=Application
        DesktopNames=Hyprland
        EOF
      ''
    )
  ];

  services.power-profiles-daemon.enable = true;

  # Enable CUPS to print documents.
  services.printing.enable = true;
  #Zram swap
  zramSwap.enable = true;
  # Enable sound with pipewire.
  services.pulseaudio.enable = false;
  #blueman
  services.blueman.enable = true;
  security.rtkit.enable = true;
  services.pipewire = {
    enable = true;
    alsa.enable = true;
    alsa.support32Bit = true;
    pulse.enable = true;
    jack.enable = true;
  };
  # Define a user account. Don't forget to set a password with ‘passwd’.
  users.users.diller = {
    isNormalUser = true;
    description = "Diller";
    extraGroups = [
      "networkmanager"
      "wheel"
      "input"
    ];
    packages = with pkgs; [
      kdePackages.kate
      kdePackages.kolourpaint
    ];
  };
  programs.firefox = {
    # Install firefox.
    enable = true;
    policies = {
      DisableTelemetry = true;
      DisableFirefoxStudies = true;
    };
  };
  #Spicetify
  programs.spicetify =
    let
      spicePkgs = inputs.spicetify-nix.legacyPackages.${pkgs.stdenv.hostPlatform.system};
    in
    {
      enable = true;

      enabledExtensions = with spicePkgs.extensions; [
        simpleBeautifulLyrics
        adblock
        spicyLyrics
      ];
      theme = spicePkgs.themes.default;

    };

  #Install steam
  programs.steam = {
    enable = true;
  };
  #Neovim config
  programs.neovim = {
    enable = true;
    defaultEditor = false;
  };
  programs.nix-ld.enable = true;
  #docker
  virtualisation.docker.enable = true;
  programs.niri.enable = true;
  nix = {
    settings = {
      experimental-features = [
        "nix-command"
        "flakes"
      ];
      auto-optimise-store = true;
      http-connections = 50;
      download-speed = 0; # Unlimited; preserve the existing download settings.
    };
    # Keep ad-hoc nix commands on the same revision as system rebuilds.
    registry.nixpkgs.flake = inputs.nixpkgs;
    nixPath = [ "nixpkgs=${inputs.nixpkgs}" ];
    gc = {
      automatic = true;
      dates = "weekly";
      options = "--delete-older-than 14d";
    };
  };
  environment.sessionVariables = {
    NIXOS_OZONE_WL = "1";
  };
  fonts.packages = with pkgs; [
    nerd-fonts.jetbrains-mono
    google-fonts
    terminus_font
  ];

  services.openssh = {
    enable = true;
    settings = {
      PasswordAuthentication = false; # NO passwords
      PermitRootLogin = "no";
      KbdInteractiveAuthentication = false;
    };
    openFirewall = true;
  };
  # Fail2ban to block brute force attempts
  services.fail2ban = {
    enable = true;
    maxretry = 3;
  };
  networking.firewall.enable = true;
  services.tailscale = {
    enable = true;
    useRoutingFeatures = "client";
    extraUpFlags = [ "--accept-dns=false" ];
  };

  networking.nameservers = [
    "100.100.100.100"
    "1.1.1.1"
  ];
  # Installation compatibility level, not the release being upgraded to.
  system.stateVersion = "24.11";
}
