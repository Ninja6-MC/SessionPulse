# Gameplay compatibility checks

The CI boot matrix preserves the Paper/Folia 1.20.4 startup checks and the
Paper/Folia/Spigot 1.21.11 gameplay checks. Every claimed 26.x platform and version
also runs a gameplay check on Java 25: Paper, Folia and Spigot 26.1.2, Paper and
Spigot 26.2, Paper, Folia and Spigot 26.3, and Paper and Spigot 26.4. Paper 26.4
runs on pinned ALPHA build 70 because Paper has published no STABLE 26.4 build yet;
Paper and Spigot 26.4.1 run the same check ahead of the 26.4.1 claim, Paper on
pinned ALPHA build 81 for the same reason. Folia 26.4 and 26.4.1 are added once a
STABLE Folia build exists, and claimed once their gameplay check passes.
Folia 26.2 has only BETA builds, is not claimed and is not covered. Weekly latest-server discovery remains a startup check only.

Each gameplay run checks received milestone chat, action bar, title, subtitle
and sound; a formatted enforcement kick; immediate cooldown refusal; admission
after expiry; no repeated milestone after rejoin; and persisted cooldown data.
Missing delivery, raw MiniMessage tags, linkage failures and scheduler exceptions
fail the run. AFK is disabled in this fixture so idle protocol clients accumulate
real counted time. AFK behavior, player commands, reload and full server-restart
persistence still require the community-server validation checklist; unit tests
cover their logic but do not replace that gameplay evidence.

## Reproduce on disposable Linux servers

Build the plugin and the appropriate test-only client with Java 21 available:

```sh
./gradlew shadowJar botClientJar botClient261Jar botClient262Jar botClient263Jar botClient264Jar botClient26Jar --no-daemon
```

Each 26.x version has its own client: `SessionPulseProbeBot261.jar` for 26.1.2,
`SessionPulseProbeBot262.jar` for 26.2, `SessionPulseProbeBot263.jar` for 26.3,
`SessionPulseProbeBot264.jar` for 26.4 and `SessionPulseProbeBot26.jar` for 26.4.1,
which uses protocol 779 rather than 26.4's 778. `SessionPulseProbeBot26.jar` is always
the newest client. MCProtocolLib has no 26.4 or 26.4.1 release yet, so those two
clients are each built from one pinned unique `26.4-SNAPSHOT` or `26.4.1-SNAPSHOT`
build from opencollab's snapshot repository, never the moving snapshot itself.

Run a 26.3 server and client on Java 25:

```sh
BOT_JAR=build/test-fixtures/SessionPulseProbeBot263.jar SERVER_BUILD=273 \
  .github/scripts/smoke-test.sh paper 26.3 build/libs/SessionPulse-0.1.0-SNAPSHOT.jar
```

For Spigot, the pinned input files in `scripts/server-inputs/` record official
revision 4598 (1.21.11), 4632 (26.1.2), 4648 (26.2), 4663 (26.3), 4678 (26.4) or 4680
(26.4.1), all four source refs, and BuildTools build 203 with its SHA-256. BuildTools comes from the fixed
GitHub release asset `https://github.com/SpigotMC/BuildTools/releases/download/build/b203/BuildTools.jar`
(never `latest`); its pinned SHA-256 matches the digest GitHub publishes for that asset.
Verify the numeric revision metadata and BuildTools JAR with `scripts/spigot-input.py`
(`--field buildtools_url` prints the asset URL), build with `--rev <revision>`, and pass the verified
input record as `SPIGOT_INPUT` plus the compiled JAR as `SPIGOT_JAR`. For older gameplay legs use
`SessionPulseProbeBot.jar` and version `1.21.11`. The script validates the fixture's
manifest protocol version before downloading anything. Every client stays outside
the plugin JAR and uses its own protocol-library classpath.

## Evidence and release promotion

A passing run writes `run-<platform>/evidence.json`, retained with server and bot
logs. It records Minecraft version, resolved build/channel, actual Java runtime,
server SHA-256, fixture SHA-256 and tested plugin SHA-256. Paper and Folia 26.x
builds are pinned, to STABLE builds except Paper 26.4 and 26.4.1, whose ALPHA channel
the evidence records. Spigot builds use numeric revisions verified against committed source
metadata and a pinned BuildTools binary digest; the BuildTools build and the input
digest key CI's cache.
All source refs are retained in `spigot-input.json` and the gameplay evidence,
alongside the compiled server digest. A metadata or tool change requires an
explicit input-file update and new gameplay evidence.

Release smoke jobs download and verify the retained candidate before testing.
Promotion requires fifteen distinct passing gameplay receipts: Paper, Folia and
Spigot 1.21.11 and 26.1.2, Paper and Spigot 26.2, Paper, Folia and Spigot 26.3, and
Paper and Spigot 26.4 and 26.4.1.
Every receipt binds server evidence to the candidate identity and digest. Missing,
duplicate, boot-only, mislabeled or wrong-runtime evidence fails closed. Publishing
continues to promote those tested bytes. A successful CI run alone does not close the community validation gap.
