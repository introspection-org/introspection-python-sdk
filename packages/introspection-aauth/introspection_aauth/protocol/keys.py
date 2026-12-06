"""Keys: signing with Ed25519 or ML-DSA-65; verifying those and ES256;
RFC 7638 thumbprints.

Algorithms are the fully-specified ones (RFC 9864, RFC 9964): a JWK's `alg`
and a JWS header say `Ed25519`, `ES256` or `ML-DSA-65`, never `EdDSA`. An
ML-DSA key is an `AKP` JWK (RFC 9964): its `alg` is required and names the
parameter set, and `pub` is the raw public key. The ML-DSA parameter sets
supported are those in `ml_dsa.PARAMETER_SETS`, today ML-DSA-65 alone.
"""

import base64
import hashlib
import json
from collections.abc import Collection, Sequence
from typing import Final, Self

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.asymmetric.utils import (
    encode_dss_signature,
)
from pydantic import BaseModel, ConfigDict

from introspection_aauth.protocol import ml_dsa
from introspection_aauth.protocol.errors import VerificationError

ED25519: Final = "Ed25519"
ES256: Final = "ES256"
#: Each algorithm this library verifies with, and the `(kty, crv)` of its key.
ALGORITHMS: dict[str, tuple[str, str | None]] = {
    ED25519: ("OKP", "Ed25519"),
    ES256: ("EC", "P-256"),
    **dict.fromkeys(ml_dsa.PARAMETER_SETS, ("AKP", None)),
}
#: What a verifier accepts unless it is told otherwise: every algorithm above.
DEFAULT_ALGORITHMS: tuple[str, ...] = tuple(ALGORITHMS)
#: The algorithms a `SigningKey` signs with.
SIGNING_ALGORITHMS: tuple[str, ...] = (ED25519, *ml_dsa.PARAMETER_SETS)


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def b64url_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


class Jwk(BaseModel):
    """A public JSON Web Key (RFC 7517), as AAuth's keys are: OKP, EC or
    AKP. A private member (`d`, `priv`) is never read."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    kty: str
    crv: str | None = None
    x: str | None = None
    y: str | None = None
    #: An AKP key's public key (RFC 9964).
    pub: str | None = None
    alg: str | None = None
    kid: str | None = None
    use: str | None = None


class Jwks(BaseModel):
    """A JSON Web Key Set."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    keys: list[Jwk]


def s256(data: bytes) -> str:
    """The base64url SHA-256 of `data`, as AAuth hashes missions and proposals."""
    return b64url(hashlib.sha256(data).digest())


def thumbprint(jwk: Jwk) -> str:
    """RFC 7638 thumbprint of an OKP, EC or AKP public key: SHA-256 over its
    required members only, as JSON with sorted keys and no whitespace. An
    AKP key's are `alg`, `kty` and `pub` (RFC 9964)."""
    members: dict[str, str]
    if jwk.kty == "OKP" and jwk.crv and jwk.x:
        members = {"crv": jwk.crv, "kty": jwk.kty, "x": jwk.x}
    elif jwk.kty == "EC" and jwk.crv and jwk.x and jwk.y:
        members = {"crv": jwk.crv, "kty": jwk.kty, "x": jwk.x, "y": jwk.y}
    elif jwk.kty == "AKP" and jwk.alg and jwk.pub:
        members = {"alg": jwk.alg, "kty": jwk.kty, "pub": jwk.pub}
    else:
        raise VerificationError(
            "invalid_key", "not an OKP, EC or AKP public key"
        )
    canonical = json.dumps(members, separators=(",", ":"), sort_keys=True)
    return s256(canonical.encode())


def algorithm(jwk: Jwk) -> str:
    """The key's algorithm: its `alg`, which must match its type, or, with
    no `alg` (RFC 7800 does not require one), the one its OKP or EC type
    names. An AKP key always names its `alg` (RFC 9964)."""
    named = jwk.alg or next(
        (
            alg
            for alg, kind in ALGORITHMS.items()
            if kind == (jwk.kty, jwk.crv) and kind[0] != "AKP"
        ),
        None,
    )
    if named is None or named not in ALGORITHMS:
        raise VerificationError(
            "unsupported_algorithm",
            f"the key is not {', '.join(ALGORITHMS)}",
        )
    if (jwk.kty, jwk.crv) != ALGORITHMS[named]:
        raise VerificationError(
            "invalid_key", "the key's type is not its alg's"
        )
    return named


