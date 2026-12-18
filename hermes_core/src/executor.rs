use std::collections::HashMap;
use std::error::Error;
use std::fmt;
use std::time::Instant;

use serde::Serialize;

use crate::acceptance::{Acceptance, check};
use crate::allocator::{AllocError, Allocator};
use crate::client::{ClientError, GenerateOptions, ModelClient};
use crate::model::ModelProfile;
use crate::task::TaskNode;

/// Maximum number of ranked models tried for a single task.
const MAX_ATTEMPTS: u32 = 2;

/// Outcome of one successfully executed task.
#[derive(Serialize, Debug, Clone)]
pub struct ExecutionResult {
    pub task_id: String,
    pub model: String,
    pub output: String,
    pub attempts: u32,
}

/// Failure modes of the executor.
#[derive(Debug)]
pub enum ExecError {
    Alloc(AllocError),
    Client(ClientError),
    VerificationFailed(String),
    MissingDependency(String),
    Trace(String),
    Cycle,
}

impl fmt::Display for ExecError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ExecError::Alloc(err) => write!(f, "allocation failed: {err}"),
            ExecError::Client(err) => write!(f, "client failed: {err}"),
            ExecError::VerificationFailed(message) => {
                write!(f, "verification failed: {message}")
            }
            ExecError::MissingDependency(id) => write!(f, "missing dependency '{id}'"),
            ExecError::Trace(message) => write!(f, "trace write failed: {message}"),
            ExecError::Cycle => write!(f, "task graph contains a cycle"),
        }
    }
}

impl Error for ExecError {
    fn source(&self) -> Option<&(dyn Error + 'static)> {
        match self {
            ExecError::Alloc(err) => Some(err),
            ExecError::Client(err) => Some(err),
            _ => None,
        }
    }
}

impl From<AllocError> for ExecError {
    fn from(err: AllocError) -> Self {
        ExecError::Alloc(err)
    }
}

impl From<ClientError> for ExecError {
    fn from(err: ClientError) -> Self {
        ExecError::Client(err)
    }
}

/// Accepts or rejects a raw model output.
pub trait Verifier {
    fn verify(&self, task: &TaskNode, output: &str) -> Result<(), String>;
}

/// Accepts any output that is not blank.
pub struct NonEmptyVerifier;

impl Verifier for NonEmptyVerifier {
    fn verify(&self, _task: &TaskNode, output: &str) -> Result<(), String> {
        if output.trim().is_empty() {
            Err("output is empty".to_string())
        } else {
            Ok(())
        }
    }
}

/// Accepts any output containing the needle string.
pub struct ContainsVerifier {
    needle: String,
}

impl ContainsVerifier {
    pub fn new(needle: impl Into<String>) -> Self {
        Self {
            needle: needle.into(),
        }
    }
}

impl Verifier for ContainsVerifier {
    fn verify(&self, _task: &TaskNode, output: &str) -> Result<(), String> {
        if output.contains(&self.needle) {
            Ok(())
        } else {
            Err(format!("output does not contain '{}'", self.needle))
        }
    }
}

/// Checks outputs against the task acceptance contract and falls back to non-empty.
pub struct ContractVerifier;

fn acceptance_is_empty(acceptance: &Acceptance) -> bool {
    acceptance.contains.is_empty() && acceptance.numeric.is_none() && acceptance.max_chars.is_none()
}

impl Verifier for ContractVerifier {
    fn verify(&self, task: &TaskNode, output: &str) -> Result<(), String> {
        if acceptance_is_empty(&task.acceptance) {
            return NonEmptyVerifier.verify(task, output);
        }
        check(&task.acceptance, output)
    }
}

const NEW: u8 = 0;
const ACTIVE: u8 = 1;
const DONE: u8 = 2;

fn visit(
    idx: usize,
    tasks: &[TaskNode],
    index: &HashMap<&str, usize>,
    marks: &mut [u8],
    order: &mut Vec<usize>,
) -> Result<(), ExecError> {
    match marks[idx] {
        DONE => return Ok(()),
        ACTIVE => return Err(ExecError::Cycle),
        _ => {}
    }
    marks[idx] = ACTIVE;
    for dep in &tasks[idx].depends_on {
        let dep_idx = *index
            .get(dep.as_str())
            .ok_or_else(|| ExecError::MissingDependency(dep.clone()))?;
        visit(dep_idx, tasks, index, marks, order)?;
    }
    marks[idx] = DONE;
    order.push(idx);
    Ok(())
}

/// Orders task indices so that every dependency precedes its dependents.
fn topo_order(tasks: &[TaskNode]) -> Result<Vec<usize>, ExecError> {
    let index: HashMap<&str, usize> = tasks
        .iter()
        .enumerate()
        .map(|(i, task)| (task.id.as_str(), i))
        .collect();
    let mut marks = vec![NEW; tasks.len()];
    let mut order = Vec::with_capacity(tasks.len());
    for idx in 0..tasks.len() {
        visit(idx, tasks, &index, &mut marks, &mut order)?;
    }
    Ok(order)
}

