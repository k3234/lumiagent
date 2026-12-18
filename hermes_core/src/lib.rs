pub mod acceptance;
pub mod allocator;
pub mod bench;
pub mod client;
pub mod controller;
pub mod executor;
pub mod model;
pub mod probe;
pub mod quality_gate;
pub mod review_log;
pub mod score;
pub mod task;
pub mod tuner;

pub use acceptance::{Acceptance, NumericCheck, TaskKind, check};
pub use allocator::{AllocError, Allocator, Assignment};
pub use bench::{
    BenchCase, BenchError, BenchResult, BenchSummary, BenchTask, run_bench, summarize, write_csv,
};
pub use client::{ClientError, GenerateOptions, GenerateResponse, ModelClient, OllamaClient};
pub use controller::{
    ArmObservation, Choice, ControlRow, HoldoutGate, RelaxStep, aggregate, apply, best_choice,
    control_trace, derive_setpoints, holdout_gate, relax_plan, write_control_csv,
};
pub use executor::{
    ContainsVerifier, ContractVerifier, ExecError, ExecutionResult, NonEmptyVerifier, Verifier,
    execute,
};
pub use model::{ModelProfile, ModelTier, Privacy};
pub use probe::{ProbeClient, ProbeError, ProbedModel, merge_profile};
pub use quality_gate::{
    Check, CheckResult, CodeArtifact, CommandCheck, GateError, QualityGate, QualityReport, Redo,
    run_until_pass,
};
pub use review_log::{ReviewLogError, ReviewRecord, append_jsonl, classify_error, load_jsonl};
pub use score::{Metrics, ScoreConfig, ScoreResult, rank, score};
pub use task::TaskNode;
pub use tuner::{
    ArmStat, TrialOutcome, TuneConfig, TuneError, TuneRow, Ucb1, derive_config, reward,
    write_csv as write_tune_csv,
};
