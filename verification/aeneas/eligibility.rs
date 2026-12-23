//! Translation root. Import the production modules without protobuf or crypto.
#![allow(dead_code)]

#[path = "../../lib/did-prism/src/did/operation/usage.rs"]
mod key_usage;

mod did {
    pub mod operation {
        pub use crate::key_usage::KeyUsage;
    }
}

#[path = "../../lib/did-prism/src/protocol/kernel/mod.rs"]
mod kernel;
