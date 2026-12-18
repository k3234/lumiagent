use hermes_core::model::{ModelTier, Privacy};
use hermes_core::probe::{parse_show, parse_tags};
use hermes_core::{ModelProfile, ProbedModel, merge_profile};

#[test]
fn parse_tags_reads_model_names() {
    let json = r#"{
        "models": [
            {"name": "qwen2.5:1.5b", "size": 9860629504},
            {"name": "qwen2.5:7b"}
        ]
    }"#;
    let names = parse_tags(json).expect("tags payload should parse");
    assert_eq!(names, vec!["qwen2.5:1.5b", "qwen2.5:7b"]);
}

#[test]
fn parse_show_reads_context_and_details() {
    let json = r#"{
        "model_info": {
            "qwen2.model.context_length": 32768,
            "general.parameter_count": 7616000000
        },
        "details": {
            "parameter_size": "7.6B",
            "quantization_level": "Q4_K_M"
        },
        "capabilities": ["completion", "tools"]
    }"#;
    let probed = parse_show("qwen2.5:7b", json).expect("show payload should parse");
    assert_eq!(probed.name, "qwen2.5:7b");
    assert_eq!(probed.context_tokens, Some(32768));
    assert_eq!(probed.parameter_size.as_deref(), Some("7.6B"));
    assert_eq!(probed.quantization.as_deref(), Some("Q4_K_M"));
    assert_eq!(probed.capabilities, vec!["completion", "tools"]);
    assert_eq!(probed.source, "probed");
}

#[test]
fn parse_show_defaults_optional_fields() {
    let json = r#"{"model_info": {}}"#;
    let probed = parse_show("tiny:latest", json).expect("show payload should parse");
    assert_eq!(probed.context_tokens, None);
    assert_eq!(probed.parameter_size, None);
    assert_eq!(probed.quantization, None);
    assert!(probed.capabilities.is_empty());
}

#[test]
fn merge_profile_overrides_context_only() {
    let profile = ModelProfile {
        name: "qwen2.5:7b".to_string(),
        tier: ModelTier::LocalLarge,
        max_context: 8192,
        cost_per_1k: 0.3,
        privacy_cap: Privacy::Secret,
        quality_prior: 80,
        source: None,
    };
    let probed = ProbedModel {
        name: "qwen2.5:7b".to_string(),
        context_tokens: Some(32768),
        parameter_size: Some("7.6B".to_string()),
        quantization: Some("Q4_K_M".to_string()),
        capabilities: vec!["completion".to_string()],
        source: "probed".to_string(),
    };
    let merged = merge_profile(&profile, &probed);
    assert_eq!(merged.max_context, 32768);
    assert_eq!(merged.source, Some("probed".to_string()));
    assert_eq!(merged.tier, ModelTier::LocalLarge);
    assert_eq!(merged.privacy_cap, Privacy::Secret);
    assert_eq!(merged.cost_per_1k, 0.3);
    assert_eq!(merged.quality_prior, 80);
}

#[test]
fn merge_profile_keeps_declared_context_when_probe_missing() {
    let profile = ModelProfile {
        name: "cloud-large".to_string(),
        tier: ModelTier::Cloud,
        max_context: 128000,
        cost_per_1k: 1.0,
        privacy_cap: Privacy::Public,
        quality_prior: 95,
        source: Some("declared".to_string()),
    };
    let probed = ProbedModel {
        name: "cloud-large".to_string(),
        context_tokens: None,
        parameter_size: None,
        quantization: None,
        capabilities: Vec::new(),
        source: "probed".to_string(),
    };
    let merged = merge_profile(&profile, &probed);
    assert_eq!(merged.max_context, 128000);
    assert_eq!(merged.source, Some("probed".to_string()));
}
