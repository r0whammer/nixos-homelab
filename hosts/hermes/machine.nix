let
  local = ../../local;
  installed = builtins.pathExists (local + "/machine.json");
  settings =
    import ./settings.nix
    // (
      if installed then
        builtins.fromJSON (builtins.readFile (local + "/machine.json"))
      else
        {
          # Evaluation fixture only. No usable disk or authorized private key.
          disk = "/dev/disk/by-id/ata-EVALUATION_ONLY";
          mac = "02:00:00:00:00:01";
          trusted4 = "192.0.2.0/24";
          keys = [ "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" ];
          members = {
            trent = 1;
            sam = 2;
          };
        }
    );
in
{
  inherit settings installed local;
}
