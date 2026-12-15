//! Authorization after signer ID parsing and lookup. The adapter supplies the verification predicate.
use super::kernel::{OperationClass, is_eligible};
use crate::did::operation::KeyUsage;

pub(crate) enum Kind {
    CreateDid,
    UpdateDid,
    DeactivateDid,
    ProtocolVersionUpdate,
    CreateStorage,
    UpdateStorage,
    DeactivateStorage,
}

pub(crate) struct Signer<K> {
    pub(crate) usage: KeyUsage,
    pub(crate) revoked: bool,
    pub(crate) key: K,
}

#[derive(Debug, PartialEq, Eq)]
pub(crate) enum Denial {
    MissingKey,
    Revoked,
    MissingOperation,
    InvalidKey(KeyUsage),
    InvalidSignature,
}

pub(crate) fn authorize<K, M, S>(
    signer: Option<Signer<K>>,
    operation: Option<(Kind, M)>,
    signature: S,
    verify: impl FnOnce(K, M, S) -> bool,
) -> Result<(), Denial> {
    let Some(signer) = signer else {
        return Err(Denial::MissingKey);
    };
    if signer.revoked {
        return Err(Denial::Revoked);
    }
    let Some((kind, message)) = operation else {
        return Err(Denial::MissingOperation);
    };
    let class = match kind {
        Kind::CreateStorage | Kind::UpdateStorage | Kind::DeactivateStorage => OperationClass::Storage,
        Kind::CreateDid | Kind::UpdateDid | Kind::DeactivateDid | Kind::ProtocolVersionUpdate => {
            OperationClass::NonStorage
        }
    };
    if !is_eligible(signer.usage, class) {
        return Err(Denial::InvalidKey(signer.usage));
    }
    if !verify(signer.key, message, signature) {
        return Err(Denial::InvalidSignature);
    }
    Ok(())
}
