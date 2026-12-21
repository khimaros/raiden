## install

### linux (reap)

```sh
reap install github.com/khimaros/raiden
```

### debian livecd

```sh
wget -qO- https://raw.githubusercontent.com/khimaros/raiden/master/install.sh | sh
```

### manual

download the archive for your architecture from the assets below, verify checksums, and extract:

```sh
sha256sum -c SHA256SUMS --ignore-missing
tar -xzf raiden-<version>-<target>.tar.gz
```

## quick start

```sh
raiden --version
raiden init                      # discover disks and write raiden.toml
raiden install --dry-run         # preview the provisioning plan without touching disks
raiden doctor                    # check installed array, boot mirrors, and initrd health
```
