use serde::{Deserialize, Serialize};

use crate::score::{Metrics, ScoreConfig, score};

/// Maximum relax attempts, so a stuck setpoint cannot loop forever.
const MAX_ATTEMPTS: u32 = 4;

/// Pressure is raised in fixed increments so each trace row is one visible step.
const PRESSURE_STEP: f64 = 0.1;

/// Pressure cap the controller starts from before any relaxation.
const INITIAL_PRESSURE: f64 = 0.8;

/// One arm observation read from a tuner CSV row.
#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct ArmObservation {
    #[serde(default)]
    pub seed: u32,
    pub model: String,
    pub num_predict: u32,
    pub temperature: f32,
    #[serde(default)]
    pub think: Option<bool>,
    pub passed: u32,
    pub total: u32,
    pub mean_latency_s: f64,
    pub total_cost: f64,
}

impl ArmObservation {
    /// Passed fraction in 0-1, zero when no samples were run.
    pub fn pass_rate(&self) -> f64 {
        if self.total == 0 {
            0.0
        } else {
            self.passed as f64 / self.total as f64
        }
    }

    /// Compact identity label, for example `qwen2.5:3b/np=32/T=0/think=-`.
    pub fn arm_label(&self) -> String {
        let think = match self.think {
            Some(true) => "true",
            Some(false) => "false",
            None => "-",
        };
        format!(
            "{}/np={}/T={}/think={}",
            self.model, self.num_predict, self.temperature, think
        )
    }
}

/// One arm accepted by the setpoints, with its score product.
#[derive(Debug, Clone)]
pub struct Choice {
    pub arm: ArmObservation,
    pub product: f64,
}

/// One relaxation the caller may apply to a [`ScoreConfig`].
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum RelaxStep {
    QualityFloor(f64),
    Pressure(f64),
    Budget(f64),
}

/// One setpoint attempt as written to the control CSV.
#[derive(Serialize, Debug, Clone)]
pub struct ControlRow {
    pub attempt: u32,
    pub budget: f64,
    pub latency_target_s: f64,
    pub quality_floor: f64,
    pub max_pressure: f64,
    pub feasible: bool,
    pub chosen: Option<String>,
    pub quality: Option<f64>,
    pub cost: Option<f64>,
    pub note: String,
}

/// Holdout verdict for the arm picked on the fit data.
#[derive(Serialize, Debug, Clone)]
pub struct HoldoutGate {
    pub arm: Option<ArmObservation>,
    pub product: f64,
    pub holdout_quality: Option<f64>,
    pub accepted: bool,
    pub reason: String,
}

fn same_arm(left: &ArmObservation, right: &ArmObservation) -> bool {
    left.model == right.model
        && left.num_predict == right.num_predict
        && left.temperature.to_bits() == right.temperature.to_bits()
        && left.think == right.think
}

fn median(sorted: &[f64]) -> Option<f64> {
    match sorted.len() {
        0 => None,
        len if len % 2 == 1 => Some(sorted[len / 2]),
        len => Some((sorted[len / 2 - 1] + sorted[len / 2]) / 2.0),
    }
}

fn percentile_95(sorted: &[f64]) -> Option<f64> {
    if sorted.is_empty() {
        return None;
    }
    let rank = (0.95 * sorted.len() as f64).ceil() as usize;
    let index = rank.saturating_sub(1).min(sorted.len() - 1);
    Some(sorted[index])
}

/// Merges rows of the same arm: counts add up, latency and cost are averaged.
pub fn aggregate(rows: &[ArmObservation]) -> Vec<ArmObservation> {
    let mut merged: Vec<ArmObservation> = Vec::new();
    let mut counts: Vec<u32> = Vec::new();
    for row in rows {
        match merged.iter().position(|arm| same_arm(arm, row)) {
            Some(index) => {
                let arm = &mut merged[index];
                arm.passed += row.passed;
                arm.total += row.total;
                arm.mean_latency_s += row.mean_latency_s;
                arm.total_cost += row.total_cost;
                counts[index] += 1;
            }
            None => {
                let mut arm = row.clone();
                arm.seed = 0;
                merged.push(arm);
                counts.push(1);
            }
        }
    }
    for (arm, count) in merged.iter_mut().zip(counts) {
        arm.mean_latency_s /= count as f64;
        arm.total_cost /= count as f64;
    }
    merged
}

