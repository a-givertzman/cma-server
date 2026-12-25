mod domain;
mod conf;
mod infra;
mod services;
mod sync;
mod tcp;
#[cfg(test)]
mod tests;

pub(crate) use domain::short_type_name;
pub(crate) use domain::short_type_name as me;
pub(crate) use sal_core::error::Error;

use std::path::PathBuf;
use clap::Parser;
use debugging::session::{DebugSession, LogLevel};
use sal_core::dbg::Dbg;
use services::app::app::App;
use crate::domain::cli::cli::Cli;

fn main() {
    let dbg = Dbg::own("main");
    let cli = Cli::parse();
    #[cfg(target_os = "linux")]
    {
        if cli.clear {
            let _ = std::process::Command::new("clear").status();
        }
    }
    DebugSession::new()
        .filter(cli.log_level.unwrap_or(LogLevel::Info))
        .module("sal_sync::thread_pool", cli.log_level.unwrap_or(LogLevel::Info))
        .init().unwrap();

    let path = cli.config.map_or_else(
        || vec![PathBuf::from("config.yaml")],
        |args| {
            args.into_iter().map(PathBuf::from).collect()
        }
    );
    let app = App::new(path);
    if let Err(err) = app.run() {
        log::error!("{dbg} | Can't execute App, error: {:#?}", err);
    };
}
