use std::error::Error;
use std::fmt;
use std::time::Duration;

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

use crate::model::ModelProfile;

/// Model metadata discovered from a live Ollama server.
#[derive(Serialize, Debug, Clone)]
pub struct ProbedModel {
    pub name: String,
    pub context_tokens: Option<u64>,
    pub parameter_size: Option<String>,
    pub quantization: Option<String>,
    pub capabilities: Vec<String>,
    pub source: String,
}

/// Failure modes of a probe request.
#[derive(Debug, Clone)]
pub enum ProbeError {
    Http(String),
    Json(String),
    MissingModel(String),
}

impl fmt::Display for ProbeError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ProbeError::Http(message) => write!(f, "http error: {message}"),
            ProbeError::Json(message) => write!(f, "json error: {message}"),
            ProbeError::MissingModel(model) => write!(f, "missing model: '{model}'"),
        }
    }
}

impl Error for ProbeError {}

/// Ollama capability probe bound to a caller-supplied base URL.
pub struct ProbeClient {
    base_url: String,
    timeout: Duration,
}

impl ProbeClient {
    pub fn new(base_url: impl Into<String>, timeout: Duration) -> Self {
        Self {
            base_url: base_url.into(),
            timeout,
        }
    }

    fn agent(&self) -> ureq::Agent {
        ureq::AgentBuilder::new().timeout(self.timeout).build()
    }

    /// List installed model names via the tags endpoint.
    pub fn list_models(&self) -> Result<Vec<String>, ProbeError> {
        let url = format!("{}/api/tags", self.base_url.trim_end_matches('/'));
        let body = read_body(self.agent().get(&url).call())?;
        parse_tags(&body)
    }

    /// Fetch metadata for a single model via the show endpoint.
    pub fn show_model(&self, name: &str) -> Result<ProbedModel, ProbeError> {
        let url = format!("{}/api/show", self.base_url.trim_end_matches('/'));
        let payload = serde_json::json!({ "name": name });
        let body = read_body(self.agent().post(&url).send_json(payload))?;
        parse_show(name, &body)
    }
}

#[derive(Deserialize)]
struct TagsResponse {
    #[serde(default)]
    models: Vec<TagEntry>,
}

#[derive(Deserialize)]
struct TagEntry {
    name: String,
}

#[derive(Deserialize)]
struct ShowResponse {
    #[serde(default)]
    error: Option<String>,
    #[serde(default)]
    model_info: Map<String, Value>,
    #[serde(default)]
    details: Option<ShowDetails>,
    #[serde(default)]
    capabilities: Vec<String>,
}

#[derive(Deserialize)]
struct ShowDetails {
    #[serde(default)]
    parameter_size: Option<String>,
    #[serde(default)]
    quantization_level: Option<String>,
}

/// Parse the tags endpoint payload into model names.
pub fn parse_tags(json: &str) -> Result<Vec<String>, ProbeError> {
    let response: TagsResponse = serde_json::from_str(json)
        .map_err(|e| ProbeError::Json(format!("failed to parse tags response: {e}")))?;
    Ok(response
        .models
        .into_iter()
        .map(|entry| entry.name)
        .collect())
}

/// Parse the show endpoint payload into a probed model.
pub fn parse_show(name: &str, json: &str) -> Result<ProbedModel, ProbeError> {
    let response: ShowResponse = serde_json::from_str(json)
        .map_err(|e| ProbeError::Json(format!("failed to parse show response: {e}")))?;
    if let Some(message) = response.error {
        return Err(ProbeError::MissingModel(format!("{name}: {message}")));
    }
    let (parameter_size, quantization) = match response.details {
        Some(details) => (details.parameter_size, details.quantization_level),
        None => (None, None),
    };
    Ok(ProbedModel {
        name: name.to_string(),
        context_tokens: context_length(&response.model_info),
        parameter_size,
        quantization,
        capabilities: response.capabilities,
        source: "probed".to_string(),
    })
}

fn context_length(model_info: &Map<String, Value>) -> Option<u64> {
    model_info.iter().find_map(|(key, value)| {
        if key == "context_length" || key.ends_with(".context_length") {
            value.as_u64()
        } else {
            None
        }
    })
}

fn read_body(result: Result<ureq::Response, ureq::Error>) -> Result<String, ProbeError> {
    match result {
        Ok(response) => response
            .into_string()
            .map_err(|e| ProbeError::Http(format!("failed to read response body: {e}"))),
        Err(ureq::Error::Status(code, response)) => {
            let text = response.status_text().to_string();
            Err(ProbeError::Http(format!("status {code} {text}")))
        }
        Err(err) => Err(ProbeError::Http(err.to_string())),
    }
}

/// Merge probed metadata into a declared profile while keeping declared policy fields.
pub fn merge_profile(profile: &ModelProfile, probed: &ProbedModel) -> ModelProfile {
    let mut merged = profile.clone();
    if let Some(tokens) = probed.context_tokens {
        merged.max_context = tokens;
    }
    merged.source = Some("probed".to_string());
    merged
}
