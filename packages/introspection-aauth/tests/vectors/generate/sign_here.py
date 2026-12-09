"""The half of ../hellocoop.json this package signs: reads the keys and
requests generate.mjs passes on stdin, writes their signed headers."""

import json
import sys

from introspection_aauth.protocol import SigningKey, httpsig
from introspection_aauth.protocol.keys import b64url_decode


def main() -> None:
    task = json.load(sys.stdin)
    signed = {}
    for name, key in task["keys"].items():
        signing_key = SigningKey.from_seed(
            b64url_decode(key["seed"]), key["alg"]
        )
        signed[name] = [
            {
                "body": case["body"],
                "content_type": "application/json" if case["body"] else None,
                "headers": httpsig.sign(
                    signing_key,
                    httpsig.jwt_key(key["jwt"]),
                    case["method"],
                    case["url"],
                    body=case["body"].encode() if case["body"] else None,
                    created=task["created"],
                ),
                "method": case["method"],
                "url": case["url"],
            }
            for case in task["requests"]
        ]
    json.dump(signed, sys.stdout)


if __name__ == "__main__":
    main()
