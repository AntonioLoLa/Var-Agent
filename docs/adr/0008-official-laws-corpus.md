# 0008. Retrieve from the official Laws of the Game, built locally

**Status:** accepted

## Context

The RAG corpus was 21 paraphrases of the IFAB Laws of the Game, written for this project. They
were short and tagged by hand, so retrieval worked, but nobody had checked them against the
text, and an agent that reasons over our own summaries of the law is only as right as the
summaries. Checking them showed they were not: they stated handball exceptions that the
2026/27 Laws no longer spell out.

The IFAB publishes the Laws as a free PDF, but the booklet "may not be reproduced or
translated in whole or in part in any manner without the permission of The IFAB".

## Decision

- Build the corpus from the official PDF on the user's machine (`var-agent laws`, run by the
  `laws` one-shot service on `make up`) and never commit the PDF or its text;
  `data/laws/official/` is git-ignored.
- Pin the edition by URL and sha256. Page ranges and sub-headings are written for that file;
  a different file fails the build instead of producing silently wrong chunks.
- Chunk along the Laws' own structure (numbered sections, listed sub-headings, introductions),
  split long sections on paragraph boundaries and keep lists with their introduction. Ids are
  readable and stable within an edition (`law12_dogso`), and every chunk keeps its page.
- Map incident subtypes to chunks by id prefix in code; the mapping is metadata, not law text.
- Rank the whole corpus and filter by subtype before taking the top 6 (was 4).
- Keep the paraphrases as a fallback for tests and for a clone without network, flagged in
  `/api/health` and the UI. The eval refuses to run on them.
- Set Ollama's `num_ctx` explicitly and cap `num_predict`: longer law text must not be
  truncated silently, and a stuck generation must not hang the eval.

## Consequences

- Decisions cite the real text with a page number. On the held-out test set accuracy stayed
  at 77%, missed overturns fell from 28-39% to 17% and law recall rose to 97%; wrong
  overturns were 6%.
- Prompts are longer: about 1.4 s more per decision on a local GPU.
- A new edition of the Laws needs a new pin and a check of the page ranges and sub-headings,
  and the eval labels (`expected_law_ids`) may need remapping.
- The illustrations in the booklet carry guidance (the handball examples) that text
  extraction loses.
- `make up` needs network once to download the PDF; without it the stack still starts, on the
  fallback.
