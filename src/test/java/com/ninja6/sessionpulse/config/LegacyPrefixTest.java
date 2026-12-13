package com.ninja6.sessionpulse.config;

import org.bukkit.configuration.file.YamlConfiguration;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.io.StringReader;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * {@code messages.prefix} and its name before 1.0.0, {@code reminders.prefix}.
 *
 * <p>Every case is built the way production builds it: the operator's file with the shipped
 * config.yml set as its defaults, which is what {@code JavaPlugin#getConfig()} hands over.
 * The shipped file carries {@code messages.prefix}, so a reader that tested presence
 * through the defaults would always find it and never see an operator's old key.
 */
class LegacyPrefixTest {

    private static final String SHIPPED_PREFIX = "<gray>[<aqua>SessionPulse</aqua>]</gray> ";

    /** The operator's file over the shipped defaults, as on a running server. */
    private static PluginConfig load(String operatorYaml) {
        YamlConfiguration operatorFile =
                YamlConfiguration.loadConfiguration(new StringReader(operatorYaml));
        operatorFile.setDefaults(ConfigFixture.shipped());
        return new PluginConfig(operatorFile);
    }

    @Test
    @DisplayName("only messages.prefix set: it is used, silently")
    void onlyTheNewKey() {
        PluginConfig config = load("messages:\n  prefix: \"<green>New</green> \"\n");

        assertEquals("<green>New</green> ", config.reminderPrefix());
        assertEquals(List.of(), config.warnings());
    }

    @Test
    @DisplayName("only reminders.prefix set: it is used, and one line names messages.prefix")
    void onlyTheOldKey() {
        PluginConfig config = load("reminders:\n  prefix: \"<red>Old</red> \"\n");

        assertEquals("<red>Old</red> ", config.reminderPrefix());
        assertEquals(List.of("reminders.prefix is now messages.prefix. Using the value under "
                + "reminders.prefix; move it to messages.prefix in config.yml."),
                config.warnings());
    }

    @Test
    @DisplayName("only reminders.prefix set, as an empty string: still honoured")
    void onlyTheOldKeyEmpty() {
        PluginConfig config = load("reminders:\n  prefix: \"\"\n");

        assertEquals("", config.reminderPrefix());
        assertEquals(1, config.warnings().size(), () -> "warnings: " + config.warnings());
        assertTrue(config.warnings().get(0).contains("messages.prefix"));
    }

    @Test
    @DisplayName("a malformed reminders.prefix falls back, and the warning names the key read")
    void aMalformedOldKey() {
        PluginConfig config = load("reminders:\n  prefix: \"<gray>unclosed\"\n");

        assertEquals(SHIPPED_PREFIX, config.reminderPrefix());
        assertEquals(2, config.warnings().size(), () -> "warnings: " + config.warnings());
        assertTrue(config.warnings().get(0).contains("messages.prefix"));
        assertTrue(config.warnings().get(1).startsWith("reminders.prefix is not valid"),
                config.warnings().get(1));
    }

    @Test
    @DisplayName("both set: messages.prefix wins, and one line says reminders.prefix is ignored")
    void bothKeys() {
        PluginConfig config = load("messages:\n  prefix: \"<green>New</green> \"\n"
                + "reminders:\n  prefix: \"<red>Old</red> \"\n");

        assertEquals("<green>New</green> ", config.reminderPrefix());
        assertEquals(List.of("reminders.prefix is ignored because messages.prefix is set. "
                + "Delete reminders.prefix from config.yml."), config.warnings());
    }

    @Test
    @DisplayName("neither set: the shipped default, silently")
    void neitherKey() {
        PluginConfig config = load("tracking:\n  window-reset-hours: 8\n");

        assertEquals(SHIPPED_PREFIX, config.reminderPrefix());
        assertEquals(List.of(), config.warnings());
    }

    @Test
    @DisplayName("only reminders.prefix set, with no defaults behind the file: still used")
    void onlyTheOldKeyWithoutDefaults() {
        PluginConfig config = ConfigFixture.parse("reminders:\n  prefix: \"<red>Old</red> \"\n");

        assertEquals("<red>Old</red> ", config.reminderPrefix());
        assertEquals(1, config.warnings().size(), () -> "warnings: " + config.warnings());
    }
}
