use std::error::Error;
use std::fmt;
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::Path;

use serde::{Deserialize, Serialize};

/// One reviewed model code attempt with its failure classification and outcome.
#[derive(Serialize, Deserialize, Debug, Clone, PartialEq, Eq)]
pub struct ReviewRecord {
    pub task_id: String,
    pub model: String,
    pub attempt: u32,
    pub error_class: String,
    pub evidence: String,
    pub fix: String,
    pub accepted: bool,
    pub tests_passed: bool,
}

/// Failure modes of the review log writer and reader.
#[derive(Debug)]
pub enum ReviewLogError {
    Io(String),
    Json(String),
}

impl fmt::Display for ReviewLogError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ReviewLogError::Io(message) => write!(f, "io error: {message}"),
            ReviewLogError::Json(message) => write!(f, "json error: {message}"),
        }
    }
}

impl Error for ReviewLogError {}

const BORROW_CODES: [&str; 7] = [
    "E0382", "E0499", "E0502", "E0503", "E0505", "E0507", "E0597",
];
const TYPE_CODES: [&str; 3] = ["E0061", "E0277", "E0308"];
const MISSING_IMPORT_CODES: [&str; 3] = ["E0432", "E0433", "E0463"];
const NAME_CODES: [&str; 2] = ["E0422", "E0425"];
const FMT_MARKERS: [&str; 2] = ["rustfmt", "Diff in"];
const TEST_FAILURE_MARKERS: [&str; 3] = ["test failed", "FAILED", "panicked at"];

/// Maps toolchain stderr to one stable error class, checked in a fixed priority order:
/// borrow -> type -> missing import -> name -> fmt -> clippy -> test failure -> unknown.
pub fn classify_error(stderr: &str) -> &'static str {
    if contains_any(stderr, &BORROW_CODES) {
        "compile_borrow"
    } else if contains_any(stderr, &TYPE_CODES) {
        "compile_type"
    } else if contains_any(stderr, &MISSING_IMPORT_CODES) {
        "compile_missing_import"
    } else if contains_any(stderr, &NAME_CODES) {
        "compile_name"
    } else if contains_any(stderr, &FMT_MARKERS) {
        "fmt"
    } else if stderr.contains("clippy") {
        "clippy"
    } else if contains_any(stderr, &TEST_FAILURE_MARKERS) {
        "test_failure"
    } else {
        "unknown"
    }
}

fn contains_any(haystack: &str, needles: &[&str]) -> bool {
    needles.iter().any(|needle| haystack.contains(needle))
}

/// Appends one record as a single JSON line, creating the parent directory when missing.
pub fn append_jsonl(path: &str, record: &ReviewRecord) -> Result<(), ReviewLogError> {
    let parent = Path::new(path)
        .parent()
        .filter(|dir| !dir.as_os_str().is_empty());
    if let Some(dir) = parent {
        fs::create_dir_all(dir).map_err(|e| ReviewLogError::Io(e.to_string()))?;
    }
    let line = serde_json::to_string(record).map_err(|e| ReviewLogError::Json(e.to_string()))?;
    let mut file = OpenOptions::new()
        .create(true)
        .append(true)
        .open(path)
        .map_err(|e| ReviewLogError::Io(e.to_string()))?;
    writeln!(file, "{line}").map_err(|e| ReviewLogError::Io(e.to_string()))?;
    file.flush().map_err(|e| ReviewLogError::Io(e.to_string()))
}

/// Reads a JSONL file into records, skipping blank lines.
pub fn load_jsonl(path: &str) -> Result<Vec<ReviewRecord>, ReviewLogError> {
    let text = fs::read_to_string(path).map_err(|e| ReviewLogError::Io(e.to_string()))?;
    let mut records = Vec::new();
    for (index, line) in text.lines().enumerate() {
        let trimmed = line.trim();
        if trimmed.is_empty() {
            continue;
        }
        let record: ReviewRecord = serde_json::from_str(trimmed).map_err(|e| {
            ReviewLogError::Json(format!("failed to parse record at line {}: {e}", index + 1))
        })?;
        records.push(record);
    }
    Ok(records)
}
