use std::cell::RefCell;
use std::collections::VecDeque;

use hermes_core::{
    Acceptance, ClientError, ContainsVerifier, ContractVerifier, ExecError, GenerateOptions,
    GenerateResponse, ModelClient, ModelProfile, ModelTier, NonEmptyVerifier, Privacy, TaskKind,
    TaskNode, Verifier, execute,
};

struct MockClient {
    responses: RefCell<VecDeque<Result<GenerateResponse, ClientError>>>,
    calls: RefCell<Vec<(String, String, Option<u32>)>>,
}

impl MockClient {
    fn new(responses: Vec<Result<GenerateResponse, ClientError>>) -> Self {
        Self {
            responses: RefCell::new(responses.into()),
            calls: RefCell::new(Vec::new()),
        }
    }
}

impl ModelClient for MockClient {
    fn generate(
        &self,
        model: &str,
        prompt: &str,
        options: &GenerateOptions,
    ) -> Result<GenerateResponse, ClientError> {
        self.calls
            .borrow_mut()
            .push((model.to_string(), prompt.to_string(), options.num_ctx));
        self.responses
            .borrow_mut()
            .pop_front()
            .expect("mock response queue is empty")
    }
}

fn make_response(text: &str) -> GenerateResponse {
    GenerateResponse {
        response: text.to_string(),
        ..Default::default()
    }
}

fn model(name: &str, tier: ModelTier, quality_prior: u8) -> ModelProfile {
    ModelProfile {
        name: name.to_string(),
        tier,
        max_context: 32768,
        cost_per_1k: 0.05,
        privacy_cap: Privacy::Secret,
        quality_prior,
        source: None,
    }
}

fn task(id: &str, depends_on: &[&str]) -> TaskNode {
    TaskNode {
        id: id.to_string(),
        prompt: format!("prompt for {id}"),
        privacy: Privacy::Internal,
        required_context: 4096,
        depends_on: depends_on.iter().map(|s| s.to_string()).collect(),
        min_quality: 10,
        kind: TaskKind::Generic,
        acceptance: Acceptance::default(),
    }
}

#[test]
fn test_executor_passes_dependency_output() {
    let tasks = vec![task("t1", &[]), task("t2", &["t1"])];
    let models = vec![
        model("qwen2.5:1.5b", ModelTier::LocalSmall, 40),
        model("qwen2.5:7b", ModelTier::LocalLarge, 80),
    ];
    let client = MockClient::new(vec![
        Ok(make_response("first")),
        Ok(make_response("second")),
    ]);
    let options = GenerateOptions::default();

    let results = execute(&tasks, &models, &client, &NonEmptyVerifier, &options, None)
        .expect("execution failed");

    assert_eq!(results.len(), 2);
    assert_eq!(results[0].task_id, "t1");
    assert_eq!(results[1].task_id, "t2");
    let calls = client.calls.borrow();
    assert_eq!(calls.len(), 2);
    assert!(calls[1].1.contains("first"));
}

#[test]
fn test_executor_escalates_on_verification_failure() {
    let tasks = vec![task("t1", &[])];
    let models = vec![
        model("qwen2.5:3b", ModelTier::LocalSmall, 40),
        model("qwen2.5:7b", ModelTier::LocalLarge, 80),
    ];
    let client = MockClient::new(vec![Ok(make_response("bad")), Ok(make_response("good"))]);
    let verifier = ContainsVerifier::new("good");
    let options = GenerateOptions::default();

    let results =
        execute(&tasks, &models, &client, &verifier, &options, None).expect("execution failed");

    assert_eq!(results.len(), 1);
    assert_eq!(results[0].model, "qwen2.5:7b");
    assert_eq!(results[0].attempts, 2);
    assert_eq!(results[0].output, "good");
    assert_eq!(client.calls.borrow().len(), 2);
}

#[test]
fn test_executor_missing_dependency_errors() {
    let tasks = vec![task("t1", &["ghost"])];
    let models = vec![model("qwen2.5:7b", ModelTier::LocalLarge, 80)];
    let client = MockClient::new(Vec::new());
    let options = GenerateOptions::default();

    let result = execute(&tasks, &models, &client, &NonEmptyVerifier, &options, None);

    match result {
        Err(ExecError::MissingDependency(id)) => assert_eq!(id, "ghost"),
        other => panic!("expected missing dependency error, got {other:?}"),
    }
    assert!(client.calls.borrow().is_empty());
}

