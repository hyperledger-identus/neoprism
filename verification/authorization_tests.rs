use super::authorization::{Denial, Kind, Signer, authorize};
use super::key_usage::KeyUsage::{self, MasterKey, VdrKey};

fn verify(key: u8, message: u8, signature: u8) -> bool {
    (key, message, signature) == (7, 8, 9)
}

fn signed(usage: KeyUsage, revoked: bool, kind: Kind) -> Result<(), Denial> {
    let signer = Signer { usage, revoked, key: 7 };
    authorize(Some(signer), Some((kind, 8)), 9, verify)
}

#[test]
fn revoked() {
    assert_eq!(signed(MasterKey, true, Kind::UpdateDid), Err(Denial::Revoked));
}

#[test]
fn valid_master() {
    assert_eq!(signed(MasterKey, false, Kind::UpdateDid), Ok(()));
}

#[test]
fn master_on_storage() {
    assert_eq!(
        signed(MasterKey, false, Kind::UpdateStorage),
        Err(Denial::InvalidKey(MasterKey))
    );
}

#[test]
fn vdr_on_method() {
    assert_eq!(signed(VdrKey, false, Kind::UpdateDid), Err(Denial::InvalidKey(VdrKey)));
}

#[test]
fn typed_operation_classes() {
    for kind in [
        Kind::CreateDid,
        Kind::UpdateDid,
        Kind::DeactivateDid,
        Kind::ProtocolVersionUpdate,
    ] {
        assert_eq!(signed(MasterKey, false, kind), Ok(()));
    }
    for kind in [Kind::CreateStorage, Kind::UpdateStorage, Kind::DeactivateStorage] {
        assert_eq!(signed(VdrKey, false, kind), Ok(()));
    }
}

#[test]
fn missing_inputs() {
    assert_eq!(
        authorize(None, Some((Kind::CreateDid, 8)), 9, verify),
        Err(Denial::MissingKey)
    );
    let signer = Signer {
        usage: MasterKey,
        revoked: false,
        key: 7,
    };
    assert_eq!(authorize(Some(signer), None, 9, verify), Err(Denial::MissingOperation));
}

#[test]
fn binds_each_argument() {
    for (key, message, signature, expected) in [
        (7, 8, 9, Ok(())),
        (6, 8, 9, Err(Denial::InvalidSignature)),
        (7, 6, 9, Err(Denial::InvalidSignature)),
        (7, 8, 6, Err(Denial::InvalidSignature)),
    ] {
        let signer = Signer {
            usage: VdrKey,
            revoked: false,
            key,
        };
        let result = authorize(Some(signer), Some((Kind::UpdateStorage, message)), signature, verify);
        assert_eq!(result, expected);
    }
}
