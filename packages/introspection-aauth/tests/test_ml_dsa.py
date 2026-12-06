"""ML-DSA-65 (FIPS 204, JOSE per RFC 9964) beside Ed25519: AKP
keys and their thumbprints, tokens of every type, RFC 9421 request
signatures, the algorithm bound to the key both ways, what a server accepts,
and both servers end to end."""

import base64
import hashlib
import json

import httpx2 as httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.mldsa import (
    MLDSA65PrivateKey,
)

from introspection_aauth.access_server import Verdict
from introspection_aauth.person_server import MemoryStore, PersonServer
from introspection_aauth.protocol import (
    Discovery,
    SigningKey,
    Unauthorized,
    VerificationError,
    httpsig,
    jwks,
    jwt,
)
from introspection_aauth.protocol.claims import (
    AGENT_DWK,
    PERSON_DWK,
    RESOURCE_DWK,
    AgentTokenClaims,
    AuthTokenClaims,
    Claims,
    Confirmation,
    PersonTokenClaims,
    ResourceTokenClaims,
)
from introspection_aauth.protocol.keys import (
    DEFAULT_ALGORITHMS,
    Jwk,
    algorithm,
    b64url,
    b64url_decode,
    thumbprint,
    verify,
)
from introspection_aauth.protocol.verification import verify_agent
from introspection_aauth.protocol.wire import (
    AccessServerMetadata,
    AuthTokenAnswer,
    PersonServerMetadata,
)

from .test_federation import inline
from .world import (
    AS,
    PS,
    RESOURCE,
    T0,
    TENANT,
    World,
    body,
    forge,
    problem,
    read,
)

#: The ML-DSA parameter sets supported; another is one entry here (and in
#: `ml_dsa.PARAMETER_SETS`), with its sizes and key class below.
ML_DSA = ("ML-DSA-65",)
#: Public key and signature sizes, FIPS 204 Table 2.
SIZES = {"ML-DSA-65": (1_952, 3_309)}
PRIVATE = {"ML-DSA-65": MLDSA65PrivateKey}


def pem(private: MLDSA65PrivateKey) -> bytes:
    return private.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def cnf(key: SigningKey) -> Confirmation:
    return Confirmation(jwk=key.public_jwk)


def tokens(key: SigningKey, holder: SigningKey) -> dict[str, Claims]:
    """One token of each type, as `key`'s issuer would sign it."""
    return {
        jwt.AGENT_TOKEN: AgentTokenClaims(
            iss="https://agents.example",
            dwk=AGENT_DWK,
            sub="aauth:travel@agents.example",
            cnf=cnf(holder),
            iat=T0,
            exp=T0 + 600,
            jti="j1",
        ),
        jwt.PERSON_TOKEN: PersonTokenClaims(
            iss=PS,
            dwk=PERSON_DWK,
            aud=RESOURCE,
            sub="person-1",
            cnf=cnf(holder),
            tenant=TENANT,
            iat=T0,
            exp=T0 + 600,
            jti="j1",
        ),
        jwt.AUTH_TOKEN: AuthTokenClaims(
            iss=PS,
            dwk=PERSON_DWK,
            aud=RESOURCE,
            sub="person-1",
            ps=PS,
            cnf=cnf(holder),
            scope="book",
            iat=T0,
            exp=T0 + 600,
            jti="j1",
        ),
        jwt.RESOURCE_TOKEN: ResourceTokenClaims(
            iss=RESOURCE,
            dwk=RESOURCE_DWK,
            aud=PS,
            agent_jkt=holder.kid,
            iat=T0,
            exp=T0 + 600,
            jti="j1",
        ),
    }


def resign(token: str, header: dict[str, str], key: SigningKey) -> str:
    """`token`'s payload under another header, signed by `key`."""
    signing_input = ".".join(
        (b64url(json.dumps(header).encode()), token.split(".")[1])
    )
    return f"{signing_input}.{b64url(key.sign(signing_input.encode()))}"


# region keys