#[test]
fn test_executor_sends_required_context_as_num_ctx() {
    let mut second = task("t2", &[]);
    second.required_context = 16384;
    let tasks = vec![task("t1", &[]), second];
    let models = vec![model("qwen2.5:7b", ModelTier::LocalLarge, 80)];
    let client = MockClient::new(vec![
        Ok(make_response("first")),
        Ok(make_response("second")),
    ]);

    execute(
        &tasks,
        &models,
        &client,
        &NonEmptyVerifier,
        &GenerateOptions::default(),
        None,
    )
    .expect("execution failed");

    let calls = client.calls.borrow();
    assert_eq!(calls[0].2, Some(4096));
    assert_eq!(calls[1].2, Some(16384));
}

#[test]
fn test_generate_options_serializes_num_ctx_only_when_set() {
    let set = GenerateOptions {
        num_predict: Some(8),
        temperature: Some(0.0),
        num_ctx: Some(8192),
        think: None,
    };
    let json = serde_json::to_string(&set).expect("serialize failed");
    assert!(json.contains("\"num_ctx\":8192"), "unexpected json: {json}");

    let unset = serde_json::to_string(&GenerateOptions::default()).expect("serialize failed");
    assert!(!unset.contains("num_ctx"), "unexpected json: {unset}");
}

fn contract_task(id: &str, tokens: &[&str]) -> TaskNode {
    let mut node = task(id, &[]);
    node.acceptance = Acceptance {
        contains: tokens.iter().map(|token| token.to_string()).collect(),
        ..Acceptance::default()
    };
    node
}

#[test]
fn test_contract_verifier_rejects_missing_token() {
    let node = contract_task("t1", &["fn main"]);

    assert_eq!(
        ContractVerifier.verify(&node, "fn run() {}"),
        Err("output is missing required token 'fn main'".to_string())
    );
}

#[test]
fn test_contract_verifier_accepts_compliant_output() {
    let node = contract_task("t1", &["fn main"]);

    assert!(ContractVerifier.verify(&node, "here: fn main() {}").is_ok());
}

#[test]
fn test_contract_verifier_legacy_task_accepts_any_non_empty_output() {
    let node = task("t1", &[]);

    assert!(ContractVerifier.verify(&node, "anything at all").is_ok());
    assert_eq!(
        ContractVerifier.verify(&node, "  \n\t "),
        Err("output is empty".to_string())
    );
}

#[test]
fn test_executor_does_not_escalate_to_equal_or_weaker_model() {
    let tasks = vec![task("t1", &[])];
    let models = vec![
        model("first", ModelTier::LocalSmall, 80),
        model("second", ModelTier::LocalSmall, 80),
        model("third", ModelTier::LocalSmall, 60),
    ];
    let client = MockClient::new(vec![Ok(make_response("bad"))]);
    let verifier = ContainsVerifier::new("good");

    let result = execute(
        &tasks,
        &models,
        &client,
        &verifier,
        &GenerateOptions::default(),
        None,
    );

    match result {
        Err(ExecError::VerificationFailed(_)) => {}
        other => panic!("expected verification failure, got {other:?}"),
    }
    assert_eq!(client.calls.borrow().len(), 1);
}

#[test]
fn test_executor_writes_escalation_trace_row() {
    let path = std::env::temp_dir().join(format!(
        "hermes_escalation_trace_{}.csv",
        std::process::id()
    ));
    let _ = std::fs::remove_file(&path);
    let trace_path = path.to_string_lossy().to_string();
    let tasks = vec![contract_task("t1", &["good"])];
    let models = vec![
        model("weak", ModelTier::LocalSmall, 40),
        model("strong", ModelTier::LocalLarge, 80),
    ];
    let client = MockClient::new(vec![Ok(make_response("bad")), Ok(make_response("good"))]);

    let results = execute(
        &tasks,
        &models,
        &client,
        &ContractVerifier,
        &GenerateOptions::default(),
        Some(trace_path.as_str()),
    )
    .expect("execution failed");

    assert_eq!(results[0].model, "strong");
    assert_eq!(results[0].attempts, 2);
    let text = std::fs::read_to_string(&path).expect("trace file should exist");
    let lines: Vec<&str> = text.lines().collect();
    assert_eq!(lines.len(), 2, "unexpected trace: {text}");
    assert_eq!(
        lines[0],
        "task_id,from_model,to_model,failed_rule,latency_s"
    );
    assert!(
        lines[1].starts_with("t1,weak,strong,"),
        "unexpected row: {}",
        lines[1]
    );
    assert!(
        lines[1].contains("output is missing required token 'good'"),
        "unexpected row: {}",
        lines[1]
    );
    let _ = std::fs::remove_file(&path);
}
