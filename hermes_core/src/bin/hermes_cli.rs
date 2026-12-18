use std::collections::HashMap;
use std::path::Path;
use std::process::ExitCode;
use std::time::Duration;

use hermes_core::tuner::TuneArm;
use hermes_core::{
    Allocator, ArmObservation, BenchCase, BenchTask, GenerateOptions, Metrics, ModelProfile,
    ModelTier, NonEmptyVerifier, OllamaClient, ProbeClient, ScoreConfig, TaskNode, TrialOutcome,
    TuneConfig, TuneRow, Ucb1, aggregate, control_trace, derive_config, execute, holdout_gate,
    merge_profile, rank, reward, run_bench, summarize, write_control_csv, write_csv,
    write_tune_csv,
};

const ENV_BASE_URL: &str = "HERMES_OLLAMA_URL";
const USAGE: &str = "usage:\n  hermes_cli allocate <tasks.json> <models.json>\n  hermes_cli run <tasks.json> <models.json>\n  hermes_cli probe <models.json>\n  hermes_cli score <metrics.json> [config.json]\n  hermes_cli bench <tasks.json> <models.json> <out.csv> [--runs N] [--num-predict N] [--temperature F] [--think true|false]\n  hermes_cli tune <bench_tasks.json> <models.json> <out.csv> [--model NAME] [--rounds N] [--exploration F] [--num-predicts 16,32,64,128] [--temperatures 0.0,0.2] [--seeds N] [--think true|false]\n  hermes_cli control <tune_rows.csv> <out.csv> [--delta 0.1] [--pressure-cap 1.0] [--budget-factor 1.5] [--floor 0.6] [--holdout-seed N]";
const TIMEOUT: Duration = Duration::from_secs(120);
const MAX_SEEDS: u32 = 20;

fn parse_num_predicts(text: &str) -> Option<Vec<u32>> {
    text.split(',')
        .map(|part| part.trim().parse().ok())
        .collect()
}

fn parse_temperatures(text: &str) -> Option<Vec<f32>> {
    text.split(',')
        .map(|part| part.trim().parse().ok())
        .collect()
}

fn parse_think(text: &str) -> Option<bool> {
    match text.trim() {
        "true" => Some(true),
        "false" => Some(false),
        _ => None,
    }
}

fn read_json<T: serde::de::DeserializeOwned>(path: &Path) -> Result<T, String> {
    let text = std::fs::read_to_string(path)
        .map_err(|e| format!("failed to read {}: {e}", path.display()))?;
    serde_json::from_str(&text).map_err(|e| format!("failed to parse {}: {e}", path.display()))
}

fn load_inputs(
    tasks_path: &str,
    models_path: &str,
) -> Result<(Vec<TaskNode>, Vec<ModelProfile>), String> {
    let tasks: Vec<TaskNode> = read_json(Path::new(tasks_path))?;
    let models: Vec<ModelProfile> = read_json(Path::new(models_path))?;
    Ok((tasks, models))
}

fn pretty_json<T: serde::Serialize>(value: &T) -> Result<String, String> {
    serde_json::to_string_pretty(value).map_err(|e| format!("failed to serialize output: {e}"))
}

fn allocate(args: &[String]) -> ExitCode {
    if args.len() != 2 {
        eprintln!("{USAGE}");
        return ExitCode::from(2);
    }
    let run = || -> Result<String, String> {
        let (tasks, models) = load_inputs(&args[0], &args[1])?;
        let assignments = Allocator::allocate(&tasks, &models).map_err(|e| e.to_string())?;
        pretty_json(&assignments)
    };
    match run() {
        Ok(text) => {
            println!("{text}");
            ExitCode::SUCCESS
        }
        Err(message) => {
            eprintln!("error: {message}");
            ExitCode::FAILURE
        }
    }
}

