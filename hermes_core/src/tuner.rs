use std::error::Error;
use std::fmt;

use serde::{Deserialize, Serialize};

use crate::score::{Metrics, ScoreConfig, score};

/// One candidate arm as a `num_predict` and `temperature` pair.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct TuneArm {
    pub num_predict: u32,
    pub temperature: f32,
}

/// Candidate arms, exploration coefficient and round budget for the bandit.
#[derive(Debug, Clone)]
pub struct TuneConfig {
    /// Candidate arms, one per `(num_predict, temperature)` pair.
    pub arms: Vec<TuneArm>,
    /// UCB1 exploration coefficient c.
    pub exploration: f64,
    /// Number of trials to run.
    pub rounds: u32,
}

impl Default for TuneConfig {
    fn default() -> Self {
        Self {
            arms: [16, 32, 64, 128]
                .into_iter()
                .map(|num_predict| TuneArm {
                    num_predict,
                    temperature: 0.0,
                })
                .collect(),
            exploration: 1.0,
            rounds: 10,
        }
    }
}

/// Upper bound on rounds so a typo cannot hammer the model for hours.
pub const MAX_ROUNDS: u32 = 1000;

impl TuneConfig {
    /// Rejects empty arms, zero rounds, more than MAX_ROUNDS, bad exploration, zero arms and duplicate arm pairs.
    pub fn validate(&self) -> Result<(), TuneError> {
        if self.arms.is_empty() {
            return Err(TuneError::Invalid("arms must not be empty".to_string()));
        }
        if self.rounds == 0 {
            return Err(TuneError::Invalid(
                "rounds must be greater than zero".to_string(),
            ));
        }
        if self.rounds > MAX_ROUNDS {
            return Err(TuneError::Invalid(format!(
                "rounds must not exceed {MAX_ROUNDS}"
            )));
        }
        if (self.arms.len() as u32) > self.rounds {
            return Err(TuneError::Invalid(
                "rounds must be at least the number of arms".to_string(),
            ));
        }
        if self.exploration < 0.0 || !self.exploration.is_finite() {
            return Err(TuneError::Invalid(
                "exploration must be finite and not negative".to_string(),
            ));
        }
        if self.arms.iter().any(|arm| arm.num_predict == 0) {
            return Err(TuneError::Invalid(
                "arm num_predict values must be greater than zero".to_string(),
            ));
        }
        for (index, arm) in self.arms.iter().enumerate() {
            if !arm.temperature.is_finite() || !(0.0..=2.0).contains(&arm.temperature) {
                return Err(TuneError::Invalid(format!(
                    "arm {index} temperature must be finite and within 0.0..=2.0"
                )));
            }
            if self.arms[..index].contains(arm) {
                return Err(TuneError::Invalid(format!(
                    "arm {index} duplicates num_predict {} and temperature {}",
                    arm.num_predict, arm.temperature
                )));
            }
        }
        Ok(())
    }
}

/// Passed and failed counts plus cost and latency measured for one trial.
#[derive(Serialize, Debug, Clone)]
pub struct TrialOutcome {
    pub passed: u32,
    pub total: u32,
    pub mean_latency_s: f64,
    pub total_cost: f64,
}

/// Pull count and accumulated reward for one arm.
#[derive(Serialize, Debug, Clone)]
pub struct ArmStat {
    pub arm: TuneArm,
    pub pulls: u32,
    pub reward_sum: f64,
}

impl ArmStat {
    /// Average reward for this arm, zero before the first pull.
    pub fn mean_reward(&self) -> f64 {
        if self.pulls == 0 {
            0.0
        } else {
            self.reward_sum / self.pulls as f64
        }
    }
}

/// One tuning round as written to the result CSV.
#[derive(Serialize, Debug, Clone)]
pub struct TuneRow {
    pub seed: u32,
    pub round: u32,
    pub model: String,
    pub num_predict: u32,
    pub temperature: f32,
    pub think: Option<bool>,
    pub passed: u32,
    pub total: u32,
    pub pass_rate: f64,
    pub mean_latency_s: f64,
    pub total_cost: f64,
    pub reward: f64,
    pub pulls: u32,
}

/// UCB1 bandit that picks an arm each round.
#[derive(Debug, Clone)]
pub struct Ucb1 {
    config: TuneConfig,
    stats: Vec<ArmStat>,
    total_pulls: u32,
}

