{
  pkgs,
  lib,
  palette,
  ...
}:
{
  programs.fish = {
    enable = true;
    functions = {
      fih = ''
        if test (count $argv) -eq 0
          echo "usage: fih <command> [args...]"
          return 1
        end

        $argv
        set cmd_status $status

        pw-play --volume 2.0 ~/Music/fih.mp3 &
        set sound_pid $last_pid
        swayimg -f -a fih-caller -c info.show=no -s fit ~/Pictures/fih.jpg
        kill $sound_pid 2>/dev/null

        return $cmd_status
      '';
    };
    interactiveShellInit = ''
      set fish_greeting
      set -g fish_color_autosuggestion '#${palette.highlight}'
      set -g fish_color_comment '#${palette.muted}'
      set -g fish_color_command '#${palette.accentBlue}'
      set -g fish_color_param '#${palette.foreground}'
      set -g fish_color_operator '#${palette.accentViolet}'
      set -g fish_color_end '#${palette.accentAmber}'
      set -g fish_color_error '#${palette.accentRose}'
      set -g fish_color_quote '#${palette.highlight}'
      set -g fish_color_valid_path --underline '#${palette.highlight}'
      set -g fish_pager_color_completion '#${palette.foreground}'
      set -g fish_pager_color_description '#${palette.accentAmber}'
      set -g fish_pager_color_prefix --bold '#${palette.accentViolet}'
      set -g fish_pager_color_progress '#${palette.highlight}'
      set -g fish_pager_color_selected_background --background='#${palette.teal}'
      set -g fish_pager_color_selected_prefix --bold '#${palette.foreground}'
      set -g fish_pager_color_selected_completion '#${palette.foreground}'
      set -g fish_pager_color_selected_description '#${palette.foreground}'
      set -g fish_pager_color_selected_progress '#${palette.foreground}'
      set -gx EDITOR hx
      if test -e ~/.cache/wal/colors-starship.toml
        set -gx STARSHIP_CONFIG ~/.cache/wal/colors-starship.toml
      end
      printf '\e[4 q'
    '';
    plugins = [
      {
        name = "grc";
        src = pkgs.fishPlugins.grc.src;
      }
      {
        name = "done";
        src = pkgs.fishPlugins.done.src;
      }
      {
        name = "autopair";
        src = pkgs.fishPlugins.autopair.src;
      }
      {
        name = "fzf";
        src = pkgs.fishPlugins.fzf.src;
      }
      {
        name = "z";
        src = pkgs.fishPlugins.z.src;
      }

    ];
    shellAliases = {
      config = "cd / && cd etc/nixos && sudoedit configuration.nix";
      rebuild = "sudo nixos-rebuild switch --flake /etc/nixos#diller";
      rebuild-test = "sudo nixos-rebuild test --flake /etc/nixos#diller";
      rebuild-home = "home-manager switch --flake ~/.config/home-manager#diller";
      rebuild-update = "cd / && cd etc/nixos && sudo nix flake update && sudo nixos-rebuild switch --flake .#diller";
      n = "just --justfile /etc/nixos/justfile --working-directory /etc/nixos";
    };
  };
  home.packages = with pkgs; [
    grc
    fzf
  ];
  programs.starship = {
    enable = true;
    settings = {
      format = lib.concatStrings [
        "[╭─](bold green)"
        "$os"
        "$username"
        "$directory"
        "$git_branch"
        "$git_status"
        "$all"
        "$line_break"
        "[╰─](bold green)$character"
      ];

      # NixOS symbol
      os = {
        disabled = false;
        style = "bold blue";
        symbols = {
          NixOS = " ";
        };
      };

      character = {
        success_symbol = "[λ](bold green)";
        error_symbol = "[](bold red)";
      };

      directory = {
        style = "bold cyan";
        format = "[$path]($style)[$read_only]($read_only_style) ";
        truncation_length = 3;
      };

      git_branch = {
        symbol = "";
        style = "bold purple";
        format = "[$symbol $branch]($style) ";
      };

      git_status = {
        format = "([\\[$all_status$ahead_behind\\]]($style) )";
        style = "bold red";
        conflicted = "=";
        ahead = "⇡\${count}";
        behind = "⇣\${count}";
        diverged = "⇕⇡\${ahead_count}⇣\${behind_count}";
        untracked = "?\${count}";
        stashed = "$";
        modified = "!\${count}";
        staged = "+\${count}";
        renamed = "»\${count}";
        deleted = "✘\${count}";
      };

      username = {
        style_user = "bold blue";
        format = "[$user]($style) ";
        show_always = true;
      };
    };
  };
}
