use identus_apollo::crypto::secp256k1::Secp256k1PrivateKey;
use identus_did_prism::did::operation::KeyUsage;
use identus_did_prism::did::{CanonicalPrismDid, PrismDidOps};
use identus_did_prism::prelude::*;
use identus_did_prism::proto::prism::prism_operation::Operation;
use identus_did_prism::proto::prism_ssi::update_didaction::Action;
use identus_did_prism::proto::prism_ssi::{
    AddKeyAction, KeyUsage as ProtoUsage, ProtoUpdateDID, RemoveKeyAction, UpdateDIDAction,
};
use identus_did_prism::protocol::error::ProcessError;
use identus_did_prism::protocol::resolver::{resolve_published, resolve_unpublished};
use test_utils::{CreateDidOptions, new_create_did_operation, new_public_key, new_signed_operation, populate_metadata};

mod test_utils;

#[test]
fn only_initial_publication_uses_candidate_keys() {
    let (create, hash, old) = new_create_did_operation(None);
    let inner = create.operation.as_ref().unwrap();
    let unpublished = resolve_unpublished(inner.clone()).unwrap();
    assert!(!unpublished.is_published);
    let mut unsigned = create.clone();
    unsigned.signature.clear();

    let new = Secp256k1PrivateKey::from_slice(&[2; 32]).unwrap();
    let rotation = Operation::UpdateDid(ProtoUpdateDID {
        previous_operation_hash: hash.to_vec(),
        id: CanonicalPrismDid::from_operation(inner)
            .unwrap()
            .suffix_hex()
            .to_string(),
        actions: vec![
            UpdateDIDAction {
                action: Some(Action::RemoveKey(RemoveKeyAction {
                    keyId: "master-0".into(),
                    ..Default::default()
                })),
                ..Default::default()
            },
            UpdateDIDAction {
                action: Some(Action::AddKey(AddKeyAction {
                    key: Some(new_public_key("new", ProtoUsage::MASTER_KEY, &new)).into(),
                    ..Default::default()
                })),
                ..Default::default()
            },
        ],
        ..Default::default()
    });
    let (self_signed, _) = new_signed_operation("new", &new, rotation.clone());
    let (authorized, head) = new_signed_operation("master-0", &old, rotation);
    let (state, debug) = resolve_published(populate_metadata(vec![
        unsigned,
        create.clone(),
        self_signed,
        authorized,
        create,
    ]));

    assert!(matches!(
        debug[0].2,
        Some(ProcessError::SignedPrismOperationInvalidSignature)
    ));
    assert!(debug[1].2.is_none());
    assert!(
        matches!(&debug[2].2, Some(ProcessError::SignedPrismOperationSignedWithKeyNotFound { id }) if id.as_str() == "new")
    );
    assert!(debug[3].2.is_none());
    assert!(
        matches!(&debug[4].2, Some(ProcessError::SignedPrismOperationSignedWithRevokedKey { id }) if id.as_str() == "master-0")
    );
    assert_eq!(*state.unwrap().last_operation_hash, head);
}

#[test]
fn published_create_and_version_update_require_the_named_master_key() {
    let second = Secp256k1PrivateKey::from_slice(&[2; 32]).unwrap();
    let (create, hash, _) = new_create_did_operation(Some(CreateDidOptions {
        public_keys: Some(vec![new_public_key("master-1", ProtoUsage::MASTER_KEY, &second)]),
        ..Default::default()
    }));
    let mut wrong_create = create.clone();
    wrong_create.signed_with = "master-1".into();
    let (version, _) = new_signed_operation(
        "master-1",
        &second,
        Operation::ProtocolVersionUpdate(Default::default()),
    );
    let mut wrong_version = version.clone();
    wrong_version.signed_with = "master-0".into();

    let (state, debug) = resolve_published(populate_metadata(vec![wrong_create, create, wrong_version, version]));
    assert!(matches!(
        debug[0].2,
        Some(ProcessError::SignedPrismOperationInvalidSignature)
    ));
    assert!(debug[1].2.is_none());
    assert!(matches!(
        debug[2].2,
        Some(ProcessError::SignedPrismOperationInvalidSignature)
    ));
    assert!(debug[3].2.is_none());
    assert_eq!(*state.unwrap().last_operation_hash, hash);
}

#[test]
fn published_operations_check_usage_before_signature_and_dispatch() {
    let keys = [
        ("master", ProtoUsage::MASTER_KEY, KeyUsage::MasterKey),
        ("vdr", ProtoUsage::VDR_KEY, KeyUsage::VdrKey),
        ("issue", ProtoUsage::ISSUING_KEY, KeyUsage::IssuingKey),
        ("agree", ProtoUsage::KEY_AGREEMENT_KEY, KeyUsage::KeyAgreementKey),
        ("auth", ProtoUsage::AUTHENTICATION_KEY, KeyUsage::AuthenticationKey),
        ("revoke", ProtoUsage::REVOCATION_KEY, KeyUsage::RevocationKey),
        (
            "invoke",
            ProtoUsage::CAPABILITY_INVOCATION_KEY,
            KeyUsage::CapabilityInvocationKey,
        ),
        (
            "delegate",
            ProtoUsage::CAPABILITY_DELEGATION_KEY,
            KeyUsage::CapabilityDelegationKey,
        ),
    ];
    let sk = Secp256k1PrivateKey::from_slice(&[2; 32]).unwrap();
    let (create, _, _) = new_create_did_operation(Some(CreateDidOptions {
        public_keys: Some(keys.map(|(id, usage, _)| new_public_key(id, usage, &sk)).into()),
        ..Default::default()
    }));

    // Malformed payloads and empty signatures distinguish authorization failures from dispatch errors.
    for (operation, eligible) in [
        (Operation::CreateDid(Default::default()), KeyUsage::MasterKey),
        (Operation::UpdateDid(Default::default()), KeyUsage::MasterKey),
        (Operation::DeactivateDid(Default::default()), KeyUsage::MasterKey),
        (
            Operation::ProtocolVersionUpdate(Default::default()),
            KeyUsage::MasterKey,
        ),
        (Operation::CreateStorageEntry(Default::default()), KeyUsage::VdrKey),
        (Operation::UpdateStorageEntry(Default::default()), KeyUsage::VdrKey),
        (Operation::DeactivateStorageEntry(Default::default()), KeyUsage::VdrKey),
    ] {
        let mut history = vec![create.clone()];
        history.extend(keys.map(|(id, _, _)| {
            SignedPrismOperation {
                signed_with: id.into(),
                operation: Some(PrismOperation {
                    operation: Some(operation.clone()),
                    ..Default::default()
                })
                .into(),
                ..Default::default()
            }
        }));
        let (_, debug) = resolve_published(populate_metadata(history));
        assert_eq!(debug.len(), keys.len() + 1);
        assert!(debug[0].2.is_none());
        for ((name, _, expected), (_, _, error)) in keys.iter().zip(&debug[1..]) {
            match error {
                Some(ProcessError::SignedPrismOperationInvalidSignature) if *expected == eligible => {}
                Some(ProcessError::SignedPrismOperationSignedWithInvalidKey { id, usage }) if *expected != eligible => {
                    assert_eq!(id.as_str(), *name);
                    assert_eq!(usage, expected);
                }
                _ => panic!("unexpected result for {name} on {operation:?}: {error:?}"),
            }
        }
    }
}
