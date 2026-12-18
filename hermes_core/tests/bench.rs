use std::collections::HashMap;

use hermes_core::{
    BenchCase, BenchResult, BenchTask, ClientError, GenerateOptions, GenerateResponse, ModelClient,
    run_bench, summarize, write_csv,
};

struct MockClient {
    output: String,
    eval_count: u64,
}

impl MockClient {
    fn new(output: &str, eval_count: u64) -> Self {
        Self {
            output: output.to_string(),
            eval_count,
        }
    }
}

impl ModelClient for MockClient {
    fn generate(
        &self,
        _model: &str,
        _prompt: &str,
        _options: &GenerateOptions,
    ) -> Result<GenerateResponse, ClientError> {
        Ok(GenerateResponse {
            response: self.output.clone(),
            eval_count: Some(self.eval_count),
            ..Default::default()
        })
    }
}

fn task(id: &str, expected: &str, match_mode: &str) -> BenchTask {
    BenchTask {
        id: id.to_string(),
        prompt: format!("prompt for {id}"),
        expected: expected.to_string(),
        match_mode: match_mode.to_string(),
    }
}

fn case(model: &str, num_predict: u32, temperature: f32) -> BenchCase {
    BenchCase {
        model: model.to_string(),
        num_predict,
        temperature,
        think: None,
    }
}

fn result(model: &str, run: u32, passed: bool, latency_s: f64, cost: f64) -> BenchResult {
    BenchResult {
        task_id: "t1".to_string(),
        model: model.to_string(),
        num_predict: 64,
        temperature: 0.0,
        think: None,
        run,
        passed,
        latency_s,
        eval_count: 100,
        cost,
    }
}

#[test]
fn test_contains_pass() {
    let tasks = vec![task("en_ok", "OK", "contains")];
    let cases = vec![case("qwen2.5:3b", 64, 0.0)];
    let client = MockClient::new("OK", 100);

    let results = run_bench(&tasks, &cases, 1, &client, &HashMap::new()).expect("bench run failed");

    assert_eq!(results.len(), 1);
    assert!(results[0].passed);
    assert_eq!(results[0].eval_count, 100);
    assert_eq!(results[0].run, 1);
}

#[test]
fn test_exact_fail() {
    let tasks = vec![task("en_ok", "OK", "exact")];
    let cases = vec![case("qwen2.5:3b", 64, 0.0)];
    let client = MockClient::new("OK, done", 100);

    let results = run_bench(&tasks, &cases, 1, &client, &HashMap::new()).expect("bench run failed");

    assert_eq!(results.len(), 1);
    assert!(!results[0].passed);
}

#[test]
fn test_cost_calculation() {
    let tasks = vec![task("en_ok", "OK", "contains")];
    let cases = vec![case("qwen2.5:3b", 64, 0.0)];
    let client = MockClient::new("OK", 100);
    let mut costs = HashMap::new();
    costs.insert("qwen2.5:3b".to_string(), 0.1);

    let results = run_bench(&tasks, &cases, 1, &client, &costs).expect("bench run failed");

    assert!((results[0].cost - 0.01).abs() < 1e-9);
}

#[test]
fn test_summarize() {
    let results = vec![
        result("model-a", 1, true, 1.0, 0.01),
        result("model-a", 2, false, 3.0, 0.02),
        result("model-b", 1, true, 0.5, 0.03),
        result("model-b", 2, true, 0.7, 0.04),
    ];

    let summary = summarize(&results);

    assert_eq!(summary.len(), 2);
    let a = summary
        .iter()
        .find(|s| s.model == "model-a")
        .expect("model-a missing");
    assert_eq!(a.runs, 2);
    assert!((a.pass_rate - 0.5).abs() < 1e-9);
    assert!((a.mean_latency_s - 2.0).abs() < 1e-9);
    assert!((a.total_cost - 0.03).abs() < 1e-9);
    assert_eq!(a.total_tokens, 200);

    let b = summary
        .iter()
        .find(|s| s.model == "model-b")
        .expect("model-b missing");
    assert_eq!(b.runs, 2);
    assert!((b.pass_rate - 1.0).abs() < 1e-9);
    assert!((b.mean_latency_s - 0.6).abs() < 1e-9);
    assert!((b.total_cost - 0.07).abs() < 1e-9);
    assert_eq!(b.total_tokens, 200);
}

#[test]
fn test_write_csv_header() {
    let path = std::env::temp_dir().join(format!("hermes_bench_{}.csv", std::process::id()));
    let path_text = path.to_string_lossy().to_string();
    let results = vec![result("model-a", 1, true, 0.5, 0.01)];

    write_csv(&path_text, &results).expect("write_csv failed");
    let content = std::fs::read_to_string(&path).expect("read back failed");
    std::fs::remove_file(&path).ok();

    let header = content.lines().next().expect("csv is empty");
    assert_eq!(
        header,
        "task_id,model,num_predict,temperature,think,run,passed,latency_s,eval_count,cost"
    );
}
