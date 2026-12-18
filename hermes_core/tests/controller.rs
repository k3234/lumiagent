use hermes_core::{
    ArmObservation, RelaxStep, ScoreConfig, aggregate, apply, best_choice, control_trace,
    derive_setpoints, holdout_gate, relax_plan,
};

const EPS: f64 = 1e-6;

fn approx(actual: f64, expected: f64) {
    assert!(
        (actual - expected).abs() < EPS,
        "expected {expected}, got {actual}"
    );
}

#[allow(clippy::too_many_arguments)]
fn arm(
    model: &str,
    num_predict: u32,
    temperature: f32,
    think: Option<bool>,
    passed: u32,
    total: u32,
    mean_latency_s: f64,
    total_cost: f64,
) -> ArmObservation {
    ArmObservation {
        seed: 1,
        model: model.to_string(),
        num_predict,
        temperature,
        think,
        passed,
        total,
        mean_latency_s,
        total_cost,
    }
}

#[test]
fn test_aggregate_merges_same_arm() {
    let rows = vec![
        arm("qwen2.5:3b", 32, 0.0, None, 4, 5, 1.0, 0.004),
        arm("qwen2.5:3b", 32, 0.0, None, 5, 5, 3.0, 0.006),
        arm("qwen2.5:3b", 64, 0.0, None, 5, 5, 2.0, 0.010),
    ];

    let merged = aggregate(&rows);

    assert_eq!(merged.len(), 2);
    assert_eq!(merged[0].passed, 9);
    assert_eq!(merged[0].total, 10);
    approx(merged[0].pass_rate(), 0.9);
    approx(merged[0].mean_latency_s, 2.0);
    approx(merged[0].total_cost, 0.005);
    assert_eq!(merged[0].seed, 0);
    assert_eq!(merged[1].num_predict, 64);
    assert_eq!(merged[1].passed, 5);
    assert_eq!(merged[1].total, 5);
}

#[test]
fn test_median_and_p95() {
    let arms = vec![
        arm("m", 32, 0.0, None, 5, 5, 1.0, 0.004),
        arm("m", 64, 0.0, None, 5, 5, 2.0, 0.006),
        arm("m", 128, 0.0, None, 5, 5, 3.0, 0.010),
        arm("m", 256, 0.0, None, 5, 5, 4.0, 0.020),
    ];

    let setpoints = derive_setpoints(&arms, 0.0, 0.8);

    approx(setpoints.budget, 0.008);
    approx(setpoints.latency_target_s, 4.0);
    approx(setpoints.quality_floor, 1.0);
    approx(setpoints.max_pressure, 0.8);
}

#[test]
fn test_quality_floor_follows_best_arm() {
    let arms = vec![
        arm("m", 32, 0.0, None, 10, 10, 1.0, 0.004),
        arm("m", 64, 0.0, None, 8, 10, 2.0, 0.010),
        arm("m", 128, 0.0, None, 6, 10, 3.0, 0.020),
    ];

    let setpoints = derive_setpoints(&arms, 0.1, 0.7);

    approx(setpoints.quality_floor, 0.9);
    approx(setpoints.budget, 0.004);
    approx(setpoints.latency_target_s, 1.0);
    approx(setpoints.max_pressure, 0.7);

    let empty = derive_setpoints(&[], 0.1, 0.5);
    approx(empty.quality_floor, 0.8);
    approx(empty.budget, 1.0);
    approx(empty.latency_target_s, 10.0);
}

#[test]
fn test_relax_quality_floor_before_budget() {
    let arms = vec![arm("m", 32, 0.0, None, 8, 10, 1.0, 0.010)];
    let setpoints = ScoreConfig {
        budget: 0.001,
        latency_target_s: 10.0,
        quality_floor: 0.9,
        max_pressure: 0.8,
    };

    let plan = relax_plan(&setpoints, &arms, 0.6, 0.95, 1.5);

    assert_eq!(plan, vec![RelaxStep::QualityFloor(0.8)]);
    let mut next = setpoints.clone();
    apply(&mut next, plan[0]);
    approx(next.quality_floor, 0.8);

    let weak = vec![arm("m", 32, 0.0, None, 5, 10, 1.0, 0.010)];
    let guarded = relax_plan(&setpoints, &weak, 0.6, 0.95, 1.5);
    assert_eq!(guarded, vec![RelaxStep::QualityFloor(0.6)]);
}