impl Ucb1 {
    /// Validates the config and builds one zeroed stat per arm.
    pub fn new(config: TuneConfig) -> Result<Self, TuneError> {
        config.validate()?;
        let stats = config
            .arms
            .iter()
            .map(|&arm| ArmStat {
                arm,
                pulls: 0,
                reward_sum: 0.0,
            })
            .collect();
        Ok(Self {
            config,
            stats,
            total_pulls: 0,
        })
    }

    /// Untried arms first in declaration order, then the highest UCB1 score.
    pub fn select(&self) -> usize {
        for (index, stat) in self.stats.iter().enumerate() {
            if stat.pulls == 0 {
                return index;
            }
        }
        let ln_total = (self.total_pulls as f64).ln();
        let mut best_index = 0;
        let mut best_value = f64::NEG_INFINITY;
        for (index, stat) in self.stats.iter().enumerate() {
            let bonus = self.config.exploration * (ln_total / stat.pulls as f64).sqrt();
            let value = stat.mean_reward() + bonus;
            if value > best_value {
                best_value = value;
                best_index = index;
            }
        }
        best_index
    }

    /// Records one finite reward for the arm at `index`.
    pub fn update(&mut self, index: usize, reward: f64) -> Result<(), TuneError> {
        if !reward.is_finite() {
            return Err(TuneError::Invalid("reward must be finite".to_string()));
        }
        let stat = self.stats.get_mut(index).ok_or(TuneError::Index(index))?;
        stat.pulls += 1;
        stat.reward_sum += reward;
        self.total_pulls += 1;
        Ok(())
    }

    pub fn stats(&self) -> &[ArmStat] {
        &self.stats
    }

    pub fn rounds(&self) -> u32 {
        self.config.rounds
    }

    pub fn arms(&self) -> &[TuneArm] {
        &self.config.arms
    }
}

/// Scores an outcome with the quality floor lowered so weak arms keep a gradient.
pub fn reward(outcome: &TrialOutcome, config: &ScoreConfig) -> f64 {
    let quality = if outcome.total == 0 {
        0.0
    } else {
        outcome.passed as f64 / outcome.total as f64
    };
    let metrics = Metrics {
        name: "trial".to_string(),
        quality,
        cost: outcome.total_cost,
        latency_s: outcome.mean_latency_s,
        coverage: 1.0,
        pressure: 0.0,
        note: None,
    };
    let relaxed = ScoreConfig {
        quality_floor: 0.0,
        max_pressure: 1.0,
        ..config.clone()
    };
    score(&metrics, &relaxed).product
}

/// Derives reward normalizers from pilot outcomes so cost and latency actually spread the score.
pub fn derive_config(outcomes: &[TrialOutcome]) -> ScoreConfig {
    let mut costs: Vec<f64> = outcomes
        .iter()
        .map(|outcome| outcome.total_cost)
        .filter(|cost| cost.is_finite() && *cost > 0.0)
        .collect();
    let mut latencies: Vec<f64> = outcomes
        .iter()
        .map(|outcome| outcome.mean_latency_s)
        .filter(|latency| latency.is_finite() && *latency > 0.0)
        .collect();
    costs.sort_by(f64::total_cmp);
    latencies.sort_by(f64::total_cmp);
    ScoreConfig {
        budget: median(&costs).unwrap_or(1e-6),
        latency_target_s: median(&latencies).unwrap_or(1e-3),
        quality_floor: 0.0,
        max_pressure: 1.0,
    }
}

fn median(values: &[f64]) -> Option<f64> {
    match values.len() {
        0 => None,
        len if len % 2 == 1 => Some(values[len / 2]),
        len => Some((values[len / 2 - 1] + values[len / 2]) / 2.0),
    }
}

/// Writes one CSV row per tuning round.
pub fn write_csv(path: &str, rows: &[TuneRow]) -> std::io::Result<()> {
    let mut writer =
        csv::Writer::from_path(path).map_err(|e| std::io::Error::other(e.to_string()))?;
    for row in rows {
        writer
            .serialize(row)
            .map_err(|e| std::io::Error::other(e.to_string()))?;
    }
    writer
        .flush()
        .map_err(|e| std::io::Error::other(e.to_string()))?;
    Ok(())
}

/// Failure modes of the tuner.
#[derive(Debug, Clone)]
pub enum TuneError {
    Invalid(String),
    Index(usize),
}

impl fmt::Display for TuneError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            TuneError::Invalid(message) => write!(f, "invalid tune config: {message}"),
            TuneError::Index(index) => write!(f, "arm index {index} is out of range"),
        }
    }
}

impl Error for TuneError {}
