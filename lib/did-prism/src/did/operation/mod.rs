mod ssi;
mod storage;
mod usage;

use std::str::FromStr;

use identus_apollo::hash::Sha256Digest;
use identus_apollo::hex::HexStr;
use serde::{Deserialize, Deserializer, Serialize, Serializer};
pub use ssi::*;
pub use storage::*;
pub use usage::KeyUsage;

use crate::prelude::SignedPrismOperation;
use crate::proto::MessageExt;
use crate::proto::prism::PrismObject;

#[derive(Debug, Clone)]
pub struct OperationParameters {
    pub max_services: usize,
    pub max_public_keys: usize,
    pub max_contexts: usize,
    pub max_context_size: usize,
    pub max_id_size: usize,
    pub max_type_size: usize,
    pub max_service_endpoint_size: usize,
}

impl OperationParameters {
    pub fn v1() -> Self {
        Self {
            max_services: 50,
            max_public_keys: 50,
            // The resolved document always prepends the W3C DID context.
            max_contexts: identus_did_core::MAX_DOCUMENT_ITEMS - 1,
            max_context_size: identus_did_core::MAX_URI_BYTES,
            max_id_size: 50,
            max_type_size: 100,
            max_service_endpoint_size: 300,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, derive_more::From, derive_more::Into)]
#[cfg_attr(feature = "openapi", derive(utoipa::ToSchema))]
#[cfg_attr(feature = "openapi", schema(description = "A hexadecimal string representing a SignedPrismOperation protobuf message (see: https://github.com/hyperledger-identus/neoprism/blob/main/lib/did-prism/proto/prism.proto). The bytes are hex-encoded after protobuf serialization.", value_type = String, example = "0a086d61737465722d30124630440220442eec28ec60464acd8df155e73f88a1c7faf4549975582ff0601449525aba31022019257250071818066b377b83a8b1765df1b7dc21d9bccfc7d5da036801d3ba0e1a420a400a3e123c0a086d61737465722d3010014a2e0a09736563703235366b3112210398e61c14328a6a844eec6dc084b825ae8525f10204e9244aaf61260bd221a457"))]
pub struct SignedPrismOperationHexStr(
    #[serde(
        serialize_with = "SignedPrismOperationHexStr::serialize",
        deserialize_with = "SignedPrismOperationHexStr::deserialize"
    )]
    SignedPrismOperation,
);

impl SignedPrismOperationHexStr {
    fn serialize<S>(op: &SignedPrismOperation, serializer: S) -> Result<S::Ok, S::Error>
    where
        S: Serializer,
    {
        let hex_str = HexStr::from(&op.encode_to_vec());
        serializer.serialize_str(&hex_str.to_string())
    }

    fn deserialize<'de, D>(deserializer: D) -> Result<SignedPrismOperation, D::Error>
    where
        D: Deserializer<'de>,
    {
        let hex_str = String::deserialize(deserializer)?;
        let bytes = HexStr::from_str(&hex_str)
            .map_err(|e| serde::de::Error::custom(format!("value is not a valid hex: {e}")))?;
        let op = SignedPrismOperation::decode(&bytes.to_bytes())
            .map_err(|e| serde::de::Error::custom(format!("value cannot be decoded to signed prism operation: {e}")))?;
        Ok(op)
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, derive_more::From, derive_more::Into)]
#[cfg_attr(feature = "openapi", derive(utoipa::ToSchema))]
#[cfg_attr(feature = "openapi", schema(description = "A hexadecimal string representing a PrismObject protobuf message (see: https://github.com/hyperledger-identus/neoprism/blob/main/lib/did-prism/proto/prism.proto). The bytes are hex-encoded after protobuf serialization.", value_type = String, example = "22d60112d3010a086d61737465722d3012463044022036393f3602cc2c17552cf72a6af1d12dc45cdf549707e76491b06d0becbd2ece02203ff703fabf4db876059aaf1ffb7803e40f5c707695ad215fd562b2f418aaded11a7f0a7d0a7b123c0a086d61737465722d3010014a2e0a09736563703235366b31122103b20404f350d87eec98982131c176acfea520f26f8901fe08b619a56a0dd9e417123b0a0769737375652d3010024a2e0a09736563703235366b311221037ee52f2a266aa874dc83feb8fcb15ab96282f67132bc7821c08ac524955114f1"))]
pub struct PrismObjectHexStr(
    #[serde(
        serialize_with = "PrismObjectHexStr::serialize",
        deserialize_with = "PrismObjectHexStr::deserialize"
    )]
    PrismObject,
);

