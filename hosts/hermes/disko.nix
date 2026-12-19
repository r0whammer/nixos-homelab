{ inheritSettings, ... }:
{
  disko.devices.disk.system = {
    type = "disk";
    device = inheritSettings.disk;
    content = {
      type = "gpt";
      partitions = {
        ESP = {
          device = "${inheritSettings.disk}-part1";
          priority = 1;
          size = "1G";
          type = "EF00";
          content = {
            type = "filesystem";
            format = "vfat";
            mountpoint = "/boot";
            mountOptions = [ "umask=0077" ];
          };
        };
        root = {
          device = "${inheritSettings.disk}-part2";
          size = "100%";
          content = {
            type = "filesystem";
            format = "ext4";
            mountpoint = "/";
          };
        };
      };
    };
  };
}