@pytest.mark.parametrize("alg", ML_DSA)
def test_an_ml_dsa_key_loads_from_pkcs8_pem_and_publishes_an_akp_jwk(alg):
    private = PRIVATE[alg].generate()
    key = SigningKey.from_pem(pem(private).decode())
    assert key.alg == alg
    published = key.public_jwk.model_dump(exclude_none=True)
    assert set(published) == {"kty", "alg", "pub", "kid", "use"}
    assert published["kty"] == "AKP" and published["use"] == "sig"
    raw = b64url_decode(published["pub"])
    assert raw == private.public_key().public_bytes_raw()
    assert len(raw) == SIZES[alg][0]
    assert "=" not in published["pub"]
    # RFC 9964: the thumbprint's members are alg, kty and pub, in that order.
    canonical = f'{{"alg":"{alg}","kty":"AKP","pub":"{published["pub"]}"}}'
    expected = base64.urlsafe_b64encode(
        hashlib.sha256(canonical.encode()).digest()
    )
    assert key.kid == expected.rstrip(b"=").decode()
    assert key.kid == thumbprint(key.public_jwk)


@pytest.mark.parametrize("alg", ML_DSA)
def test_a_seed_makes_the_same_ml_dsa_key(alg):
    seed = bytes(range(32))
    first, second = (SigningKey.from_seed(seed, alg) for _ in range(2))
    assert first.kid == second.kid and first.alg == alg
    assert SigningKey.from_seed(seed).alg == "Ed25519"


def test_a_signing_key_is_ed25519_or_ml_dsa_65():
    p256 = ec.generate_private_key(ec.SECP256R1()).private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    with pytest.raises(ValueError, match="Ed25519, ML-DSA-65"):
        SigningKey.from_pem(p256)
    for unsupported in ("ML-DSA-44", "ML-DSA-87", "EdDSA", "ES256", "none"):
        with pytest.raises(ValueError):
            SigningKey.generate(unsupported)
        with pytest.raises(ValueError):
            SigningKey.from_seed(bytes(32), unsupported)


def test_a_public_akp_key_never_carries_its_private_part():
    key = SigningKey.generate("ML-DSA-65")
    published = key.public_jwk.model_dump(exclude_none=True)
    read_back = Jwk.model_validate(published | {"priv": "c2VjcmV0"})
    assert "priv" not in read_back.model_dump(exclude_none=True)
    assert "priv" not in jwks([key]).model_dump_json()


@pytest.mark.parametrize(
    ("jwk", "error"),
    [
        # An AKP key names its algorithm; nothing defaults it.
        ({"kty": "AKP", "pub": "AA"}, "unsupported_algorithm"),
        ({"kty": "AKP", "alg": "Ed25519", "pub": "AA"}, "invalid_key"),
        (
            {"kty": "AKP", "alg": "ML-DSA-65", "crv": "x", "pub": "AA"},
            "invalid_key",
        ),
        (
            {"kty": "AKP", "alg": "ML-DSA-44", "pub": "AA"},
            "unsupported_algorithm",
        ),
        (
            {"kty": "AKP", "alg": "ML-DSA-87", "pub": "AA"},
            "unsupported_algorithm",
        ),
        (
            {"kty": "OKP", "crv": "Ed25519", "x": "AA", "alg": "ML-DSA-65"},
            "invalid_key",
        ),
        (
            {"kty": "OKP", "crv": "Ed25519", "x": "AA", "alg": "EdDSA"},
            "unsupported_algorithm",
        ),
    ],
)
def test_a_keys_algorithm_is_bound_to_its_type(jwk, error):
    with pytest.raises(VerificationError) as refused:
        algorithm(Jwk.model_validate(jwk))
    assert refused.value.code == error


def test_an_akp_key_without_alg_or_pub_has_no_thumbprint():
    for jwk in (
        {"kty": "AKP", "pub": "AA"},
        {"kty": "AKP", "alg": "ML-DSA-65"},
    ):
        with pytest.raises(VerificationError):
            thumbprint(Jwk.model_validate(jwk))


