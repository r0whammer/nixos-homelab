{
  lib,
  instances,
  inheritSettings,
  ...
}:
let
  folders = [
    "family-documents"
    "recipes"
    "home-automation"
    "manuals"
    "projects"
  ];
  base = "/var/lib/homelab-shared-files";
  mount = name: "${base}/${name}:/shared/${name}";
  forMember =
    i:
    let
      room = i.room != null;
      visible =
        if room then
          inheritSettings.roomSharedFolders.${i.name} or inheritSettings.defaultRoomFolders
        else
          folders;
      unit = if room then "hermes-${i.name}" else "work-${i.name}@";
    in
    lib.mkMerge [
      {
        assertions = [
          {
            assertion = lib.all (name: lib.elem name folders) visible;
            message = "Unknown shared folder.";
          }
        ];
        systemd.services."hermes-${i.name}".environment.SHARED_FOLDERS = lib.concatStringsSep ":" visible;
      }
      {
        systemd.services.${unit}.serviceConfig = {
          SupplementaryGroups = [ "family-files" ];
        }
        // (
          if room then { BindReadOnlyPaths = map mount visible; } else { BindPaths = map mount visible; }
        );
      }
    ];
in
{
  config = lib.mkMerge (
    [
      {
        users.groups.family-files = { };
        systemd.tmpfiles.rules = [
          "d ${base} 0700 root root -"
        ]
        ++ map (name: "d ${base}/${name} 2770 root family-files -") folders;
      }
    ]
    ++ map forMember instances
  );
}
