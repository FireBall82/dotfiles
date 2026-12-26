{
  description = "Diller's NixOS workstation";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    stable.url = "github:NixOS/nixpkgs/nixos-26.05";
    spicetify-nix = {
      url = "github:Gerg-L/spicetify-nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    quickshell = {
      url = "git+https://git.outfoxxed.me/outfoxxed/quickshell";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    noctalia = {
      url = "github:noctalia-dev/noctalia-shell";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    calc = {
      url = "path:/home/diller/Documents/rust_calc/calc";
      inputs.nixpkgs.follows = "nixpkgs";
    };

  };

  outputs =
    {
      self,
      nixpkgs,
      stable,
      ...
    }@inputs:
    let
      system = "x86_64-linux";
    in
    {
      nixosConfigurations.diller = nixpkgs.lib.nixosSystem {
        modules = [
          ./configuration.nix
          { nixpkgs.hostPlatform = system; }
        ];
        specialArgs = {
          inherit inputs;
          stable = import stable {
            inherit system;
            config.allowUnfree = true;
          };
        };
      };

      formatter.${system} = nixpkgs.legacyPackages.${system}.nixfmt;
      checks.${system}.nixos = self.nixosConfigurations.diller.config.system.build.toplevel;
    };
}
