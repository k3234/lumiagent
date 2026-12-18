use std::error::Error;
use std::fmt;
use std::time::Duration;

use serde::{Deserialize, Serialize};

/// Sampling knobs forwarded to the Ollama generate API.
#[derive(Serialize, Debug, Clone, Copy, Default)]
pub struct GenerateOptions {
    #[serde(skip_serializing_if = "Option::is_none")]
    pub num_predict: Option<u32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub temperature: Option<f32>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub num_ctx: Option<u32>,
    /// Sent as a top-level request field instead of an `options` entry.
    #[serde(skip)]
    pub think: Option<bool>,
}

/// Decoded payload of the Ollama generate API.
#[derive(Deserialize, Debug, Clone, Default)]
pub struct GenerateResponse {
    pub response: String,
    #[serde(default)]
    pub eval_count: Option<u64>,
    #[serde(default)]
    pub eval_duration: Option<u64>,
    #[serde(default)]
    pub total_duration: Option<u64>,
    #[serde(default)]
    pub load_duration: Option<u64>,
    #[serde(default)]
    pub prompt_eval_count: Option<u64>,
    #[serde(default)]
    pub prompt_eval_duration: Option<u64>,
}

/// Failure modes of a model client call.
#[derive(Debug, Clone)]
pub enum ClientError {
    Http(String),
    Json(String),
    EmptyModel(String),
}

impl fmt::Display for ClientError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ClientError::Http(message) => write!(f, "http error: {message}"),
            ClientError::Json(message) => write!(f, "json error: {message}"),
            ClientError::EmptyModel(model) => write!(f, "empty model name: '{model}'"),
        }
    }
}

impl Error for ClientError {}

/// Text generation backend.
pub trait ModelClient {
    fn generate(
        &self,
        model: &str,
        prompt: &str,
        options: &GenerateOptions,
    ) -> Result<GenerateResponse, ClientError>;
}

#[derive(Serialize)]
struct GenerateRequest<'a> {
    model: &'a str,
    prompt: &'a str,
    stream: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    think: Option<bool>,
    options: &'a GenerateOptions,
}

/// Ollama HTTP client bound to a caller-supplied base URL.
pub struct OllamaClient {
    base_url: String,
    timeout: Duration,
}

impl OllamaClient {
    pub fn new(base_url: impl Into<String>, timeout: Duration) -> Self {
        Self {
            base_url: base_url.into(),
            timeout,
        }
    }
}

impl ModelClient for OllamaClient {
    fn generate(
        &self,
        model: &str,
        prompt: &str,
        options: &GenerateOptions,
    ) -> Result<GenerateResponse, ClientError> {
        if model.trim().is_empty() {
            return Err(ClientError::EmptyModel(model.to_string()));
        }
        let url = format!("{}/api/generate", self.base_url.trim_end_matches('/'));
        let agent = ureq::AgentBuilder::new().timeout(self.timeout).build();
        let body = GenerateRequest {
            model,
            prompt,
            stream: false,
            think: options.think,
            options,
        };
        match agent.post(&url).send_json(&body) {
            Ok(response) => response
                .into_json::<GenerateResponse>()
                .map_err(|e| ClientError::Json(format!("failed to decode response body: {e}"))),
            Err(ureq::Error::Status(code, response)) => {
                let text = response.status_text().to_string();
                Err(ClientError::Http(format!("status {code} {text}")))
            }
            Err(err) => Err(ClientError::Http(err.to_string())),
        }
    }
}
