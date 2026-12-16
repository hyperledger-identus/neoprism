use chrono::DateTime;
use identus_apollo::crypto::secp256k1::Secp256k1PrivateKey;
use identus_apollo::hash::sha256;

use super::*;
use crate::did::error::PublicKeyIdError;
use crate::did::operation::PublicKey;
use crate::dlt::BlockMetadata;

fn state_with_signers() -> DidStateRc {
    let mut state = DidStateRc::new(CanonicalPrismDid { suffix: sha256([0]) }, true);
    let metadata = OperationMetadata {
        block_metadata: BlockMetadata {
            slot_number: 0.into(),
            block_number: 0.into(),
            cbt: DateTime::UNIX_EPOCH,
            tx_id: sha256([0]).into(),
            absn: 0,
        },
        osn: 0,
    };
    let master = Secp256k1PrivateKey::from_slice(&[1; 32]).unwrap().to_public_key();
    let vdr = Secp256k1PrivateKey::from_slice(&[2; 32]).unwrap().to_public_key();
    for (name, data) in [
        ("revoked", PublicKeyData::Master { data: master.clone() }),
        ("master", PublicKeyData::Master { data: master }),
        ("vdr", PublicKeyData::Vdr { data: vdr }),
    ] {
        let key = PublicKey {
            id: PublicKeyId::parse(name, 50).unwrap(),
            data,
            orig: Default::default(),
        };
        state.add_public_key(key, &metadata).unwrap();
    }
    state
        .revoke_public_key(&PublicKeyId::parse("revoked", 50).unwrap(), &metadata)
        .unwrap();
    state
}

#[test]
fn checks_signer_before_payload_and_skips_verification_on_rejection() {
    let state = state_with_signers();
    let reject = |name: &str, operation: Option<PrismOperation>| {
        let signed = SignedPrismOperation {
            signed_with: name.into(),
            operation: operation.into(),
            ..Default::default()
        };
        V1Processor::default()
            .check_signature_with(&state, &signed, |_, _, _| panic!("unexpected verification for {name}"))
            .unwrap_err()
    };
    assert!(matches!(
        reject("", None),
        ProcessError::SignedPrismOperationInvalidSignedWith {
            source: PublicKeyIdError::Empty
        }
    ));
    assert!(
        matches!(reject("absent", None), ProcessError::SignedPrismOperationSignedWithKeyNotFound { id } if id.as_str() == "absent")
    );
    assert!(
        matches!(reject("revoked", None), ProcessError::SignedPrismOperationSignedWithRevokedKey { id } if id.as_str() == "revoked")
    );
    for operation in [None, Some(PrismOperation::default())] {
        assert!(matches!(
            reject("master", operation),
            ProcessError::SignedPrismOperationMissingOperation
        ));
    }
    let storage = PrismOperation::decode(&[0x42, 0]).unwrap();
    assert!(matches!(
        reject("master", Some(storage)),
        ProcessError::SignedPrismOperationSignedWithInvalidKey {
            usage: KeyUsage::MasterKey,
            ..
        }
    ));
}

#[test]
fn verifies_once_with_selected_key_reencoded_operation_and_original_signature() {
    let state = state_with_signers();
    // Empty UpdateDID (field 2) or UpdateStorageEntry (field 8), plus an unknown wrapper field 10.
    // The codec writes known fields first, even if they arrived after the unknown field.
    for (name, secret, tag) in [("master", 1, 0x12), ("vdr", 2, 0x42)] {
        let expected_key = Secp256k1PrivateKey::from_slice(&[secret; 32]).unwrap().to_public_key();
        let signed = SignedPrismOperation {
            signed_with: name.into(),
            signature: vec![0x30, 0x00, 0xff],
            operation: Some(PrismOperation::decode(&[0x50, 1, tag, 0]).unwrap()).into(),
            ..Default::default()
        };
        let mut called = false;
        let result = V1Processor::default().check_signature_with(&state, &signed, |key, message, signature| {
            called = true;
            assert_eq!(key, &expected_key);
            assert_eq!(message, [tag, 0, 0x50, 1]);
            assert_eq!(signature, [0x30, 0x00, 0xff]);
            false
        });
        assert!(called);
        assert!(matches!(
            result,
            Err(ProcessError::SignedPrismOperationInvalidSignature)
        ));
    }
}
