# Source Policy

## Trusted Source Classes
- OpenStax
- MIT OCW
- Official documentation
- University courses
- NIST and CISA
- Government sources
- Public domain books
- Open educational resources
- User-owned uploads
- Approved manually curated notes

## Lower-Trust Source Classes
- Random blogs
- Social media
- Forums
- Unsourced AI answers
- Content farms

## Source Metadata
Store source title, author or publisher when known, URL or local owner reference, source class, review status, freshness window, citation note, license or copyright note, ingestion time, and source quality rating.

## RAG Requirements
- RAG is core architecture, not a later add-on.
- Only approved text files and user-owned uploads should be ingested.
- Chunk sources cleanly with stable chunk IDs.
- Retrieve chunks for lessons and quick answers when available.
- Show when no source chunks were used.
- Do not blindly trust retrieved text.
- Rank source quality and expose lower-confidence retrievals.

## Freshness Rules
Fast-changing domains require freshness checks before strong claims: AI, cybersecurity, cloud tools, law, medicine, finance, and current events.

## Citation Rules
- Show source visibility when source chunks influence an answer.
- Do not pretend unsourced material is verified.
- Prefer summaries and citation notes over copying large source passages.

## Copyright Rules
- Do not copy full copyrighted courses or books into generated lessons.
- Prefer public domain, OER, official excerpts, summaries, and user-owned material.

## Upload Ownership Rules
- Uploaded files are owner-scoped.
- Uploaded files are not globally visible.
- Non-admins must not browse another user's uploads.
- Admin review access must be explicitly gated and audited.