fn best_quality(arms: &[ArmObservation]) -> f64 {
    arms.iter()
        .map(ArmObservation::pass_rate)
        .fold(f64::MIN, f64::max)
}

fn quality_floor(best: f64, delta: f64) -> f64 {
    best * (1.0 - delta)
}

fn pressure_of(arm: &ArmObservation, setpoints: &ScoreConfig) -> f64 {
    if setpoints.latency_target_s > 0.0 {
        arm.mean_latency_s / setpoints.latency_target_s
    } else {
        f64::INFINITY
    }
}

fn to_metrics(arm: &ArmObservation, setpoints: &ScoreConfig) -> Metrics {
    let label = arm.arm_label();
    Metrics {
        name: label.clone(),
        quality: arm.pass_rate(),
        cost: arm.total_cost,
        latency_s: arm.mean_latency_s,
        coverage: 1.0,
        pressure: pressure_of(arm, setpoints),
        note: Some(label),
    }
}

/// Derives setpoints from observed arms: floor from the best arm, budget and latency from the arms that clear the floor.
pub fn derive_setpoints(arms: &[ArmObservation], delta: f64, max_pressure: f64) -> ScoreConfig {
    if arms.is_empty() {
        return ScoreConfig::default();
    }
    let best = best_quality(arms);
    let floor = quality_floor(best, delta);
    let mut selected: Vec<&ArmObservation> =
        arms.iter().filter(|arm| arm.pass_rate() >= floor).collect();
    if selected.is_empty() {
        selected = arms.iter().collect();
    }
    let mut costs: Vec<f64> = selected.iter().map(|arm| arm.total_cost).collect();
    costs.sort_by(f64::total_cmp);
    let mut latencies: Vec<f64> = selected.iter().map(|arm| arm.mean_latency_s).collect();
    latencies.sort_by(f64::total_cmp);
    ScoreConfig {
        budget: median(&costs).unwrap_or(1.0),
        latency_target_s: percentile_95(&latencies).unwrap_or(1.0),
        quality_floor: floor,
        max_pressure,
    }
}

/// Highest product among feasible arms, or `None` when every arm fails a constraint.
pub fn best_choice(arms: &[ArmObservation], setpoints: &ScoreConfig) -> Option<Choice> {
    let mut best: Option<Choice> = None;
    for arm in arms {
        let result = score(&to_metrics(arm, setpoints), setpoints);
        if !result.feasible {
            continue;
        }
        match &best {
            Some(current) if result.product <= current.product => {}
            _ => {
                best = Some(Choice {
                    arm: arm.clone(),
                    product: result.product,
                })
            }
        }
    }
    best
}

/// Writes one relaxation into the setpoints.
pub fn apply(setpoints: &mut ScoreConfig, step: RelaxStep) {
    match step {
        RelaxStep::QualityFloor(value) => setpoints.quality_floor = value,
        RelaxStep::Pressure(value) => setpoints.max_pressure = value,
        RelaxStep::Budget(value) => setpoints.budget = value,
    }
}

/// Returns at most one relaxation, cheapest constraint first: quality floor, then pressure, then budget.
pub fn relax_plan(
    setpoints: &ScoreConfig,
    arms: &[ArmObservation],
    floor: f64,
    pressure_cap: f64,
    budget_factor: f64,
) -> Vec<RelaxStep> {
    if arms.is_empty() {
        return Vec::new();
    }
    let best = best_quality(arms);
    if best < setpoints.quality_floor {
        return vec![RelaxStep::QualityFloor(floor.max(best))];
    }
    let quality_ok: Vec<&ArmObservation> = arms
        .iter()
        .filter(|arm| arm.pass_rate() >= setpoints.quality_floor)
        .collect();
    let blocked_by_pressure = quality_ok
        .iter()
        .any(|arm| pressure_of(arm, setpoints) > setpoints.max_pressure);
    if blocked_by_pressure && setpoints.max_pressure < pressure_cap {
        let next = (setpoints.max_pressure + PRESSURE_STEP).min(pressure_cap);
        return vec![RelaxStep::Pressure(next)];
    }
    if quality_ok.iter().any(|arm| {
        pressure_of(arm, setpoints) <= setpoints.max_pressure && arm.total_cost > setpoints.budget
    }) {
        return vec![RelaxStep::Budget(setpoints.budget * budget_factor)];
    }
    Vec::new()
}

