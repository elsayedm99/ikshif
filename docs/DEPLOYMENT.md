# Deploying Ikshif

A practical guide for setting up one box in one clinic. Hardware guidance is a starting point; measure on your own hardware with `ikshif check` and `ikshif eval`.

## Hardware

- A mini-PC or refurbished laptop with **8 GB RAM** for the default model (4 GB for `small`, 16 GB for `quality`), an SSD, and a 64-bit x86 or ARM processor.
- A laptop's built-in battery rides through short power cuts. With a solar system, connect the box to the same battery bank as the lights, and keep the vaccine fridge as the first priority.
- A basic Wi-Fi router dedicated to clinic staff, with a strong password. The box does not need internet.

## Install (Ubuntu or Debian)

```bash
sudo useradd --system --no-create-home --home-dir /opt/ikshif ikshif
sudo mkdir /opt/ikshif && sudo chown ikshif /opt/ikshif
sudo -u ikshif git clone https://github.com/elsayedm99/ikshif.git /opt/ikshif
cd /opt/ikshif
sudo -u ikshif python3 -m venv .venv && sudo -u ikshif .venv/bin/pip install .
sudo -u ikshif ./scripts/get-model.sh            # needs internet once

sudo mkdir -p /etc/ikshif /var/lib/ikshif
sudo cp ikshif.example.toml /etc/ikshif/ikshif.toml   # then edit: clinic name, PIN
sudo cp -r ikshif/knowledge/playbook /etc/ikshif/playbook # then rewrite for your clinic
sudo chown -R ikshif /var/lib/ikshif

sudo cp deploy/*.service /etc/systemd/system/
sudo systemctl enable --now ikshif-model ikshif
sudo -u ikshif IKSHIF_CONFIG=/etc/ikshif/ikshif.toml .venv/bin/ikshif check
```

## Hardening checklist

- [ ] Staff PIN set in `/etc/ikshif/ikshif.toml`
- [ ] Full-disk encryption enabled when the operating system is installed
- [ ] Router password changed from the default; guest network kept separate from staff
- [ ] Automatic operating-system updates applied during a monthly maintenance visit, not over clinic Wi-Fi
- [ ] Update public key installed at `/etc/ikshif/signing-key.pub.pem`; private key never on the box
- [ ] Printed playbook page with the support contact, next to the box
- [ ] Audit log retention agreed (for example 90 days) and a cron job to delete older files

## Updating

Bring the signed bundle on a USB stick:

```bash
ikshif bundle verify /media/usb/update.tar.gz --pubkey /etc/ikshif/signing-key.pub.pem
ikshif bundle apply  /media/usb/update.tar.gz --pubkey /etc/ikshif/signing-key.pub.pem --dest /var/lib/ikshif/updates
```

Run `ikshif eval` after any model update, before staff use it.
