{
  description = "Wired family Hermes appliance";
  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";
    disko = {
      url = "github:nix-community/disko/latest";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    hermes.url = "github:NousResearch/hermes-agent";
  };
  outputs =
    {
      nixpkgs,
      disko,
      hermes,
      ...
    }:
    let
      system = "x86_64-linux";
      pkgs = nixpkgs.legacyPackages.${system};
      agent = hermes.packages.${system}.minimal.override {
        # The upstream Nix wrapper otherwise stamps 0.0.0, which mobile clients reject.
        version = (builtins.fromTOML (builtins.readFile "${hermes}/pyproject.toml")).project.version;
        extraDependencyGroups = [
          "anthropic"
          "sms"
        ];
      };
      host = nixpkgs.lib.nixosSystem {
        inherit system;
        specialArgs = {
          inheritSettings = (import ./hosts/hermes/machine.nix).settings;
          inherit agent;
        };
        modules = [
          disko.nixosModules.disko
          ./hosts/hermes
        ];
      };
    in
    {
      nixosConfigurations.hermes = host;
      devShells.${system}.default = pkgs.mkShellNoCC {
        packages = with pkgs; [
          nixfmt
          statix
          deadnix
          shellcheck
          gitleaks
          (python3.withPackages (ps: [ ps.pyyaml ]))
          openssh
        ];
      };
      checks.${system}.safety =
        pkgs.runCommand "homelab-safety"
          {
            nativeBuildInputs = with pkgs; [
              gitMinimal
              gnutar
              (python3.withPackages (ps: [ ps.pyyaml ]))
              openssh
              shellcheck
            ];
          }
          ''
            cd ${./.}
            for script in scripts/*.sh; do bash -n "$script"; done
            shellcheck -x scripts/*.sh
            python3 -B -m unittest discover -s tests
            touch "$out"
          '';
      packages.${system} = {
        inherit agent;
        vm = import ./tests/vm.nix {
          inherit pkgs agent;
          inherit (import ./hosts/hermes/machine.nix) settings;
        };
        system = host.config.system.build.toplevel;
        provision = host.config.system.build.destroyFormatMount;
      };
      formatter.${system} = pkgs.nixfmt;
    };
}