fn same_config(left: &ScoreConfig, right: &ScoreConfig) -> bool {
    left.budget == right.budget
        && left.latency_target_s == right.latency_target_s
        && left.quality_floor == right.quality_floor
        && left.max_pressure == right.max_pressure
}

fn describe_step(step: RelaxStep, before: &ScoreConfig, arms: &[ArmObservation]) -> String {
    match step {
        RelaxStep::QualityFloor(value) => format!(
            "relaxed quality_floor from {:.4} to {:.4}: best arm quality {:.4} is below the floor",
            before.quality_floor,
            value,
            best_quality(arms)
        ),
        RelaxStep::Pressure(value) => format!(
            "relaxed max_pressure from {:.4} to {:.4}: quality-passing arms exceed the pressure cap",
            before.max_pressure, value
        ),
        RelaxStep::Budget(value) => format!(
            "relaxed budget from {:.6} to {:.6}: quality-and-pressure-passing arms exceed the budget",
            before.budget, value
        ),
    }
}

/// Records the initial setpoints and one row per relaxation until an arm is feasible or no step helps.
pub fn control_trace(
    arms: &[ArmObservation],
    delta: f64,
    pressure_cap: f64,
    budget_factor: f64,
    floor: f64,
) -> Vec<ControlRow> {
    let mut setpoints = derive_setpoints(arms, delta, INITIAL_PRESSURE.min(pressure_cap));
    let mut rows: Vec<ControlRow> = Vec::new();
    let mut note = "initial setpoints".to_string();
    for attempt in 1..=MAX_ATTEMPTS {
        let choice = best_choice(arms, &setpoints);
        rows.push(ControlRow {
            attempt,
            budget: setpoints.budget,
            latency_target_s: setpoints.latency_target_s,
            quality_floor: setpoints.quality_floor,
            max_pressure: setpoints.max_pressure,
            feasible: choice.is_some(),
            chosen: choice.as_ref().map(|choice| choice.arm.arm_label()),
            quality: choice.as_ref().map(|choice| choice.arm.pass_rate()),
            cost: choice.as_ref().map(|choice| choice.arm.total_cost),
            note: note.clone(),
        });
        if choice.is_some() {
            break;
        }
        let Some(step) = relax_plan(&setpoints, arms, floor, pressure_cap, budget_factor)
            .into_iter()
            .next()
        else {
            break;
        };
        let mut next = setpoints.clone();
        apply(&mut next, step);
        if same_config(&next, &setpoints) {
            break;
        }
        note = describe_step(step, &setpoints, arms);
        setpoints = next;
    }
    rows
}

/// Approves the fit-picked arm only when the holdout data keeps the quality floor.
pub fn holdout_gate(
    fit: &[ArmObservation],
    holdout: &[ArmObservation],
    setpoints: &ScoreConfig,
) -> HoldoutGate {
    let Some(choice) = best_choice(fit, setpoints) else {
        return HoldoutGate {
            arm: None,
            product: 0.0,
            holdout_quality: None,
            accepted: false,
            reason: "no feasible arm in fit data".to_string(),
        };
    };
    let product = choice.product;
    let label = choice.arm.arm_label();
    match holdout.iter().find(|arm| same_arm(arm, &choice.arm)) {
        Some(matched) => {
            let quality = matched.pass_rate();
            let accepted = quality >= setpoints.quality_floor - 1e-9;
            let reason = if accepted {
                format!(
                    "holdout quality {quality:.4} keeps the floor {:.4}",
                    setpoints.quality_floor
                )
            } else {
                format!(
                    "holdout quality {quality:.4} is below the floor {:.4}",
                    setpoints.quality_floor
                )
            };
            HoldoutGate {
                arm: Some(choice.arm),
                product,
                holdout_quality: Some(quality),
                accepted,
                reason,
            }
        }
        None => HoldoutGate {
            arm: Some(choice.arm),
            product,
            holdout_quality: None,
            accepted: false,
            reason: format!("holdout has no arm matching {label}"),
        },
    }
}

/// Writes one CSV row per setpoint attempt.
pub fn write_control_csv(path: &str, rows: &[ControlRow]) -> std::io::Result<()> {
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
