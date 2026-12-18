use hermes_core::tuner::{TuneArm, write_csv};
use hermes_core::{
    Metrics, ScoreConfig, TrialOutcome, TuneConfig, TuneError, TuneRow, Ucb1, derive_config,
    reward, score,
};

fn arm(num_predict: u32, temperature: f32) -> TuneArm {
    TuneArm {
        num_predict,
        temperature,
    }
}

fn outcome(passed: u32, total: u32, mean_latency_s: f64, total_cost: f64) -> TrialOutcome {
    TrialOutcome {
        passed,
        total,
        mean_latency_s,
        total_cost,
    }
}

#[test]
fn test_untried_arms_selected_in_order() {
    let config = TuneConfig {
        arms: vec![arm(7, 0.0), arm(9, 0.0), arm(11, 0.0)],
        exploration: 1.0,
        rounds: 3,
    };
    let mut bandit = Ucb1::new(config).expect("config should be valid");

    for expected in 0..3 {
        let arm = bandit.select();
        assert_eq!(arm, expected);
        bandit.update(arm, 0.5).expect("update should succeed");
    }

    let pulls: Vec<u32> = bandit.stats().iter().map(|stat| stat.pulls).collect();
    assert_eq!(pulls, vec![1, 1, 1]);
}

#[test]
fn test_bandit_converges_on_best_arm() {
    let config = TuneConfig {
        arms: vec![arm(16, 0.0), arm(32, 0.0), arm(64, 0.0)],
        exploration: 1.0,
        rounds: 60,
    };
    let mut bandit = Ucb1::new(config).expect("config should be valid");
    let mut last = 0;

    for _ in 0..60 {
        let arm = bandit.select();
        let observed = if arm == 1 { 1.0 } else { 0.0 };
        bandit.update(arm, observed).expect("update should succeed");
        last = arm;
    }

    let stats = bandit.stats();
    assert!(stats[1].pulls > stats[0].pulls);
    assert!(stats[1].pulls > stats[2].pulls);
    assert!(stats[1].mean_reward() > 0.7);
    assert_eq!(last, 1);
}

#[test]
fn test_reward_keeps_gradient_under_quality_floor() {
    let trial = outcome(3, 5, 0.4, 0.001);

    let value = reward(&trial, &ScoreConfig::default());
    assert!(value > 0.0, "reward should stay positive, got {value}");

    let metrics = Metrics {
        name: "trial".to_string(),
        quality: 0.6,
        cost: 0.001,
        latency_s: 0.4,
        coverage: 1.0,
        pressure: 0.0,
        note: None,
    };
    let strict = score(&metrics, &ScoreConfig::default());
    assert!(!strict.feasible);
    assert!((strict.product - 0.0).abs() < 1e-12);
}

#[test]
fn test_invalid_configs_rejected() {
    let empty = TuneConfig {
        arms: Vec::new(),
        ..TuneConfig::default()
    };
    assert!(empty.validate().is_err());
    assert!(Ucb1::new(empty).is_err());

    let zero_rounds = TuneConfig {
        rounds: 0,
        ..TuneConfig::default()
    };
    assert!(zero_rounds.validate().is_err());

    let duplicates = TuneConfig {
        arms: vec![arm(16, 0.0), arm(16, 0.0), arm(32, 0.0)],
        ..TuneConfig::default()
    };
    assert!(duplicates.validate().is_err());

    let zero_arm = TuneConfig {
        arms: vec![arm(0, 0.0), arm(16, 0.0)],
        ..TuneConfig::default()
    };
    assert!(zero_arm.validate().is_err());

    let negative_exploration = TuneConfig {
        exploration: -0.5,
        ..TuneConfig::default()
    };
    assert!(negative_exploration.validate().is_err());

    let too_many_rounds = TuneConfig {
        rounds: hermes_core::tuner::MAX_ROUNDS + 1,
        ..TuneConfig::default()
    };
    assert!(too_many_rounds.validate().is_err());

    let too_few_rounds = TuneConfig {
        arms: vec![arm(16, 0.0), arm(32, 0.0), arm(64, 0.0), arm(128, 0.0)],
        rounds: 2,
        exploration: 1.0,
    };
    assert!(too_few_rounds.validate().is_err());
}

#[test]
fn test_duplicate_arm_pairs_rejected() {
    let duplicate_pair = TuneConfig {
        arms: vec![arm(16, 0.2), arm(32, 0.0), arm(16, 0.2)],
        rounds: 3,
        exploration: 1.0,
    };
    assert!(duplicate_pair.validate().is_err());
    assert!(Ucb1::new(duplicate_pair).is_err());

    let shared_num_predict = TuneConfig {
        arms: vec![arm(16, 0.0), arm(16, 0.2)],
        rounds: 2,
        exploration: 1.0,
    };
    assert!(shared_num_predict.validate().is_ok());
}

