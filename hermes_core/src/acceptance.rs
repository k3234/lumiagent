//! Task-kind quality floors and machine-checkable output acceptance contracts.

use serde::{Deserialize, Serialize};

/// Task kind that selects the preferred quality floor.
#[derive(Serialize, Deserialize, Debug, Clone, Copy, PartialEq, Eq, Default)]
#[serde(rename_all = "snake_case")]
pub enum TaskKind {
    Code,
    Typeset,
    Plan,
    #[default]
    Generic,
}

impl TaskKind {
    /// Returns the quality prior a model should reach for this task kind.
    pub fn preferred_quality_floor(&self) -> u8 {
        match self {
            TaskKind::Code => 70,
            TaskKind::Typeset => 60,
            TaskKind::Plan => 70,
            TaskKind::Generic => 0,
        }
    }
}

/// Machine-checkable conditions an accepted output must satisfy.
#[derive(Serialize, Deserialize, Debug, Clone, Default)]
pub struct Acceptance {
    /// Case-insensitive tokens that must appear in the output.
    #[serde(default)]
    pub contains: Vec<String>,
    /// Number the output must contain within tolerance.
    #[serde(default)]
    pub numeric: Option<NumericCheck>,
    /// Maximum accepted output length in characters.
    #[serde(default)]
    pub max_chars: Option<usize>,
}

/// Target number with the absolute tolerance allowed around it.
#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct NumericCheck {
    pub target: f64,
    pub tolerance: f64,
}

/// Scans the text for numbers shaped as optional '-', digits, optional '.', digits.
fn extract_numbers(text: &str) -> Vec<f64> {
    let chars: Vec<char> = text.chars().collect();
    let mut numbers = Vec::new();
    let mut index = 0;
    while index < chars.len() {
        if !chars[index].is_ascii_digit() && chars[index] != '-' {
            index += 1;
            continue;
        }
        let start = index;
        if chars[index] == '-' {
            index += 1;
        }
        let digits_start = index;
        while index < chars.len() && chars[index].is_ascii_digit() {
            index += 1;
        }
        if index == digits_start {
            index = start + 1;
            continue;
        }
        if index < chars.len() && chars[index] == '.' {
            index += 1;
            while index < chars.len() && chars[index].is_ascii_digit() {
                index += 1;
            }
        }
        let literal: String = chars[start..index].iter().collect();
        if let Ok(value) = literal.parse::<f64>() {
            numbers.push(value);
        }
    }
    numbers
}

/// Checks an output against every rule of the acceptance contract.
pub fn check(acceptance: &Acceptance, output: &str) -> Result<(), String> {
    if output.trim().is_empty() {
        return Err("output is empty".to_string());
    }
    for token in &acceptance.contains {
        let needle = token.to_lowercase();
        if !output.to_lowercase().contains(&needle) {
            return Err(format!("output is missing required token '{token}'"));
        }
    }
    if let Some(numeric) = &acceptance.numeric {
        let matched = extract_numbers(output)
            .into_iter()
            .any(|value| (value - numeric.target).abs() <= numeric.tolerance);
        if !matched {
            return Err(format!(
                "output has no number within {} of {}",
                numeric.tolerance, numeric.target
            ));
        }
    }
    if let Some(limit) = acceptance.max_chars {
        let length = output.chars().count();
        if length > limit {
            return Err(format!("output length {length} exceeds max_chars {limit}"));
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::task::TaskNode;

    fn contains_contract(tokens: &[&str]) -> Acceptance {
        Acceptance {
            contains: tokens.iter().map(|token| token.to_string()).collect(),
            ..Acceptance::default()
        }
    }

    fn numeric_contract(target: f64, tolerance: f64) -> Acceptance {
        Acceptance {
            numeric: Some(NumericCheck { target, tolerance }),
            ..Acceptance::default()
        }
    }

    #[test]
    fn test_empty_output_fails() {
        let result = check(&Acceptance::default(), "   \n\t ");
        assert_eq!(result, Err("output is empty".to_string()));
    }

    #[test]
    fn test_contains_token_passes() {
        let contract = contains_contract(&["fn main"]);
        assert!(check(&contract, "here: fn main() {}").is_ok());
    }

    #[test]
    fn test_contains_token_missing_fails() {
        let contract = contains_contract(&["fn main"]);
        let result = check(&contract, "here: fn run() {}");
        assert_eq!(
            result,
            Err("output is missing required token 'fn main'".to_string())
        );
    }

    #[test]
    fn test_contains_is_case_insensitive() {
        let contract = contains_contract(&["SELECT"]);
        assert!(check(&contract, "select * from t").is_ok());
    }

    #[test]
    fn test_numeric_within_tolerance_passes() {
        let contract = numeric_contract(0.333, 0.001);
        assert!(check(&contract, "value 0.3334").is_ok());
    }

    #[test]
    fn test_numeric_outside_tolerance_fails() {
        let contract = numeric_contract(0.333, 0.001);
        let result = check(&contract, "value 0.3341");
        assert_eq!(
            result,
            Err("output has no number within 0.001 of 0.333".to_string())
        );
    }

    #[test]
    fn test_numeric_embedded_in_prose_passes() {
        let contract = numeric_contract(1.0 / 3.0, 0.0001);
        assert!(check(&contract, "the answer is 0.3334 ok").is_ok());
    }

    #[test]
    fn test_numeric_negative_literal_passes() {
        let contract = numeric_contract(-2.5, 0.01);
        assert!(check(&contract, "delta = -2.5 units").is_ok());
    }

    #[test]
    fn test_max_chars_boundary() {
        let contract = Acceptance {
            max_chars: Some(5),
            ..Acceptance::default()
        };
        assert!(check(&contract, "abcde").is_ok());
        assert_eq!(
            check(&contract, "abcdef"),
            Err("output length 6 exceeds max_chars 5".to_string())
        );
    }

    #[test]
    fn test_default_task_kind_is_generic() {
        assert_eq!(TaskKind::default(), TaskKind::Generic);
    }

    #[test]
    fn test_preferred_quality_floors() {
        assert_eq!(TaskKind::Code.preferred_quality_floor(), 70);
        assert_eq!(TaskKind::Typeset.preferred_quality_floor(), 60);
        assert_eq!(TaskKind::Plan.preferred_quality_floor(), 70);
        assert_eq!(TaskKind::Generic.preferred_quality_floor(), 0);
    }

    #[test]
    fn test_task_json_without_new_fields_uses_defaults() {
        let json = r#"{
            "id": "t1",
            "prompt": "hello",
            "privacy": "public",
            "required_context": 1024,
            "depends_on": []
        }"#;
        let task: TaskNode = serde_json::from_str(json).expect("task should parse");
        assert_eq!(task.kind, TaskKind::Generic);
        assert!(task.acceptance.contains.is_empty());
        assert!(task.acceptance.numeric.is_none());
        assert!(task.acceptance.max_chars.is_none());
    }
}
