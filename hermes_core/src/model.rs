use serde::{Deserialize, Serialize};

/// Data sensitivity level. Ordering is Public < Internal < Secret.
#[derive(Serialize, Deserialize, Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
#[serde(rename_all = "snake_case")]
pub enum Privacy {
    Public,
    Internal,
    Secret,
}

/// Model placement tier. Ordering is LocalSmall < LocalLarge < Cloud.
#[derive(Serialize, Deserialize, Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
#[serde(rename_all = "snake_case")]
pub enum ModelTier {
    LocalSmall,
    LocalLarge,
    Cloud,
}

fn default_quality_prior() -> u8 {
    50
}

/// Static description of a candidate model.
#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct ModelProfile {
    pub name: String,
    pub tier: ModelTier,
    pub max_context: u64,
    pub cost_per_1k: f64,
    pub privacy_cap: Privacy,
    /// Expected output quality on a 0-100 scale.
    #[serde(default = "default_quality_prior")]
    pub quality_prior: u8,
    /// Origin of the profile facts, e.g. declared or probed.
    #[serde(default)]
    pub source: Option<String>,
}
