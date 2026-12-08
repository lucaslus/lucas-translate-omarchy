//! Conservative review hints for numeric values, units, and engineering symbols.
use regex::Regex;
use std::{
    collections::{HashMap, HashSet},
    sync::LazyLock,
};

const MAX_WARNINGS: usize = 8;
const MAX_TOKEN_BYTES: usize = 48;
static TOKEN: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(concat!(
        r"(?P<number>[+\-−±]?(?:[0-9]+(?:[.,][0-9]+)*|\.[0-9]+)(?:[eE][+\-−]?[0-9]+)?)",
        r"(?:[\p{Zs}\t]*(?P<unit>",
        r"kg/m[³3]|W/m[²2]|m/s[²2]?|GPa|MPa|kPa|Pa|bar|atm|psi|",
        r"kWh|Wh|MW|kW|W|MJ|kJ|J|GHz|MHz|kHz|Hz|rpm|mV|kV|V|mA|A|",
        r"nm|[µμ]m|mm|cm|km|mol|ms|min|m[²³]?|kg|mg|g|s|°[CF]|K|%",
        r"))?|(?P<symbol>Nu|Re|Ra|Pr|Gr|Pe|Bi|Fo|Sc|Sh|St|[αβγδεηθκλμνρστφψω])",
    ))
    .expect("the built-in technical token pattern must compile")
});

fn identifier_char(ch: char) -> bool {
    ch.is_ascii_alphanumeric() || ch == '_' || ('\u{0370}'..='\u{03ff}').contains(&ch)
}

fn tokens(text: &str) -> impl Iterator<Item = (String, String)> + '_ {
    TOKEN.captures_iter(text).filter_map(move |capture| {
        let matched = capture.get(0)?;
        if text[..matched.start()]
            .chars()
            .next_back()
            .is_some_and(identifier_char)
        {
            return None;
        }
        if let Some(number) = capture.name("number") {
            let unit = capture.name("unit").filter(|unit| {
                !text[unit.end()..]
                    .chars()
                    .next()
                    .is_some_and(identifier_char)
            });
            if number.len() > MAX_TOKEN_BYTES
                || (unit.is_none()
                    && text[number.end()..]
                        .chars()
                        .next()
                        .is_some_and(identifier_char))
            {
                return None;
            }
            let normalized = number.as_str().replace('−', "-").to_ascii_lowercase();
            Some(match unit {
                Some(unit) => (
                    format!("{normalized} {}", unit.as_str().replace('µ', "μ")),
                    format!("{} {}", number.as_str(), unit.as_str()),
                ),
                None => (normalized, number.as_str().into()),
            })
        } else if text[matched.end()..]
            .chars()
            .next()
            .is_some_and(identifier_char)
        {
            None
        } else {
            Some((matched.as_str().into(), matched.as_str().into()))
        }
    })
}

/// Returns distinct source tokens missing from a successful translation.
pub fn missing_tokens(source: &str, paragraphs: &[String]) -> Vec<String> {
    let original: Vec<_> = tokens(source).collect();
    if original.is_empty() {
        return Vec::new();
    }
    let mut remaining: HashMap<_, usize> =
        original.iter().map(|(key, _)| (key.as_str(), 0)).collect();
    for (key, _) in paragraphs.iter().flat_map(|paragraph| tokens(paragraph)) {
        if let Some(count) = remaining.get_mut(key.as_str()) {
            *count += 1;
        }
    }
    let mut reported = HashSet::new();
    original
        .iter()
        .filter(|(key, _)| {
            let count = remaining.entry(key.as_str()).or_default();
            if *count > 0 {
                *count -= 1;
                false
            } else {
                reported.insert(key.as_str())
            }
        })
        .take(MAX_WARNINGS)
        .map(|(_, original)| original.clone())
        .collect()
}

#[cfg(test)]
mod tests {
    use super::missing_tokens;

    #[test]
    fn checks_units_symbols_and_repeated_values() {
        let source = "At 5 MPa, 1.2e-3 W, 5 mol, and 10 ms, Nu changes. 5 MPa is the reference.";
        let target =
            "在 5 MPa、1.2e-2 W、5 mg 和 10 min 时，Re 变化。15 MPa 是参考值。".to_string();
        assert_eq!(
            missing_tokens(source, &[target]),
            ["1.2e-3 W", "5 mol", "10 ms", "Nu", "5 MPa"]
        );
    }

    #[test]
    fn ignores_unit_spacing_and_identifiers_containing_numbers_or_symbols() {
        let source = "5 MPa, −3.2 °C, 40 µm, 120 kPa, channel2 and NuValue, or 5 samples.";
        let target = "5MPa、-3.2°C、40 μm、120 kPa，以及 5 个试样。".to_string();
        assert!(missing_tokens(source, &[target]).is_empty());
    }
}
