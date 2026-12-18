use std::collections::BTreeMap;
use std::collections::HashMap;
use std::error::Error;
use std::fmt;
use std::time::Instant;

use serde::{Deserialize, Serialize};

use crate::client::{ClientError, GenerateOptions, ModelClient};

fn default_match_mode() -> String {
    "contains".to_string()
}

/// One bench prompt together with its expected answer and comparison mode.
#[derive(Deserialize, Debug, Clone)]
pub struct BenchTask {
    pub id: String,
    pub prompt: String,
    pub expected: String,
    /// `exact` or `contains`; defaults to `contains`.
    #[serde(default = "default_match_mode")]
    pub match_mode: String,
}

/// One model configuration exercised by the bench.
#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct BenchCase {
    pub model: String,
    pub num_predict: u32,
    pub temperature: f32,
    pub think: Option<bool>,
}

/// One measured run of a task on a model configuration.
#[derive(Serialize, Debug, Clone)]
pub struct BenchResult {
    pub task_id: String,
    pub model: String,
    pub num_predict: u32,
    pub temperature: f32,
    pub think: Option<bool>,
    pub run: u32,
    pub passed: bool,
    pub latency_s: f64,
    pub eval_count: u64,
    pub cost: f64,
}

/// Aggregated bench numbers for one model.
#[derive(Serialize, Debug, Clone)]
pub struct BenchSummary {
    pub model: String,
    pub runs: u32,
    pub pass_rate: f64,
    pub mean_latency_s: f64,
    pub total_cost: f64,
    pub total_tokens: u64,
}

/// Failure modes of the bench runner.
#[derive(Debug)]
pub enum BenchError {
    Client(ClientError),
    Io(String),
}

impl fmt::Display for BenchError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            BenchError::Client(err) => write!(f, "client failed: {err}"),
            BenchError::Io(message) => write!(f, "io error: {message}"),
        }
    }
}

impl Error for BenchError {
    fn source(&self) -> Option<&(dyn Error + 'static)> {
        match self {
            BenchError::Client(err) => Some(err),
            BenchError::Io(_) => None,
        }
    }
}

impl From<ClientError> for BenchError {
    fn from(err: ClientError) -> Self {
        BenchError::Client(err)
    }
}

fn passes(task: &BenchTask, output: &str) -> bool {
    let got = output.trim();
    let want = task.expected.trim();
    if task.match_mode == "exact" {
        got == want
    } else {
        got.contains(want)
    }
}

/// Runs every task on every case for the given number of repetitions.
pub fn run_bench(
    tasks: &[BenchTask],
    cases: &[BenchCase],
    runs: u32,
    client: &dyn ModelClient,
    model_costs: &HashMap<String, f64>,
) -> Result<Vec<BenchResult>, BenchError> {
    let mut results = Vec::with_capacity(tasks.len() * cases.len() * runs as usize);
    for case in cases {
        let options = GenerateOptions {
            num_predict: Some(case.num_predict),
            temperature: Some(case.temperature),
            num_ctx: None,
            think: case.think,
        };
        let cost_per_1k = model_costs.get(&case.model).copied().unwrap_or(0.0);
        for task in tasks {
            for run in 1..=runs {
                let start = Instant::now();
                let response = client.generate(&case.model, &task.prompt, &options)?;
                let latency_s = start.elapsed().as_secs_f64();
                let eval_count = response.eval_count.unwrap_or(0);
                results.push(BenchResult {
                    task_id: task.id.clone(),
                    model: case.model.clone(),
                    num_predict: case.num_predict,
                    temperature: case.temperature,
                    think: case.think,
                    run,
                    passed: passes(task, &response.response),
                    latency_s,
                    eval_count,
                    cost: eval_count as f64 / 1000.0 * cost_per_1k,
                });
            }
        }
    }
    Ok(results)
}

/// Writes measured runs to a CSV file without prompt or output text.
pub fn write_csv(path: &str, results: &[BenchResult]) -> Result<(), BenchError> {
    let mut writer = csv::Writer::from_path(path).map_err(|e| BenchError::Io(e.to_string()))?;
    for result in results {
        writer
            .serialize(result)
            .map_err(|e| BenchError::Io(e.to_string()))?;
    }
    writer.flush().map_err(|e| BenchError::Io(e.to_string()))?;
    Ok(())
}

/// Aggregates results per model, ordered by model name.
pub fn summarize(results: &[BenchResult]) -> Vec<BenchSummary> {
    let mut groups: BTreeMap<&str, (u32, u32, f64, f64, u64)> = BTreeMap::new();
    for result in results {
        let entry = groups
            .entry(result.model.as_str())
            .or_insert((0, 0, 0.0, 0.0, 0));
        entry.0 += 1;
        if result.passed {
            entry.1 += 1;
        }
        entry.2 += result.latency_s;
        entry.3 += result.cost;
        entry.4 += result.eval_count;
    }
    groups
        .into_iter()
        .map(
            |(model, (runs, passed, latency, cost, tokens))| BenchSummary {
                model: model.to_string(),
                runs,
                pass_rate: if runs == 0 {
                    0.0
                } else {
                    passed as f64 / runs as f64
                },
                mean_latency_s: if runs == 0 {
                    0.0
                } else {
                    latency / runs as f64
                },
                total_cost: cost,
                total_tokens: tokens,
            },
        )
        .collect()
}
