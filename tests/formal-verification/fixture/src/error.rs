// These are modeled lock outcomes, not diagnostics. Keep extraction dependency-free
// rather than pulling in derive_more for Display and Error.
#[derive(Debug, PartialEq)]
pub enum Error {
    Unauthorized,
    InvalidTransition,
}
