use std::collections::HashMap;

use identus_apollo::hash::Sha256Digest;

use crate::did::operation::{KeyUsage, PublicKeyId, UpdateOperationAction};
use crate::dlt::OperationMetadata;
use crate::protocol::rotation::{Action, Conflict, Record, State, update};
use crate::protocol::{DidStateConflictError, DidStateRc, Revocable};

/// None means the batch also needs service or context processing.
pub(super) fn key_only<'a>(
    state: &'a DidStateRc,
    actions: &'a [UpdateOperationAction],
    metadata: &OperationMetadata,
    next: Sha256Digest,
    limit: usize,
) -> Option<Result<DidStateRc, DidStateConflictError>> {
    // Intern by ID equality, not pointer or key material. Absence is a vacant
    // slot, never a revoked record. Include even keys untouched by the batch.
    let mut ids = Vec::new();
    let mut slots = HashMap::new();
    let mut intern = |id: &'a PublicKeyId| {
        *slots.entry(id).or_insert_with(|| {
            ids.push(id);
            ids.len() - 1
        })
    };
    let mut batch = Vec::with_capacity(actions.len());
    for action in actions {
        batch.push(match action {
            UpdateOperationAction::AddKey(key) => {
                Action::Add(intern(&key.id), key, key.data.usage() == KeyUsage::MasterKey)
            }
            UpdateOperationAction::RemoveKey(id) => Action::Remove(intern(id)),
            _ => return None,
        });
    }
    for (id, _) in &state.public_keys {
        intern(id);
    }

    let before = State {
        head: *state.prev_operation_hash,
        keys: ids
            .iter()
            .map(|&id| {
                state.public_keys.get(id).map(|pk| Record {
                    key: pk.get(),
                    master: pk.get().data.usage() == KeyUsage::MasterKey,
                    added: &pk.added_at,
                    revoked: pk.revoked_at.as_ref(),
                })
            })
            .collect(),
    };

    Some(match update(before, &batch, metadata, next, limit) {
        Ok(after) => {
            let mut candidate = state.clone();
            candidate.with_last_operation_hash(after.head);
            for record in after.keys.into_iter().flatten() {
                candidate.public_keys.insert(
                    record.key.id.clone(),
                    Revocable {
                        inner: record.key.clone(),
                        added_at: record.added.clone(),
                        revoked_at: record.revoked.cloned(),
                    },
                );
            }
            Ok(candidate)
        }
        Err(reason) => Err(match reason {
            Conflict::Duplicate(i) => DidStateConflictError::AddPublicKeyWithExistingId { id: ids[i].clone() },
            Conflict::Missing(i) => DidStateConflictError::RevokePublicKeyNotExists { id: ids[i].clone() },
            Conflict::Revoked(i) => DidStateConflictError::RevokePublicKeyIsAlreadyRevoked { id: ids[i].clone() },
            Conflict::NoMaster => DidStateConflictError::AfterUpdateMissingMasterKey,
            Conflict::TooMany(actual) => DidStateConflictError::AfterUpdatePublicKeyExceedLimit { limit, actual },
        }),
    })
}
