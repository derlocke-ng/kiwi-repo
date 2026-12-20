# Kiwi Repo

A signed Flatpak repository for Linux, maintained by [derlocke-ng](https://github.com/derlocke-ng). The first app is [AppShelf](https://github.com/derlocke-ng/appshelf), a manager for AppImages. The stable channel currently supports x86-64.

[Open the installation page](https://derlocke-ng.github.io/kiwi-repo/) · [Add Kiwi Repo](https://derlocke-ng.github.io/kiwi-repo/kiwi.flatpakrepo) · [Install AppShelf](https://derlocke-ng.github.io/kiwi-repo/appshelf.flatpakref)

## Install

Open the repository file in your software center and then open the AppShelf installer. To use a terminal instead, add the remote for your account.

```sh
flatpak remote-add --user --if-not-exists kiwi https://derlocke-ng.github.io/kiwi-repo/kiwi.flatpakrepo
```

If you need the GNOME 50 runtime, run `flatpak install flathub org.gnome.Platform//50`. The runtime works independently of your desktop version. AppShelf uses [host file and command access](https://github.com/derlocke-ng/appshelf#build-from-source) to manage and launch your AppImages.

**New installation**

```sh
flatpak install --user kiwi io.github.derlocke_ng.AppShelf
```

**Switch an existing user installation from a GitHub bundle**

Close AppShelf after any active downloads finish. Add the remote as above, then switch sources. The application ID stays the same, so AppShelf continues using your existing preferences and update sources.

```sh
flatpak install --user --reinstall kiwi io.github.derlocke_ng.AppShelf
flatpak info --user --show-origin io.github.derlocke_ng.AppShelf
```

The last command should print `kiwi`.

## Updates

Your desktop can apply these updates if automatic Flatpak updates are enabled. You can also check manually.

```sh
flatpak update --user io.github.derlocke_ng.AppShelf
```

On a systemd desktop without automatic updates, the optional user timer checks once an hour while you are logged in. It skips AppShelf if the installed copy comes from a different remote. These commands run from a checkout of this repository after you review the two unit files.

```sh
install -Dm644 kiwi-update.service kiwi-update.timer -t ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now kiwi-update.timer
```

To stop the timer, run `systemctl --user disable --now kiwi-update.timer`. It only updates AppShelf itself. AppImage updates remain under your control inside AppShelf.

## Signing and publishing

The [OpenPGP public key](https://derlocke-ng.github.io/kiwi-repo/kiwi.gpg) has fingerprint `D10A8FCFB02CF1E398875EEF9EB5F0257DF9A799`. The installation files include the public key for Flatpak to verify repository metadata and application commits.

The publisher runs on the maintainer’s computer. Each hour it checks the latest stable AppShelf release on GitHub. It verifies both asset digests and the supplied checksum, then checks the Flatpak ID, branch, runtime, permissions and embedded version. A change to the expected permissions, a downgrade or a replaced release stops publication for review. The publisher trusts the AppShelf GitHub release account as the source of the binaries.

The signing key stays out of Git and GitHub Actions. Only generated static files go to the [gh-pages branch](https://github.com/derlocke-ng/kiwi-repo/tree/gh-pages). New releases appear after the publishing computer is online and the Pages deployment finishes.

Maintainers can run `python3 -B test_publish.py` offline. The publishing service uses an installed copy of `publish.py` and `site/index.html` under `~/.local/libexec/kiwi-repo/`. Its private configuration in `~/.config/kiwi-repo/publisher.conf` sets `KIWI_KEY_HOME` to the dedicated GnuPG directory. It requires Python 3.11 or later, Flatpak, OSTree, Git, GnuPG and an authenticated GitHub CLI. Run `systemctl --user start kiwi-publish.service` for an immediate check.

## Credits

[AppShelf](https://github.com/derlocke-ng/appshelf) builds on [Gear Lever](https://github.com/mijorus/gearlever) by Lorenzo Paderi and its contributors. AppShelf and its icon are licensed under GPL-3.0-or-later. Each release links to the corresponding [source and license](https://github.com/derlocke-ng/appshelf/releases).
