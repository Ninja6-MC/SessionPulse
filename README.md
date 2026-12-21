# SessionPulse

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/icon-transparent-dark.svg">
    <img src="docs/assets/icon-transparent-light.svg" width="160" height="160" alt="">
  </picture>
</p>

<p align="center">
  <b>Gentle session health reminders, playtime tracking, and optional session limits for PaperMC, Spigot &amp; Folia.</b>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-GPLv3-blue.svg" alt="License: GPL v3" /></a>
</p>

Part of the [Ninja6-MC](https://github.com/Ninja6-MC) plugin suite.

**[Download](https://github.com/Ninja6-MC/SessionPulse/releases)** ·
[Modrinth](https://modrinth.com/plugin/sessionpulse) ·
[Hangar](https://hangar.papermc.io/Ninja6-MC/SessionPulse)

---

## Status

**Stable from 1.0.0.** SessionPulse follows [Semantic Versioning](https://semver.org/).
From 1.0.0, a release without a suffix is a stable release, and what the next section
lists as the public surface changes only as it says. Versions before 1.0.0 are
pre-releases and carry no such promise: their configuration keys and behaviour may change
between versions, so read the changelog before upgrading from one.

### What a release may change

The public surface is what a server owner or a player touches:

- the keys in `config.yml`, their meaning, range and defaults, and the fallbacks the
  [Configuration Reference](docs/CONFIG.md) documents, such as `reminders.prefix` for
  `messages.prefix`;
- the layout recorded by `config-version` in `config.yml` and by `schema-version` in
  `data.yml`: a number may rise, but a file from an earlier 1.x release keeps loading;
- the `/spulse` command, its subcommands and the `/sessionpulse` alias;
- the permission nodes `sessionpulse.use`, `sessionpulse.admin` and `sessionpulse.exempt`,
  what each grants, and its default and children;
- the message placeholders `<player>`, `<hours>`, `<minutes>` and `<cooldown>`;
- the Minecraft versions, server platforms and Java runtimes under Requirements below.

Log lines, the comments in the default `config.yml`, the wording of the built-in messages
and the plugin's internal classes are not part of it, and may change in any release.

| Release | May change |
| --- | --- |
| Patch (1.0.x) | Bug fixes, security fixes and documentation. Behaviour that contradicted the documentation is corrected to match it. A patch release adds nothing to the surface above, except support for a newer Minecraft version under the support policy below. |
| Minor (1.x.0) | Everything a patch may, plus additions: new configuration keys, commands, permission nodes and placeholders, and newer Minecraft versions. A minor release may raise `config-version` or `schema-version` when it adds or moves a key, as long as a `config.yml` and `data.yml` that worked on an earlier 1.x release keep loading and behaving the same without edits. A key or fallback that will be removed in 2.0.0 is announced in the changelog, and the plugin logs a warning where it can detect that it is still in use. |
| Major (2.0.0) | Removals and incompatible changes: removing or renaming configuration keys and fallbacks (the `reminders.prefix` fallback is removed in 2.0.0), changing how a key is read, incompatible changes to the file layouts, removing commands, permission nodes or placeholders, and dropping a Minecraft version or Java 21. Each is announced in the changelog and the README one minor release ahead. |

The support matrix and the support policy for 1.x are under Requirements below.

### Pre-releases

A version with an `-alpha.N`, `-beta.N` or `-rc.N` suffix is a pre-release, published
ahead of the stable version it precedes. The stable version is tagged on the commit of its last release
candidate and built again from its own tag, so the two JARs are not byte-identical. Pre-releases are never GitHub's *Latest*
release, and a later pre-release never takes the store pages from an earlier stable
version.

| Suffix | GitHub | Modrinth | Hangar |
| --- | --- | --- | --- |
| `-alpha.N` | Pre-release | Alpha | Alpha channel, hidden by default |
| `-beta.N` and `-rc.N` | Pre-release | Beta | Beta channel |
| None (stable) | Release, marked *Latest* when it is the highest stable version | Release | Release channel |

---

## What it does

SessionPulse watches how long each player has been online and sends configurable,
non-intrusive health reminders — hydration, posture, eye breaks — at milestones
you define. It never kicks anyone by default; enforcement is an optional layer for
servers that want structured rest breaks (families, schools, wellness communities).

### Features

- **Configurable milestones** — any number of one-time alerts keyed by minutes played.
- **Recurring overtime** — optional repeating reminders after a threshold (marathon safety net).
- **Optional enforcement** — graceful disconnect + rejoin cooldown, disabled by default.
- **No reset by rejoining** — playtime accumulates across sessions and resets only after
  a configurable time offline.
- **AFK-aware** — pauses the session clock when idle (EssentialsX hook or built-in detection).
- **Multi-platform** — Paper, Spigot and Folia, via FoliaLib + Adventure.
- **Rich formatting** — MiniMessage on all platforms, action bar, sound, optional title.
- **Folia-ready** — region-safe schedulers throughout.

---

## Requirements

The same plugin JAR runs on the following server versions:

| Server | Minecraft versions | Server Java runtime |
| --- | --- | --- |
| Paper | 1.20.4 to 1.21.11; 26.1.2, 26.2, 26.3, 26.4 and 26.4.1 | Java 21 for 1.x; Java 25 for 26.x |
| Spigot | 1.20.4 to 1.21.11; 26.1.2, 26.2, 26.3, 26.4 and 26.4.1 | Java 21 for 1.x; Java 25 for 26.x |
| Folia | 1.20.4 to 1.21.11; 26.1.2 and 26.3 | Java 21 for 1.x; Java 25 for 26.x |

The plugin remains compiled for Java 21; upgrading an older supported server does not
require Java 25. Minecraft 26.1 and 26.1.1 are not claimed, only 26.1.2. Folia 26.2 is
not claimed: Folia has published only BETA builds for it, and it is added only once a
STABLE build exists. Folia 26.4 and 26.4.1 are not claimed yet: Folia has not
published a 26.4 or 26.4.1 build, and they are added in a later patch release only once a STABLE build exists and its
gameplay check passes.

Modrinth lists Paper and Spigot only, because its version filters cannot represent
Folia's separate Minecraft range. Folia users can download the same JAR from GitHub
Releases, Modrinth or Hangar for the Folia versions above.

All three platforms have CI checks, with a gameplay check on every claimed 26.x version
for each platform and on Paper, Spigot and Folia 1.21.11. Purpur is a Paper fork and is
expected to work, but it is not tested.

- **EssentialsX** is optional. Where it is installed, SessionPulse can use its AFK state;
  where it is not, a built-in idle timer is used instead.

EssentialsX 2.22.0 logs an unsupported-server-version warning on Minecraft 26.3.
SessionPulse's AFK integration tests do not establish support for other EssentialsX
features on that version. Check EssentialsX's own compatibility guidance before
upgrading a server that depends on it.

### Support policy for 1.x

- Every 1.x release supports Minecraft 1.20.4 to 1.21.11 on Java 21, alongside the 26.x
  versions above.
- New Minecraft versions are added in 1.x releases once they pass the same gameplay
  checks.
- Dropping a Minecraft version, or Java 21, is a breaking change and happens only in
  2.0.0. It is announced in the changelog and the README one minor release ahead.

---

## Install

1. Download the jar from
   [GitHub Releases](https://github.com/Ninja6-MC/SessionPulse/releases). Pre-releases
   are listed there too, marked *Pre-release*; the one marked *Latest* is the highest stable
   version. The same builds are published to Modrinth and Hangar.
2. Drop it into your server's `plugins/` directory and start the server.
3. `plugins/SessionPulse/config.yml` is generated on that first start, with every setting
   at its default — enforcement off, two health milestones, overtime off.
4. Edit it and run `/spulse reload`; nothing in it needs a restart.

To build from source instead:

```bash
./gradlew build
```

The shaded jar is written to `build/libs/`.

---

## Commands

The command is `/spulse`, with the alias `/sessionpulse`.

| Command | Permission | What it does |
| --- | --- | --- |
| `/spulse time` | `sessionpulse.use` | Your own counted playtime and lifetime playtime. |
| `/spulse time <player>` | `sessionpulse.admin` | Another player's playtime, online or offline. |
| `/spulse top` | `sessionpulse.use` | The ten longest lifetime playtimes. |
| `/spulse reset <player>` | `sessionpulse.admin` | Clears a player's counted playtime and any rejoin cooldown. |
| `/spulse reload` | `sessionpulse.admin` | Re-reads `config.yml`, without a restart. |

---

## Permissions

| Node | Default | Grants |
| --- | --- | --- |
| `sessionpulse.use` | everyone | `/spulse time` for yourself, and `/spulse top`. |
| `sessionpulse.admin` | operators | `/spulse time <player>`, `reset` and `reload`. Includes `sessionpulse.use`. |
| `sessionpulse.exempt` | nobody | No reminders and no enforcement. Playtime is still counted. |

---

## Documentation

- [Configuration Reference](docs/CONFIG.md) — every key in `config.yml`, its range and
  default, and what happens to a value that cannot be used.
- [Admin Guide](docs/ADMIN_GUIDE.md) — commands, permissions, the counted window, AFK
  detection, enabling enforcement safely, stored data and troubleshooting.
- [Changelog](CHANGELOG.md) — what changed in each version.

---

## Support

- **Questions and setup help:** [Discord](https://discord.gg/KEHaeHC8FB).
- **Bugs and feature requests:**
  [GitHub Issues](https://github.com/Ninja6-MC/SessionPulse/issues). Include the plugin
  version, the server software and version, and the steps that produced the problem.
- **Security vulnerabilities:** report them privately, as described in the
  [security policy](https://github.com/Ninja6-MC/.github/blob/main/SECURITY.md), never
  in a public issue.

---

## License

[GNU General Public License v3.0](LICENSE).

---

<p align="center">
  <a href="https://github.com/Ninja6-MC"><img src="assets/ninja6-primary-256.png" width="48" height="48" alt=""></a>
</p>

<p align="center">
  <sub>A <a href="https://github.com/Ninja6-MC">Ninja6</a> project.</sub>
</p>
