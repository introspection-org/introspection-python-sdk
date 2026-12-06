"""ML-DSA (FIPS 204) as JOSE uses it (RFC 9964): an `AKP` key whose `alg`
names its parameter set and whose `pub` is the raw public key.

Only ML-DSA-65 is supported for now. Every caller takes the parameter set
from `PARAMETER_SETS` by the key's `alg`, so supporting another (ML-DSA-87,
say) is one entry here, with its key classes and sizes, and its tests."""

from dataclasses import dataclass
from typing import Final

from cryptography.hazmat.primitives.asymmetric.mldsa import (
    MLDSA65PrivateKey,
    MLDSA65PublicKey,
)

__all__ = [
    "ML_DSA_65",
    "PARAMETER_SETS",
    "MlDsaPrivateKey",
    "ParameterSet",
    "generate",
    "from_seed",
    "parameter_set",
    "verify",
]

ML_DSA_65: Final = "ML-DSA-65"

#: The private key classes of the supported parameter sets.
# A type alias, not key material.
MlDsaPrivateKey = MLDSA65PrivateKey  # gitleaks:allow


@dataclass(frozen=True)
class ParameterSet:
    """One ML-DSA parameter set: its JOSE `alg`, its key classes, and its
    public key and signature sizes (FIPS 204, Table 2)."""

    alg: str
    private: type[MlDsaPrivateKey]
    public: type[MLDSA65PublicKey]
    public_key_bytes: int
    signature_bytes: int


PARAMETER_SETS: dict[str, ParameterSet] = {
    ML_DSA_65: ParameterSet(
        ML_DSA_65, MLDSA65PrivateKey, MLDSA65PublicKey, 1_952, 3_309
    ),
}


def parameter_set(key: MlDsaPrivateKey) -> ParameterSet:
    """The parameter set of a private key."""
    return next(
        p for p in PARAMETER_SETS.values() if isinstance(key, p.private)
    )


def generate(alg: str) -> MlDsaPrivateKey:
    return PARAMETER_SETS[alg].private.generate()


def from_seed(alg: str, seed: bytes) -> MlDsaPrivateKey:
    """A key from its 32-byte FIPS 204 seed ξ."""
    return PARAMETER_SETS[alg].private.from_seed_bytes(seed)


def verify(alg: str, public_key: bytes, data: bytes, signature: bytes) -> bool:
    """Whether the `alg` public key made `signature` over `data`; raises
    `InvalidSignature` when it did not, and False when a size is wrong."""
    params = PARAMETER_SETS[alg]
    if (
        len(public_key) != params.public_key_bytes
        or len(signature) != params.signature_bytes
    ):
        return False
    params.public.from_public_bytes(public_key).verify(signature, data)
    return True