#[test]
fn test_grid_arms_selected_in_declaration_order() {
    let config = TuneConfig {
        arms: vec![arm(16, 0.0), arm(16, 0.2), arm(32, 0.0), arm(32, 0.2)],
        rounds: 4,
        exploration: 1.0,
    };
    let mut bandit = Ucb1::new(config).expect("config should be valid");

    for expected in 0..4 {
        let index = bandit.select();
        assert_eq!(index, expected);
        bandit.update(index, 0.5).expect("update should succeed");
    }

    let temperatures: Vec<f32> = bandit
        .stats()
        .iter()
        .map(|stat| stat.arm.temperature)
        .collect();
    assert_eq!(temperatures, vec![0.0, 0.2, 0.0, 0.2]);
}

#[test]
fn test_invalid_temperature_rejected() {
    let nan_temperature = TuneConfig {
        arms: vec![arm(16, f32::NAN)],
        rounds: 1,
        exploration: 1.0,
    };
    assert!(nan_temperature.validate().is_err());

    let too_hot = TuneConfig {
        arms: vec![arm(16, 2.5)],
        rounds: 1,
        exploration: 1.0,
    };
    assert!(too_hot.validate().is_err());

    let negative = TuneConfig {
        arms: vec![arm(16, -0.1)],
        rounds: 1,
        exploration: 1.0,
    };
    assert!(negative.validate().is_err());

    let upper_bound = TuneConfig {
        arms: vec![arm(16, 2.0)],
        rounds: 1,
        exploration: 1.0,
    };
    assert!(upper_bound.validate().is_ok());
}

#[test]
fn test_derive_config_uses_medians() {
    let outcomes = vec![
        outcome(2, 3, 0.2, 0.001),
        outcome(3, 3, 0.4, 0.002),
        outcome(3, 3, 0.6, 0.003),
        outcome(3, 3, 0.8, 0.004),
    ];

    let config = derive_config(&outcomes);

    assert!(
        (config.budget - 0.0025).abs() < 1e-12,
        "budget {}",
        config.budget
    );
    assert!(
        (config.latency_target_s - 0.5).abs() < 1e-12,
        "latency target {}",
        config.latency_target_s
    );
    assert_eq!(config.quality_floor, 0.0);
    assert_eq!(config.max_pressure, 1.0);
}

#[test]
fn test_derive_config_falls_back_on_zero_measurements() {
    let config = derive_config(&[outcome(0, 3, 0.0, 0.0)]);

    assert!(config.budget > 0.0);
    assert!(config.latency_target_s > 0.0);
}

#[test]
fn test_update_rejects_bad_index_and_non_finite_reward() {
    let mut bandit = Ucb1::new(TuneConfig {
        arms: vec![arm(16, 0.0), arm(32, 0.0)],
        exploration: 1.0,
        rounds: 2,
    })
    .expect("config should be valid");

    assert!(matches!(bandit.update(5, 0.1), Err(TuneError::Index(5))));
    assert!(bandit.update(0, f64::NAN).is_err());
    assert!(bandit.update(0, f64::INFINITY).is_err());
    assert_eq!(bandit.stats()[0].pulls, 0);
}

#[test]
fn test_write_csv_header_and_rows() {
    let path = std::env::temp_dir().join(format!("hermes_tune_{}.csv", std::process::id()));
    let path_text = path.to_string_lossy().to_string();
    let rows = vec![
        TuneRow {
            seed: 1,
            round: 1,
            model: "qwen2.5:3b".to_string(),
            num_predict: 16,
            temperature: 0.0,
            think: None,
            passed: 2,
            total: 4,
            pass_rate: 0.5,
            mean_latency_s: 0.4,
            total_cost: 0.002,
            reward: 0.48,
            pulls: 1,
        },
        TuneRow {
            seed: 1,
            round: 2,
            model: "qwen2.5:3b".to_string(),
            num_predict: 32,
            temperature: 0.2,
            think: None,
            passed: 3,
            total: 4,
            pass_rate: 0.75,
            mean_latency_s: 0.6,
            total_cost: 0.004,
            reward: 0.71,
            pulls: 1,
        },
    ];

    write_csv(&path_text, &rows).expect("write_csv failed");
    let content = std::fs::read_to_string(&path).expect("read back failed");
    std::fs::remove_file(&path).ok();

    let mut lines = content.lines();
    let header = lines.next().expect("csv is empty");
    assert_eq!(
        header,
        "seed,round,model,num_predict,temperature,think,passed,total,pass_rate,mean_latency_s,total_cost,reward,pulls"
    );
    assert_eq!(content.lines().count(), 3);
}
