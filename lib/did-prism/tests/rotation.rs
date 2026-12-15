use identus_apollo::crypto::secp256k1::Secp256k1PrivateKey;
use identus_apollo::hash::Sha256Digest;
use identus_did_prism::did::{CanonicalPrismDid, PrismDidOps};
use identus_did_prism::proto::prism::prism_operation::Operation;
use identus_did_prism::proto::prism_ssi::update_didaction::Action;
use identus_did_prism::proto::prism_ssi::{AddKeyAction, KeyUsage, ProtoUpdateDID, RemoveKeyAction, UpdateDIDAction};
use identus_did_prism::protocol::error::{DidStateConflictError as Conflict, ProcessError};
use identus_did_prism::protocol::resolver::resolve_published;
use test_utils::{CreateDidOptions, new_create_did_operation, new_public_key, new_signed_operation, populate_metadata};

mod test_utils;

fn add(id: &str, usage: KeyUsage, sk: &Secp256k1PrivateKey) -> Action {
    Action::AddKey(AddKeyAction {
        key: Some(new_public_key(id, usage, sk)).into(),
        ..Default::default()
    })
}

fn remove(id: &str) -> Action {
    Action::RemoveKey(RemoveKeyAction {
        keyId: id.into(),
        ..Default::default()
    })
}

fn update(did: &CanonicalPrismDid, prev: Sha256Digest, actions: Vec<Action>) -> Operation {
    Operation::UpdateDid(ProtoUpdateDID {
        previous_operation_hash: prev.to_vec(),
        id: did.suffix_hex().to_string(),
        actions: actions
            .into_iter()
            .map(|action| UpdateDIDAction {
                action: Some(action),
                ..Default::default()
            })
            .collect(),
        ..Default::default()
    })
}

#[test]
fn rotation_counts_retained_not_active_keys() {
    let fresh = Secp256k1PrivateKey::from_slice(&[2; 32]).unwrap();
    // Method 648–652 permits the second case: 50 active. V1 counts 51 including the outgoing master.
    for (initial, replace, accepts) in [(49, true, true), (50, true, false), (50, false, false)] {
        let (create, head, old) = new_create_did_operation(Some(CreateDidOptions {
            public_keys: Some(
                (1..initial)
                    .map(|i| new_public_key(&format!("k{i}"), KeyUsage::ISSUING_KEY, &fresh))
                    .collect(),
            ),
            ..Default::default()
        }));
        let did = CanonicalPrismDid::from_operation(create.operation.as_ref().unwrap()).unwrap();
        let mut actions = vec![add("fresh", KeyUsage::MASTER_KEY, &fresh)];
        if replace {
            actions.insert(0, remove("master-0"));
        }
        let (rotation, next) = new_signed_operation("master-0", &old, update(&did, head, actions));
        let (state, debug) = resolve_published(populate_metadata(vec![create, rotation]));
        let state = state.unwrap();
        assert!(debug[0].2.is_none());
        if accepts {
            assert!(debug[1].2.is_none(), "{:?}", debug[1].2);
            assert_eq!(*state.last_operation_hash, next);
            assert_eq!(state.public_keys.len(), initial);
        } else {
            assert!(matches!(
                debug[1].2,
                Some(ProcessError::DidStateConflict {
                    source: Conflict::AfterUpdatePublicKeyExceedLimit { limit: 50, actual: 51 }
                })
            ));
            assert_eq!(*state.last_operation_hash, head);
            assert_eq!(state.public_keys.len(), initial);
            assert!(state.public_keys.iter().any(|key| key.id.as_str() == "master-0"));
        }
    }
}

