# Providers

Choose where MainBus runs: a Linux workstation, Hetzner Cloud or AWS. The
platform is the same on each. Only provisioning, load balancing, the VPN
address and object storage differ ([Architecture](architecture.md#layers)).

The provider's section in `environment.yml` (`libvirt`, `hcloud` or `aws`)
decides which steps `mainbus` runs.

## Comparison

| Aspect | Local (libvirt) | Hetzner Cloud | AWS |
|---|---|---|---|
| **Use** | Local environment on a workstation | Rented cloud servers in the customer's account | Public cloud in the customer's account |
| **Release testing** | Full cycle on real infrastructure | Installation, drills and restore on real infrastructure | Provisioning against an AWS emulator |
| **Compute** | 3 QEMU/KVM VMs on Leap Micro 6.2 | 3 Cloud Servers (CPX42 or CPX52) with Volumes | 3 EC2 Nitro instances (c6a.2xlarge) with gp3 EBS |
| **API and ingress** | kube-vip virtual address and LoadBalancer pool | Hetzner Load Balancer (PROXY protocol) | Network Load Balancer (PROXY protocol v2, security group on 6443) |
| **VPN address** | kube-vip LoadBalancer IP (`51820/udp`) | Floating IP, moved by keepalived (`51821/udp`) | Elastic IP on a floating private address, moved by keepalived (`51821/udp`) |
| **Longhorn replicas** | 2 | 2 | 1 (EBS replicates inside the zone) |
| **Backup and logs buckets** | Garage VM on the workstation | Hetzner Object Storage in 2 projects, Object Lock on `pre` and `prod` | S3 in another EU region, Object Lock on `pre` and `prod` |
| **Pod traffic encryption** | Off by default | Required (`encrypt_pod_traffic: true`) | In transit by the hardware, on Nitro families that offer it |
| **Hardware keys (YubiKey)** | Not required | Required for API tokens | Required for IAM access keys |
| **Reference** | [Local environment](local-environment.md) | [Hetzner Cloud](hcloud.md) | [AWS](aws.md) |

Not every command exists on every provider: see
[Environments](environments.md#the-commands-by-provider).

## Quick start by provider

The tabs show the order of the commands on each provider. Follow the linked
page for the details of each step.

<div class="mb-tabs">
<input type="radio" name="provider-tab" id="tab-libvirt" checked>
<label for="tab-libvirt">Local (libvirt)</label>
<div class="mb-tab-panel">

Three RKE2 VMs plus a separate Garage backup store VM on your Linux
workstation (QEMU/KVM).

**Prerequisites:** libvirt, QEMU/KVM, dnsmasq, nftables, Docker with
buildx, `uv` ([A new workstation](new-workstation.md)).

```sh
bin/mainbus deps
bin/mainbus repo add ../mainbus-env-local
mainbus secrets-init -e local
# add both Flux deploy keys, set mail-relay-upstream with mainbus secret-set, commit and push
mainbus up -e local
mainbus trust-ca -e local
mainbus vpn-import -e local && mainbus vpn-up -e local
mainbus smoke -e local
```

To pause it without deleting disks, use `mainbus stop -e local` and
`mainbus start -e local`. Full reference:
[Local environment](local-environment.md).

</div>

<input type="radio" name="provider-tab" id="tab-hcloud">
<label for="tab-hcloud">Hetzner Cloud</label>
<div class="mb-tab-panel">

Three Hetzner Cloud servers across a private Network, Load Balancer,
Floating IP for WireGuard, and two Hetzner projects (cluster and backups).

**Prerequisites:** two YubiKeys with `age-plugin-yubikey`, two Hetzner
projects, and the backup bucket created by hand in the backup project.

```sh
mainbus hcloud-operator-recipients -e <env>
mainbus hcloud-token-set -e <env> --project cluster
mainbus hcloud-token-set -e <env> --project cluster --kind failover
mainbus reserve -e <env>        # writes provider.yml; set vpn.endpoint and commit
mainbus node-image -e <env>     # builds the Leap Micro snapshot
mainbus secrets-init -e <env>   # plus typed secrets: mail, backup-store, logs-store
# commit and push the environment repository
mainbus up -e <env>
mainbus smoke -e <env>
```

`mainbus stop` and `mainbus start` are not available, because Hetzner bills
stopped servers. `mainbus down -e <env>` deletes the servers with their data
and keeps the addresses. Full reference: [Hetzner Cloud](hcloud.md).

</div>

<input type="radio" name="provider-tab" id="tab-aws">
<label for="tab-aws">AWS</label>
<div class="mb-tab-panel">

Three EC2 instances in one EU Availability Zone behind a Network Load
Balancer, with S3 buckets in a second EU region and one IAM user per task.

**Prerequisites:** dedicated AWS account with root MFA, two YubiKeys with
`age-plugin-yubikey`, `mkfs.ext4` (`e2fsprogs` 1.43+).

```sh
mainbus aws-bootstrap -e <env>          # renders bootstrap IAM stack; deploy by hand
mainbus aws-operator-recipients -e <env>
mainbus aws-key-set -e <env> --kind cluster_write
mainbus aws-key-set -e <env> --kind backup_write
mainbus aws-key-set -e <env> --kind cluster_read
mainbus aws-key-set -e <env> --kind cluster_failover
mainbus aws-smoke -e <env>              # checks the IAM policies with DryRun
mainbus reserve -e <env>                # CloudFormation stack + provider.yml
mainbus node-image -e <env>             # uploads Leap Micro AMI via EBS direct APIs
mainbus secrets-init -e <env>           # plus typed secrets: mail, backup-store, logs-store
# commit and push the environment repository
mainbus up -e <env>
```

Full reference and the checklist for a new account: [AWS](aws.md).

</div>
</div>
