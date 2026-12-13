package com.ninja6.sessionpulse.config;

import com.ninja6.sessionpulse.platform.SourceTree;
import org.bukkit.configuration.file.YamlConfiguration;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import java.io.StringReader;
import java.nio.file.Path;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * {@code config-version}: absent, current, newer and malformed.
 *
 * <p>Most cases load the operator's file over the shipped one, the shape
 * {@code JavaPlugin#getConfig()} has on a running server. The shipped file carries the key,
 * so these are the cases that would catch presence being read through the defaults.
 */
class ConfigVersionTest {

    /** The operator's file over the shipped defaults, as on startup and on reload. */
    private static YamlConfiguration operatorFile(String yaml) {
        YamlConfiguration file = YamlConfiguration.loadConfiguration(new StringReader(yaml));
        file.setDefaults(ConfigFixture.shipped());
        return file;
    }

    private static PluginConfig load(String yaml) {
        return new PluginConfig(operatorFile(yaml));
    }

    @Test
    @DisplayName("the shipped file carries the current version, silently")
    void theShippedFileIsCurrent() {
        PluginConfig config = new PluginConfig(ConfigFixture.shipped());

        assertEquals(PluginConfig.CONFIG_VERSION, config.configVersion());
        assertEquals(List.of(), config.warnings());
        assertTrue(ConfigFixture.shippedText().contains(
                "\n" + PluginConfig.VERSION + ": " + PluginConfig.CONFIG_VERSION + "\n"),
                "the shipped config.yml does not stamp the version this build reads");
    }

    @Test
    @DisplayName("absent, over the shipped defaults: a 0.x file, read as before, silently")
    void absentOverTheShippedDefaults() {
        PluginConfig config = load("tracking:\n  window-reset-hours: 12\n");

        assertEquals(PluginConfig.UNVERSIONED, config.configVersion());
        assertEquals(12, config.windowResetHours());
        assertEquals(List.of(), config.warnings());
    }

    @Test
    @DisplayName("absent, with no defaults behind the file: a 0.x file, silently")
    void absentWithoutDefaults() {
        PluginConfig config = ConfigFixture.parse("tracking:\n  window-reset-hours: 12\n");

        assertEquals(PluginConfig.UNVERSIONED, config.configVersion());
        assertEquals(List.of(), config.warnings());
    }

    @Test
    @DisplayName("present with no value: treated as absent")
    void presentWithNoValue() {
        PluginConfig config = load("config-version:\ntracking:\n  window-reset-hours: 12\n");

        assertEquals(PluginConfig.UNVERSIONED, config.configVersion());
        assertEquals(List.of(), config.warnings());
    }

    @ParameterizedTest(name = "config-version: {0} is current, silently")
    @ValueSource(strings = {"1", "\"1\"", "1.0"})
    void current(String written) {
        PluginConfig config = load("config-version: " + written
                + "\ntracking:\n  window-reset-hours: 12\n");

        assertEquals(1L, config.configVersion());
        assertEquals(12, config.windowResetHours());
        assertEquals(List.of(), config.warnings());
    }

    @Test
    @DisplayName("newer: loads what it recognises, and one warning names both numbers")
    void newer() {
        PluginConfig config = load("config-version: 2\n"
                + "tracking:\n  window-reset-hours: 12\n  some-future-key: true\n"
                + "a-future-section:\n  enabled: true\n");

        assertEquals(2L, config.configVersion());
        assertEquals(12, config.windowResetHours());
        assertEquals(List.of("config-version is 2, but this build understands version 1 at "
                + "most. Loading the settings it recognises and ignoring the rest; "
                + "config.yml is not changed."), config.warnings());
    }

    @Test
    @DisplayName("newer, past the range of an int: quoted as written")
    void newerThanAnInt() {
        PluginConfig config = load("config-version: 99999999999999\n");

        assertEquals(99_999_999_999_999L, config.configVersion());
        assertEquals(1, config.warnings().size(), () -> "warnings: " + config.warnings());
        assertTrue(config.warnings().get(0).startsWith("config-version is 99999999999999, "),
                config.warnings().get(0));
    }

    @ParameterizedTest(name = "config-version: {0} is malformed: read as current, with a warning")
    @ValueSource(strings = {"abc", "1.5", "0", "-3", "\"\"", "[]", "true"})
    void malformed(String written) {
        PluginConfig config = load("config-version: " + written
                + "\ntracking:\n  window-reset-hours: 12\n");

        assertEquals(PluginConfig.CONFIG_VERSION, config.configVersion());
        assertEquals(12, config.windowResetHours());
        assertEquals(1, config.warnings().size(), () -> "warnings: " + config.warnings());
        String warning = config.warnings().get(0);
        assertTrue(warning.startsWith("config-version is '"), warning);
        assertTrue(warning.endsWith("Reading the file as version 1."), warning);
    }

    @Test
    @DisplayName("loading reads the file and never changes it")
    void loadingNeverChangesTheFile() {
        YamlConfiguration file = operatorFile("config-version: 7\nunknown: x\n"
                + "tracking:\n  window-reset-hours: 999\n");
        String before = file.saveToString();

        new PluginConfig(file);

        assertEquals(before, file.saveToString());
    }

    @Test
    @DisplayName("the plugin never writes config.yml back")
    void thePluginNeverSavesItsConfig() {
        for (Path source : SourceTree.mainSources()) {
            String code = SourceTree.stripCommentsAndStrings(SourceTree.read(source));
            assertFalse(code.contains("saveConfig("),
                    source + " writes config.yml, which would overwrite a newer file");
        }
    }

    @Test
    @DisplayName("every load says it again, as startup and reload both build a new snapshot")
    void everyLoadWarnsAgain() {
        YamlConfiguration file = operatorFile("config-version: 3\n");

        assertEquals(new PluginConfig(file).warnings(), new PluginConfig(file).warnings());
        assertEquals(1, new PluginConfig(file).warnings().size());
    }

    @Test
    @DisplayName("version 1 does not switch off the reminders.prefix fallback")
    void legacyPrefixStillReadAtTheCurrentVersion() {
        PluginConfig config = load("config-version: 1\nreminders:\n  prefix: \"<red>Old</red> \"\n");

        assertEquals("<red>Old</red> ", config.reminderPrefix());
        assertEquals(1, config.warnings().size(), () -> "warnings: " + config.warnings());
        assertTrue(config.warnings().get(0).startsWith("reminders.prefix is now messages.prefix"));
    }

    @Test
    @DisplayName("newer with the old prefix: both are said, the version first")
    void newerWithTheLegacyPrefix() {
        PluginConfig config = load("config-version: 2\nreminders:\n  prefix: \"<red>Old</red> \"\n");

        assertEquals("<red>Old</red> ", config.reminderPrefix());
        assertEquals(2, config.warnings().size(), () -> "warnings: " + config.warnings());
        assertTrue(config.warnings().get(0).startsWith("config-version is 2"));
        assertTrue(config.warnings().get(1).startsWith("reminders.prefix is now messages.prefix"));
    }
}
