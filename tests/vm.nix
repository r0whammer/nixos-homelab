{
  pkgs,
  agent,
  settings,
}:
pkgs.testers.runNixOSTest {
  name = "family-headless";
  node.specialArgs = {
    inherit agent;
    inheritSettings = settings // {
      primaryLogin = "alex";
      rooms.sam = "Test Room";
      localInference = true;
      roomLans = [ "192.0.2.0/24" ];
      approvers = [ "trent" ];
      serverOperators = [
        "trent"
        "sam"
      ];
      developmentNetwork = true;
      additionalLans = [
        {
          cidr = "10.10.5.0/24";
          ssh = false;
        }
        {
          cidr = "10.10.6.0/24";
          ssh = true;
        }
      ];
    };
  };
  node.pkgsReadOnly = false;
  nodes.server =
    {
      pkgs,
      lib,
      inheritSettings,
      ...
    }:
    {
      imports = [
        ../modules/core/access.nix
        ../modules/core/networking.nix
        ../modules/services
      ];
      users.users.root.hashedPasswordFile = lib.mkForce null;
      system.stateVersion = "26.11";
      virtualisation = {
        memorySize = 8192;
        cores = 4;
        diskSize = 4096;
      };
      environment.systemPackages = [
        pkgs.python3
        pkgs.curl
        pkgs.jq
      ];
      services.openssh.authorizedKeysFiles = [ "/run/test-key.pub" ];
      environment.etc."homelab/machine.json".text = builtins.toJSON {
        inherit (inheritSettings)
          admin
          domain
          members
          rooms
          serverOperators
          ;
        primaryLogin = "alex";
      };
      system.activationScripts.testCredentials.text = ''
          for member in sam trent; do
            dir=/var/lib/homelab/secrets/$member
            mkdir -p "$dir"
            chmod 700 "$dir"
            for name in api signing; do
              test -s "$dir/$name" || ${pkgs.openssl}/bin/openssl rand -hex 32 > "$dir/$name"
            done
            ${pkgs.python3}/bin/python3 - "$member" "$dir" <<'PY'
        import base64, hashlib, os, pathlib, secrets, sys
        os.umask(0o077)
        secret = secrets.token_hex(20)
        pathlib.Path("/run/test-" + sys.argv[1]).write_text(secret)
        salt = os.urandom(16)
        digest = hashlib.scrypt(secret.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
        (pathlib.Path(sys.argv[2]) / "owner").write_text("scrypt$16384$8$1$" + "$".join(
            base64.b64encode(x).decode() for x in (salt, digest)))
        PY
            echo '{"model":{"provider":"openrouter","default":"unconfigured"}}' > "$dir/provider"
          done
      '';
    };
  testScript = ''
    from datetime import timedelta
    server.start(allow_reboot=True)
    server.wait_for_unit("multi-user.target")
    server.wait_for_unit("sshd.service")
    server.wait_for_unit("caddy.service")
    server.succeed("sshd -T -f /etc/ssh/sshd_config | grep -ix 'passwordauthentication no'")
    server.succeed("sshd -T -f /etc/ssh/sshd_config | grep -ix 'permitrootlogin no'")
    server.succeed("su - trent -c 'sudo -n true'")
    server.succeed("ssh-keygen -q -N \"\" -t ed25519 -f /run/test-key")
    # Introduce the management link after boot. Test real packet filtering from a second namespace.
    server.succeed("ip netns add client; ip link add lan0 type veth peer name peer netns client")
    server.succeed("ip addr add 192.0.2.1/24 dev lan0; ip link set lan0 up")
    server.succeed("ip netns exec client ip addr add 192.0.2.2/24 dev peer; ip netns exec client ip link set peer up")
    ssh = "ip netns exec client ssh -oConnectTimeout=20 -oStrictHostKeyChecking=no -oBatchMode=yes -i /run/test-key "
    server.wait_until_succeeds(ssh + "trent@192.0.2.1 sudo -n true", timeout=timedelta(minutes=2))
    server.fail(ssh + "root@192.0.2.1 true")
    server.fail("ip netns exec client curl -fsS --max-time 3 http://192.0.2.1:19001/health")
    server.wait_until_succeeds("ip netns exec client curl --resolve alex.hermes.home.arpa:443:192.0.2.1 --cacert /var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt -fsS https://alex.hermes.home.arpa/api/status", timeout=timedelta(minutes=15))
    server.succeed("ip addr add 198.51.100.1/24 dev lan0; ip netns exec client ip addr add 198.51.100.2/24 dev peer")
    server.fail(ssh + "trent@198.51.100.1 true")
    for n in [5, 6]:
        server.succeed(f"ip addr add 10.10.{n}.1/24 dev lan0; ip netns exec client ip addr add 10.10.{n}.2/24 dev peer")
        server.succeed(f"ip netns exec client curl --resolve alex.hermes.home.arpa:443:10.10.{n}.1 --cacert /var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt -fsS https://alex.hermes.home.arpa/api/status")
    server.fail(ssh.replace("Timeout=20", "Timeout=3") + "trent@10.10.5.1 true")
    server.succeed(ssh + "trent@10.10.6.1 true")
    server.fail("ip netns exec client curl --max-time 3 -ksS https://198.51.100.1/")
    server.wait_for_open_port(18001, addr="127.0.0.1")
    server.wait_for_open_port(18002, addr="127.0.0.1")
    server.succeed("python3 ${../scripts/probe.py}")
    server.succeed("grep -Fq 127.0.0.1:11434/v1 /var/lib/hermes-sam/.hermes/config.yaml && grep -Eq 'context_length[^0-9]+65536' /var/lib/hermes-sam/.hermes/config.yaml")
    server.succeed("grep -Fq '\"skills\"' /var/lib/hermes-sam/.hermes/config.yaml && grep -Fq '\"connections\"' /var/lib/hermes-trent/.hermes/config.yaml")
    server.fail("grep -Fq '\"platform_toolsets\": {\"cli\": [\"memory\", \"household\", \"skills\"' /var/lib/hermes-sam/.hermes/config.yaml")
    server.succeed("runuser -u hermes-trent -- python3 ${./workspace_vm.py} personal")
    server.fail("systemctl is-active hermes-ops.service")
    server.succeed("test ! -e /run/hermes-ops/submit")
    server.fail("getent group hermes-ops")
    server.fail("runuser -u hermes-trent -- sudo -n true")
    server.succeed("runuser -u hermes-sam -- python3 ${./workspace_vm.py} room")
    server.succeed("nsenter --mount=/proc/$(systemctl show -p MainPID --value hermes-sam)/ns/mnt -- bash -ec 'test ! -e /shared/family-documents; test ! -e /shared/projects; for f in recipes manuals home-automation; do grep test /shared/$f/probe; if touch /shared/$f/write; then exit 1; fi; done'")
    server.succeed("runuser -u hermes-sam -- python3 ${./household_vm.py} propose")
    server.succeed("runuser -u hermes-trent -- python3 ${./household_vm.py} check")
    server.succeed("runuser -u hermes-sam -- python3 ${./household_vm.py} approve")
    server.fail("systemctl is-active hermes-enroll")
    server.succeed("systemctl start hermes-enroll")
    server.wait_until_succeeds("test -S /run/hermes-enroll/prompt.sock")
    server.succeed("python3 ${./review_vm.py}")
    server.fail("runuser -u hermes-sam -- python3 ${./enroll_vm.py}")
    server.succeed("runuser -u hermes-trent -- python3 ${./enroll_vm.py}")
    server.wait_until_succeeds("test ! -S /run/hermes-enroll/prompt.sock")
    server.succeed("test $(stat -c %u:%a /var/lib/homelab/family-ha/access) = 0:600")
    server.fail("runuser -u hermes-trent -- test -r /var/lib/homelab/family-ha/access")
    server.succeed("mkdir -p /etc/homelab; echo '{\"lights\":{},\"batteries\":[]}' > /etc/homelab/family-ha-devices.json")
    server.wait_for_unit("family-ha.socket")
    server.succeed("runuser -u hermes-trent -- python3 ${./devices_vm.py} allowed")
    server.succeed("runuser -u hermes-sam -- python3 ${./devices_vm.py} denied")
    server.fail("runuser -u hermes-sam -- cat /var/lib/household/requests.sqlite")
    server.fail("runuser -u hermes-sam -- cat /var/lib/hermes-trent/.hermes/config.yaml")
    server.fail("runuser -u hermes-sam -- curl --max-time 3 http://127.0.0.1:18001/v1/models")
    server.succeed("runuser -u hermes-sam -- touch /var/lib/hermes-sam/workspace/saved")
    server.succeed("systemctl kill --signal=KILL hermes-sam")
    server.wait_until_succeeds("test $(systemctl show -p NRestarts --value hermes-sam) -gt 0")
    server.wait_for_open_port(18002, addr="127.0.0.1")
    server.reboot()
    server.wait_for_unit("multi-user.target")
    server.wait_for_open_port(18002, addr="127.0.0.1")
    server.succeed("test -f /var/lib/hermes-sam/workspace/saved")
    server.succeed("runuser -u hermes-trent -- python3 ${./household_vm.py} check")
  '';
}