#[test]
fn failed_batches_preserve_the_published_state_and_outgoing_authority() {
    use identus_did_prism::proto::prism_ssi::Service;
    use identus_did_prism::proto::prism_storage::ProtoCreateStorageEntry;
    use identus_did_prism::proto::prism_storage::proto_create_storage_entry::Data;

    let fresh = Secp256k1PrivateKey::from_slice(&[2; 32]).unwrap();
    let vdr = Secp256k1PrivateKey::from_slice(&[3; 32]).unwrap();
    let (create, head, old) = new_create_did_operation(Some(CreateDidOptions {
        public_keys: Some(vec![new_public_key("vdr", KeyUsage::VDR_KEY, &vdr)]),
        contexts: Some(vec!["https://example.com/context".into()]),
        services: Some(vec![Service {
            id: "site".into(),
            type_: "LinkedDomains".into(),
            service_endpoint: "https://example.com".into(),
            ..Default::default()
        }]),
    }));
    let did = CanonicalPrismDid::from_operation(create.operation.as_ref().unwrap()).unwrap();
    let (storage, storage_head) = new_signed_operation(
        "vdr",
        &vdr,
        Operation::CreateStorageEntry(ProtoCreateStorageEntry {
            did_prism_hash: head.to_vec(),
            nonce: vec![1],
            data: Some(Data::Bytes(vec![42])),
            ..Default::default()
        }),
    );
    let master = || add("new", KeyUsage::MASTER_KEY, &fresh);
    let rotate = || vec![remove("master-0"), master()];
    let sign = |actions| new_signed_operation("master-0", &old, update(&did, head, actions));
    let (valid, next) = sign(rotate());
    let mut history = populate_metadata(vec![
        create,
        storage,
        new_signed_operation("new", &fresh, update(&did, head, rotate())).0,
        sign(vec![remove("master-0"), add("new", KeyUsage::ISSUING_KEY, &fresh)]).0,
        sign(vec![remove("master-0"), add("master-0", KeyUsage::MASTER_KEY, &fresh)]).0,
        sign(vec![master(), master()]).0,
        sign(vec![master(), remove("master-0"), remove("master-0")]).0,
        sign(vec![remove("master-0"), master(), remove("absent")]).0,
        valid,
        sign(rotate()).0,
        new_signed_operation("new", &fresh, update(&did, next, vec![remove("master-0")])).0,
        new_signed_operation(
            "new",
            &fresh,
            update(&did, next, vec![add("master-0", KeyUsage::MASTER_KEY, &old)]),
        )
        .0,
    ]);
    for (i, (metadata, _)) in history.iter_mut().enumerate() {
        metadata.block_metadata.cbt = chrono::DateTime::from_timestamp_secs(i as i64).unwrap();
    }
    let snapshot = |len| {
        let (state, debug) = resolve_published(history[..len].to_vec());
        let mut state = state.unwrap();
        state.public_keys.sort_by(|a, b| a.id.as_str().cmp(b.id.as_str()));
        (state, debug)
    };
    let (before, initial) = snapshot(2);
    assert!(initial.iter().all(|(_, _, error)| error.is_none()));
    assert_eq!(*before.last_operation_hash, head);
    assert_eq!(*before.storage[0].last_operation_hash, storage_head);
    assert_eq!(before.services.len(), 1);
    for len in 3..=8 {
        assert_eq!(snapshot(len).0, before);
    }
    let (after, debug) = snapshot(history.len());
    assert_eq!(after, snapshot(9).0);
    assert!(
        matches!(&debug[2].2, Some(ProcessError::SignedPrismOperationSignedWithKeyNotFound { id }) if id.as_str() == "new")
    );
    let conflict = |i: usize| match &debug[i].2 {
        Some(ProcessError::DidStateConflict { source }) => source,
        other => panic!("unexpected result at {i}: {other:?}"),
    };
    assert!(matches!(conflict(3), Conflict::AfterUpdateMissingMasterKey));
    for (i, expected) in [(4, "master-0"), (5, "new"), (11, "master-0")] {
        assert!(matches!(conflict(i), Conflict::AddPublicKeyWithExistingId { id } if id.as_str() == expected));
    }
    for i in [6, 10] {
        assert!(matches!(conflict(i), Conflict::RevokePublicKeyIsAlreadyRevoked { id } if id.as_str() == "master-0"));
    }
    assert!(matches!(conflict(7), Conflict::RevokePublicKeyNotExists { id } if id.as_str() == "absent"));
    assert!(debug[8].2.is_none());
    assert!(
        matches!(&debug[9].2, Some(ProcessError::SignedPrismOperationSignedWithRevokedKey { id }) if id.as_str() == "master-0")
    );
    assert_eq!(*after.last_operation_hash, next);
    assert_eq!(after.updated_at.timestamp(), 8);
    assert_eq!(after.public_keys.len(), 2);
    assert_eq!(
        after.public_keys[0].orig,
        new_public_key("new", KeyUsage::MASTER_KEY, &fresh)
    );
    assert_eq!(after.public_keys[1], before.public_keys[1]);
    assert_eq!(after.storage, before.storage);
    assert_eq!(after.services, before.services);
    assert_eq!(after.context, before.context);
    assert_eq!(after.did, before.did);
    assert_eq!(after.created_at, before.created_at);
    assert!(after.is_published);
}
