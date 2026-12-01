//!
//! Display input points on the various types of diagrams.
//! 
//! **Note !** To activate fn Plot use:
//! - `cargo test --features=plot` or 
//! - `cargo run --features=plot`
#[cfg(feature = "ui")]
mod fn_plot;
#[cfg(feature = "plot")]
#[cfg(feature = "ui")]
mod ui_plot;

#[cfg(feature = "ui")]
pub use fn_plot::*;
#[cfg(feature = "plot")]
#[cfg(feature = "ui")]
pub use ui_plot::*;