fn build_prompt(task: &TaskNode, outputs: &HashMap<String, String>) -> String {
    if task.depends_on.is_empty() {
        return task.prompt.clone();
    }
    let parts: Vec<String> = task
        .depends_on
        .iter()
        .filter_map(|id| outputs.get(id).map(|output| format!("{id}: {output}")))
        .collect();
    format!("{}\n\nContext:\n{}", task.prompt, parts.join("\n"))
}

/// Appends one escalation row to the trace CSV, writing the header on first use.
fn write_trace_row(
    path: &str,
    task_id: &str,
    from_model: &str,
    to_model: &str,
    failed_rule: &str,
    latency_s: f64,
) -> Result<(), ExecError> {
    let needs_header = match std::fs::metadata(path) {
        Ok(meta) => meta.len() == 0,
        Err(_) => true,
    };
    let file = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(path)
        .map_err(|err| ExecError::Trace(err.to_string()))?;
    let mut writer = csv::WriterBuilder::new()
        .has_headers(false)
        .from_writer(file);
    if needs_header {
        writer
            .write_record([
                "task_id",
                "from_model",
                "to_model",
                "failed_rule",
                "latency_s",
            ])
            .map_err(|err| ExecError::Trace(err.to_string()))?;
    }
    let latency = format!("{latency_s:.3}");
    writer
        .write_record([task_id, from_model, to_model, failed_rule, latency.as_str()])
        .map_err(|err| ExecError::Trace(err.to_string()))?;
    writer
        .flush()
        .map_err(|err| ExecError::Trace(err.to_string()))
}

/// Executes tasks in dependency order, escalating only to strictly stronger models.
pub fn execute(
    tasks: &[TaskNode],
    models: &[ModelProfile],
    client: &dyn ModelClient,
    verifier: &dyn Verifier,
    options: &GenerateOptions,
    trace_path: Option<&str>,
) -> Result<Vec<ExecutionResult>, ExecError> {
    let order = topo_order(tasks)?;
    let mut outputs: HashMap<String, String> = HashMap::new();
    let mut results: Vec<ExecutionResult> = Vec::with_capacity(tasks.len());
    for idx in order {
        let task = &tasks[idx];
        let prompt = build_prompt(task, &outputs);
        let eligible = Allocator::rank_eligible(task, models);
        if eligible.is_empty() {
            return Err(AllocError::NoEligibleModel(task.id.clone()).into());
        }
        let mut attempts = 0;
        let mut failed_prior: Option<u8> = None;
        let mut verify_error: Option<String> = None;
        let mut client_error: Option<ClientError> = None;
        let mut accepted: Option<(String, String)> = None;
        let mut task_options = *options;
        // Match the runtime context window to the allocation decision.
        task_options.num_ctx = Some(task.required_context.min(u32::MAX as u64) as u32);
        for (index, model) in eligible.iter().enumerate() {
            if failed_prior.is_some_and(|prior| model.quality_prior <= prior) {
                continue;
            }
            if attempts >= MAX_ATTEMPTS {
                break;
            }
            attempts += 1;
            let started = Instant::now();
            let outcome = client.generate(&model.name, &prompt, &task_options);
            let latency_s = started.elapsed().as_secs_f64();
            let failed_rule = match outcome {
                Ok(response) => match verifier.verify(task, &response.response) {
                    Ok(()) => {
                        accepted = Some((model.name.clone(), response.response));
                        break;
                    }
                    Err(message) => {
                        verify_error = Some(message.clone());
                        message
                    }
                },
                Err(err) => {
                    let message = format!("client_error: {err}");
                    client_error = Some(err);
                    message
                }
            };
            failed_prior = Some(model.quality_prior);
            let next_model = if attempts < MAX_ATTEMPTS {
                eligible[index + 1..]
                    .iter()
                    .find(|candidate| candidate.quality_prior > model.quality_prior)
                    .copied()
            } else {
                None
            };
            if let (Some(path), Some(next)) = (trace_path, next_model) {
                write_trace_row(
                    path,
                    &task.id,
                    &model.name,
                    &next.name,
                    &failed_rule,
                    latency_s,
                )?;
            }
        }
        let (model, output) = match accepted {
            Some(pair) => pair,
            None => {
                if let Some(message) = verify_error {
                    return Err(ExecError::VerificationFailed(message));
                }
                if let Some(err) = client_error {
                    return Err(err.into());
                }
                return Err(AllocError::NoEligibleModel(task.id.clone()).into());
            }
        };
        outputs.insert(task.id.clone(), output.clone());
        results.push(ExecutionResult {
            task_id: task.id.clone(),
            model,
            output,
            attempts,
        });
    }
    Ok(results)
}
