"""Publication task names and required checks shared with the CLI parser."""

INVITATION = ("expertise", "time", "conflicts_clear", "confidentiality", "review_authorized",
              "co_review_authorized", "agent_use_authorized")
AUTHOR = ("contributions", "ordering", "all_authors_approved", "accountability",
          "competing_interests", "source_provenance", "adverse_findings", "text_reuse",
          "material_permissions", "tool_input_permission", "tool_disclosure")
REPLY = ("original_requests", "revision_locations", "editor_private_separated", "public_redaction",
         "reuse_permissions", "author_approved")
SUBMISSION = ("venue_identity", "funder_open_access", "related_disclosure",
              "method_publication_policy", "distribution_policy")
OUTREACH = ("version_public", "authorized_scope", "claims_checked", "record_link", "author_approved")

TASKS = {
    "review-intake": INVITATION, "submission": SUBMISSION, "responsibility": AUTHOR,
    "public-reply": REPLY, "correction": (), "outreach": OUTREACH,
}
