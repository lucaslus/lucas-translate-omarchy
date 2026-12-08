use rusqlite::{Connection, DatabaseName, OpenFlags};
use serde_json::Value;
use std::path::{Path, PathBuf};

fn xdg(name: &str, fallback: &str) -> Result<PathBuf, String> {
    if let Some(path) = std::env::var_os(name)
        .map(PathBuf::from)
        .filter(|p| p.is_absolute())
    {
        return Ok(path);
    }
    let home = std::env::var_os("HOME").ok_or("HOME is unavailable")?;
    Ok(PathBuf::from(home).join(fallback))
}

pub fn initialize() -> Result<(), String> {
    let data = xdg("XDG_DATA_HOME", ".local/share")?;
    let native = data.join("lucas-translate-omarchy");
    migrate(&data.join("com.lucas.translate"), &native)?;
    crate::config::set_config_dir(native.clone());
    crate::db::set_db_path(native.join("lucas.db"));
    crate::diagnostics::init(Some(
        xdg("XDG_STATE_HOME", ".local/state")?.join("lucas-translate-omarchy/logs"),
    ));
    Ok(())
}

/// Copy once; a SQLite snapshot includes committed WAL data from a running app.
pub fn migrate(legacy: &Path, native: &Path) -> Result<(), String> {
    prepare_profile(legacy, native)?;
    let config = native.join("config.json");
    if !config.exists() && legacy.join("config.json").is_file() {
        let bytes = std::fs::read(legacy.join("config.json"))
            .map_err(|_| "Cannot read existing settings")?;
        let mut value: Value = serde_json::from_slice(&bytes)
            .map_err(|_| "Existing settings are invalid; original preserved")?;
        let object = value
            .as_object_mut()
            .ok_or("Existing settings must be an object")?;
        object.insert("preferences".into(), serde_json::json!({"language":"auto"}));
        for key in ["theme", "dark_mode", "light_mode"] {
            object.remove(key);
        }
        let mut file =
            tempfile::NamedTempFile::new_in(native).map_err(|_| "Cannot migrate settings")?;
        serde_json::to_writer_pretty(&mut file, &value).map_err(|_| "Cannot migrate settings")?;
        file.persist_noclobber(config)
            .map_err(|_| "Cannot migrate settings")?;
    }
    let database = native.join("lucas.db");
    if !database.exists() && legacy.join("lucas.db").is_file() {
        let source =
            Connection::open_with_flags(legacy.join("lucas.db"), OpenFlags::SQLITE_OPEN_READ_ONLY)
                .map_err(|_| "Cannot read existing history")?;
        let temporary =
            tempfile::NamedTempFile::new_in(native).map_err(|_| "Cannot migrate history")?;
        source
            .backup(DatabaseName::Main, temporary.path(), None)
            .map_err(|_| "Cannot snapshot existing history")?;
        temporary
            .persist_noclobber(database)
            .map_err(|_| "Cannot migrate history")?;
    }
    Ok(())
}

fn prepare_profile(legacy: &Path, native: &Path) -> Result<(), String> {
    // An earlier native launch may have created only the directory. Imported
    // settings or history also carry forward the old default.
    if native.exists() || legacy.join("config.json").is_file() || legacy.join("lucas.db").is_file()
    {
        return std::fs::create_dir_all(native)
            .map_err(|_| "Cannot create native data directory".into());
    }
    let parent = native
        .parent()
        .ok_or("Cannot locate native data directory")?;
    std::fs::create_dir_all(parent).map_err(|_| "Cannot create native data directory")?;
    // Publish the directory and its first-run settings together, so a second
    // startup cannot interpret a partially created profile as an old one.
    let staged = tempfile::tempdir_in(parent).map_err(|_| "Cannot stage native settings")?;
    let settings = serde_json::json!({"translation_mode": crate::config::TranslationMode::Single});
    std::fs::write(staged.path().join("config.json"), settings.to_string())
        .map_err(|_| "Cannot write initial native settings")?;
    match std::fs::rename(staged.path(), native) {
        Ok(()) => Ok(()),
        Err(_) if native.is_dir() => Ok(()),
        Err(_) => Err("Cannot create native data directory".into()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn new_profile_keeps_single_mode_across_startups() {
        let dir = tempfile::tempdir().unwrap();
        let legacy = dir.path().join("legacy");
        let native = dir.path().join("native");
        migrate(&legacy, &native).unwrap();
        migrate(&legacy, &native).unwrap();

        let path = native.join("config.json");
        assert!(
            path.is_file(),
            "new profile did not persist its default mode"
        );
        let settings: Value = serde_json::from_slice(&std::fs::read(path).unwrap()).unwrap();
        assert_eq!(settings["translation_mode"], "single");
    }

    #[test]
    fn existing_empty_profile_is_not_seeded_as_new() {
        let dir = tempfile::tempdir().unwrap();
        let native = dir.path().join("native");
        std::fs::create_dir(&native).unwrap();
        migrate(&dir.path().join("legacy"), &native).unwrap();
        assert!(!native.join("config.json").exists());
    }

    #[test]
    fn migration_preserves_legacy_and_includes_wal_without_theme() {
        let dir = tempfile::tempdir().unwrap();
        let old = dir.path().join("old");
        let new = dir.path().join("new");
        std::fs::create_dir(&old).unwrap();
        let original =
            r#"{"preferences":{"font_size":16,"shortcuts":{}},"theme":"dark","model":"local"}"#;
        std::fs::write(old.join("config.json"), original).unwrap();
        let c = Connection::open(old.join("lucas.db")).unwrap();
        c.execute_batch("PRAGMA journal_mode=WAL; CREATE TABLE sample(value TEXT); INSERT INTO sample VALUES('retained');").unwrap();
        migrate(&old, &new).unwrap();
        let native: Value =
            serde_json::from_slice(&std::fs::read(new.join("config.json")).unwrap()).unwrap();
        assert!(native.get("theme").is_none());
        assert!(native.get("translation_mode").is_none());
        assert_eq!(native["model"], "local");
        assert_eq!(
            native["preferences"],
            serde_json::json!({"language":"auto"})
        );
        assert_eq!(
            std::fs::read_to_string(old.join("config.json")).unwrap(),
            original
        );
        let d = Connection::open(new.join("lucas.db")).unwrap();
        assert_eq!(
            d.query_row("SELECT value FROM sample", [], |r| r.get::<_, String>(0))
                .unwrap(),
            "retained"
        );
        std::fs::write(new.join("config.json"), "native-user-settings").unwrap();
        migrate(&old, &new).unwrap();
        assert_eq!(
            std::fs::read_to_string(new.join("config.json")).unwrap(),
            "native-user-settings"
        );
    }
}