fn run_tasks(args: &[String]) -> ExitCode {
    if args.len() != 2 {
        eprintln!("{USAGE}");
        return ExitCode::from(2);
    }
    let base_url = match std::env::var(ENV_BASE_URL) {
        Ok(value) if !value.trim().is_empty() => value,
        _ => {
            eprintln!(
                "error: environment variable {ENV_BASE_URL} is not set\n\
                 hint: export {ENV_BASE_URL} with your local Ollama endpoint, then retry"
            );
            return ExitCode::from(2);
        }
    };
    let run = || -> Result<String, String> {
        let (tasks, models) = load_inputs(&args[0], &args[1])?;
        let client = OllamaClient::new(base_url, TIMEOUT);
        let verifier = NonEmptyVerifier;
        let options = GenerateOptions {
            num_predict: Some(128),
            temperature: Some(0.0),
            num_ctx: None,
            think: None,
        };
        let results = execute(&tasks, &models, &client, &verifier, &options, None)
            .map_err(|e| e.to_string())?;
        pretty_json(&results)
    };
    match run() {
        Ok(text) => {
            println!("{text}");
            ExitCode::SUCCESS
        }
        Err(message) => {
            eprintln!("error: {message}");
            ExitCode::FAILURE
        }
    }
}

fn probe(args: &[String]) -> ExitCode {
    if args.len() != 1 {
        eprintln!("{USAGE}");
        return ExitCode::from(2);
    }
    let base_url = match std::env::var(ENV_BASE_URL) {
        Ok(value) if !value.trim().is_empty() => value,
        _ => {
            eprintln!(
                "error: environment variable {ENV_BASE_URL} is not set\n\
                 hint: export {ENV_BASE_URL} with your local Ollama endpoint, then retry"
            );
            return ExitCode::from(2);
        }
    };
    let run = || -> Result<String, String> {
        let models: Vec<ModelProfile> = read_json(Path::new(&args[0]))?;
        let client = ProbeClient::new(base_url, TIMEOUT);
        let mut merged = Vec::with_capacity(models.len());
        for profile in &models {
            if profile.tier == ModelTier::Cloud {
                merged.push(profile.clone());
                continue;
            }
            let probed = client
                .show_model(&profile.name)
                .map_err(|e| format!("failed to probe {}: {e}", profile.name))?;
            merged.push(merge_profile(profile, &probed));
        }
        pretty_json(&merged)
    };
    match run() {
        Ok(text) => {
            println!("{text}");
            ExitCode::SUCCESS
        }
        Err(message) => {
            eprintln!("error: {message}");
            ExitCode::FAILURE
        }
    }
}

fn score_candidates(args: &[String]) -> ExitCode {
    if args.is_empty() || args.len() > 2 {
        eprintln!("{USAGE}");
        return ExitCode::from(2);
    }
    let run = || -> Result<String, String> {
        let metrics: Vec<Metrics> = read_json(Path::new(&args[0]))?;
        let config: ScoreConfig = match args.get(1) {
            Some(path) => read_json(Path::new(path))?,
            None => ScoreConfig::default(),
        };
        let ranked = rank(&metrics, &config);
        pretty_json(&ranked)
    };
    match run() {
        Ok(text) => {
            println!("{text}");
            ExitCode::SUCCESS
        }
        Err(message) => {
            eprintln!("error: {message}");
            ExitCode::FAILURE
        }
    }
}

