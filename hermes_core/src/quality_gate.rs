//! Dynamic quality gate: check, redo on failure, check again, until a pass or the attempt cap.
//! The gate sees code versions only, never the generating model.

use std::error::Error;
use std::fmt;
use std::path::PathBuf;
use std::process::{Command, Output};

use serde::Serialize;

const MAX_EVIDENCE_CHARS: usize = 2000;

/// One code version under review, identified by version number and workspace root.
#[derive(Clone, Debug)]
pub struct CodeArtifact {
    pub version: u32,
    pub root: PathBuf,
}

/// Outcome of a single check with the evidence it produced.
#[derive(Serialize, Debug)]
pub struct CheckResult {
    pub name: String,
    pub passed: bool,
    pub evidence: String,
}

/// Aggregated outcome of running every check against one code version.
#[derive(Serialize, Debug)]
pub struct QualityReport {
    pub version: u32,
    pub results: Vec<CheckResult>,
    pub passed: bool,
}

/// One reviewable condition over a code artifact.
pub trait Check {
    fn run(&self, artifact: &CodeArtifact) -> CheckResult;
}

/// Runs an external program in a directory without a shell and captures its output.
#[derive(Debug)]
pub struct CommandCheck {
    pub name: String,
    pub program: String,
    pub args: Vec<String>,
    pub cwd: Option<PathBuf>,
}

impl Check for CommandCheck {
    fn run(&self, artifact: &CodeArtifact) -> CheckResult {
        let cwd = self.cwd.clone().unwrap_or_else(|| artifact.root.clone());
        let output = Command::new(&self.program)
            .args(&self.args)
            .current_dir(cwd)
            .output();
        match output {
            Ok(output) => CheckResult {
                name: self.name.clone(),
                passed: output.status.success(),
                evidence: summarize(&output),
            },
            Err(error) => CheckResult {
                name: self.name.clone(),
                passed: false,
                evidence: truncate(format!("failed to spawn {}: {error}", self.program)),
            },
        }
    }
}

fn summarize(output: &Output) -> String {
    let stdout = String::from_utf8_lossy(&output.stdout);
    let stderr = String::from_utf8_lossy(&output.stderr);
    let stdout_text = stdout.trim();
    let stderr_text = stderr.trim();
    let mut evidence = String::new();
    if !stderr_text.is_empty() {
        evidence.push_str("stderr:\n");
        evidence.push_str(stderr_text);
    }
    if !stdout_text.is_empty() {
        if !evidence.is_empty() {
            evidence.push('\n');
        }
        evidence.push_str("stdout:\n");
        evidence.push_str(stdout_text);
    }
    truncate(evidence)
}

fn truncate(text: String) -> String {
    text.chars().take(MAX_EVIDENCE_CHARS).collect()
}

/// Produces the next code version after a failed report.
pub trait Redo {
    fn redo(
        &self,
        artifact: &CodeArtifact,
        report: &QualityReport,
    ) -> Result<CodeArtifact, GateError>;
}

/// Failure modes of the gate loop and of redo implementations.
#[derive(Debug)]
pub enum GateError {
    Redo(String),
    MaxAttempts {
        attempts: u32,
        reports: Vec<QualityReport>,
    },
    Invalid(String),
}

impl fmt::Display for GateError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            GateError::Redo(message) => write!(f, "redo error: {message}"),
            GateError::MaxAttempts { attempts, .. } => {
                write!(f, "no passing version after {attempts} attempts")
            }
            GateError::Invalid(message) => write!(f, "invalid gate input: {message}"),
        }
    }
}

impl Error for GateError {}

/// Ordered set of checks evaluated against one code artifact.
pub struct QualityGate {
    checks: Vec<Box<dyn Check>>,
}

impl QualityGate {
    pub fn new(checks: Vec<Box<dyn Check>>) -> Self {
        QualityGate { checks }
    }

    /// Runs every check in order and collects the reports.
    pub fn run(&self, artifact: &CodeArtifact) -> QualityReport {
        let results: Vec<CheckResult> = self
            .checks
            .iter()
            .map(|check| check.run(artifact))
            .collect();
        let passed = results.iter().all(|result| result.passed);
        QualityReport {
            version: artifact.version,
            results,
            passed,
        }
    }
}

/// Reviews, redoes on failure, and reviews again until a pass or `max_attempts` reports.
pub fn run_until_pass(
    gate: &QualityGate,
    artifact: CodeArtifact,
    redo: &dyn Redo,
    max_attempts: u32,
) -> Result<(CodeArtifact, Vec<QualityReport>), GateError> {
    if max_attempts == 0 {
        return Err(GateError::Invalid(
            "max_attempts must be at least 1".to_string(),
        ));
    }
    let mut reports = Vec::new();
    let mut current = artifact;
    let mut attempt = 1;
    loop {
        let report = gate.run(&current);
        let passed = report.passed;
        reports.push(report);
        if passed {
            return Ok((current, reports));
        }
        if attempt >= max_attempts {
            return Err(GateError::MaxAttempts {
                attempts: max_attempts,
                reports,
            });
        }
        let last = reports.last().expect("report was just pushed");
        current = redo.redo(&current, last)?;
        attempt += 1;
    }
}
