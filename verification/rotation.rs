//! Standalone translation root for the V1 key-only batch, not a second implementation.
#![allow(dead_code)]

#[path = "../lib/did-prism/src/protocol/kernel/rotation.rs"]
pub mod rotation;

#[cfg(test)]
mod rotation_tests;
