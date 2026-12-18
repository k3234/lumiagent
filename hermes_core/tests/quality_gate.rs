use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};

use hermes_core::{
    Check, CheckResult, CodeArtifact, CommandCheck, GateError, QualityGate, QualityReport, Redo,
    run_until_pass,
};

struct FakeCheck {
    name: String,
    pass_on_attempts: Vec<bool>,
    calls: Arc<AtomicUsize>,
}

impl Check for FakeCheck {
    fn run(&self, _artifact: &CodeArtifact) -> CheckResult {
        let index = self.calls.fetch_add(1, Ordering::SeqCst);
        let passed = self.pass_on_attempts.get(index).copied().unwrap_or(false);
        CheckResult {
            name: self.name.clone(),
            passed,
            evidence: format!("attempt {index}"),
        }
    }
}

struct FakeRedo {
    versions: Vec<u32>,
    calls: AtomicUsize,
}

impl Redo for FakeRedo {
    fn redo(
        &self,
        artifact: &CodeArtifact,
        _report: &QualityReport,
    ) -> Result<CodeArtifact, GateError> {
        let index = self.calls.fetch_add(1, Ordering::SeqCst);
        let version = self
            .versions
            .get(index)
            .copied()
            .ok_or_else(|| GateError::Redo("no version left".to_string()))?;
        Ok(CodeArtifact {
            version,
            root: artifact.root.clone(),
        })
    }
}

fn artifact(version: u32) -> CodeArtifact {
    CodeArtifact {
        version,
        root: std::env::temp_dir(),
    }
}

#[test]
fn test_pass_first_attempt() {
    let calls = Arc::new(AtomicUsize::new(0));
    let gate = QualityGate::new(vec![Box::new(FakeCheck {
        name: "fake".to_string(),
        pass_on_attempts: vec![true],
        calls: Arc::clone(&calls),
    })]);
    let redo = FakeRedo {
        versions: vec![2],
        calls: AtomicUsize::new(0),
    };

    let (final_artifact, reports) =
        run_until_pass(&gate, artifact(1), &redo, 3).expect("should pass on the first attempt");

    assert_eq!(reports.len(), 1);
    assert!(reports[0].passed);
    assert_eq!(reports[0].version, 1);
    assert_eq!(final_artifact.version, 1);
    assert_eq!(calls.load(Ordering::SeqCst), 1);
    assert_eq!(redo.calls.load(Ordering::SeqCst), 0);
}

#[test]
fn test_fail_then_pass() {
    let calls = Arc::new(AtomicUsize::new(0));
    let gate = QualityGate::new(vec![Box::new(FakeCheck {
        name: "fake".to_string(),
        pass_on_attempts: vec![false, true],
        calls: Arc::clone(&calls),
    })]);
    let redo = FakeRedo {
        versions: vec![2],
        calls: AtomicUsize::new(0),
    };

    let (final_artifact, reports) =
        run_until_pass(&gate, artifact(1), &redo, 3).expect("should pass on the second attempt");

    assert_eq!(reports.len(), 2);
    assert!(!reports[0].passed);
    assert!(reports[1].passed);
    assert_eq!(reports[1].version, 2);
    assert_eq!(final_artifact.version, 2);
    assert!(final_artifact.version > 1);
    assert_eq!(redo.calls.load(Ordering::SeqCst), 1);
    assert_eq!(calls.load(Ordering::SeqCst), 2);
}

#[test]
fn test_max_attempts() {
    let calls = Arc::new(AtomicUsize::new(0));
    let gate = QualityGate::new(vec![Box::new(FakeCheck {
        name: "fake".to_string(),
        pass_on_attempts: vec![false, false, false],
        calls: Arc::clone(&calls),
    })]);
    let redo = FakeRedo {
        versions: vec![2, 3],
        calls: AtomicUsize::new(0),
    };

    let error =
        run_until_pass(&gate, artifact(1), &redo, 2).expect_err("should run out of attempts");

    match error {
        GateError::MaxAttempts { attempts, reports } => {
            assert_eq!(attempts, 2);
            assert_eq!(reports.len(), 2);
        }
        other => panic!("unexpected error: {other}"),
    }
    assert_eq!(calls.load(Ordering::SeqCst), 2);
    assert_eq!(redo.calls.load(Ordering::SeqCst), 1);
}

#[test]
fn test_max_attempts_zero() {
    let calls = Arc::new(AtomicUsize::new(0));
    let gate = QualityGate::new(vec![Box::new(FakeCheck {
        name: "fake".to_string(),
        pass_on_attempts: vec![true],
        calls: Arc::clone(&calls),
    })]);
    let redo = FakeRedo {
        versions: vec![2],
        calls: AtomicUsize::new(0),
    };

    let error = run_until_pass(&gate, artifact(1), &redo, 0).expect_err("zero attempts is invalid");

    assert!(matches!(error, GateError::Invalid(_)));
    assert_eq!(calls.load(Ordering::SeqCst), 0);
    assert_eq!(redo.calls.load(Ordering::SeqCst), 0);
}

#[test]
fn test_command_check_success_failure() {
    let root = std::env::temp_dir();
    let artifact = CodeArtifact {
        version: 1,
        root: root.clone(),
    };
    let success = CommandCheck {
        name: "rustc-version".to_string(),
        program: "rustc".to_string(),
        args: vec!["--version".to_string()],
        cwd: None,
    };
    let failure = CommandCheck {
        name: "rustc-bad-flag".to_string(),
        program: "rustc".to_string(),
        args: vec!["--definitely-invalid-flag".to_string()],
        cwd: Some(root),
    };

    let ok = success.run(&artifact);
    let bad = failure.run(&artifact);

    assert!(ok.passed, "unexpected evidence: {}", ok.evidence);
    assert!(ok.evidence.contains("rustc"));
    assert!(!bad.passed);
    assert!(!bad.evidence.is_empty());
}