def accepted(jwk: Jwk, algorithms: Collection[str]) -> str:
    """The key's algorithm, if it is one of `algorithms`; refused otherwise,
    so the algorithm always comes from the key and never from a message."""
    alg = algorithm(jwk)
    if alg not in algorithms:
        raise VerificationError(
            "unsupported_algorithm", f"{alg} is not accepted here"
        )
    return alg


def verify(
    jwk: Jwk,
    data: bytes,
    signature: bytes,
    algorithms: Collection[str] = DEFAULT_ALGORITHMS,
) -> bool:
    """Whether `jwk` made `signature` over `data`, under its own algorithm,
    which must be one of `algorithms`."""
    try:
        alg = accepted(jwk, algorithms)
        if alg in ml_dsa.PARAMETER_SETS:
            return jwk.pub is not None and ml_dsa.verify(
                alg, b64url_decode(jwk.pub), data, signature
            )
        if jwk.x is None:
            return False
        if alg == ED25519:
            Ed25519PublicKey.from_public_bytes(b64url_decode(jwk.x)).verify(
                signature, data
            )
            return True
        if len(signature) != 64 or jwk.y is None:
            return False
        public = ec.EllipticCurvePublicNumbers(
            int.from_bytes(b64url_decode(jwk.x), "big"),
            int.from_bytes(b64url_decode(jwk.y), "big"),
            ec.SECP256R1(),
        ).public_key()
        der = encode_dss_signature(
            int.from_bytes(signature[:32], "big"),
            int.from_bytes(signature[32:], "big"),
        )
        public.verify(der, data, ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError, VerificationError):
        return False


# A type alias, not key material.
PrivateKey = Ed25519PrivateKey | ml_dsa.MlDsaPrivateKey  # gitleaks:allow


class SigningKey:
    """An Ed25519 or ML-DSA-65 signing key; its `kid` is its thumbprint and
    its `alg` the one it signs JWTs and requests with."""

    def __init__(self, private_key: PrivateKey):
        self._private = private_key
        if isinstance(private_key, Ed25519PrivateKey):
            x = b64url(private_key.public_key().public_bytes_raw())
            self.alg: str = ED25519
            public = Jwk(kty="OKP", crv="Ed25519", x=x, alg=ED25519)
        elif isinstance(private_key, ml_dsa.MlDsaPrivateKey):
            pub = b64url(private_key.public_key().public_bytes_raw())
            self.alg = ml_dsa.parameter_set(private_key).alg
            public = Jwk(kty="AKP", alg=self.alg, pub=pub)
        else:
            raise TypeError(
                f"an AAuth signing key is {', '.join(SIGNING_ALGORITHMS)}"
            )
        self.kid = thumbprint(public)
        self.public_jwk = public.model_copy(
            update={"kid": self.kid, "use": "sig"}
        )

    @classmethod
    def generate(cls, alg: str = ED25519) -> Self:
        """A new key: Ed25519 by default, or `alg="ML-DSA-65"`."""
        if alg in ml_dsa.PARAMETER_SETS:
            return cls(ml_dsa.generate(alg))
        if alg == ED25519:
            return cls(Ed25519PrivateKey.generate())
        raise ValueError(f"cannot sign with {alg}")

    @classmethod
    def from_pem(cls, pem: str | bytes) -> Self:
        """A PKCS#8 PEM private key: Ed25519 or ML-DSA-65."""
        key = serialization.load_pem_private_key(
            pem.encode() if isinstance(pem, str) else pem, password=None
        )
        if not isinstance(key, PrivateKey):
            raise ValueError(
                "an AAuth signing key is a PKCS#8 PEM of"
                f" {', '.join(SIGNING_ALGORITHMS)}"
            )
        return cls(key)

    @classmethod
    def from_seed(cls, seed: bytes, alg: str = ED25519) -> Self:
        """A key from its 32-byte seed: Ed25519 by default, or an ML-DSA
        parameter set's `alg` (the FIPS 204 seed ξ)."""
        if alg in ml_dsa.PARAMETER_SETS:
            return cls(ml_dsa.from_seed(alg, seed))
        if alg == ED25519:
            return cls(Ed25519PrivateKey.from_private_bytes(seed))
        raise ValueError(f"cannot sign with {alg}")

    def sign(self, data: bytes) -> bytes:
        return self._private.sign(data)


def jwks(keys: Sequence[SigningKey]) -> Jwks:
    """A JWKS publishing `keys`: the current key and any previous ones."""
    return Jwks(keys=[k.public_jwk for k in keys])