impl PrismObjectHexStr {
    fn serialize<S>(obj: &PrismObject, serializer: S) -> Result<S::Ok, S::Error>
    where
        S: Serializer,
    {
        let hex_str = HexStr::from(&obj.encode_to_vec());
        serializer.serialize_str(&hex_str.to_string())
    }

    fn deserialize<'de, D>(deserializer: D) -> Result<PrismObject, D::Error>
    where
        D: Deserializer<'de>,
    {
        let hex_str = String::deserialize(deserializer)?;
        let bytes = HexStr::from_str(&hex_str)
            .map_err(|e| serde::de::Error::custom(format!("value is not a valid hex: {e}")))?;
        let obj = PrismObject::decode(&bytes.to_bytes())
            .map_err(|e| serde::de::Error::custom(format!("value cannot be decoded to prism object: {e}")))?;
        Ok(obj)
    }
}

impl PrismObjectHexStr {
    pub fn signed_operations(&self) -> Vec<SignedPrismOperation> {
        self.0
            .block_content
            .as_ref()
            .map(|block| block.operations.clone())
            .unwrap_or_default()
    }
}

#[derive(
    Clone, PartialEq, Eq, Hash, Serialize, Deserialize, derive_more::Debug, derive_more::Display, derive_more::From,
)]
#[display("{}", identus_apollo::hex::HexStr::from(self.0.as_bytes()))]
#[debug("{}", identus_apollo::hex::HexStr::from(self.0.as_bytes()))]
#[cfg_attr(feature = "openapi", derive(utoipa::ToSchema))]
#[cfg_attr(feature = "openapi", schema(value_type = String, example = "a1b2c3d4e5f6789012345678901234567890123456789012345678901234abcd"))]
pub struct OperationId(
    #[serde(
        serialize_with = "OperationId::serialize",
        deserialize_with = "OperationId::deserialize"
    )]
    Sha256Digest,
);

impl OperationId {
    /// Create an OperationId from raw bytes (must be 32 bytes)
    pub fn from_bytes(bytes: &[u8]) -> Result<Self, identus_apollo::hash::Error> {
        Sha256Digest::from_bytes(bytes).map(Self)
    }

    /// Convert OperationId to vector of bytes
    pub fn to_vec(&self) -> Vec<u8> {
        self.0.to_vec()
    }

    /// Get reference to underlying bytes
    pub fn as_bytes(&self) -> &[u8] {
        self.0.as_bytes()
    }

    fn serialize<S>(bytes: &Sha256Digest, serializer: S) -> Result<S::Ok, S::Error>
    where
        S: Serializer,
    {
        let hex_str = HexStr::from(bytes.as_bytes());
        serializer.serialize_str(&hex_str.to_string())
    }

    fn deserialize<'de, D>(deserializer: D) -> Result<Sha256Digest, D::Error>
    where
        D: Deserializer<'de>,
    {
        let hex_str = String::deserialize(deserializer)?;
        let bytes = HexStr::from_str(&hex_str)
            .map_err(|e| serde::de::Error::custom(format!("value is not a valid hex: {e}")))?;
        let digest = Sha256Digest::from_bytes(&bytes.to_bytes())
            .map_err(|e| serde::de::Error::custom(format!("value is not a valid digest: {e}")))?;
        Ok(digest)
    }
}

impl std::str::FromStr for OperationId {
    type Err = String;

    fn from_str(s: &str) -> Result<Self, Self::Err> {
        let bytes = HexStr::from_str(s).map_err(|e| format!("invalid hex string: {}", e))?;
        Self::from_bytes(&bytes.to_bytes()).map_err(|e| format!("invalid operation id: {}", e))
    }
}