@pytest.mark.parametrize("alg", ML_DSA)
def test_an_ml_dsa_signature_verifies_only_under_its_own_parameter_set(alg):
    key = SigningKey.generate(alg)
    signature = key.sign(b"data")
    assert len(signature) == SIZES[alg][1]
    assert verify(key.public_jwk, b"data", signature)
    assert not verify(key.public_jwk, b"datum", signature)
    assert not verify(key.public_jwk, b"data", signature[:-1])
    for other in ("ML-DSA-44", "ML-DSA-87", "Ed25519"):
        relabelled = key.public_jwk.model_copy(update={"alg": other})
        assert not verify(relabelled, b"data", signature)
    assert not verify(key.public_jwk, b"data", signature, ("Ed25519",))


# endregion
# region tokens


@pytest.mark.parametrize("alg", ML_DSA)
@pytest.mark.parametrize(
    "typ",
    [jwt.AGENT_TOKEN, jwt.PERSON_TOKEN, jwt.AUTH_TOKEN, jwt.RESOURCE_TOKEN],
)
def test_every_token_type_round_trips_under_ml_dsa(alg, typ):
    key, holder = SigningKey.generate(alg), SigningKey.generate(alg)
    claims = tokens(key, holder)[typ]
    token = jwt.encode(claims, key, typ)
    header = jwt.decode(token).header
    assert (header.alg, header.kid, header.typ) == (alg, key.kid, typ)
    assert len(jwt.decode(token).signature) == SIZES[alg][1]
    assert jwt.verify(token, jwks([key]), typ, T0, type(claims)) == claims


@pytest.mark.parametrize("alg", ML_DSA)
def test_a_tampered_ml_dsa_token_does_not_verify(alg):
    key = SigningKey.generate(alg)
    claims = tokens(key, key)[jwt.PERSON_TOKEN]
    header, payload, signature = jwt.encode(
        claims, key, jwt.PERSON_TOKEN
    ).split(".")
    forged = json.loads(b64url_decode(payload)) | {"sub": "someone-else"}
    tampered = ".".join(
        (header, b64url(json.dumps(forged).encode()), signature)
    )
    with pytest.raises(VerificationError) as refused:
        jwt.verify(
            tampered, jwks([key]), jwt.PERSON_TOKEN, T0, PersonTokenClaims
        )
    assert refused.value.code == "invalid_jwt"


def test_an_ml_dsa_header_against_an_okp_key_is_refused():
    ed, ml = SigningKey.generate(), SigningKey.generate("ML-DSA-65")
    token = jwt.encode(tokens(ed, ed)[jwt.AUTH_TOKEN], ed, jwt.AUTH_TOKEN)
    # Signed by an ML-DSA key, named as the Ed25519 key.
    forged = resign(
        token, {"alg": "ML-DSA-65", "typ": jwt.AUTH_TOKEN, "kid": ed.kid}, ml
    )
    keys = jwks([ed])
    with pytest.raises(VerificationError, match="does not verify"):
        jwt.verify(forged, keys, jwt.AUTH_TOKEN, T0, AuthTokenClaims)
    # Even with the AKP key itself relabelled to the Ed25519 key's kid.
    relabelled = jwks([ed]).model_copy(
        update={"keys": [ml.public_jwk.model_copy(update={"kid": ed.kid})]}
    )
    lying = resign(
        token, {"alg": "Ed25519", "typ": jwt.AUTH_TOKEN, "kid": ed.kid}, ml
    )
    with pytest.raises(VerificationError, match="does not verify"):
        jwt.verify(lying, relabelled, jwt.AUTH_TOKEN, T0, AuthTokenClaims)


def test_an_ed25519_header_against_an_akp_key_is_refused():
    ed, ml = SigningKey.generate(), SigningKey.generate("ML-DSA-65")
    token = jwt.encode(tokens(ml, ml)[jwt.AUTH_TOKEN], ml, jwt.AUTH_TOKEN)
    forged = resign(
        token, {"alg": "Ed25519", "typ": jwt.AUTH_TOKEN, "kid": ml.kid}, ed
    )
    with pytest.raises(VerificationError, match="does not verify"):
        jwt.verify(forged, jwks([ml]), jwt.AUTH_TOKEN, T0, AuthTokenClaims)


