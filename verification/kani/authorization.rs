//! AUTH.SIGNED, after signer lookup and operation parsing.
#[path = "../authorization.rs"]
mod target;
use key_usage::KeyUsage;
use target::authorization::{Kind, Signer, authorize};
pub use target::{did, key_usage};

#[kani::proof]
fn signed_decision() {
    // Total decoding: no assumptions or discarded bit patterns. Absent values have aliases.
    let selectors: u8 = kani::any();
    let usage = selectors & 7;
    let present = selectors & 8 != 0;
    let revoked = selectors & 16 != 0;
    let kind = selectors >> 5;
    let key: bool = kani::any();
    let message: bool = kani::any();
    let signature: bool = kani::any();
    let table: u8 = kani::any();
    // Every total predicate on Bool × Bool × Bool, not an unbound success flag.
    let verify = |k: bool, m: bool, s: bool| {
        let index = ((k as u8) << 2) | ((m as u8) << 1) | s as u8;
        table & (1 << index) != 0
    };
    let signer = present.then_some(Signer {
        key,
        revoked,
        usage: match usage {
            0 => KeyUsage::MasterKey,
            1 => KeyUsage::IssuingKey,
            2 => KeyUsage::KeyAgreementKey,
            3 => KeyUsage::AuthenticationKey,
            4 => KeyUsage::RevocationKey,
            5 => KeyUsage::CapabilityInvocationKey,
            6 => KeyUsage::CapabilityDelegationKey,
            _ => KeyUsage::VdrKey,
        },
    });
    let operation = match kind {
        0 => Some((Kind::CreateDid, message)),
        1 => Some((Kind::UpdateDid, message)),
        2 => Some((Kind::DeactivateDid, message)),
        3 => Some((Kind::ProtocolVersionUpdate, message)),
        4 => Some((Kind::CreateStorage, message)),
        5 => Some((Kind::UpdateStorage, message)),
        6 => Some((Kind::DeactivateStorage, message)),
        _ => None,
    };
    let accepted = authorize(signer, operation, signature, verify).is_ok();

    // Prism.classify + Prism.eligible (AUTH.ROLE): four method operations, three storage.
    let method = kind < 4;
    let eligible = usage == if method { 0 } else { 7 };
    let live = present && !revoked;
    let signed = verify(key, message, signature);
    // Prism.authorized (AUTH.SIGNED): both acceptance and rejection, not error precedence.
    let expected = live && kind != 7 && eligible && signed;
    kani::cover!(expected && method, "valid master");
    kani::cover!(expected && !method, "valid vdr");
    kani::cover!(!present && kind != 7, "missing key");
    kani::cover!(present && revoked && kind != 7 && eligible && signed, "revoked key");
    kani::cover!(live && kind == 7, "missing operation");
    kani::cover!(live && kind != 7 && eligible && !signed, "invalid signature");
    kani::cover!(
        live && kind >= 4 && kind != 7 && usage == 0 && signed,
        "master on storage"
    );
    kani::cover!(live && method && usage == 7 && signed, "vdr on method");
    kani::cover!(live && kind != 7 && usage > 0 && usage < 7 && signed, "other purpose");
    assert!(accepted == expected, "AUTH.SIGNED decision mismatch");
}
