package com.ninja6.sessionpulse.upgrade;

import com.ninja6.sessionpulse.config.AfkMode;
import com.ninja6.sessionpulse.config.EnforcementPolicy;
import com.ninja6.sessionpulse.config.Milestone;
import com.ninja6.sessionpulse.config.OvertimePolicy;
import com.ninja6.sessionpulse.config.PluginConfig;
import com.ninja6.sessionpulse.platform.RecordingScheduler;
import com.ninja6.sessionpulse.session.SessionSnapshot;
import com.ninja6.sessionpulse.storage.StoredPlayer;
import com.ninja6.sessionpulse.storage.YamlDataStorage;
import org.bukkit.Sound;
import org.bukkit.configuration.file.YamlConfiguration;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import java.io.IOException;
import java.io.InputStreamReader;
import java.io.Reader;
import java.io.StringReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.attribute.FileTime;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.function.Predicate;
import java.util.logging.Handler;
import java.util.logging.Level;
import java.util.logging.LogRecord;
import java.util.logging.Logger;
import java.util.stream.Stream;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * The first start of this build over a data folder written by 0.1.0 or 0.2.0.
 *
 * <p>The fixtures are in {@code src/test/resources/upgrade/<tag>/}, and the README there says
 * how each was produced: {@code config.yml} is the tag's shipped file byte for byte,
 * {@code config-custom.yml} is that file edited by an operator, and {@code data.yml} was
 * written by the tag's own storage code. Every pre-release tag shipped the same storage
 * code and the same config keys, so these two tags cover every format a 0.x server can
 * hold.
 *
 * <p>Each case copies a pair into a fresh data folder and starts up the way
 * {@code SessionPulsePlugin#onEnable} does: {@code saveDefaultConfig} leaves the existing
 * file alone, {@code getConfig} reads it with the shipped config.yml as its defaults, and
 * {@link YamlDataStorage} loads {@code data.yml} before anyone joins.
 */
class UpgradeFromPreReleaseTest {

    private static final Path FIXTURES = Path.of("src", "test", "resources", "upgrade");
    private static final Path SHIPPED = Path.of("src", "main", "resources", "config.yml");

    private static final String SHIPPED_PREFIX = "<gray>[<aqua>SessionPulse</aqua>]</gray> ";
    private static final String PREFIX_MOVED = "reminders.prefix is now messages.prefix. "
            + "Using the value under reminders.prefix; move it to messages.prefix in config.yml.";

    private static final UUID STEVE = UUID.fromString("8667ba71-b85a-4004-af54-457a9734eed7");
    private static final UUID ALEX = UUID.fromString("ec561538-f3fd-461d-aff5-086b22154bce");
    private static final UUID NOTCH = UUID.fromString("069a79f4-44e9-4726-a5be-fca90e38aaf5");
    private static final UUID JEB = UUID.fromString("853c80ef-3c37-49fd-aa49-938b674adae6");
    private static final UUID DINNERBONE =
            UUID.fromString("61699b2e-d327-4a01-9f1e-0ea8c3f06bc6");

    /** Every record the generator wrote, exactly. */
    private static final Map<UUID, StoredPlayer> WRITTEN = Map.of(
            STEVE, new StoredPlayer("Steve", 7_384_215L, 1_765_000_000_000L, 14_400L,
                    1_765_014_400_000L, 4_102_444_800_000L),
            ALEX, new StoredPlayer("Alex", 1_802L, 1_765_100_000_000L, 1_802L,
                    1_765_101_802_123L, 0L),
            NOTCH, new StoredPlayer("Notch", 360_000L, 1_764_000_000_000L, 0L,
                    1_764_990_000_000L, 1_764_991_800_000L),
            JEB, new StoredPlayer("jeb_", 86_399L, 1_765_200_000_000L, 3_599L,
                    1_765_203_599_999L, 4_102_444_800_000L),
            DINNERBONE, new StoredPlayer("Dinnerbone", 0L, 0L, 0L, 0L, 4_102_448_400_000L));

    @TempDir
    Path dataFolder;

    // ------------------------------------------------------------------------------------
    // config.yml
    // ------------------------------------------------------------------------------------

    @ParameterizedTest(name = "{0}: the shipped config.yml loads as on a fresh install")
    @ValueSource(strings = {"v0.1.0-rc.1", "v0.2.0-beta.2"})
    void shippedConfig(String tag) throws IOException {
        PluginConfig upgraded = startConfig(tag, "config.yml");
        PluginConfig fresh = new PluginConfig(shipped());

        assertEquals(0L, upgraded.configVersion(), "a file without config-version reads as 0");
        assertEquals(fresh.windowResetHours(), upgraded.windowResetHours());
        assertEquals(fresh.afkMode(), upgraded.afkMode());
        assertEquals(fresh.afkIdleSeconds(), upgraded.afkIdleSeconds());
        assertEquals(fresh.flushIntervalMinutes(), upgraded.flushIntervalMinutes());
        assertEquals(fresh.reminderPrefix(), upgraded.reminderPrefix());
        assertEquals(fresh.milestones(), upgraded.milestones());
        assertEquals(fresh.overtime(), upgraded.overtime());
        assertEquals(fresh.enforcement(), upgraded.enforcement());

        // And the values themselves, so a change to the shipped file cannot hide one here.
        assertEquals(8, upgraded.windowResetHours());
        assertEquals(AfkMode.AUTO, upgraded.afkMode());
        assertEquals(300, upgraded.afkIdleSeconds());
        assertEquals(5, upgraded.flushIntervalMinutes());
        assertEquals(SHIPPED_PREFIX, upgraded.reminderPrefix());
        assertEquals(List.of(
                new Milestone(60, "<aqua>You have been playing for an hour.</aqua> "
                        + "<gray>Stretch and drink some water.</gray>",
                        "<aqua>1 hour</aqua>", null, null, Sound.BLOCK_NOTE_BLOCK_CHIME),
                new Milestone(120, "<yellow>Two hours in.</yellow> "
                        + "<gray>Look at something 20 feet away for 20 seconds.</gray>",
                        null, "<yellow>Eye break</yellow>", "<gray>20 seconds, 20 feet</gray>",
                        null)), upgraded.milestones());
        assertEquals(new OvertimePolicy(false, 180, 30,
                "<red>You have been playing for <white><hours></white> hours.</red>"),
                upgraded.overtime());
        assertEquals(new EnforcementPolicy(false, 240, "<yellow>Time for a break.</yellow>", 30),
                upgraded.enforcement());

        // The shipped 0.x file sets reminders.prefix, so every upgraded server sees this once
        // per load, and nothing else.
        assertEquals(List.of(PREFIX_MOVED), upgraded.warnings());
    }

    @ParameterizedTest(name = "{0}: every customised value survives, the prefix included")
    @ValueSource(strings = {"v0.1.0-rc.1", "v0.2.0-beta.2"})
    void customisedConfig(String tag) throws IOException {
        PluginConfig upgraded = startConfig(tag, "config-custom.yml");

        assertEquals(0L, upgraded.configVersion());
        assertEquals(12, upgraded.windowResetHours());
        assertEquals(AfkMode.BUILT_IN, upgraded.afkMode());
        assertEquals(600, upgraded.afkIdleSeconds());
        assertEquals(15, upgraded.flushIntervalMinutes());
        // Read from reminders.prefix, and used where messages.prefix is.
        assertEquals("<gold>[Breaks]</gold> ", upgraded.reminderPrefix());
        assertEquals(List.of(
                new Milestone(45, "<aqua>You have been playing for an hour.</aqua> "
                        + "<gray>Stretch and drink some water.</gray>",
                        "<aqua>45 minutes</aqua>", null, null,
                        Sound.ENTITY_EXPERIENCE_ORB_PICKUP),
                new Milestone(120, "<yellow>Two hours in.</yellow> "
                        + "<gray>Look at something 20 feet away for 20 seconds.</gray>",
                        null, "<yellow>Eye break</yellow>", "<gray>20 seconds, 20 feet</gray>",
                        null),
                new Milestone(200, "<red>Over three hours.</red>", null, null, null,
                        Sound.BLOCK_BELL_USE)), upgraded.milestones());
        assertEquals(new OvertimePolicy(true, 200, 20,
                "<gold>Still here after <white><minutes></white> minutes.</gold>"),
                upgraded.overtime());
        assertEquals(new EnforcementPolicy(true, 300,
                "<red>Session over, <player>. Back in <cooldown> minutes.</red>", 45),
                upgraded.enforcement());
        assertEquals(List.of(PREFIX_MOVED), upgraded.warnings());
    }

    // ------------------------------------------------------------------------------------
    // data.yml
    // ------------------------------------------------------------------------------------

    @ParameterizedTest(name = "{0}: every record loads exactly, with one info line and no warning")
    @ValueSource(strings = {"v0.1.0-rc.1", "v0.2.0-beta.2"})
    void dataLoads(String tag) throws IOException {
        install(tag, "config.yml");
        Log log = new Log();
        YamlDataStorage storage = storage(log);

        storage.loadFromDisk();

        assertEquals(WRITTEN, storage.records());
        for (Map.Entry<UUID, StoredPlayer> entry : WRITTEN.entrySet()) {
            StoredPlayer expected = entry.getValue();
            assertEquals(expected.cooldownExpiresMillis(),
                    storage.cooldownExpiresMillis(entry.getKey()));
            SessionSnapshot snapshot = storage.load(entry.getKey());
            assertEquals(expected.toSnapshot(), snapshot);
        }
        assertEquals(List.of("Storage loaded: 5 player record(s) from data.yml."),
                log.at(Level.INFO));
        assertEquals(List.of(), log.above(Level.INFO));
    }

    @ParameterizedTest(name = "{0}: nothing is written until something changes")
    @ValueSource(strings = {"v0.1.0-rc.1", "v0.2.0-beta.2"})
    void nothingIsRewrittenAtStartup(String tag) throws IOException {
        install(tag, "config.yml");
        byte[] config = Files.readAllBytes(dataFolder.resolve("config.yml"));
        byte[] data = Files.readAllBytes(dataFolder.resolve("data.yml"));
        FileTime dataTime = Files.getLastModifiedTime(dataFolder.resolve("data.yml"));
        RecordingScheduler scheduler = new RecordingScheduler();
        Log log = new Log();
        PluginConfig settings = new PluginConfig(shipped());
        YamlDataStorage storage = new YamlDataStorage(dataFolder.resolve("data.yml"),
                scheduler, () -> settings, log.logger);

        storage.loadFromDisk();
        storage.startFlushing(Map::of);
        // A periodic flush with nobody online: the loaded file is clean, so it is not touched.
        assertEquals(1, scheduler.scheduled.size());
        scheduler.scheduled.get(0).body.run();

        assertArrayEquals(data, Files.readAllBytes(dataFolder.resolve("data.yml")));
        assertEquals(dataTime, Files.getLastModifiedTime(dataFolder.resolve("data.yml")));
        assertArrayEquals(config, Files.readAllBytes(dataFolder.resolve("config.yml")));
        assertEquals(List.of("config.yml", "data.yml"), folderContents(),
                "nothing was set aside and no temporary file was left");
        assertEquals(List.of(), log.above(Level.INFO));
    }

    @ParameterizedTest(name = "{0}: the first save keeps every value and schema-version 1")
    @ValueSource(strings = {"v0.1.0-rc.1", "v0.2.0-beta.2"})
    void firstSaveRoundTrips(String tag) throws IOException {
        install(tag, "config-custom.yml");
        byte[] config = Files.readAllBytes(dataFolder.resolve("config.yml"));
        Path data = dataFolder.resolve("data.yml");
        Log log = new Log();
        YamlDataStorage first = storage(log);
        first.loadFromDisk();

        // One player plays on and quits; another is kicked. Everyone else is untouched.
        SessionSnapshot played = new SessionSnapshot("Alex", 2_402L, 1_765_100_000_000L,
                2_402L, 1_765_200_000_000L);
        first.save(ALEX, played);
        first.setCooldown(STEVE, "Steve", 4_102_448_400_000L);
        first.shutdown();

        YamlConfiguration written = YamlConfiguration.loadConfiguration(
                new StringReader(Files.readString(data, StandardCharsets.UTF_8)));
        assertEquals(1, written.getInt("schema-version"));

        Log afterLog = new Log();
        YamlDataStorage second = storage(afterLog);
        second.loadFromDisk();

        Map<UUID, StoredPlayer> expected = new HashMap<>(WRITTEN);
        expected.put(ALEX, new StoredPlayer("Alex", 2_402L, 1_765_100_000_000L, 2_402L,
                1_765_200_000_000L, 0L));
        expected.put(STEVE, new StoredPlayer("Steve", 7_384_215L, 1_765_000_000_000L, 14_400L,
                1_765_014_400_000L, 4_102_448_400_000L));
        assertEquals(expected, second.records());
        assertEquals(List.of(), log.above(Level.INFO));
        assertEquals(List.of(), afterLog.above(Level.INFO));
        assertArrayEquals(config, Files.readAllBytes(dataFolder.resolve("config.yml")));
        assertEquals(List.of("config.yml", "data.yml"), folderContents());
    }

    @ParameterizedTest(name = "{0}: a save with no changes writes the same file back")
    @ValueSource(strings = {"v0.1.0-rc.1", "v0.2.0-beta.2"})
    void shutdownWithoutChangesKeepsTheFile(String tag) throws IOException {
        install(tag, "config.yml");
        byte[] before = Files.readAllBytes(dataFolder.resolve("data.yml"));
        YamlDataStorage storage = storage(new Log());

        storage.loadFromDisk();
        storage.shutdown();

        assertArrayEquals(before, Files.readAllBytes(dataFolder.resolve("data.yml")));
    }

    // ------------------------------------------------------------------------------------
    // Fixtures.
    // ------------------------------------------------------------------------------------

    /** Copies a tag's pair into the data folder under the names the plugin reads. */
    private void install(String tag, String configName) throws IOException {
        Path source = FIXTURES.resolve(tag);
        Files.copy(source.resolve(configName), dataFolder.resolve("config.yml"),
                StandardCopyOption.REPLACE_EXISTING);
        Files.copy(source.resolve("data.yml"), dataFolder.resolve("data.yml"),
                StandardCopyOption.REPLACE_EXISTING);
    }

    /**
     * Installs the pair and reads the configuration as {@code JavaPlugin#reloadConfig}
     * does, then checks the read left config.yml exactly as it was.
     */
    private PluginConfig startConfig(String tag, String configName) throws IOException {
        install(tag, configName);
        Path file = dataFolder.resolve("config.yml");
        byte[] before = Files.readAllBytes(file);

        YamlConfiguration operatorFile = YamlConfiguration.loadConfiguration(file.toFile());
        operatorFile.setDefaults(shipped());
        PluginConfig config = new PluginConfig(operatorFile);

        assertArrayEquals(before, Files.readAllBytes(file), "config.yml was rewritten");
        assertArrayEquals(Files.readAllBytes(FIXTURES.resolve(tag).resolve(configName)),
                before);
        return config;
    }

    /** The shipped config.yml, read the way the plugin reads its jar resource. */
    private static YamlConfiguration shipped() throws IOException {
        try (Reader reader = new InputStreamReader(Files.newInputStream(SHIPPED),
                StandardCharsets.UTF_8)) {
            return YamlConfiguration.loadConfiguration(reader);
        }
    }

    private YamlDataStorage storage(Log log) {
        return new YamlDataStorage(dataFolder.resolve("data.yml"), new RecordingScheduler(),
                () -> new PluginConfig(new YamlConfiguration()), log.logger);
    }

    private List<String> folderContents() throws IOException {
        try (Stream<Path> files = Files.list(dataFolder)) {
            return files.map(path -> path.getFileName().toString()).sorted().toList();
        }
    }

    /** A logger that keeps what it is given and prints nothing. */
    private static final class Log {

        final Logger logger = Logger.getAnonymousLogger();
        final List<LogRecord> records = Collections.synchronizedList(new ArrayList<>());

        Log() {
            logger.setUseParentHandlers(false);
            logger.setLevel(Level.ALL);
            logger.addHandler(new Handler() {
                @Override
                public void publish(LogRecord record) {
                    records.add(record);
                }

                @Override
                public void flush() {
                }

                @Override
                public void close() {
                }
            });
        }

        List<String> at(Level level) {
            return messages(record -> record.getLevel().intValue() == level.intValue());
        }

        List<String> above(Level level) {
            return messages(record -> record.getLevel().intValue() > level.intValue());
        }

        private List<String> messages(Predicate<LogRecord> wanted) {
            List<String> messages = new ArrayList<>();
            synchronized (records) {
                for (LogRecord record : records) {
                    if (wanted.test(record)) {
                        messages.add(record.getMessage());
                    }
                }
            }
            return messages;
        }
    }
}
