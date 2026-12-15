//! Non-vacuity: discharge authorize's callback premises on both outcomes.
use vstd::prelude::*;

use crate::authorization::{Kind, Signer, authorize};
use crate::key_usage::KeyUsage::MasterKey;

verus! {

fn matches_tuple(k: u8, m: u8, s: u8) -> (valid: bool)
    ensures valid == (k == 7 && m == 8 && s == 9),
{
    k == 7 && m == 8 && s == 9
}

fn reach_accept_and_reject() {
    let key = Signer { key: 7u8, usage: MasterKey, revoked: false };
    let yes = authorize(Some(key), Some((Kind::UpdateDid, 8u8)), 9u8, matches_tuple);
    assert(yes.is_ok());

    let key = Signer { key: 7u8, usage: MasterKey, revoked: false };
    let no = authorize(Some(key), Some((Kind::UpdateDid, 8u8)), 6u8, matches_tuple);
    assert(no.is_err());
}

}