@pytest.mark.parametrize("alg", ["none", "HS256", "EdDSA", "ML-DSA-44"])
def test_an_algorithm_not_accepted_is_refused_before_any_key(alg):
    key = SigningKey.generate("ML-DSA-65")
    token = jwt.encode(tokens(key, key)[jwt.AUTH_TOKEN], key, jwt.AUTH_TOKEN)
    forged = resign(
        token, {"alg": alg, "typ": jwt.AUTH_TOKEN, "kid": key.kid}, key
    )
    if alg == "none":
        forged = forged.rsplit(".", 1)[0] + "."
    with pytest.raises(VerificationError) as refused:
        jwt.verify(forged, jwks([key]), jwt.AUTH_TOKEN, T0, AuthTokenClaims)
    assert refused.value.code == "unsupported_algorithm"


@pytest.mark.parametrize("alg", ML_DSA)
def test_a_verifier_accepts_only_its_configured_algorithms(alg):
    key = SigningKey.generate(alg)
    token = jwt.encode(tokens(key, key)[jwt.AUTH_TOKEN], key, jwt.AUTH_TOKEN)
    with pytest.raises(VerificationError) as refused:
        jwt.verify(
            token,
            jwks([key]),
            jwt.AUTH_TOKEN,
            T0,
            AuthTokenClaims,
            algorithms=("Ed25519", "ES256"),
        )
    assert refused.value.code == "unsupported_algorithm"
    assert jwt.verify(
        token,
        jwks([key]),
        jwt.AUTH_TOKEN,
        T0,
        AuthTokenClaims,
        algorithms=(alg,),
    )


def test_a_mixed_jwks_verifies_each_key_under_its_own_algorithm():
    ed, ml = SigningKey.generate(), SigningKey.generate("ML-DSA-65")
    # A key of a parameter set not supported, which no token names, is
    # passed over (`#jwks-discovery-and-caching`).
    unsupported = Jwk(kty="AKP", alg="ML-DSA-87", pub="AA", kid="other")
    keys = jwks([ed, ml]).model_copy(
        update={"keys": [*jwks([ed, ml]).keys, unsupported]}
    )
    assert [k.kty for k in keys.keys] == ["OKP", "AKP", "AKP"]
    for key in (ed, ml):
        claims = tokens(key, key)[jwt.PERSON_TOKEN]
        token = jwt.encode(claims, key, jwt.PERSON_TOKEN)
        assert jwt.decode(token).header.alg == key.alg
        assert (
            jwt.verify(token, keys, jwt.PERSON_TOKEN, T0, PersonTokenClaims)
            == claims
        )


# endregion
# region configuration


def person_server(key, **options) -> PersonServer:
    return PersonServer(
        PS,
        key,
        MemoryStore(),
        subject_secret=b"s",
        agent_providers=["https://agents.example"],
        http=httpx.AsyncClient(),
        **options,
    )


def test_the_default_configuration_is_unchanged():
    key = SigningKey.generate()
    assert key.alg == "Ed25519" and key.public_jwk.kty == "OKP"
    server = person_server(key)
    assert server.identity.key is key
    assert server.jwks().keys == [key.public_jwk]
    assert server.algorithms == DEFAULT_ALGORITHMS
    token = server.identity.token(
        tokens(key, key)[jwt.PERSON_TOKEN], jwt.PERSON_TOKEN
    )
    assert jwt.decode(token).header.alg == "Ed25519"


@pytest.mark.parametrize("alg", ML_DSA)
def test_a_server_signs_with_its_first_key_and_publishes_every_key(alg):
    ml, ed, old = (
        SigningKey.generate(alg),
        SigningKey.generate(),
        SigningKey.generate(),
    )
    server = person_server([ml, ed], previous_keys=[old])
    assert server.identity.key is ml
    assert [k.kid for k in server.jwks().keys] == [ml.kid, ed.kid, old.kid]
    claims = tokens(ml, ml)[jwt.PERSON_TOKEN]
    token = server.identity.token(claims, jwt.PERSON_TOKEN)
    assert jwt.decode(token).header.alg == alg
    assert (
        server.identity.verify_own(
            token, jwt.PERSON_TOKEN, T0, PersonTokenClaims
        )
        == claims
    )
    # What its Ed25519 key signed still verifies against the same set.
    by_ed = jwt.encode(claims, ed, jwt.PERSON_TOKEN)
    assert server.identity.verify_own(
        by_ed, jwt.PERSON_TOKEN, T0, PersonTokenClaims
    )
    # The same key twice is published once.
    assert len(person_server([ml, ml]).jwks().keys) == 1