#[test]
fn test_relax_pressure_when_pressure_exceeds() {
    let arms = vec![arm("m", 32, 0.0, None, 9, 10, 10.0, 0.010)];
    let setpoints = ScoreConfig {
        budget: 1.0,
        latency_target_s: 5.0,
        quality_floor: 0.8,
        max_pressure: 0.8,
    };

    let plan = relax_plan(&setpoints, &arms, 0.6, 0.95, 1.5);

    assert_eq!(plan, vec![RelaxStep::Pressure(0.9)]);
}

#[test]
fn test_relax_budget_when_cost_exceeds() {
    let arms = vec![arm("m", 32, 0.0, None, 9, 10, 2.0, 0.5)];
    let setpoints = ScoreConfig {
        budget: 0.1,
        latency_target_s: 5.0,
        quality_floor: 0.8,
        max_pressure: 0.8,
    };

    let plan = relax_plan(&setpoints, &arms, 0.6, 0.95, 1.5);

    assert_eq!(plan.len(), 1);
    match plan[0] {
        RelaxStep::Budget(value) => approx(value, 0.15),
        other => panic!("expected a budget step, got {other:?}"),
    }
}

#[test]
fn test_holdout_gate_rejects_quality_drop() {
    let fit = vec![arm("m", 32, 0.0, None, 10, 10, 1.0, 0.010)];
    let holdout = vec![arm("m", 32, 0.0, None, 5, 10, 1.0, 0.010)];
    let setpoints = ScoreConfig {
        budget: 0.1,
        latency_target_s: 2.0,
        quality_floor: 0.9,
        max_pressure: 0.8,
    };

    let gate = holdout_gate(&fit, &holdout, &setpoints);

    assert!(!gate.accepted);
    approx(gate.holdout_quality.expect("holdout arm should match"), 0.5);
    assert_eq!(
        gate.arm.as_ref().map(ArmObservation::arm_label),
        Some("m/np=32/T=0/think=-".to_string())
    );
    assert!(gate.reason.contains("below"));
}

#[test]
fn test_holdout_gate_missing_arm_rejected() {
    let fit = vec![arm("m", 32, 0.0, None, 10, 10, 1.0, 0.010)];
    let holdout = vec![arm("m", 64, 0.0, None, 10, 10, 1.0, 0.010)];
    let setpoints = ScoreConfig {
        budget: 0.1,
        latency_target_s: 2.0,
        quality_floor: 0.9,
        max_pressure: 0.8,
    };

    let gate = holdout_gate(&fit, &holdout, &setpoints);

    assert!(!gate.accepted);
    assert!(gate.holdout_quality.is_none());
    assert!(gate.reason.contains("no arm matching"));
}

#[test]
fn test_control_trace_single_row_when_feasible() {
    let arms = vec![
        arm("m", 32, 0.0, None, 5, 5, 1.0, 0.010),
        arm("m", 64, 0.0, None, 5, 5, 2.0, 0.020),
    ];

    let trace = control_trace(&arms, 0.1, 0.8, 1.5, 0.6);

    assert_eq!(trace.len(), 1);
    assert_eq!(trace[0].attempt, 1);
    assert!(trace[0].feasible);
    assert_eq!(trace[0].note, "initial setpoints");
    approx(trace[0].quality_floor, 0.9);
    approx(trace[0].budget, 0.015);
    approx(trace[0].latency_target_s, 2.0);
    assert!(
        trace[0]
            .chosen
            .as_deref()
            .is_some_and(|label| label.contains("np=32"))
    );
}

#[test]
fn test_control_trace_stops_when_no_step_helps() {
    let arms = vec![arm("m", 32, 0.0, None, 5, 5, 1.0, 0.010)];

    let trace = control_trace(&arms, 0.1, 0.8, 1.5, 0.6);

    assert_eq!(trace.len(), 1);
    assert!(!trace[0].feasible);
    assert!(trace[0].chosen.is_none());
    approx(trace[0].max_pressure, 0.8);
}

#[test]
fn test_relax_loop_reaches_feasibility() {
    let arms = vec![
        arm("m", 32, 0.0, None, 9, 10, 1.0, 0.010),
        arm("m", 64, 0.0, None, 8, 10, 10.0, 0.020),
    ];
    let mut setpoints = derive_setpoints(&arms, 0.05, 0.8);

    assert!(best_choice(&arms, &setpoints).is_none());
    for _ in 0..3 {
        let plan = relax_plan(&setpoints, &arms, 0.6, 1.0, 1.5);
        let Some(step) = plan.first() else {
            break;
        };
        apply(&mut setpoints, *step);
    }
    let choice =
        best_choice(&arms, &setpoints).expect("relaxed setpoints should accept the fast arm");
    assert!(choice.arm.arm_label().contains("np=32"));
}
