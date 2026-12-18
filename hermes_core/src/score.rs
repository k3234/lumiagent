use serde::{Deserialize, Serialize};

/// Measured or estimated candidate metrics for one deployment option.
#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct Metrics {
    pub name: String,
    /// Output quality on a normalized 0-1 scale.
    pub quality: f64,
    /// Relative cost per request on a normalized scale.
    pub cost: f64,
    /// Observed latency in seconds.
    pub latency_s: f64,
    /// Fraction of the task set covered, 0-1.
    pub coverage: f64,
    /// Device pressure, 0-1, where 1.0 saturates the host.
    pub pressure: f64,
    /// Free-form provenance note.
    #[serde(default)]
    pub note: Option<String>,
}

fn default_budget() -> f64 {
    1.0
}

fn default_latency_target_s() -> f64 {
    10.0
}

fn default_quality_floor() -> f64 {
    0.8
}

fn default_max_pressure() -> f64 {
    0.8
}

/// Constraints and normalizers used by [`score`].
#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct ScoreConfig {
    /// Cost normalizer; also the reference cost budget.
    #[serde(default = "default_budget")]
    pub budget: f64,
    /// Latency normalizer in seconds.
    #[serde(default = "default_latency_target_s")]
    pub latency_target_s: f64,
    /// Minimum acceptable quality.
    #[serde(default = "default_quality_floor")]
    pub quality_floor: f64,
    /// Maximum acceptable device pressure.
    #[serde(default = "default_max_pressure")]
    pub max_pressure: f64,
}

impl Default for ScoreConfig {
    fn default() -> Self {
        Self {
            budget: default_budget(),
            latency_target_s: default_latency_target_s(),
            quality_floor: default_quality_floor(),
            max_pressure: default_max_pressure(),
        }
    }
}

/// Normalized score for one candidate. Scores are zero when infeasible.
#[derive(Serialize, Debug, Clone)]
pub struct ScoreResult {
    pub name: String,
    pub feasible: bool,
    pub reason: String,
    pub cost_score: f64,
    pub latency_score: f64,
    pub product: f64,
    pub geometric_mean: f64,
    pub quality_per_cost: f64,
}

/// Score one candidate against the given constraints.
pub fn score(metrics: &Metrics, config: &ScoreConfig) -> ScoreResult {
    let mut failures: Vec<&str> = Vec::new();
    if metrics.quality < config.quality_floor {
        failures.push("quality_below_floor");
    }
    if metrics.pressure > config.max_pressure {
        failures.push("pressure_above_max");
    }
    if metrics.coverage <= 0.0 {
        failures.push("coverage_not_positive");
    }
    if metrics.cost < 0.0 {
        failures.push("cost_negative");
    }
    if metrics.latency_s <= 0.0 {
        failures.push("latency_not_positive");
    }
    let feasible = failures.is_empty();

    let cost_score = if config.budget > 0.0 {
        config.budget / (config.budget + metrics.cost)
    } else {
        0.0
    };
    let latency_score = if config.latency_target_s > 0.0 {
        config.latency_target_s / (config.latency_target_s + metrics.latency_s)
    } else {
        0.0
    };
    let product = if feasible {
        metrics.quality * cost_score * latency_score * metrics.coverage
    } else {
        0.0
    };
    let geometric_mean = product.powf(0.25);
    let quality_per_cost = if metrics.cost > 0.0 {
        metrics.quality / metrics.cost
    } else {
        0.0
    };

    let reason = if feasible {
        "feasible".to_string()
    } else {
        failures.join(";")
    };

    ScoreResult {
        name: metrics.name.clone(),
        feasible,
        reason,
        cost_score,
        latency_score,
        product,
        geometric_mean,
        quality_per_cost,
    }
}

/// Score every candidate and sort by product, then quality per cost, then name.
pub fn rank(metrics: &[Metrics], config: &ScoreConfig) -> Vec<ScoreResult> {
    let mut results: Vec<ScoreResult> = metrics.iter().map(|m| score(m, config)).collect();
    results.sort_by(|a, b| {
        b.product
            .partial_cmp(&a.product)
            .unwrap_or(std::cmp::Ordering::Equal)
            .then_with(|| {
                b.quality_per_cost
                    .partial_cmp(&a.quality_per_cost)
                    .unwrap_or(std::cmp::Ordering::Equal)
            })
            .then_with(|| a.name.cmp(&b.name))
    });
    results
}
