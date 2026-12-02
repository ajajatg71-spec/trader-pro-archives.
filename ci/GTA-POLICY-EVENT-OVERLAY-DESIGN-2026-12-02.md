# Trader Pro 2.0 — GTA policy-event overlay design (2 December 2026)

## Purpose

Add a read-only policy-event context layer to research and risk dashboards. It translates analyst-verified trade and industrial-policy measures into timestamped context for asset/sector research. It must not be an order signal, execution trigger, portfolio allocation rule, or substitute for broker/market-data validation.

## Data contract

Store each GTA intervention as an external observation with:
- source namespace and immutable GTA intervention ID;
- state-act ID and source/reference URL;
- title, intervention type, MAST chapter and GTA evaluation;
- implementing and affected jurisdictions;
- affected HS products and CPC sectors (never mix HS goods codes with CPC sector IDs);
- announced, implemented, removed and last-modified timestamps;
- lifecycle state (proposed / in force / revoked) and latest-action marker;
- source provenance, retrieved-at timestamp and raw-source checksum;
- analyst review state and internal relevance assessment.

Preserve each source update as a separate versioned observation. Do not overwrite an earlier description; use `(source, intervention_id, modified, order)` as the natural version key where available, and deduplicate repeated ticker rows that carry the same intervention/update timestamp.

## Lifecycle and event semantics

Keep distinct dimensions:
1. Announcement time — when the government announced the measure.
2. Effective time — when the measure legally takes effect.
3. Record modification time — when GTA changed its observation.
4. Lifecycle — proposed, in force, revoked/removed.

A ticker update marked `new` or `changed` describes the source-record update, not necessarily a new policy. A measure can pre-date the ticker window and still have a newly recorded extension, review or amendment. Always fetch the full intervention timeline before treating it as a new event.

GTA evaluation Red/Amber/Green is a trade-policy assessment, not an investment recommendation or a signed market direction. Preserve its label and do not translate it into long/short.

## Relevance mapping

Apply rules in order:
- Country/region exposure: issuer domicile, listing, revenue/geography and portfolio exposure map to implementing/affected jurisdiction.
- Product exposure: map issuer activities to HS codes for specific goods and CPC for broad sectors/services.
- Supply-chain exposure: represent first-order counterparties only when sourced; never infer a complete supply chain from a broad code match.
- Event class: tariff/trade defence/export controls/subsidy/investment measure.
- Time horizon: announced vs effective vs under investigation; proposed events stay scenario-only.

Each relevance edge carries its own basis, confidence, mapping version, reviewer, and evidence links. No confidence score may be presented without explainable evidence.

## Risk consumption

Initial use is a non-blocking context panel in research, portfolio review and risk review:
- show event headline, source date, effective date/status, affected countries/products, GTA rating, original source;
- show stale-data warning and source coverage;
- allow user dismissal/annotation and mark reviewed;
- never adjust sizing, submit orders, override kill-switches, or bypass Risk Management;
- only a future separately approved release may expose a bounded alert into risk workflow, still requiring human review and independent validation.

## Freshness and ingestion

Use the GTA ticker as a discovery feed; then retrieve the complete intervention before persistence. Schedule incremental polling by `date_modified_gte`, keep an overlap window, deduplicate on intervention/version key, and periodically reconcile a broader range to recover pagination/late arrivals. Capture quota/coverage notices, API pagination, record provenance and retrieval timestamp.

Never interpret an empty or partial ticker page as proof that no policy change exists. Maintain source status: current / delayed / quota-limited / unavailable.

## Current discovery examples — 2 December 2026

The live GTA ticker returned 60 rows for records modified since 25 November across USA, EU and China, with pagination remaining. Relevant verified records inspected:
- China legged-robot export licensing (GTA 163200): announced 30 Nov; effective 29 Dec 2026; dual-use licensing; China; 141 affected jurisdictions. It is not yet in force.
- U.S. proposed Section 301 modifications on Brazil (GTA 163165 aircraft; GTA 163166 sugar): announced 25 Nov; proposed, not in force. Aircraft lines cover HS headings 8801/8802 with 10 additional percentage points proposed; sugar lines include HS 1701/1702/2106 with specific per-kg duties. A proposal must remain a scenario and not be represented as enacted law.
- EU anti-dumping investigation on sustainable aviation fuel from China and Singapore (GTA 163154): initiated 27 Nov; investigation only, not a duty in force.
- EU anti-dumping investigation on automotive glass from China (GTA 163151): initiated 26 Nov; investigation only.
- EU dual-use export restrictions (GTA 163039) entered into force 27 Nov and added 15 Russia-linked entities; separate GTA 163042 records the delisting of one Chinese entity. These are separate changes with opposite affected parties, not one generic “sanctions increase” signal.

These examples are discovery evidence, not a complete global policy feed. The GTA ticker returned pagination (`next_offset=60`); the next page was not part of this initial design pass. Some GTA records point to primary documents but have `official_source=false` at record-level metadata; store primary citation URLs and do not mislabel GTA record review status as government-source verification.

## Acceptance gates

Before implementation:
- confirm source/API plan, license and quota budget;
- confirm database ownership and migration sequencing;
- define approved HS/CPC, issuer-to-sector and portfolio exposure mapping;
- establish source-version and deletion/revocation semantics;
- add idempotent ingestion, pagination recovery, provenance and freshness monitoring;
- provide unit and integration coverage for lifecycle, duplicate updates, timezone, stale/partial feeds, and HS/CPC separation;
- security review of outbound calls, stored payloads and dashboard authorization.

No new production migration, provider secret, order path or LLM key is required for this read-only design note.

## Decision

Proceed with an additive prototype only after the current R120 Neon validation gate is resolved. Until then, keep this specification separate from production schema and consume GTA only for research/analysis.