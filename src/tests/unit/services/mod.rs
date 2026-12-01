mod api_client;
mod app;
mod cache_service;
#[cfg(feature = "frdm")]
mod frdm_service;
mod history;
mod jds_request;
mod mock;
mod profinet_client;
mod slmp_client;
mod task;
mod tcp_client;
mod tcp_server;
// mod udp_client;      // Перенес функционал в vibro_monitir, оригинальный код оставил на месте
