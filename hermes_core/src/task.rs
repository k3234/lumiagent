use serde::{Deserialize, Serialize};

use crate::acceptance::{Acceptance, TaskKind};
use crate::model::Privacy;

/// A single unit of work to be placed on a model.
#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct TaskNode {
    pub id: String,
    pub prompt: String,
    pub privacy: Privacy,
    pub required_context: u64,
    pub depends_on: Vec<String>,
    /// Minimum model quality prior required to accept this task.
    #[serde(default)]
    pub min_quality: u8,
    /// Task kind that raises the minimum quality prior to its preferred floor.
    #[serde(default)]
    pub kind: TaskKind,
    /// Output contract checked after generation.
    #[serde(default)]
    pub acceptance: Acceptance,
}