@pytest.mark.parametrize(
    "algorithms", [["none"], ["HS256"], ["EdDSA"], ["ML-DSA-44"], []]
)
def test_a_server_accepts_only_algorithms_this_library_verifies(algorithms):
    with pytest.raises(ValueError):
        person_server(SigningKey.generate(), algorithms=algorithms)


def test_a_server_accepts_what_it_signs_with():
    with pytest.raises(ValueError, match="accepts what it signs with"):
        person_server(SigningKey.generate("ML-DSA-65"), algorithms=["Ed25519"])
    with pytest.raises(ValueError, match="at least one key"):
        person_server([])


# endregion
# region request signatures


def signed_get(
    key: SigningKey, signature_key: str, params: str
) -> dict[str, str]:
    """A GET signed with `params` in its signature parameters, built by hand
    so a test can carry what `httpsig.sign` never writes."""
    covered = '("@method" "@authority" "@path" "signature-key")'
    base = "\n".join(
        (
            '"@method": GET',
            '"@authority": as.example',
            '"@path": /pending/1',
            f'"signature-key": {signature_key}',
            f'"@signature-params": {covered}{params}',
        )
    )
    signature = base64.b64encode(key.sign(base.encode())).decode()
    return {
        "signature-key": signature_key,
        "signature-input": f"sig={covered}{params}",
        "signature": f"sig=:{signature}:",
    }


@pytest.mark.parametrize("alg", ML_DSA)
async def test_an_ml_dsa_request_signature_verifies_by_its_published_key(alg):
    server = SigningKey.generate(alg)
    url = "https://as.example/pending/1"
    signature_key = httpsig.jwks_uri_key(PS, "aauth-person.json", server.kid)
    headers = httpsig.sign(
        server, signature_key, "POST", url, body=b"{}", created=100
    )

    async def resolve(issuer: str, dwk: str, kid: str) -> Jwk:
        return server.public_jwk

    verified = await httpsig.verify(
        httpsig.SignedRequest("POST", url, headers, b"{}"), 100, resolve
    )
    assert verified.jwk == server.public_jwk
    assert verified.thumbprint == server.kid
    tampered = httpsig.SignedRequest("POST", url, headers, b'{"a":1}')
    with pytest.raises(VerificationError):
        await httpsig.verify(tampered, 100, resolve)


@pytest.mark.parametrize("alg", ML_DSA)
async def test_an_ml_dsa_agent_signs_with_the_key_in_its_token(alg):
    provider, agent = SigningKey.generate(alg), SigningKey.generate(alg)
    token = jwt.encode(
        tokens(provider, agent)[jwt.AGENT_TOKEN], provider, jwt.AGENT_TOKEN
    )
    url = "https://ps.example/aauth/mission"
    headers = httpsig.sign(
        agent, httpsig.jwt_key(token), "GET", url, created=100
    )
    verified = await httpsig.verify(
        httpsig.SignedRequest("GET", url, headers), 100
    )
    assert verified.scheme == "jwt" and verified.thumbprint == agent.kid
    assert verified.jwk.kty == "AKP" and verified.jwk.alg == alg


async def test_the_alg_signature_parameter_is_never_read():
    """RFC 9421 section 3.3.7: a JOSE algorithm comes from the key, so an
    `alg` parameter naming another algorithm changes nothing."""
    key = SigningKey.generate("ML-DSA-65")
    signature_key = httpsig.jwks_uri_key(PS, "aauth-person.json", key.kid)
    headers = signed_get(key, signature_key, ';created=100;alg="ed25519"')

    async def resolve(issuer: str, dwk: str, kid: str) -> Jwk:
        return key.public_jwk

    request = httpsig.SignedRequest(
        "GET", "https://as.example/pending/1", headers
    )
    verified = await httpsig.verify(request, 100, resolve)
    assert verified.jwk.alg == "ML-DSA-65"


