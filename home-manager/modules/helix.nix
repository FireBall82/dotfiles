{ pkgs, palette, ... }:
{
  programs.helix = {
    enable = true;
    defaultEditor = true;
    settings = {
      theme = "palette_forest";
      editor = {
        line-number = "relative";
        cursorline = true;
        auto-save = true;
        completion-trigger-len = 1;
        color-modes = true;
        indent-guides.render = true;
        soft-wrap.enable = true;
        cursor-shape = {
          normal = "block";
          insert = "bar";
          select = "underline";
        };
        lsp = {
          display-inlay-hints = true;
          display-messages = true;
        };
        statusline = {
          left = [
            "mode"
            "spinner"
            "file-name"
            "read-only-indicator"
            "file-modification-indicator"
          ];
          right = [
            "diagnostics"
            "selections"
            "position"
            "file-encoding"
            "file-type"
          ];
          separator = "│";
        };
        file-picker = {
          hidden = false;
          git-ignore = true;
        };
      };
    };
    languages = {
      language-server.nil = {
        command = "${pkgs.nil}/bin/nil";
      };
      language-server.rust-analyzer = {
        command = "${pkgs.rust-analyzer}/bin/rust-analyzer";
      };
      language-server.qmlls = {
        command = "${pkgs.kdePackages.qtdeclarative}/bin/qmlls";
        config.diagnostics = false;
      };
      language-server.pyright = {
        command = "${pkgs.pyright}/bin/pyright-langserver";
        args = [ "--stdio" ];
      };
      language-server.ruff = {
        command = "${pkgs.ruff}/bin/ruff";
        args = [ "server" ];
      };
      language-server.just-lsp = {
        command = "${pkgs.just-lsp}/bin/just-lsp";
      };
      language-server.clangd = {
        command = "${pkgs.clang-tools}/bin/clangd";
      };
      language = [
        {
          name = "nix";
          auto-format = true;
          language-servers = [ "nil" ];
          formatter.command = "${pkgs.nixfmt}/bin/nixfmt";
        }
        {
          name = "python";
          auto-format = true;
          language-servers = [
            "pyright"
            "ruff"
          ];
          formatter = {
            command = "${pkgs.ruff}/bin/ruff";
            args = [
              "format"
              "-"
            ];
          };
        }
        {
          name = "rust";
          auto-format = true;
          formatter.command = "${pkgs.rustfmt}/bin/rustfmt";
        }
        {
          name = "just";
          auto-format = true;
          language-servers = [ "just-lsp" ];
        }
        {
          name = "qml";
          auto-format = true;
          file-types = [ "qml" ];
          scope = "source.qml";
          language-servers = [ "qmlls" ];
          diagnostic-severity = "error";
        }
      ];
    };
    themes = {
      palette_forest = {
        palette = {
          background = "#${palette.background}";
          surface = "#${palette.surface}";
          deep-teal = "#${palette.deepTeal}";
          teal = "#${palette.teal}";
          highlight = "#${palette.highlight}";
          foreground = "#${palette.foreground}";
          muted = "#${palette.muted}";
          accent-blue = "#${palette.accentBlue}";
          accent-amber = "#${palette.accentAmber}";
          accent-violet = "#${palette.accentViolet}";
          accent-rose = "#${palette.accentRose}";
        };
        "ui.background" = {
          fg = "foreground";
          bg = "background";
        };
        "ui.text" = "foreground";
        "ui.cursor" = {
          fg = "foreground";
          bg = "teal";
        };
        "ui.cursor.primary" = {
          fg = "foreground";
          bg = "teal";
        };
        "ui.selection" = {
          bg = "teal";
        };
        "ui.statusline" = {
          fg = "foreground";
          bg = "surface";
        };
        "ui.statusline.insert" = {
          fg = "foreground";
          bg = "teal";
        };
        "ui.statusline.select" = {
          fg = "foreground";
          bg = "teal";
        };
        "ui.linenr" = "muted";
        "ui.linenr.selected" = {
          fg = "foreground";
          bg = "background";
        };
        "ui.menu" = {
          fg = "foreground";
          bg = "surface";
        };
        "ui.menu.selected" = {
          fg = "foreground";
          bg = "teal";
        };
        "ui.window" = {
          fg = "deep-teal";
        };
        "comment" = "muted";
        "keyword" = "accent-violet";
        "function" = "accent-blue";
        "string" = "highlight";
        "type" = "accent-amber";
        "variable" = "foreground";
        "constant" = "accent-amber";
        "operator" = "accent-violet";
        "attribute" = "accent-blue";
        "constructor" = "accent-amber";
        "diagnostic.error" = "accent-rose";
      };
    };
  };
}
