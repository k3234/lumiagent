use std::error::Error;
use std::fmt;

use serde::Serialize;

use crate::model::ModelProfile;
use crate::task::TaskNode;

/// Placement of one task onto one model.
#[derive(Serialize, Debug, Clone)]
pub struct Assignment {
    pub task_id: String,
    pub model: String,
    pub reason: String,
}

/// Failure modes of the allocation pass.
#[derive(Debug, Clone)]
pub enum AllocError {
    NoEligibleModel(String),
}

impl fmt::Display for AllocError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            AllocError::NoEligibleModel(task_id) => {
                write!(f, "no eligible model for task '{task_id}'")
            }
        }
    }
}

impl Error for AllocError {}

/// Stateless task-to-model allocator.
pub struct Allocator;

const REASON: &str = "privacy_ok; context_ok; quality_ok; lowest_tier_cost";

impl Allocator {
    /// Allocates every task independently, in input order.
    pub fn allocate(
        tasks: &[TaskNode],
        models: &[ModelProfile],
    ) -> Result<Vec<Assignment>, AllocError> {
        let mut assignments = Vec::with_capacity(tasks.len());
        for task in tasks {
            let chosen = Self::rank_eligible(task, models)
                .into_iter()
                .next()
                .ok_or_else(|| AllocError::NoEligibleModel(task.id.clone()))?;
            assignments.push(Assignment {
                task_id: task.id.clone(),
                model: chosen.name.clone(),
                reason: REASON.to_string(),
            });
        }
        Ok(assignments)
    }

    /// Returns every eligible model ordered by tier, cost, then name.
    pub fn rank_eligible<'a>(task: &TaskNode, models: &'a [ModelProfile]) -> Vec<&'a ModelProfile> {
        let quality_floor = task.min_quality.max(task.kind.preferred_quality_floor());
        let mut eligible: Vec<&ModelProfile> = models
            .iter()
            .filter(|m| {
                m.privacy_cap >= task.privacy
                    && m.max_context >= task.required_context
                    && m.quality_prior >= quality_floor
            })
            .collect();
        eligible.sort_by(|a, b| {
            a.tier
                .cmp(&b.tier)
                .then_with(|| a.cost_per_1k.total_cmp(&b.cost_per_1k))
                .then_with(|| a.name.cmp(&b.name))
        });
        eligible
    }
}
