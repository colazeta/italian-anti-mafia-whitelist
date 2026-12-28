"""Restrictions on single-population attribution, independent of raw acquisition."""

# Matera, protected job 161914527451. The first file contains 254 listings
# and 33 requests. The second contains 33 requests and 67 updates: two
# distinct statuses already supported within the applicant series.
EXCLUDED_ROLES = {
    "466a6c87f281dd8f98935dcd563c7085ac14793bc62ac5b037590f7f782fec70": frozenset({"listed", "applicant"}),
    "d9eaa4e4a46d479bad8a04346a092a89b0208b12773e58095226cfc0d54649fb": frozenset({"listed"}),
}


def needs_review(originals):
    return any(role in EXCLUDED_ROLES.get(sha, ()) for role, sha in originals.items())


def require_compatible(rows):
    """Check each resource, including those nested inside a source bundle."""
    for row in rows:
        role = row.get("population_scope")
        if any(needs_review({role: part.get("sha256")})
               for part in (row, *(row.get("resources") or {}).values())):
            raise ValueError("Mixed attachment requires population review")
