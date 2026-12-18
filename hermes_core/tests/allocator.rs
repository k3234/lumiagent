use hermes_core::{
    Acceptance, AllocError, Allocator, ModelProfile, ModelTier, Privacy, TaskKind, TaskNode,
};

fn task(id: &str, privacy: Privacy, min_quality: u8, required_context: u64) -> TaskNode {
    TaskNode {
        id: id.to_string(),
        prompt: format!("prompt for {id}"),
        privacy,
        required_context,
        depends_on: Vec::new(),
        min_quality,
        kind: TaskKind::Generic,
        acceptance: Acceptance::default(),
    }
}

fn task_of_kind(id: &str, privacy: Privacy, min_quality: u8, kind: TaskKind) -> TaskNode {
    let mut node = task(id, privacy, min_quality, 4096);
    node.kind = kind;
    node
}

fn model(
    name: &str,
    tier: ModelTier,
    max_context: u64,
    cost_per_1k: f64,
    privacy_cap: Privacy,
    quality_prior: u8,
) -> ModelProfile {
    ModelProfile {
        name: name.to_string(),
        tier,
        max_context,
        cost_per_1k,
        privacy_cap,
        quality_prior,
        source: None,
    }
}

fn fixture_models() -> Vec<ModelProfile> {
    vec![
        model(
            "qwen2.5:1.5b",
            ModelTier::LocalSmall,
            32768,
            0.05,
            Privacy::Secret,
            40,
        ),
        model(
            "qwen2.5:3b",
            ModelTier::LocalSmall,
            32768,
            0.1,
            Privacy::Secret,
            60,
        ),
        model(
            "qwen2.5:7b",
            ModelTier::LocalLarge,
            32768,
            0.3,
            Privacy::Secret,
            80,
        ),
        model(
            "cloud-large",
            ModelTier::Cloud,
            128000,
            1.0,
            Privacy::Public,
            95,
        ),
    ]
}

#[test]
fn test_public_simple_uses_cheapest_local() {
    let tasks = vec![task("t1", Privacy::Public, 10, 4096)];
    let assignments = Allocator::allocate(&tasks, &fixture_models()).expect("allocation failed");
    assert_eq!(assignments.len(), 1);
    assert_eq!(assignments[0].task_id, "t1");
    assert_eq!(assignments[0].model, "qwen2.5:1.5b");
    assert_eq!(
        assignments[0].reason,
        "privacy_ok; context_ok; quality_ok; lowest_tier_cost"
    );
}

#[test]
fn test_quality_routes_to_7b() {
    let tasks = vec![task("t2", Privacy::Internal, 70, 16384)];
    let assignments = Allocator::allocate(&tasks, &fixture_models()).expect("allocation failed");
    assert_eq!(assignments.len(), 1);
    assert_eq!(assignments[0].model, "qwen2.5:7b");
}

#[test]
fn test_secret_never_uses_cloud() {
    let tasks = vec![task("t3", Privacy::Secret, 10, 4096)];
    let assignments = Allocator::allocate(&tasks, &fixture_models()).expect("allocation failed");
    assert_eq!(assignments.len(), 1);
    assert_ne!(assignments[0].model, "cloud-large");
    assert_eq!(assignments[0].model, "qwen2.5:1.5b");
}

#[test]
fn test_no_eligible_model_errors() {
    let tasks = vec![task("t1", Privacy::Public, 0, 4096)];
    let models: Vec<ModelProfile> = Vec::new();
    let result = Allocator::allocate(&tasks, &models);
    match result {
        Err(AllocError::NoEligibleModel(id)) => assert_eq!(id, "t1"),
        Ok(assignments) => panic!("expected error, got {assignments:?}"),
    }
}

#[test]
fn test_quality_filter_excludes_low_prior() {
    let tasks = vec![task("t1", Privacy::Public, 90, 4096)];
    let models = fixture_models();
    let assignments = Allocator::allocate(&tasks, &models).expect("allocation failed");
    assert_eq!(assignments.len(), 1);
    assert_eq!(assignments[0].model, "cloud-large");

    let locals_only: Vec<ModelProfile> = models
        .into_iter()
        .filter(|m| m.tier != ModelTier::Cloud)
        .collect();
    match Allocator::allocate(&tasks, &locals_only) {
        Err(AllocError::NoEligibleModel(id)) => assert_eq!(id, "t1"),
        Ok(assignments) => panic!("expected error, got {assignments:?}"),
    }
}

#[test]
fn test_code_kind_raises_quality_floor() {
    let models = vec![
        model(
            "small-1.5b",
            ModelTier::LocalSmall,
            32768,
            0.05,
            Privacy::Public,
            40,
        ),
        model(
            "mid-3b",
            ModelTier::LocalSmall,
            32768,
            0.1,
            Privacy::Public,
            60,
        ),
        model(
            "large-7b",
            ModelTier::LocalLarge,
            32768,
            0.3,
            Privacy::Public,
            80,
        ),
    ];

    let code_tasks = vec![task_of_kind("c1", Privacy::Public, 0, TaskKind::Code)];
    let ranked = Allocator::rank_eligible(&code_tasks[0], &models);
    assert!(ranked.iter().all(|m| m.quality_prior >= 70));
    let assignments = Allocator::allocate(&code_tasks, &models).expect("allocation failed");
    assert_eq!(assignments[0].model, "large-7b");

    let generic_tasks = vec![task_of_kind("g1", Privacy::Public, 0, TaskKind::Generic)];
    let assignments = Allocator::allocate(&generic_tasks, &models).expect("allocation failed");
    assert_eq!(assignments[0].model, "small-1.5b");
}
