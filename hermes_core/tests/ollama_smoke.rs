use std::time::Duration;

use hermes_core::{GenerateOptions, ModelClient, OllamaClient};

#[test]
#[ignore = "requires a running Ollama endpoint via HERMES_OLLAMA_URL"]
fn real_ollama_smoke() {
    let base_url = std::env::var("HERMES_OLLAMA_URL")
        .expect("set HERMES_OLLAMA_URL to your local Ollama endpoint");
    let model = std::env::var("HERMES_OLLAMA_MODEL").unwrap_or_else(|_| "qwen2.5:7b".to_string());
    let client = OllamaClient::new(base_url, Duration::from_secs(120));
    let options = GenerateOptions {
        num_predict: Some(16),
        temperature: Some(0.0),
        num_ctx: None,
        think: None,
    };

    let response = client
        .generate(&model, "Reply with exactly: OK", &options)
        .expect("ollama generate failed");

    assert!(response.response.contains("OK"));
}