fn bench(args: &[String]) -> ExitCode {
    let mut positional: Vec<&str> = Vec::new();
    let mut runs: u32 = 5;
    let mut num_predict: u32 = 64;
    let mut temperature: f32 = 0.0;
    let mut think: Option<bool> = None;
    let mut index = 0;
    while index < args.len() {
        let arg = args[index].as_str();
        match arg {
            "--runs" => {
                index += 1;
                match args.get(index).and_then(|value| value.parse::<u32>().ok()) {
                    Some(value) => runs = value,
                    None => {
                        eprintln!("error: --runs expects an unsigned integer");
                        return ExitCode::from(2);
                    }
                }
            }
            "--num-predict" => {
                index += 1;
                match args.get(index).and_then(|value| value.parse::<u32>().ok()) {
                    Some(value) => num_predict = value,
                    None => {
                        eprintln!("error: --num-predict expects an unsigned integer");
                        return ExitCode::from(2);
                    }
                }
            }
            "--temperature" => {
                index += 1;
                match args.get(index).and_then(|value| value.parse::<f32>().ok()) {
                    Some(value) => temperature = value,
                    None => {
                        eprintln!("error: --temperature expects a number");
                        return ExitCode::from(2);
                    }
                }
            }
            "--think" => {
                index += 1;
                match args
                    .get(index)
                    .and_then(|value| parse_think(value.as_str()))
                {
                    Some(value) => think = Some(value),
                    None => {
                        eprintln!("error: --think expects true or false");
                        return ExitCode::from(2);
                    }
                }
            }
            other if other.starts_with("--") => {
                eprintln!("error: unknown option {other}");
                eprintln!("{USAGE}");
                return ExitCode::from(2);
            }
            other => positional.push(other),
        }
        index += 1;
    }
    if positional.len() != 3 {
        eprintln!("{USAGE}");
        return ExitCode::from(2);
    }
    let base_url = match std::env::var(ENV_BASE_URL) {
        Ok(value) if !value.trim().is_empty() => value,
        _ => {
            eprintln!(
                "error: environment variable {ENV_BASE_URL} is not set\n\
                 hint: export {ENV_BASE_URL} with your local Ollama endpoint, then retry"
            );
            return ExitCode::from(2);
        }
    };
    let run = || -> Result<String, String> {
        let tasks: Vec<BenchTask> = read_json(Path::new(positional[0]))?;
        let models: Vec<ModelProfile> = read_json(Path::new(positional[1]))?;
        let cases: Vec<BenchCase> = models
            .iter()
            .filter(|profile| profile.tier != ModelTier::Cloud)
            .map(|profile| BenchCase {
                model: profile.name.clone(),
                num_predict,
                temperature,
                think,
            })
            .collect();
        let costs: HashMap<String, f64> = models
            .iter()
            .map(|profile| (profile.name.clone(), profile.cost_per_1k))
            .collect();
        let client = OllamaClient::new(base_url.clone(), TIMEOUT);
        let results =
            run_bench(&tasks, &cases, runs, &client, &costs).map_err(|e| e.to_string())?;
        write_csv(positional[2], &results).map_err(|e| e.to_string())?;
        pretty_json(&summarize(&results))
    };
    match run() {
        Ok(text) => {
            println!("{text}");
            ExitCode::SUCCESS
        }
        Err(message) => {
            eprintln!("error: {message}");
            ExitCode::FAILURE
        }
    }
}

fn run_trial(
    client: &OllamaClient,
    tasks: &[BenchTask],
    costs: &HashMap<String, f64>,
    model: &str,
    arm: TuneArm,
    think: Option<bool>,
) -> Result<TrialOutcome, String> {
    let cases = vec![BenchCase {
        model: model.to_string(),
        num_predict: arm.num_predict,
        temperature: arm.temperature,
        think,
    }];
    let results = run_bench(tasks, &cases, 1, client, costs).map_err(|e| e.to_string())?;
    let total = results.len() as u32;
    let passed = results.iter().filter(|result| result.passed).count() as u32;
    let mean_latency_s = if total == 0 {
        0.0
    } else {
        results.iter().map(|result| result.latency_s).sum::<f64>() / total as f64
    };
    let total_cost = results.iter().map(|result| result.cost).sum();
    Ok(TrialOutcome {
        passed,
        total,
        mean_latency_s,
        total_cost,
    })
}

#[allow(clippy::too_many_arguments)]
fn tune_row(
    seed: u32,
    round: u32,
    model: &str,
    arm: TuneArm,
    think: Option<bool>,
    outcome: &TrialOutcome,
    reward: f64,
    pulls: u32,
) -> TuneRow {
    TuneRow {
        seed,
        round,
        model: model.to_string(),
        num_predict: arm.num_predict,
        temperature: arm.temperature,
        think,
        passed: outcome.passed,
        total: outcome.total,
        pass_rate: if outcome.total == 0 {
            0.0
        } else {
            outcome.passed as f64 / outcome.total as f64
        },
        mean_latency_s: outcome.mean_latency_s,
        total_cost: outcome.total_cost,
        reward,
        pulls,
    }
}

