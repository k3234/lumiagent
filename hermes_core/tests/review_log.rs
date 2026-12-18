use std::sync::atomic::{AtomicU32, Ordering};

use hermes_core::{ReviewRecord, append_jsonl, classify_error, load_jsonl};

static COUNTER: AtomicU32 = AtomicU32::new(0);

fn temp_path(stem: &str) -> std::path::PathBuf {
    let unique = COUNTER.fetch_add(1, Ordering::SeqCst);
    std::env::temp_dir().join(format!(
        "hermes_review_{}_{unique}_{stem}",
        std::process::id()
    ))
}

fn record(task_id: &str, attempt: u32) -> ReviewRecord {
    ReviewRecord {
        task_id: task_id.to_string(),
        model: "qwen2.5:7b".to_string(),
        attempt,
        error_class: "compile_borrow".to_string(),
        evidence: "error[E0499]".to_string(),
        fix: "split the borrow".to_string(),
        accepted: attempt > 1,
        tests_passed: attempt > 1,
    }
}

#[test]
fn test_classify_error() {
    assert_eq!(
        classify_error("error[E0499]: cannot borrow `v` as mutable more than once"),
        "compile_borrow"
    );
    assert_eq!(
        classify_error("error[E0382]: use of moved value: `x`"),
        "compile_borrow"
    );
    assert_eq!(
        classify_error("error[E0505]: cannot move out of `x` because it is borrowed"),
        "compile_borrow"
    );
    assert_eq!(
        classify_error("error[E0597]: `x` does not live long enough"),
        "compile_borrow"
    );
    assert_eq!(
        classify_error("error[E0061]: this function takes 2 arguments but 1 was supplied"),
        "compile_type"
    );
    assert_eq!(
        classify_error("error[E0308]: mismatched types"),
        "compile_type"
    );
    assert_eq!(
        classify_error("error[E0277]: the trait bound `T: Copy` is not satisfied"),
        "compile_type"
    );
    assert_eq!(
        classify_error("error[E0432]: unresolved import `crate::missing`"),
        "compile_missing_import"
    );
    assert_eq!(
        classify_error("error[E0463]: can't find crate for `foo`"),
        "compile_missing_import"
    );
    assert_eq!(
        classify_error("error[E0425]: cannot find value `x` in this scope"),
        "compile_name"
    );
    assert_eq!(
        classify_error("thread 'main' panicked at src/lib.rs:21:9"),
        "test_failure"
    );
    assert_eq!(
        classify_error("test result: FAILED. 2 passed; 1 failed"),
        "test_failure"
    );
    assert_eq!(
        classify_error(
            "warning: needless range loop\n  = note: `#[warn(clippy::needless_range_loop)]`"
        ),
        "clippy"
    );
    assert_eq!(classify_error("Diff in /work/src/main.rs:12:"), "fmt");
    assert_eq!(classify_error("rustfmt could not parse the file"), "fmt");
    assert_eq!(classify_error("something unrelated happened"), "unknown");
}

#[test]
fn test_append_and_load() {
    let path = temp_path("append.jsonl");
    let path_text = path.to_string_lossy().to_string();
    let first = record("t1", 1);
    let second = record("t1", 2);

    append_jsonl(&path_text, &first).expect("first append failed");
    append_jsonl(&path_text, &second).expect("second append failed");
    let loaded = load_jsonl(&path_text).expect("load failed");
    std::fs::remove_file(&path).ok();

    assert_eq!(loaded.len(), 2);
    assert_eq!(loaded[0], first);
    assert_eq!(loaded[1], second);
    assert_eq!(loaded[1].task_id, "t1");
    assert_eq!(loaded[1].attempt, 2);
    assert!(loaded[1].accepted);
    assert!(loaded[1].tests_passed);
    assert!(!loaded[0].accepted);
    assert!(!loaded[0].tests_passed);
}

#[test]
fn test_append_creates_parent_dir() {
    let dir = temp_path("nested");
    let path = dir.join("deep").join("records.jsonl");
    let path_text = path.to_string_lossy().to_string();

    append_jsonl(&path_text, &record("t2", 1)).expect("append failed");
    assert!(path.exists());
    assert_eq!(load_jsonl(&path_text).expect("load failed").len(), 1);
    std::fs::remove_dir_all(&dir).ok();
}

#[test]
fn test_load_reports_line_number() {
    let path = temp_path("bad.jsonl");
    let path_text = path.to_string_lossy().to_string();
    let valid = serde_json::to_string(&record("t3", 1)).expect("serialize failed");
    std::fs::write(&path, format!("{valid}\nnot-json\n")).expect("write failed");

    let error = load_jsonl(&path_text).expect_err("should fail");
    std::fs::remove_file(&path).ok();
    assert!(
        error.to_string().contains("line 2"),
        "unexpected error: {error}"
    );
}
