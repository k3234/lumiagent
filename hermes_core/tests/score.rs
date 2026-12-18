use hermes_core::{Metrics, ScoreConfig, rank, score};

const EPS: f64 = 1e-6;

fn approx(actual: f64, expected: f64) {
    assert!(
        (actual - expected).abs() < EPS,
        "expected {expected}, got {actual}"
    );
}

fn metrics(
    name: &str,
    quality: f64,
    cost: f64,
    latency_s: f64,
    coverage: f64,
    pressure: f64,
) -> Metrics {
    Metrics {
        name: name.to_string(),
        quality,
        cost,
        latency_s,
        coverage,
        pressure,
        note: None,
    }
}

#[test]
fn test_score_hand_numbers() {
    let m = metrics("candidate", 0.8, 0.15, 5.0, 1.0, 0.5);
    let config = ScoreConfig {
        budget: 1.0,
        latency_target_s: 10.0,
        quality_floor: 0.8,
        max_pressure: 0.8,
    };

    let result = score(&m, &config);

    assert!(result.feasible);
    assert_eq!(result.reason, "feasible");
    approx(result.cost_score, 0.869565);
    approx(result.latency_score, 0.666667);
    approx(result.product, 0.463768);
    approx(result.geometric_mean, 0.825231);
}

#[test]
fn test_quality_floor_fails() {
    let m = metrics("low-quality", 0.7, 0.15, 5.0, 1.0, 0.5);
    let config = ScoreConfig {
        quality_floor: 0.8,
        ..ScoreConfig::default()
    };

    let result = score(&m, &config);

    assert!(!result.feasible);
    approx(result.product, 0.0);
    assert!(result.reason.contains("quality_below_floor"));
}

#[test]
fn test_pressure_limit_fails() {
    let m = metrics("hot-device", 0.85, 0.15, 5.0, 1.0, 0.9);
    let config = ScoreConfig {
        max_pressure: 0.8,
        ..ScoreConfig::default()
    };

    let result = score(&m, &config);

    assert!(!result.feasible);
    assert!(result.reason.contains("pressure_above_max"));
}

#[test]
fn test_rank_prefers_product() {
    let config = ScoreConfig::default();
    let candidates = vec![
        metrics("cheap-but-weak", 0.81, 0.10, 2.0, 1.0, 0.30),
        metrics("strong-and-fast", 0.95, 0.15, 2.0, 1.0, 0.40),
    ];

    let ranked = rank(&candidates, &config);

    assert_eq!(ranked.len(), 2);
    assert_eq!(ranked[0].name, "strong-and-fast");
    assert!(ranked[0].product > ranked[1].product);
}

#[test]
fn test_rank_breaks_ties_on_quality_per_cost() {
    // Powers of two keep both products exactly equal in f64.
    let config = ScoreConfig {
        budget: 1.0,
        latency_target_s: 1.0,
        quality_floor: 0.1,
        max_pressure: 1.0,
    };
    let candidates = vec![
        metrics("z-cheap", 0.5, 1.0, 7.0, 1.0, 0.5),
        metrics("a-pricey", 0.25, 3.0, 1.0, 1.0, 0.5),
    ];

    let ranked = rank(&candidates, &config);

    approx(ranked[0].product, 0.03125);
    approx(ranked[1].product, 0.03125);
    assert_eq!(ranked[0].name, "z-cheap");
    assert!(ranked[0].quality_per_cost > ranked[1].quality_per_cost);
}
