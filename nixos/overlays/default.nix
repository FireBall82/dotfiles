# Managed by the justfile; prefer `just overlay`, `just dis-overlay` and the
# pin actions in `just list` over editing this file.
#
# * Every directory here containing package.nix (or default.nix) replaces the
#   nixpkgs package of the same name, built with callPackage.
# * pins.json maps package names to a locked nixpkgs revision; those packages
#   are taken from that revision instead of the current nixpkgs input.
{ lib, ... }:
let
  entries = builtins.readDir ./.;
  entryFile =
    name:
    if builtins.pathExists (./. + "/${name}/package.nix") then
      ./. + "/${name}/package.nix"
    else
      ./. + "/${name}/default.nix";
  localPackages = lib.filterAttrs (
    name: type: type == "directory" && builtins.pathExists (entryFile name)
  ) entries;
  pins =
    if builtins.pathExists ./pins.json then builtins.fromJSON (builtins.readFile ./pins.json) else { };
in
{
  nixpkgs.overlays = [
    (final: prev: lib.mapAttrs (name: _: final.callPackage (entryFile name) { }) localPackages)
    (
      final: prev:
      lib.mapAttrs (
        name: pin:
        let
          source = builtins.fetchTree {
            inherit (pin)
              type
              owner
              repo
              rev
              narHash
              ;
          };
          pinned = import source {
            inherit (prev.stdenv.hostPlatform) system;
            config.allowUnfree = prev.config.allowUnfree or false;
          };
        in
        pinned.${name}
      ) pins
    )
  ];
}