fn tune(args: &[String]) -> ExitCode {
    let mut positional: Vec<&str> = Vec::new();
    let mut model: Option<String> = None;
    let defaults = TuneConfig::default();
    let mut rounds: u32 = defaults.rounds;
    let mut exploration: f64 = defaults.exploration;
    let mut num_predicts: Vec<u32> = defaults.arms.iter().map(|arm| arm.num_predict).collect();
    let mut temperatures: Vec<f32> = vec![0.0];
    let mut seeds: u32 = 1;
    let mut think: Option<bool> = None;
    let mut index = 0;
    while index < args.len() {
        let arg = args[index].as_str();
        match arg {
            "--model" => {
                index += 1;
                match args.get(index) {
                    Some(value) => model = Some(value.clone()),
                    None => {
                        eprintln!("error: --model expects a model name");
                        return ExitCode::from(2);
                    }
                }
            }
            "--rounds" => {
                index += 1;
                match args.get(index).and_then(|value| value.parse::<u32>().ok()) {
                    Some(value) => rounds = value,
                    None => {
                        eprintln!("error: --rounds expects an unsigned integer");
                        return ExitCode::from(2);
                    }
                }
            }
            "--exploration" => {
                index += 1;
                match args.get(index).and_then(|value| value.parse::<f64>().ok()) {
                    Some(value) => exploration = value,
                    None => {
                        eprintln!("error: --exploration expects a number");
                        return ExitCode::from(2);
                    }
                }
            }
            "--num-predicts" => {
                index += 1;
                match args
                    .get(index)
                    .and_then(|value| parse_num_predicts(value.as_str()))
                {
                    Some(values) => num_predicts = values,
                    None => {
                        eprintln!(
                            "error: --num-predicts expects a comma separated list of unsigned integers"
                        );
                        return ExitCode::from(2);
                    }
                }
            }
            "--temperatures" => {
                index += 1;
                match args
                    .get(index)
                    .and_then(|value| parse_temperatures(value.as_str()))
                {
                    Some(values) => temperatures = values,
                    None => {
                        eprintln!(
                            "error: --temperatures expects a comma separated list of numbers"
                        );
                        return ExitCode::from(2);
                    }
                }
            }
            "--seeds" => {
                index += 1;
                match args.get(index).and_then(|value| value.parse::<u32>().ok()) {
                    Some(value) if value > 0 && value <= MAX_SEEDS => seeds = value,
                    Some(_) => {
                        eprintln!("error: --seeds expects a value between 1 and {MAX_SEEDS}");
                        return ExitCode::from(2);
                    }
                    None => {
                        eprintln!("error: --seeds expects an unsigned integer");
                        return ExitCode::from(2);
                    }
                }
            }
            "--think" => {
                index += 1;
                match args
                    .get(index)
                    .and_then(|value| parse_think(value.as_str()))
                {
                    Some(value) => think = Some(value),
                    None => {
                        eprintln!("error: --think expects true or false");
                        return ExitCode::from(2);
                    }
                }
            }
            other if other.starts_with("--") => {
                eprintln!("error: unknown option {other}");
                eprintln!("{USAGE}");
                return ExitCode::from(2);
            }
            other => positional.push(other),
        }
        index += 1;
    }
    if positional.len() != 3 {
        eprintln!("{USAGE}");
        return ExitCode::from(2);
    }
    let base_url = match std::env::var(ENV_BASE_URL) {
        Ok(value) if !value.trim().is_empty() => value,
        _ => {
            eprintln!(
                "error: environment variable {ENV_BASE_URL} is not set\n\
                 hint: export {ENV_BASE_URL} with your local Ollama endpoint, then retry"
            );
            return ExitCode::from(2);
        }
    };
    let run = || -> Result<String, String> {
        let tasks: Vec<BenchTask> = read_json(Path::new(positional[0]))?;
        let models: Vec<ModelProfile> = read_json(Path::new(positional[1]))?;
        let model_name = match model {
            Some(name) => name,
            None => models
                .iter()
                .find(|profile| profile.tier != ModelTier::Cloud)
                .map(|profile| profile.name.clone())
                .ok_or_else(|| "no non-cloud model found in models file".to_string())?,
        };
        let profile = models
            .iter()
            .find(|profile| profile.name == model_name)
            .ok_or_else(|| format!("model '{model_name}' not found in models file"))?;
        if profile.tier == ModelTier::Cloud {
            return Err(format!(
                "model '{model_name}' is cloud tier; tune only runs local models"
            ));
        }
        let costs: HashMap<String, f64> = models
            .iter()
            .map(|profile| (profile.name.clone(), profile.cost_per_1k))
            .collect();
        let client = OllamaClient::new(base_url.clone(), TIMEOUT);
        let mut arms: Vec<TuneArm> = Vec::new();
        for &num_predict in &num_predicts {
            for &temperature in &temperatures {
                arms.push(TuneArm {
                    num_predict,
                    temperature,
                });
            }
        }
        let mut rows: Vec<TuneRow> = Vec::new();
        let mut totals: Vec<(u32, f64)> = vec![(0, 0.0); arms.len()];
        for seed in 1..=seeds {
            let config = TuneConfig {
                arms: arms.clone(),
                exploration,
                rounds,
            };
            let mut bandit = Ucb1::new(config).map_err(|e| e.to_string())?;
            let mut pilot: Vec<(usize, TrialOutcome)> = Vec::new();
            for (index, &arm) in arms.iter().enumerate() {
                let outcome = run_trial(&client, &tasks, &costs, &model_name, arm, think)?;
                pilot.push((index, outcome));
            }
            let pilot_outcomes: Vec<TrialOutcome> =
                pilot.iter().map(|(_, outcome)| outcome.clone()).collect();
            let score_config = derive_config(&pilot_outcomes);
            for (offset, (index, outcome)) in pilot.into_iter().enumerate() {
                let value = reward(&outcome, &score_config);
                bandit.update(index, value).map_err(|e| e.to_string())?;
                rows.push(tune_row(
                    seed,
                    offset as u32 + 1,
                    &model_name,
                    arms[index],
                    think,
                    &outcome,
                    value,
                    bandit.stats()[index].pulls,
                ));
            }
            let pilot_rounds = arms.len() as u32;
            for round in (pilot_rounds + 1)..=bandit.rounds() {
                let index = bandit.select();
                let outcome = run_trial(&client, &tasks, &costs, &model_name, arms[index], think)?;
                let value = reward(&outcome, &score_config);
                bandit.update(index, value).map_err(|e| e.to_string())?;
                rows.push(tune_row(
                    seed,
                    round,
                    &model_name,
                    arms[index],
                    think,
                    &outcome,
                    value,
                    bandit.stats()[index].pulls,
                ));
            }
            for (total, stat) in totals.iter_mut().zip(bandit.stats()) {
                total.0 += stat.pulls;
                total.1 += stat.reward_sum;
            }
        }
        write_tune_csv(positional[2], &rows).map_err(|e| e.to_string())?;
        let arms: Vec<serde_json::Value> = arms
            .iter()
            .zip(totals.iter())
            .map(|(arm, &(pulls, reward_sum))| {
                serde_json::json!({
                    "num_predict": arm.num_predict,
                    "temperature": arm.temperature,
                    "think": think,
                    "pulls": pulls,
                    "mean_reward": if pulls == 0 { 0.0 } else { reward_sum / pulls as f64 },
                })
            })
            .collect();
        pretty_json(&serde_json::json!({
            "rounds": rounds,
            "seeds": seeds,
            "arms": arms,
        }))
    };
    match run() {
        Ok(text) => {
            println!("{text}");
            ExitCode::SUCCESS
        }
        Err(message) => {
            eprintln!("error: {message}");
            ExitCode::FAILURE
        }
    }
}

