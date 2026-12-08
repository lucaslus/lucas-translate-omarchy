//! Local, reusable terminology for the native AI translation service.
use crate::{config::LANGUAGES, db};
use csv::{ReaderBuilder, Trim};
use lucas_core::services::openai_compat::GlossaryTerm;
use rusqlite::{params, Connection};
use std::{fs::OpenOptions, io::Read, os::unix::fs::OpenOptionsExt};
use url::Url;

const MAX_CSV_BYTES: u64 = 256 * 1024;
const MAX_ENTRIES: usize = 1000;
const MAX_TERM_LENGTH: usize = 120;
const MAX_MATCHES: usize = 16;

struct Entry {
    term: GlossaryTerm,
    target_language: String,
}

fn parse_csv(bytes: &[u8]) -> Result<Vec<Entry>, String> {
    let mut reader = ReaderBuilder::new().trim(Trim::All).from_reader(bytes);
    let header = reader.headers().map_err(|_| "Invalid glossary header")?;
    if !header.iter().eq(["source", "target"])
        && !header.iter().eq(["source", "target", "target_language"])
    {
        return Err("Invalid glossary header".into());
    }
    let mut entries = Vec::new();
    for (index, result) in reader.records().enumerate() {
        if entries.len() == MAX_ENTRIES {
            return Err("Too many glossary entries".into());
        }
        let invalid = || format!("Invalid glossary row {}", index + 2);
        let row = result.map_err(|_| invalid())?;
        let source = &row[0];
        let target = &row[1];
        let language = row
            .get(2)
            .filter(|value| !value.is_empty())
            .unwrap_or("zh-Hans");
        if !LANGUAGES.contains(&language)
            || [source, target].into_iter().any(|term| {
                term.is_empty()
                    || term.chars().count() > MAX_TERM_LENGTH
                    || term.chars().any(char::is_control)
            })
        {
            return Err(invalid());
        }
        entries.push(Entry {
            term: GlossaryTerm {
                source: source.into(),
                target: target.into(),
            },
            target_language: language.into(),
        });
    }
    if entries.is_empty() {
        return Err("Glossary CSV contains no entries".into());
    }
    Ok(entries)
}

fn entry_count(connection: &Connection) -> rusqlite::Result<usize> {
    connection.query_row("SELECT COUNT(*) FROM glossary", [], |row| row.get(0))
}

pub fn count() -> Result<usize, String> {
    db::with_conn(entry_count)
}

pub fn clear() -> Result<usize, String> {
    db::with_conn(|connection| {
        connection.execute("DELETE FROM glossary", [])?;
        Ok(0)
    })
}

pub fn import(file_url: &str) -> Result<usize, String> {
    let path = Url::parse(file_url)
        .ok()
        .filter(|url| url.scheme() == "file" && url.query().is_none() && url.fragment().is_none())
        .and_then(|url| url.to_file_path().ok())
        .ok_or("Select a local glossary CSV file")?;
    if !path.is_file() {
        return Err("Select a local glossary CSV file".into());
    }
    // Recheck the opened file in case the selected path was replaced.
    let file = OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NONBLOCK | libc::O_NOCTTY)
        .open(&path)
        .map_err(|_| "Cannot read glossary CSV")?;
    if !file.metadata().is_ok_and(|metadata| metadata.is_file()) {
        return Err("Select a local glossary CSV file".into());
    }
    let mut bytes = Vec::new();
    file.take(MAX_CSV_BYTES + 1)
        .read_to_end(&mut bytes)
        .map_err(|_| "Cannot read glossary CSV")?;
    if bytes.len() as u64 > MAX_CSV_BYTES {
        return Err("Glossary CSV exceeds 256 KiB".into());
    }
    let entries = parse_csv(&bytes)?;

    db::with_conn(|connection| {
        let transaction = connection.unchecked_transaction()?;
        {
            let mut upsert = transaction.prepare(
                "INSERT INTO glossary (target_language, source, target) VALUES (?1, ?2, ?3)
                 ON CONFLICT(target_language, source) DO UPDATE SET source=excluded.source, target=excluded.target",
            )?;
            for entry in entries {
                upsert.execute(params![entry.target_language, entry.term.source, entry.term.target])?;
            }
        }
        let count = entry_count(&transaction)?;
        if count > MAX_ENTRIES {
            return Ok(None);
        }
        transaction.commit()?;
        Ok(Some(count))
    })?
    .ok_or_else(|| "Too many glossary entries".into())
}

pub fn matching(text: &str, target_language: &str) -> Result<Vec<GlossaryTerm>, String> {
    let terms = db::with_conn(|connection| {
        let mut query = connection.prepare_cached(
            "SELECT source, target FROM glossary WHERE target_language = ?1
             ORDER BY length(source) DESC, source",
        )?;
        let rows = query.query_map([target_language], |row| {
            Ok(GlossaryTerm {
                source: row.get(0)?,
                target: row.get(1)?,
            })
        })?;
        rows.collect::<rusqlite::Result<Vec<_>>>()
    })?;
    let text = text.to_ascii_lowercase();
    Ok(terms
        .into_iter()
        .filter(|term| matches_term(&text, &term.source.to_ascii_lowercase()))
        .take(MAX_MATCHES)
        .collect())
}

fn matches_term(text: &str, term: &str) -> bool {
    let word = |ch: char| ch.is_ascii_alphanumeric() || ch == '_';
    let left_edge = term.chars().next().is_some_and(word);
    let right_edge = term.chars().next_back().is_some_and(word);
    text.match_indices(term).any(|(start, _)| {
        (!left_edge || !text[..start].chars().next_back().is_some_and(word))
            && (!right_edge || !text[start + term.len()..].chars().next().is_some_and(word))
    })
}