async def test_a_verifier_not_accepting_ml_dsa_names_what_it_accepts():
    provider, agent = SigningKey.generate(), SigningKey.generate("ML-DSA-65")
    token = jwt.encode(
        tokens(provider, agent)[jwt.AGENT_TOKEN], provider, jwt.AGENT_TOKEN
    )
    url = "https://ps.example/aauth/mission"
    headers = httpsig.sign(
        agent, httpsig.jwt_key(token), "GET", url, created=T0
    )
    with pytest.raises(Unauthorized) as refused:
        await verify_agent(
            httpsig.SignedRequest("GET", url, headers),
            Discovery(httpx.AsyncClient()),
            {"https://agents.example"},
            T0,
            algorithms=("Ed25519", "ES256"),
        )
    assert refused.value.error == "unsupported_algorithm"
    assert refused.value.headers == {
        "Accept-Signature-Alg": '"Ed25519", "ES256"'
    }


# endregion
# region end to end


@pytest.mark.parametrize("alg", ML_DSA)
async def test_a_person_server_on_ml_dsa_runs_a_mission_end_to_end(alg):
    world = World(alg=alg)
    mission = await world.approved_mission(budget=100_000)
    person_token = mission.person_tokens[RESOURCE]
    assert jwt.decode(person_token).header.alg == alg
    issued = await world.ask(mission, 60_000)
    assert issued.status_code == 200, issued.text
    token = body(issued, AuthTokenAnswer).auth_token
    assert jwt.decode(token).header.alg == alg
    claims = jwt.verify(
        token, world.ps.jwks(), jwt.AUTH_TOKEN, world.now, AuthTokenClaims
    )
    assert claims.cnf.jwk == world.agent_key.public_jwk
    assert await world.spent(mission.s256) == 60_000


async def test_a_person_server_on_ml_dsa_serves_ed25519_agents():
    world = World(
        ps_key=[SigningKey.generate("ML-DSA-65"), SigningKey.generate()]
    )
    mission = await world.approved_mission(budget=100_000)
    issued = await world.ask(mission, 10_000)
    assert issued.status_code == 200, issued.text
    token = body(issued, AuthTokenAnswer).auth_token
    assert jwt.decode(token).header.alg == "ML-DSA-65"
    assert jwt.decode(world.agent_token).header.alg == "Ed25519"


@pytest.mark.parametrize("alg", ML_DSA)
async def test_both_servers_publish_what_they_accept(alg):
    world = World(alg=alg)
    expected = list(DEFAULT_ALGORITHMS)
    for url, model in (
        (f"{PS}/.well-known/aauth-person.json", PersonServerMetadata),
        (f"{AS}/.well-known/aauth-access.json", AccessServerMetadata),
    ):
        metadata = body(await world.http.get(url), model)
        assert metadata.accept_signature_algs == expected
        extension = (
            "signing_alg_values_supported",
            "http_signature_alg_values_supported",
        )
        assert not set(extension) & set(metadata.model_dump(exclude_none=True))
        keys = (await world.http.get(metadata.jwks_uri)).json()["keys"]
        assert [k["kty"] for k in keys] == ["AKP"]
        assert keys[0]["alg"] == alg and "priv" not in keys[0]


# endregion
# region access server


@pytest.mark.parametrize("alg", ML_DSA)
async def test_the_access_server_on_ml_dsa_issues_for_a_ml_dsa_person_server(
    alg,
):
    """Every verification the Access Server makes, under ML-DSA: the Person
    Server's signed POST /token (`verify_server`), the resource token, the
    agent token and the presented person token; and the auth token it signs,
    which the Person Server verifies."""
    world = World(alg=alg)
    inline(world)
    mission = await world.approved_mission(budget=100_000)
    issued = await world.follow(await world.ask(mission, 60_000, aud=AS))
    assert issued.status_code == 200, issued.text
    token = body(issued, AuthTokenAnswer).auth_token
    assert jwt.decode(token).header.alg == alg
    claims = read(token, AuthTokenClaims)
    assert claims.iss == AS and claims.ps == PS
    assert claims.cnf.jwk == world.agent_key.public_jwk


