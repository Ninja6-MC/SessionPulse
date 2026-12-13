# Upgrade fixtures

The files a server running a 0.x release has in `plugins/SessionPulse/`, loaded by
`UpgradeFromPreReleaseTest` to prove that the first start of this build keeps every
setting and every stored value.

| Directory | Tag | Commit |
| --- | --- | --- |
| `v0.1.0-rc.1/` | `v0.1.0-rc.1`, the last 0.1.0 release | `ee50bfc3cf61abc23ac408cc4697c6e68473ec6e` |
| `v0.2.0-beta.2/` | `v0.2.0-beta.2` | `5b401b9a12cd70ab97574223731fc4c0fdd2a891` |

No other fixture is needed. `src/main/java/com/ninja6/sessionpulse/storage/` is identical
at every release tag - `v0.1.0-alpha.1`, `v0.1.0-beta.1`, `v0.1.0-rc.1`,
`v0.2.0-beta.1`, `v0.2.0-beta.2` - so they all write the same `data.yml`.
`src/main/resources/config.yml` is byte-identical from `v0.1.0-alpha.1` to
`v0.2.0-beta.1`, and `v0.2.0-beta.2` changes only comments. Check again with
`git diff --stat <tag> <tag> -- <path>` before adding a later 0.x tag.

## `config.yml`

The tag's shipped file, byte for byte:

```bash
git show <tag>:src/main/resources/config.yml > <tag>/config.yml
```

## `config-custom.yml`

The same file as an operator would edit it, with every value changed in place and the
comments left alone:

| Key | Shipped | Custom |
| --- | --- | --- |
| `tracking.window-reset-hours` | `8` | `12` |
| `tracking.afk.mode` | `AUTO` | `BUILT_IN` |
| `tracking.afk.idle-seconds` | `300` | `600` |
| `tracking.flush-interval-minutes` | `5` | `15` |
| `reminders.prefix` | `<gray>[<aqua>SessionPulse</aqua>]</gray> ` | `<gold>[Breaks]</gold> ` |
| first milestone `minute` | `60` | `45` |
| first milestone `action-bar` | `<aqua>1 hour</aqua>` | `<aqua>45 minutes</aqua>` |
| first milestone `sound` | `BLOCK_NOTE_BLOCK_CHIME` | `ENTITY_EXPERIENCE_ORB_PICKUP` |
| third milestone | none | `minute: 200`, `message: "<red>Over three hours.</red>"`, `sound: BLOCK_BELL_USE` |
| `reminders.overtime.enabled` | `false` | `true` |
| `reminders.overtime.after-minutes` | `180` | `200` |
| `reminders.overtime.every-minutes` | `30` | `20` |
| `reminders.overtime.message` | shipped | `<gold>Still here after <white><minutes></white> minutes.</gold>` |
| `enforcement.enabled` | `false` | `true` |
| `enforcement.at-minutes` | `240` | `300` |
| `enforcement.kick-message` | shipped | `<red>Session over, <player>. Back in <cooldown> minutes.</red>` |
| `enforcement.cooldown-minutes` | `30` | `45` |

The diff against `config.yml` in the same directory is exactly these lines.

## `data.yml`

Written by the tag's own `YamlDataStorage`, not by hand. To regenerate, check the tag out
into a scratch worktree, add the test below as
`src/test/java/com/ninja6/sessionpulse/storage/UpgradeFixtureGenerator.java` there, and
run it:

```bash
git worktree add --detach /tmp/sessionpulse-<tag> <tag>
cd /tmp/sessionpulse-<tag>
FIXTURE_OUT=/tmp/<tag>-data.yml \
    ./gradlew test --tests com.ninja6.sessionpulse.storage.UpgradeFixtureGenerator
```

Copy the output to `<tag>/data.yml`, then remove the worktree. The generator is never
committed to the tag's tree. Both tags produce byte-identical output.

```java
package com.ninja6.sessionpulse.storage;

import com.ninja6.sessionpulse.config.PluginConfig;
import com.ninja6.sessionpulse.platform.RecordingScheduler;
import com.ninja6.sessionpulse.session.SessionSnapshot;
import org.bukkit.configuration.file.YamlConfiguration;
import org.junit.jupiter.api.Test;

import java.io.StringReader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.UUID;
import java.util.logging.Logger;

class UpgradeFixtureGenerator {

    @Test
    void generate() throws Exception {
        Path out = Path.of(System.getenv("FIXTURE_OUT"));
        Files.deleteIfExists(out);
        PluginConfig config = new PluginConfig(
                YamlConfiguration.loadConfiguration(new StringReader("")));
        YamlDataStorage store = new YamlDataStorage(out, new RecordingScheduler(),
                () -> config, Logger.getLogger("fixture"));
        store.loadFromDisk();

        UUID steve = UUID.fromString("8667ba71-b85a-4004-af54-457a9734eed7");
        UUID alex = UUID.fromString("ec561538-f3fd-461d-aff5-086b22154bce");
        UUID notch = UUID.fromString("069a79f4-44e9-4726-a5be-fca90e38aaf5");
        UUID jeb = UUID.fromString("853c80ef-3c37-49fd-aa49-938b674adae6");
        UUID dinnerbone = UUID.fromString("61699b2e-d327-4a01-9f1e-0ea8c3f06bc6");

        // Counted state, then a cooldown on top: a kick by enforcement.
        store.save(steve, new SessionSnapshot("Steve", 7_384_215L, 1_765_000_000_000L,
                14_400L, 1_765_014_400_000L));
        store.setCooldown(steve, "Steve", 4_102_444_800_000L);

        // Saved twice: a heartbeat, then the quit.
        store.save(alex, new SessionSnapshot("Alex", 1_000L, 1_765_100_000_000L,
                1_000L, 1_765_101_000_000L));
        store.save(alex, new SessionSnapshot("Alex", 1_802L, 1_765_100_000_000L,
                1_802L, 1_765_101_802_123L));

        // A cooldown that has already run out, and an empty counted window.
        store.save(notch, new SessionSnapshot("Notch", 360_000L, 1_764_000_000_000L,
                0L, 1_764_990_000_000L));
        store.setCooldown(notch, "Notch", 1_764_991_800_000L);

        // The cooldown written first, then the counted state.
        store.setCooldown(jeb, "jeb_", 4_102_444_800_000L);
        store.save(jeb, new SessionSnapshot("jeb_", 86_399L, 1_765_200_000_000L,
                3_599L, 1_765_203_599_999L));

        // A cooldown and nothing else.
        store.setCooldown(dinnerbone, "Dinnerbone", 4_102_448_400_000L);

        store.shutdown();
    }
}
```
