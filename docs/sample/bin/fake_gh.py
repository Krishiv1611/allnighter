"""Stands in for GitHub's tool. It knows one private repository and never uses the internet."""
import json, sys
words = " ".join(sys.argv[1:])
if words.startswith("api repos/asha/menu-guard-allnighter"):
    print(json.dumps({"full_name": "asha/menu-guard-allnighter", "private": True, "permissions": {"admin": True, "push": True}}))
elif words.startswith("auth"):
    print("")
else:
    print("HTTP 404: the stand-in doesn't know this", file=sys.stderr); sys.exit(1)