@pytest.mark.parametrize("alg", ML_DSA)
async def test_the_access_server_polls_a_ml_dsa_person_server(alg):
    """The Person Server's signed GET of a pending request (`verify_server`
    on poll), under ML-DSA."""
    world = World(policy=lambda request: Verdict.approval(), alg=alg)
    inline_ran: list[str] = []

    async def kick(tenant, approval) -> None:
        inline_ran.append(approval.id)

    world.ps._on_federate = kick
    mission = await world.approved_mission(budget=100_000)
    asked = await world.ask(mission, 60_000, aud=AS)
    due = await world.ps.federation_due(TENANT, inline_ran[0])
    assert due is not None
    fed, jkt = due
    client = world.ps.access_server_client()
    metadata = await client.discover(fed.access_server)
    assert isinstance(metadata, AccessServerMetadata)
    outcome = await client.request(fed, jkt, metadata)
    assert outcome.step.value == "pending"
    await world.ps.record_federation(TENANT, inline_ran[0], outcome)
    [pending] = list(world.access_store.requests.values())
    await world.access.decide(pending.id, True, decided_by="flight-sector")
    assert outcome.location is not None
    outcome = await client.poll(outcome.location, fed, jkt, metadata)
    assert outcome.step.value == "issued"
    await world.ps.record_federation(TENANT, inline_ran[0], outcome)
    collected = await world.follow(asked)
    assert collected.status_code == 200, collected.text
    assert (
        jwt.decode(body(collected, AuthTokenAnswer).auth_token).header.alg
        == alg
    )


async def test_an_ed25519_access_server_takes_a_ml_dsa_person_server():
    world = World(ps_key=SigningKey.generate("ML-DSA-65"))
    inline(world)
    mission = await world.approved_mission(budget=100_000)
    issued = await world.follow(await world.ask(mission, 60_000, aud=AS))
    assert issued.status_code == 200, issued.text
    token = body(issued, AuthTokenAnswer).auth_token
    assert jwt.decode(token).header.alg == "Ed25519"


async def test_an_access_server_not_accepting_ml_dsa_refuses_its_signature():
    world = World(
        ps_key=SigningKey.generate("ML-DSA-65"),
        as_algorithms=("Ed25519", "ES256"),
    )
    inline(world)
    mission = await world.approved_mission(budget=100_000)
    asked = await world.follow(await world.ask(mission, 60_000, aud=AS))
    # The Access Server refused the Person Server's ML-DSA request
    # signature, and the Person Server relays its refusal.
    assert asked.status_code == 401, asked.text
    assert problem(asked).error == "unsupported_algorithm"
    signed = world.ps.identity.signed("POST", f"{AS}/token", b"{}", world.now)
    refused = await world.http.post(
        f"{AS}/token", content=b"{}", headers=signed
    )
    assert refused.status_code == 401
    assert refused.headers["accept-signature-alg"] == '"Ed25519", "ES256"'


async def test_an_access_server_signs_with_an_ml_dsa_key():
    world = World(as_key=SigningKey.generate("ML-DSA-65"))
    assert world.access.identity.key.alg == "ML-DSA-65"
    inline(world)
    mission = await world.approved_mission(budget=100_000)
    issued = await world.follow(await world.ask(mission, 60_000, aud=AS))
    assert issued.status_code == 200, issued.text
    token = body(issued, AuthTokenAnswer).auth_token
    assert jwt.decode(token).header.alg == "ML-DSA-65"
    assert jwt.verify(
        token, world.access.jwks(), jwt.AUTH_TOKEN, world.now, AuthTokenClaims
    )


async def test_a_ml_dsa_access_servers_token_is_refused_by_a_person_server_not_accepting_it():
    world = World(
        as_key=SigningKey.generate("ML-DSA-65"),
        ps_algorithms=("Ed25519", "ES256"),
    )
    inline(world)
    mission = await world.approved_mission(budget=100_000)
    issued = await world.follow(await world.ask(mission, 60_000, aud=AS))
    assert issued.status_code == 502, issued.text
    assert "ML-DSA-65 is not accepted" in (problem(issued).detail or "")
    assert await world.spent(mission.s256) == 0


# endregion


def test_forge_signs_under_its_keys_algorithm():
    key = SigningKey.generate("ML-DSA-65")
    token = forge({"iss": PS}, key, jwt.AUTH_TOKEN)
    assert jwt.decode(token).header.alg == "ML-DSA-65"
