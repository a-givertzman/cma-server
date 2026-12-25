use clap::Parser;
use debugging::session::LogLevel;
/// Application CLI arguments
#[derive(Parser, Debug)]
#[command(version, about = "CMA Server | Handling data on fly", long_about = None)]
pub struct Cli {
    /// Paths to configuration files separated by spaces (default: `config.yaml` in the current directory)
    ///
    /// Example: `cma-server --config my-conf.yaml`
    /// Example: `cma-server --config my-conf.yaml cma-recorder.yaml`
    /// Example: `cargo run --release -- --config my-conf.yaml cma-recorder.yaml`
    #[arg(short, long, value_parser, num_args = 1.., value_delimiter = ' ')]
    pub config: Option<Vec<String>>,
    /// Clear the terminal at startup
    ///
    /// Example: `cma-server --clear`
    /// Example: `cargo run --release -- --clear`
    #[arg(long)]
    pub clear: bool,
    /// Logging level: `info` (default), `debug`, `trace`, `warn`, `error`, `off`
    ///
    /// Example: `cma-server --log-level debug`
    /// Example: `cargo run --release -- --log-level debug`
    #[arg(long, value_parser = parse_log_level)]
    pub log_level: Option<LogLevel>,
}

fn parse_log_level(s: &str) -> Result<LogLevel, String> {
    match s.to_lowercase().as_str() {
        "info" => Ok(LogLevel::Info),
        "debug" => Ok(LogLevel::Debug),
        "trace" => Ok(LogLevel::Trace),
        "warn" | "warning" => Ok(LogLevel::Warn),
        "err" | "error" => Ok(LogLevel::Error),
        "off" => Ok(LogLevel::Off),
        _ => Err(format!("Unknown log level: {s}")),
    }
}