fn read_tune_rows(path: &Path) -> Result<Vec<ArmObservation>, String> {
    let mut reader = csv::Reader::from_path(path)
        .map_err(|e| format!("failed to open {}: {e}", path.display()))?;
    let mut rows = Vec::new();
    for record in reader.deserialize() {
        let row: ArmObservation =
            record.map_err(|e| format!("failed to parse {}: {e}", path.display()))?;
        rows.push(row);
    }
    Ok(rows)
}

fn control(args: &[String]) -> ExitCode {
    let mut positional: Vec<&str> = Vec::new();
    let mut delta: f64 = 0.1;
    let mut pressure_cap: f64 = 1.0;
    let mut budget_factor: f64 = 1.5;
    let mut floor: f64 = 0.6;
    let mut holdout_seed: Option<u32> = None;
    let mut index = 0;
    while index < args.len() {
        let arg = args[index].as_str();
        match arg {
            "--delta" => {
                index += 1;
                match args.get(index).and_then(|value| value.parse::<f64>().ok()) {
                    Some(value) => delta = value,
                    None => {
                        eprintln!("error: --delta expects a number");
                        return ExitCode::from(2);
                    }
                }
            }
            "--pressure-cap" => {
                index += 1;
                match args.get(index).and_then(|value| value.parse::<f64>().ok()) {
                    Some(value) => pressure_cap = value,
                    None => {
                        eprintln!("error: --pressure-cap expects a number");
                        return ExitCode::from(2);
                    }
                }
            }
            "--budget-factor" => {
                index += 1;
                match args.get(index).and_then(|value| value.parse::<f64>().ok()) {
                    Some(value) => budget_factor = value,
                    None => {
                        eprintln!("error: --budget-factor expects a number");
                        return ExitCode::from(2);
                    }
                }
            }
            "--floor" => {
                index += 1;
                match args.get(index).and_then(|value| value.parse::<f64>().ok()) {
                    Some(value) => floor = value,
                    None => {
                        eprintln!("error: --floor expects a number");
                        return ExitCode::from(2);
                    }
                }
            }
            "--holdout-seed" => {
                index += 1;
                match args.get(index).and_then(|value| value.parse::<u32>().ok()) {
                    Some(value) => holdout_seed = Some(value),
                    None => {
                        eprintln!("error: --holdout-seed expects an unsigned integer");
                        return ExitCode::from(2);
                    }
                }
            }
            other if other.starts_with("--") => {
                eprintln!("error: unknown option {other}");
                eprintln!("{USAGE}");
                return ExitCode::from(2);
            }
            other => positional.push(other),
        }
        index += 1;
    }
    if positional.len() != 2 {
        eprintln!("{USAGE}");
        return ExitCode::from(2);
    }
    if !(delta > 0.0 && delta < 1.0) {
        eprintln!("error: --delta must be between 0 and 1, exclusive");
        return ExitCode::from(2);
    }
    if !(pressure_cap > 0.0 && pressure_cap <= 1.0) {
        eprintln!("error: --pressure-cap must be greater than 0 and at most 1");
        return ExitCode::from(2);
    }
    if budget_factor < 1.0 {
        eprintln!("error: --budget-factor must be at least 1");
        return ExitCode::from(2);
    }
    if !(floor > 0.0 && floor <= 1.0) {
        eprintln!("error: --floor must be greater than 0 and at most 1");
        return ExitCode::from(2);
    }
    let run = || -> Result<String, String> {
        let rows = read_tune_rows(Path::new(positional[0]))?;
        let (fit, holdout_rows) = match holdout_seed {
            Some(seed) => {
                let fit_rows: Vec<ArmObservation> =
                    rows.iter().filter(|row| row.seed < seed).cloned().collect();
                let held: Vec<ArmObservation> = rows
                    .iter()
                    .filter(|row| row.seed == seed)
                    .cloned()
                    .collect();
                (aggregate(&fit_rows), Some(aggregate(&held)))
            }
            None => (aggregate(&rows), None),
        };
        if fit.is_empty() {
            return Err("no fit rows after aggregation".to_string());
        }
        let trace = control_trace(&fit, delta, pressure_cap, budget_factor, floor);
        let last = trace
            .last()
            .ok_or_else(|| "control trace is empty".to_string())?;
        write_control_csv(positional[1], &trace).map_err(|e| e.to_string())?;
        let setpoints = ScoreConfig {
            budget: last.budget,
            latency_target_s: last.latency_target_s,
            quality_floor: last.quality_floor,
            max_pressure: last.max_pressure,
        };
        let gate = holdout_rows.map(|holdout| holdout_gate(&fit, &holdout, &setpoints));
        let steps: Vec<serde_json::Value> = trace
            .windows(2)
            .map(|pair| {
                let (before, after) = (&pair[0], &pair[1]);
                let (parameter, from, to) = if before.quality_floor != after.quality_floor {
                    ("quality_floor", before.quality_floor, after.quality_floor)
                } else if before.max_pressure != after.max_pressure {
                    ("max_pressure", before.max_pressure, after.max_pressure)
                } else {
                    ("budget", before.budget, after.budget)
                };
                serde_json::json!({
                    "parameter": parameter,
                    "from": from,
                    "to": to,
                    "note": after.note,
                })
            })
            .collect();
        pretty_json(&serde_json::json!({
            "setpoints": setpoints,
            "chosen": last.chosen.clone(),
            "chosen_quality": last.quality,
            "chosen_cost": last.cost,
            "holdout": gate,
            "relaxation_steps": steps,
        }))
    };
    match run() {
        Ok(text) => {
            println!("{text}");
            ExitCode::SUCCESS
        }
        Err(message) => {
            eprintln!("error: {message}");
            ExitCode::FAILURE
        }
    }
}

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.first().map(String::as_str) {
        Some("allocate") => allocate(&args[1..]),
        Some("run") => run_tasks(&args[1..]),
        Some("probe") => probe(&args[1..]),
        Some("score") => score_candidates(&args[1..]),
        Some("bench") => bench(&args[1..]),
        Some("tune") => tune(&args[1..]),
        Some("control") => control(&args[1..]),
        _ => {
            eprintln!("{USAGE}");
            ExitCode::from(2)
        }
    }
}
