//! V1 key eligibility only. The processor must still choose the candidate or pre-operation state,
//! parse and look up the signer, reject revoked keys, classify the operation and map the key usage.
//! It must bind the selected key, re-encoded operation and supplied signature to verification and
//! preserve error precedence. Eligibility alone does not authorize an operation.

use crate::did::operation::KeyUsage;

pub(super) enum OperationClass {
    Storage,
    NonStorage,
}

pub(super) fn is_eligible(usage: KeyUsage, class: OperationClass) -> bool {
    matches!(
        (usage, class),
        (KeyUsage::MasterKey, OperationClass::NonStorage) | (KeyUsage::VdrKey, OperationClass::Storage)
    )
}
