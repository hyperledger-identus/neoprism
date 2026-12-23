//! Standalone translation root: all three modules are production files.
#![allow(dead_code)]

#[path = "../lib/did-prism/src/did/operation/usage.rs"]
pub mod key_usage;

pub mod did {
    pub mod operation {
        pub use crate::key_usage::KeyUsage;
    }
}

#[path = "../lib/did-prism/src/protocol/kernel/mod.rs"]
mod kernel;

#[path = "../lib/did-prism/src/protocol/kernel/authorization.rs"]
pub mod authorization;

#[cfg(test)]
mod authorization_tests;
